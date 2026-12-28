# EFNAI backend (login, entitlement, paywall)

The web/mobile app runs in **DEMO mode** (on-device accounts, simulated checkout) until `window.EFNAI_CONFIG.firebase` holds real keys.

## Go live
1. Create a Firebase project (Blaze plan); enable Auth providers: Email/Password, Google, Apple. Add `8ry8.github.io` to authorized domains.
2. In `v9/index.html` set real values (or inject `window.EFNAI_CONFIG` before the main script):
   `firebase: { apiKey, authDomain, projectId, appId }`, plus plan labels/prices.
3. Stripe: create 4 recurring Prices (daily/weekly/monthly/annual); put IDs in `functions/.env`; set secrets
   `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`; point a Stripe webhook at the deployed `stripeWebhook` URL for
   `customer.subscription.created|updated|deleted`.
4. `firebase deploy --only firestore:rules,functions --project <id>`.
5. Mobile: Apple/Google require in-app purchase for digital subscriptions. Provide a Capacitor plugin exposing
   `Capacitor.Plugins.EfnaiPurchases.purchase({productId})` and implement `verifyStorePurchase`.

## Security model
Entitlement and usage are written only by Functions (Admin SDK). Rules block client writes to them. Note the archive itself is local-first,
so quota enforcement guards the app UI, not data already stored on a device.
