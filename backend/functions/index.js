/**
 * EFNAI Index Engine v9.1.0.1: billing, entitlement, promo codes, store IAP & admin policy backend
 * (Cloud Functions for Firebase, 2nd gen — Node 22).
 *
 * Source of truth for plans, free-tier quota, promo codes, and global admin tab-lock / paywall policy.
 * Clients can read their own `users/{uid}` document and `config/app`, while `entitlement`, `usage`,
 * `billing`, `role`, `promoCodes`, and `adminAudit` are governed server-side (see backend/firestore.rules).
 *
 * Configure:
 *   firebase functions:secrets:set STRIPE_SECRET_KEY
 *   firebase functions:secrets:set STRIPE_WEBHOOK_SECRET
 *   firebase functions:secrets:set GOOGLE_PLAY_SERVICE_ACCOUNT_JSON   # optional, for Android Play Billing
 *   backend/functions/.env -> PRICE_DAILY, PRICE_WEEKLY, PRICE_MONTHLY, PRICE_ANNUAL, TRIAL_DAYS,
 *                             FREE_FILE_LIMIT, ALLOWED_RETURN_ORIGINS, ADMIN_EMAILS,
 *                             APPLE_BUNDLE_ID, ANDROID_PACKAGE_NAME
 */
'use strict';

const crypto = require('node:crypto');
const { onCall, onRequest, HttpsError } = require('firebase-functions/v2/https');
const { defineSecret } = require('firebase-functions/params');
const admin = require('firebase-admin');

if (!admin.apps.length) {
  admin.initializeApp();
}
const db = admin.firestore();

const STRIPE_SECRET_KEY = defineSecret('STRIPE_SECRET_KEY');
const STRIPE_WEBHOOK_SECRET = defineSecret('STRIPE_WEBHOOK_SECRET');
const GOOGLE_PLAY_SERVICE_ACCOUNT_JSON = defineSecret('GOOGLE_PLAY_SERVICE_ACCOUNT_JSON');

const DEFAULT_FREE_FILE_LIMIT = Number(process.env.FREE_FILE_LIMIT || 15);
const DEFAULT_TRIAL_DAYS = Number(process.env.TRIAL_DAYS || 7);
const BUNDLE_ID_APPLE = process.env.APPLE_BUNDLE_ID || 'org.efnai.indexengine';
const PACKAGE_NAME_ANDROID = process.env.ANDROID_PACKAGE_NAME || 'org.efnai.indexengine';

const TAB_IDS = [
  'dashboard',
  'constructor',
  'ingest',
  'queue',
  'search',
  'cleanup',
  'packages',
  'ledger',
  'settings',
];
const VALID_LOCK_MODES = new Set(['unlocked', 'quiz', 'hard']);

const SEED_ADMIN_EMAILS = [
  'b@pulselaw.me',
  'brian.kingbsk@gmail.com',
  'brianking00999@gmail.com',
  'brianking0099@gmail.com',
  'briansking@me.com',
];

const PLAN_DAYS = {
  daily: 1,
  weekly: 7,
  monthly: 30,
  annual: 365,
  lifetime: 36500,
};

const PLAN_PRICES = {
  daily: process.env.PRICE_DAILY || 'price_PLACEHOLDER_DAILY',
  weekly: process.env.PRICE_WEEKLY || 'price_PLACEHOLDER_WEEKLY',
  monthly: process.env.PRICE_MONTHLY || 'price_PLACEHOLDER_MONTHLY',
  annual: process.env.PRICE_ANNUAL || 'price_PLACEHOLDER_ANNUAL',
};
const PLAN_BY_PRICE = Object.fromEntries(
  Object.entries(PLAN_PRICES).map(([plan, price]) => [price, plan])
);

const STORE_PRODUCT_TO_PLAN = {
  'org.efnai.indexengine.daily': 'daily',
  'org.efnai.indexengine.weekly': 'weekly',
  'org.efnai.indexengine.monthly': 'monthly',
  'org.efnai.indexengine.annual': 'annual',
  'com.efnai.indexengine.daily': 'daily',
  'com.efnai.indexengine.weekly': 'weekly',
  'com.efnai.indexengine.monthly': 'monthly',
  'com.efnai.indexengine.annual': 'annual',
};

function defaultLockedTabs(mode = 'unlocked') {
  const m = VALID_LOCK_MODES.has(mode) ? mode : 'unlocked';
  return Object.fromEntries(TAB_IDS.map((id) => [id, m]));
}

function configuredAdminEmailSet(extraEmails = []) {
  const envEmails = (process.env.ADMIN_EMAILS || '')
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
  return new Set([
    ...SEED_ADMIN_EMAILS,
    ...envEmails,
    ...(Array.isArray(extraEmails)
      ? extraEmails.map((s) => String(s || '').trim().toLowerCase()).filter(Boolean)
      : []),
  ]);
}

function stripeClient() {
  const key = STRIPE_SECRET_KEY.value();
  if (!key || key.startsWith('sk_PLACEHOLDER')) {
    throw new HttpsError(
      'failed-precondition',
      'STRIPE_SECRET_KEY secret is not configured in Firebase Functions yet.'
    );
  }
  return require('stripe')(key);
}

function requireAuth(request) {
  if (!request.auth || !request.auth.uid) {
    throw new HttpsError('unauthenticated', 'Sign in required.');
  }
  return request.auth.uid;
}

function entitlementActive(ent, now = Date.now()) {
  if (!ent) return false;
  if (ent.status === 'trialing') return Number(ent.trialEndsAt) > now;
  if (ent.status === 'active') return !Number(ent.periodEnd) || Number(ent.periodEnd) > now;
  return false;
}

function safeReturnUrl(url) {
  const allowed = (process.env.ALLOWED_RETURN_ORIGINS || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  try {
    const u = new URL(url);
    if (!['https:', 'http:'].includes(u.protocol)) throw new Error('protocol');
    if (allowed.length && !allowed.includes(u.origin)) throw new Error('origin');
    return u.toString();
  } catch (e) {
    throw new HttpsError('invalid-argument', 'Return URL is not allowed.');
  }
}

async function loadAppPolicyDoc() {
  const snap = await db.doc('config/app').get();
  const raw = snap.exists ? snap.data() || {} : {};
  return sanitizeAppPolicy(raw, raw.updatedBy || 'system');
}

function sanitizeAppPolicy(input = {}, actor = 'admin') {
  const tabLockMode = VALID_LOCK_MODES.has(input.tabLockMode) ? input.tabLockMode : 'unlocked';
  const rawTabs = input.lockedTabs && typeof input.lockedTabs === 'object' ? input.lockedTabs : {};
  const lockedTabs = {};
  for (const id of TAB_IDS) {
    lockedTabs[id] = VALID_LOCK_MODES.has(rawTabs[id]) ? rawTabs[id] : tabLockMode;
  }
  const freeLimitRaw = Number(input.freeFileLimit);
  const freeFileLimit = Number.isInteger(freeLimitRaw) && freeLimitRaw >= 0 && freeLimitRaw <= 100000
    ? freeLimitRaw
    : DEFAULT_FREE_FILE_LIMIT;
  const trialRaw = Number(input.trialDays);
  const trialDays = Number.isInteger(trialRaw) && trialRaw >= 0 && trialRaw <= 365
    ? trialRaw
    : DEFAULT_TRIAL_DAYS;

  const adminSet = configuredAdminEmailSet(input.adminEmails);
  const adminEmails = Array.from(adminSet).slice(0, 25);

  const rawLinks = input.paymentLinks && typeof input.paymentLinks === 'object' ? input.paymentLinks : {};
  const paymentLinks = {};
  for (const k of ['daily', 'weekly', 'monthly', 'annual', 'portal']) {
    if (typeof rawLinks[k] === 'string' && rawLinks[k].trim()) {
      const link = rawLinks[k].trim().slice(0, 480);
      if (/^https:\/\//i.test(link)) paymentLinks[k] = link;
    }
  }

  return {
    tabLockMode,
    lockedTabs,
    autoOpenTour: Boolean(input.autoOpenTour),
    paywallEnabled: input.paywallEnabled === undefined ? true : Boolean(input.paywallEnabled),
    freeFileLimit,
    trialDays,
    adminBypassLocks: input.adminBypassLocks === undefined ? true : Boolean(input.adminBypassLocks),
    adminEmails,
    paymentLinks,
    updatedAt: Date.now(),
    updatedBy: String(actor || 'admin').slice(0, 180),
  };
}

async function checkIsAdmin(request, policyOverride = null) {
  if (!request.auth || !request.auth.uid) return false;
  const token = request.auth.token || {};
  if (token.admin === true) return true;
  const policy = policyOverride || (await loadAppPolicyDoc());
  const allowSet = configuredAdminEmailSet(policy.adminEmails);
  const email = String(token.email || '').trim().toLowerCase();
  if (email && token.email_verified === true && allowSet.has(email)) {
    return true;
  }
  const userSnap = await db.doc(`users/${request.auth.uid}`).get();
  if (userSnap.exists && userSnap.data().role === 'admin') {
    return true;
  }
  return false;
}

async function requireAdmin(request) {
  requireAuth(request);
  const ok = await checkIsAdmin(request);
  if (!ok) {
    throw new HttpsError('permission-denied', 'Administrator privileges are required.');
  }
  return request.auth.uid;
}

async function recordAdminAudit(uid, email, action, detail) {
  await db.collection('adminAudit').add({
    uid,
    email: String(email || '').slice(0, 180),
    action: String(action || ''),
    detail: detail || {},
    createdAt: Date.now(),
  });
}

/**
 * Synchronizes admin status (custom claim + Firestore role) for allowlisted admin emails
 * and returns the latest global app policy + caller role.
 */
exports.syncAccountSession = onCall(async (request) => {
  const uid = requireAuth(request);
  const policy = await loadAppPolicyDoc();
  const isAdmin = await checkIsAdmin(request, policy);
  const token = request.auth.token || {};
  if (isAdmin) {
    const updates = { role: 'admin', email: String(token.email || '').toLowerCase(), updatedAt: Date.now() };
    await db.doc(`users/${uid}`).set(updates, { merge: true });
    if (token.admin !== true) {
      try {
        const userRecord = await admin.auth().getUser(uid);
        const existingClaims = userRecord.customClaims || {};
        await admin.auth().setCustomUserClaims(uid, { ...existingClaims, admin: true });
      } catch (e) {
        // Non-fatal in emulator/restricted IAM environments; Firestore role + email check still authorizes.
      }
    }
  }
  return { uid, isAdmin, policy };
});

/** Reads global app policy (`config/app`) with safe defaults (all 9 tabs unlocked by default). */
exports.getAppPolicy = onCall(async (request) => {
  requireAuth(request);
  const policy = await loadAppPolicyDoc();
  const isAdmin = await checkIsAdmin(request, policy);
  return { policy, isAdmin };
});

/** Admin-only update of global tab-locking and paywall governance (`config/app`). */
exports.setAppPolicy = onCall(async (request) => {
  const uid = await requireAdmin(request);
  const email = (request.auth.token && request.auth.token.email) || uid;
  const policy = sanitizeAppPolicy((request.data && request.data.policy) || request.data || {}, email);
  await db.doc('config/app').set(policy);
  await recordAdminAudit(uid, email, 'SET_APP_POLICY', {
    tabLockMode: policy.tabLockMode,
    lockedTabs: policy.lockedTabs,
    paywallEnabled: policy.paywallEnabled,
    freeFileLimit: policy.freeFileLimit,
    trialDays: policy.trialDays,
  });
  return { policy };
});

/** Admin-only: grant or revoke Pro entitlement on a target user by email or uid. */
exports.adminSetEntitlement = onCall(async (request) => {
  const adminUid = await requireAdmin(request);
  const adminEmail = (request.auth.token && request.auth.token.email) || adminUid;
  const { targetEmail, targetUid, status = 'active', plan = 'annual', days = 365 } = request.data || {};
  let uid = String(targetUid || '').trim();
  if (!uid && targetEmail) {
    const userRecord = await admin.auth().getUserByEmail(String(targetEmail).trim().toLowerCase());
    uid = userRecord.uid;
  }
  if (!uid) throw new HttpsError('invalid-argument', 'Provide targetUid or targetEmail.');
  const safeDays = Math.max(1, Math.min(36500, Number(days) || PLAN_DAYS[plan] || 365));
  const entitlement = status === 'free'
    ? { status: 'free', plan: null, periodEnd: 0, source: 'admin', updatedAt: Date.now() }
    : {
        status: 'active',
        plan: String(plan || 'annual'),
        trialUsed: true,
        trialEndsAt: 0,
        periodEnd: Date.now() + safeDays * 864e5,
        source: 'admin',
        updatedAt: Date.now(),
      };
  await db.doc(`users/${uid}`).set({ entitlement }, { merge: true });
  await recordAdminAudit(adminUid, adminEmail, 'ADMIN_SET_ENTITLEMENT', { targetUid: uid, entitlement });
  return { targetUid: uid, entitlement };
});

/** Admin-only: create a server-verified promo / license code in `promoCodes/{codeHash}`. */
exports.createPromoCode = onCall(async (request) => {
  const adminUid = await requireAdmin(request);
  const adminEmail = (request.auth.token && request.auth.token.email) || adminUid;
  const data = request.data || {};
  const plan = PLAN_DAYS[data.plan] ? data.plan : 'annual';
  const days = Math.max(1, Math.min(36500, Number(data.days) || PLAN_DAYS[plan]));
  const maxUses = Math.max(1, Math.min(10000, Number(data.maxUses) || 1));
  const rawCode = data.code
    ? String(data.code).trim().toUpperCase().replace(/[^A-Z0-9-]/g, '')
    : `EFNAI-${plan.slice(0, 3).toUpperCase()}-${crypto.randomBytes(3).toString('hex').toUpperCase()}-${crypto.randomBytes(3).toString('hex').toUpperCase()}`;
  if (rawCode.length < 8) {
    throw new HttpsError('invalid-argument', 'Promo code must be at least 8 characters.');
  }
  const codeId = crypto.createHash('sha256').update(rawCode).digest('hex');
  const docData = {
    codePreview: `${rawCode.slice(0, 6)}…${rawCode.slice(-4)}`,
    plan,
    days,
    maxUses,
    uses: 0,
    redeemedBy: [],
    active: true,
    expiresAt: data.expiresAt ? Number(data.expiresAt) : 0,
    createdBy: adminEmail,
    createdAt: Date.now(),
  };
  await db.doc(`promoCodes/${codeId}`).set(docData);
  await recordAdminAudit(adminUid, adminEmail, 'CREATE_PROMO_CODE', {
    codePreview: docData.codePreview,
    plan,
    days,
    maxUses,
  });
  return { code: rawCode, plan, days, maxUses };
});

/** Signed-in user: redeem a promo / license code to activate an entitlement atomically. */
exports.redeemPromoCode = onCall(async (request) => {
  const uid = requireAuth(request);
  const rawCode = String((request.data && request.data.code) || '')
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9-]/g, '');
  if (!rawCode) throw new HttpsError('invalid-argument', 'Enter an activation or promo code.');
  const codeId = crypto.createHash('sha256').update(rawCode).digest('hex');
  const promoRef = db.doc(`promoCodes/${codeId}`);
  const userRef = db.doc(`users/${uid}`);

  return db.runTransaction(async (tx) => {
    const promoSnap = await tx.get(promoRef);
    if (!promoSnap.exists) {
      throw new HttpsError('not-found', 'Invalid or unrecognized activation code.');
    }
    const promo = promoSnap.data();
    const now = Date.now();
    if (!promo.active || (promo.expiresAt && Number(promo.expiresAt) < now)) {
      throw new HttpsError('failed-precondition', 'This activation code has expired.');
    }
    const redeemedBy = Array.isArray(promo.redeemedBy) ? promo.redeemedBy : [];
    if (redeemedBy.includes(uid)) {
      throw new HttpsError('already-exists', 'You have already redeemed this code.');
    }
    if (Number(promo.uses || 0) >= Number(promo.maxUses || 1)) {
      throw new HttpsError('resource-exhausted', 'This activation code has reached its redemption limit.');
    }
    const days = Number(promo.days) || PLAN_DAYS[promo.plan] || 365;
    const entitlement = {
      status: 'active',
      plan: promo.plan || 'annual',
      trialUsed: true,
      trialEndsAt: 0,
      periodEnd: promo.plan === 'lifetime' ? 0 : now + days * 864e5,
      source: 'promo',
      updatedAt: now,
    };
    tx.update(promoRef, {
      uses: Number(promo.uses || 0) + 1,
      redeemedBy: redeemedBy.concat([uid]),
      lastRedeemedAt: now,
    });
    tx.set(userRef, { entitlement }, { merge: true });
    return { entitlement };
  });
});

/** Atomically counts one distinct file name against the free tier. Idempotent per fileKey. */
exports.consumeFile = onCall(async (request) => {
  const uid = requireAuth(request);
  const key = String((request.data && request.data.fileKey) || '').slice(0, 300);
  if (!key) throw new HttpsError('invalid-argument', 'fileKey required.');
  const policy = await loadAppPolicyDoc();
  const isAdmin = await checkIsAdmin(request, policy);
  const freeLimit = policy.freeFileLimit;
  const paywallEnabled = policy.paywallEnabled;
  const ref = db.doc(`users/${uid}`);

  return db.runTransaction(async (tx) => {
    const snap = await tx.get(ref);
    const data = snap.exists ? snap.data() : {};
    const keys = (data.usage && data.usage.keys) || [];
    const entitled = isAdmin || !paywallEnabled || entitlementActive(data.entitlement);
    if (entitled || keys.includes(key)) {
      return { keys, entitled };
    }
    if (keys.length >= freeLimit) {
      throw new HttpsError('resource-exhausted', `Free limit of ${freeLimit} files reached.`);
    }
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
  if (price.startsWith('price_PLACEHOLDER_')) {
    throw new HttpsError(
      'failed-precondition',
      `Stripe Price ID for "${planId}" is still a placeholder (${price}). Set PRICE_${planId.toUpperCase()} in backend/functions/.env or configure a Stripe Payment Link in the Admin Console.`
    );
  }
  const policy = await loadAppPolicyDoc();
  const trialDays = policy.trialDays;
  const stripe = stripeClient();
  const ref = db.doc(`users/${uid}`);
  const snap = await ref.get();
  const data = snap.exists ? snap.data() : {};
  let customer = data.billing && data.billing.stripeCustomerId;
  if (!customer) {
    const created = await stripe.customers.create({
      email: request.auth.token && request.auth.token.email,
      metadata: { uid },
    });
    customer = created.id;
    await ref.set({ billing: { stripeCustomerId: customer } }, { merge: true });
  }
  const trialUsed = !!(data.entitlement && data.entitlement.trialUsed);
  const session = await stripe.checkout.sessions.create({
    mode: 'subscription',
    customer,
    client_reference_id: uid,
    line_items: [{ price, quantity: 1 }],
    subscription_data: Object.assign(
      { metadata: { uid, planId } },
      trialUsed || trialDays <= 0 ? {} : { trial_period_days: trialDays }
    ),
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
  if (!customer) throw new HttpsError('failed-precondition', 'No Stripe billing account is linked yet.');
  const session = await stripeClient().billingPortal.sessions.create({
    customer,
    return_url: safeReturnUrl((request.data || {}).returnUrl),
  });
  return { url: session.url };
});

/** Stripe webhook: keeps Firestore `users/{uid}.entitlement` synchronized with subscription lifecycle. */
exports.stripeWebhook = onRequest({ secrets: [STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET] }, async (req, res) => {
  const stripe = stripeClient();
  let event;
  try {
    event = stripe.webhooks.constructEvent(
      req.rawBody,
      req.headers['stripe-signature'],
      STRIPE_WEBHOOK_SECRET.value()
    );
  } catch (err) {
    res.status(400).send('Invalid signature');
    return;
  }

  if (event.type === 'checkout.session.completed') {
    const sess = event.data.object;
    if (sess.client_reference_id && sess.customer) {
      await db.doc(`users/${sess.client_reference_id}`).set(
        { billing: { stripeCustomerId: String(sess.customer) } },
        { merge: true }
      );
    }
  }

  if (event.type.startsWith('customer.subscription.')) {
    const sub = event.data.object;
    let uid = sub.metadata && sub.metadata.uid;
    if (!uid) {
      const q = await db
        .collection('users')
        .where('billing.stripeCustomerId', '==', sub.customer)
        .limit(1)
        .get();
      uid = q.empty ? null : q.docs[0].id;
    }
    if (uid) {
      const price = sub.items.data[0] && sub.items.data[0].price && sub.items.data[0].price.id;
      const ending = ['canceled', 'unpaid', 'incomplete_expired'].includes(sub.status);
      const entitlement = {
        status: ending
          ? 'canceled'
          : sub.status === 'trialing'
          ? 'trialing'
          : sub.status === 'active' || sub.status === 'past_due'
          ? 'active'
          : 'free',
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

/* ── Apple StoreKit 2 JWS & Google Play Developer API Verification Helpers ── */
function b64UrlToBuffer(str) {
  const pad = '='.repeat((4 - (str.length % 4)) % 4);
  return Buffer.from(str.replace(/-/g, '+').replace(/_/g, '/') + pad, 'base64');
}

function verifyAppleStoreKit2Jws(jws) {
  const parts = String(jws || '').split('.');
  if (parts.length !== 3) {
    throw new HttpsError('invalid-argument', 'Malformed Apple StoreKit 2 JWS transaction.');
  }
  const header = JSON.parse(b64UrlToBuffer(parts[0]).toString('utf8'));
  if (header.alg !== 'ES256' || !Array.isArray(header.x5c) || header.x5c.length < 2) {
    throw new HttpsError('invalid-argument', 'Unsupported Apple JWS header or missing x5c chain.');
  }
  const certs = header.x5c.map(
    (b64) => new crypto.X509Certificate(`-----BEGIN CERTIFICATE-----\n${b64}\n-----END CERTIFICATE-----`)
  );
  for (let i = 0; i < certs.length - 1; i++) {
    if (!certs[i].verify(certs[i + 1].publicKey)) {
      throw new HttpsError('permission-denied', 'Apple x5c certificate chain signature check failed.');
    }
  }
  const rootCert = certs[certs.length - 1];
  if (!rootCert.subject.includes('Apple Root CA') || !rootCert.verify(rootCert.publicKey)) {
    throw new HttpsError('permission-denied', 'Apple JWS chain does not terminate at Apple Root CA.');
  }
  const expectedRootFp = (process.env.APPLE_ROOT_CA_G3_SHA256 || '').trim().toUpperCase();
  if (expectedRootFp && rootCert.fingerprint256.replace(/:/g, '').toUpperCase() !== expectedRootFp) {
    throw new HttpsError('permission-denied', 'Apple Root CA fingerprint mismatch.');
  }
  const signingInput = Buffer.from(`${parts[0]}.${parts[1]}`, 'utf8');
  const sigBytes = b64UrlToBuffer(parts[2]);
  const ok = crypto.verify(
    'sha256',
    signingInput,
    { key: certs[0].publicKey, dsaEncoding: 'ieee-p1363' },
    sigBytes
  );
  if (!ok) {
    throw new HttpsError('permission-denied', 'Invalid Apple StoreKit 2 JWS signature.');
  }
  return JSON.parse(b64UrlToBuffer(parts[1]).toString('utf8'));
}

async function verifyGooglePlaySubscription(purchaseToken) {
  let rawJson = '';
  try {
    rawJson = GOOGLE_PLAY_SERVICE_ACCOUNT_JSON.value();
  } catch (e) {
    rawJson = '';
  }
  if (!rawJson || rawJson.startsWith('PLACEHOLDER')) {
    throw new HttpsError(
      'failed-precondition',
      'GOOGLE_PLAY_SERVICE_ACCOUNT_JSON secret is not configured in Firebase Functions yet.'
    );
  }
  const sa = JSON.parse(rawJson);
  const nowSec = Math.floor(Date.now() / 1000);
  const toB64Url = (obj) =>
    Buffer.from(JSON.stringify(obj))
      .toString('base64')
      .replace(/=/g, '')
      .replace(/\+/g, '-')
      .replace(/\//g, '_');
  const jwtHeader = toB64Url({ alg: 'RS256', typ: 'JWT' });
  const jwtClaim = toB64Url({
    iss: sa.client_email,
    scope: 'https://www.googleapis.com/auth/androidpublisher',
    aud: sa.token_uri || 'https://oauth2.googleapis.com/token',
    iat: nowSec,
    exp: nowSec + 3600,
  });
  const signer = crypto.createSign('RSA-SHA256');
  signer.update(`${jwtHeader}.${jwtClaim}`);
  const jwtSig = signer
    .sign(sa.private_key, 'base64')
    .replace(/=/g, '')
    .replace(/\+/g, '-')
    .replace(/\//g, '_');

  const tokenRes = await fetch(sa.token_uri || 'https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer',
      assertion: `${jwtHeader}.${jwtClaim}.${jwtSig}`,
    }),
  });
  if (!tokenRes.ok) {
    throw new HttpsError('internal', 'Failed to obtain Google Play publisher OAuth token.');
  }
  const { access_token: accessToken } = await tokenRes.json();
  const apiUrl = `https://androidpublisher.googleapis.com/androidpublisher/v3/applications/${encodeURIComponent(
    PACKAGE_NAME_ANDROID
  )}/purchases/subscriptionsv2/tokens/${encodeURIComponent(purchaseToken)}`;
  const subRes = await fetch(apiUrl, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!subRes.ok) {
    throw new HttpsError('permission-denied', `Google Play verification rejected (${subRes.status}).`);
  }
  return subRes.json();
}

/**
 * Apple App Store (StoreKit 2 JWS) & Google Play Billing v2 server-side receipt verification.
 */
exports.verifyStorePurchase = onCall({ secrets: [GOOGLE_PLAY_SERVICE_ACCOUNT_JSON] }, async (request) => {
  const uid = requireAuth(request);
  const { platform, planId, receipt } = request.data || {};
  if (!receipt || typeof receipt !== 'object') {
    throw new HttpsError('invalid-argument', 'Missing native store receipt payload.');
  }

  let entitlement;
  let txLockId;

  if (platform === 'ios' || platform === 'macos' || receipt.signedTransactionInfo) {
    const payload = verifyAppleStoreKit2Jws(receipt.signedTransactionInfo || receipt.jwsRepresentation);
    if (payload.bundleId !== BUNDLE_ID_APPLE) {
      throw new HttpsError('permission-denied', `Unexpected Apple bundleId: ${payload.bundleId}`);
    }
    if (payload.revocationDate) {
      throw new HttpsError('permission-denied', 'Apple transaction has been revoked/refunded.');
    }
    const expiresAt = Number(payload.expiresDate || 0);
    if (expiresAt && expiresAt <= Date.now()) {
      throw new HttpsError('failed-precondition', 'Apple subscription transaction has expired.');
    }
    const resolvedPlan = STORE_PRODUCT_TO_PLAN[payload.productId] || planId || 'monthly';
    txLockId = `apple_${String(payload.originalTransactionId || payload.transactionId)}`;
    entitlement = {
      status: payload.offerDiscountType === 'FREE_TRIAL' || payload.offerType === 1 ? 'trialing' : 'active',
      plan: resolvedPlan,
      trialUsed: true,
      trialEndsAt: payload.offerType === 1 ? expiresAt : 0,
      periodEnd: expiresAt || Date.now() + (PLAN_DAYS[resolvedPlan] || 30) * 864e5,
      source: 'apple',
      environment: payload.environment || 'Production',
      updatedAt: Date.now(),
    };
  } else if (platform === 'android' || receipt.purchaseToken) {
    const token = String(receipt.purchaseToken || '').trim();
    if (!token) throw new HttpsError('invalid-argument', 'Missing Google Play purchaseToken.');
    const sub = await verifyGooglePlaySubscription(token);
    const activeStates = new Set(['SUBSCRIPTION_STATE_ACTIVE', 'SUBSCRIPTION_STATE_IN_GRACE_PERIOD']);
    if (!activeStates.has(sub.subscriptionState)) {
      throw new HttpsError('failed-precondition', `Google Play subscription is not active (${sub.subscriptionState}).`);
    }
    const lineItem = (sub.lineItems && sub.lineItems[0]) || {};
    const expiryMs = lineItem.expiryTime ? Date.parse(lineItem.expiryTime) : 0;
    const resolvedPlan = STORE_PRODUCT_TO_PLAN[lineItem.productId] || planId || 'monthly';
    const tokenHash = crypto.createHash('sha256').update(token).digest('hex');
    txLockId = `google_${tokenHash}`;
    entitlement = {
      status: 'active',
      plan: resolvedPlan,
      trialUsed: true,
      trialEndsAt: 0,
      periodEnd: expiryMs || Date.now() + (PLAN_DAYS[resolvedPlan] || 30) * 864e5,
      source: 'google',
      updatedAt: Date.now(),
    };
  } else {
    throw new HttpsError('invalid-argument', 'Unsupported native store platform or receipt format.');
  }

  const txRef = db.doc(`storeTransactions/${txLockId}`);
  const userRef = db.doc(`users/${uid}`);
  await db.runTransaction(async (tx) => {
    const existing = await tx.get(txRef);
    if (existing.exists && existing.data().uid !== uid) {
      throw new HttpsError('already-exists', 'This store subscription is already linked to another account.');
    }
    tx.set(txRef, { uid, entitlement, updatedAt: Date.now() }, { merge: true });
    tx.set(userRef, { entitlement }, { merge: true });
  });

  return { entitlement };
});
