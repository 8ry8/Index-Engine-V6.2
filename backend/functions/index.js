/**
 * EFNAI Index Engine: billing + entitlement backend (Cloud Functions for Firebase, 2nd gen).
 *
 * Source of truth for plans and the free-tier limit. Clients can read their own
 * users/{uid} document but cannot write `entitlement` or `usage` (see backend/firestore.rules).
 *
 * Configure (placeholders until you provide real values):
 *   firebase functions:secrets:set STRIPE_SECRET_KEY
 *   firebase functions:secrets:set STRIPE_WEBHOOK_SECRET
 *   backend/functions/.env  ->  PRICE_DAILY, PRICE_WEEKLY, PRICE_MONTHLY, PRICE_ANNUAL, TRIAL_DAYS, FREE_FILE_LIMIT
 */
'use strict';
const { onCall, onRequest, HttpsError } = require('firebase-functions/v2/https');
const { defineSecret } = require('firebase-functions/params');
const admin = require('firebase-admin');

admin.initializeApp();
const db = admin.firestore();

const STRIPE_SECRET_KEY = defineSecret('STRIPE_SECRET_KEY');
const STRIPE_WEBHOOK_SECRET = defineSecret('STRIPE_WEBHOOK_SECRET');

const FREE_FILE_LIMIT = Number(process.env.FREE_FILE_LIMIT || 15);
const TRIAL_DAYS = Number(process.env.TRIAL_DAYS || 7);
const PLAN_PRICES = {
  daily: process.env.PRICE_DAILY || 'price_PLACEHOLDER_DAILY',
  weekly: process.env.PRICE_WEEKLY || 'price_PLACEHOLDER_WEEKLY',
  monthly: process.env.PRICE_MONTHLY || 'price_PLACEHOLDER_MONTHLY',
  annual: process.env.PRICE_ANNUAL || 'price_PLACEHOLDER_ANNUAL',
};
const PLAN_BY_PRICE = Object.fromEntries(Object.entries(PLAN_PRICES).map(([plan, price]) => [price, plan]));

function stripeClient() {
  return require('stripe')(STRIPE_SECRET_KEY.value());
}
function requireAuth(request) {
  if (!request.auth) throw new HttpsError('unauthenticated', 'Sign in required.');
  return request.auth.uid;
}
function entitlementActive(ent, now = Date.now()) {
  if (!ent) return false;
  if (ent.status === 'trialing') return Number(ent.trialEndsAt) > now;
  if (ent.status === 'active') return !Number(ent.periodEnd) || Number(ent.periodEnd) > now;
  return false;
}
function safeReturnUrl(url) {
  const allowed = (process.env.ALLOWED_RETURN_ORIGINS || '').split(',').map(s => s.trim()).filter(Boolean);
  try {
    const u = new URL(url);
    if (allowed.length && !allowed.includes(u.origin)) throw new Error('origin');
    return u.toString();
  } catch (e) {
    throw new HttpsError('invalid-argument', 'Return URL is not allowed.');
  }
}

/** Atomically counts one distinct file name against the free tier. Idempotent per fileKey. */
exports.consumeFile = onCall(async (request) => {
  const uid = requireAuth(request);
  const key = String((request.data && request.data.fileKey) || '').slice(0, 300);
  if (!key) throw new HttpsError('invalid-argument', 'fileKey required.');
  const ref = db.doc(`users/${uid}`);
  return db.runTransaction(async (tx) => {
    const snap = await tx.get(ref);
    const data = snap.exists ? snap.data() : {};
    const keys = (data.usage && data.usage.keys) || [];
    if (entitlementActive(data.entitlement) || keys.includes(key)) return { keys, entitled: entitlementActive(data.entitlement) };
    if (keys.length >= FREE_FILE_LIMIT) throw new HttpsError('resource-exhausted', 'Free limit reached.');
    const next = keys.concat([key]);
    tx.set(ref, { usage: { keys: next, updatedAt: Date.now() } }, { merge: true });
    return { keys: next, entitled: false };
  });
});

exports.createCheckoutSession = onCall({ secrets: [STRIPE_SECRET_KEY] }, async (request) => {
  const uid = requireAuth(request);
  const { planId, successUrl, cancelUrl } = request.data || {};
  const price = PLAN_PRICES[planId];
  if (!price) throw new HttpsError('invalid-argument', 'Unknown plan.');
  const stripe = stripeClient();
  const ref = db.doc(`users/${uid}`);
  const snap = await ref.get();
  const data = snap.exists ? snap.data() : {};
  let customer = data.billing && data.billing.stripeCustomerId;
  if (!customer) {
    const created = await stripe.customers.create({ email: request.auth.token.email, metadata: { uid } });
    customer = created.id;
    await ref.set({ billing: { stripeCustomerId: customer } }, { merge: true });
  }
  const trialUsed = !!(data.entitlement && data.entitlement.trialUsed);
  const session = await stripe.checkout.sessions.create({
    mode: 'subscription',
    customer,
    client_reference_id: uid,
    line_items: [{ price, quantity: 1 }],
    subscription_data: Object.assign({ metadata: { uid, planId } }, trialUsed ? {} : { trial_period_days: TRIAL_DAYS }),
    success_url: safeReturnUrl(successUrl),
    cancel_url: safeReturnUrl(cancelUrl),
    allow_promotion_codes: true,
  });
  return { url: session.url };
});

exports.createPortalSession = onCall({ secrets: [STRIPE_SECRET_KEY] }, async (request) => {
  const uid = requireAuth(request);
  const snap = await db.doc(`users/${uid}`).get();
  const customer = snap.exists && snap.data().billing && snap.data().billing.stripeCustomerId;
  if (!customer) throw new HttpsError('failed-precondition', 'No billing account yet.');
  const session = await stripeClient().billingPortal.sessions.create({
    customer,
    return_url: safeReturnUrl((request.data || {}).returnUrl),
  });
  return { url: session.url };
});

/** Stripe is the source of truth: every subscription change rewrites the user's entitlement. */
exports.stripeWebhook = onRequest({ secrets: [STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET] }, async (req, res) => {
  const stripe = stripeClient();
  let event;
  try {
    event = stripe.webhooks.constructEvent(req.rawBody, req.headers['stripe-signature'], STRIPE_WEBHOOK_SECRET.value());
  } catch (err) {
    res.status(400).send('Invalid signature');
    return;
  }
  if (event.type.startsWith('customer.subscription.')) {
    const sub = event.data.object;
    let uid = sub.metadata && sub.metadata.uid;
    if (!uid) {
      const q = await db.collection('users').where('billing.stripeCustomerId', '==', sub.customer).limit(1).get();
      uid = q.empty ? null : q.docs[0].id;
    }
    if (uid) {
      const price = sub.items.data[0] && sub.items.data[0].price && sub.items.data[0].price.id;
      const ending = ['canceled', 'unpaid', 'incomplete_expired'].includes(sub.status);
      const entitlement = {
        status: ending ? 'canceled' : (sub.status === 'trialing' ? 'trialing' : (sub.status === 'active' || sub.status === 'past_due' ? 'active' : 'free')),
        plan: PLAN_BY_PRICE[price] || (sub.metadata && sub.metadata.planId) || null,
        trialUsed: true,
        trialEndsAt: sub.trial_end ? sub.trial_end * 1000 : 0,
        periodEnd: sub.current_period_end ? sub.current_period_end * 1000 : 0,
        source: 'stripe',
        updatedAt: Date.now(),
      };
      await db.doc(`users/${uid}`).set({ entitlement }, { merge: true });
    }
  }
  res.json({ received: true });
});

/**
 * Apple App Store / Google Play receipt verification for the native apps.
 * Placeholder until store credentials exist: it refuses rather than trusting the client.
 * Implement with App Store Server API (JWT) and Google Play Developer API (androidpublisher),
 * then write entitlement { status:'active', plan, periodEnd, source:'apple'|'google' }.
 */
exports.verifyStorePurchase = onCall(async (request) => {
  requireAuth(request);
  throw new HttpsError('unimplemented', 'Store receipt verification is not configured yet.');
});
