# EFNAI Backend — Authentication, Admin Governance, Stripe & Native IAP Verification

The web and mobile apps run out-of-the-box in **on-device DEMO mode** (PBKDF2-SHA256 local accounts, local Admin Governance Console, promo code generator/redeemer, and simulated checkout) until real Firebase project keys are provided in `window.EFNAI_CONFIG.firebase`.

All application code, Firestore Security Rules ([`backend/firestore.rules`](firestore.rules)), Firebase Cloud Functions ([`backend/functions/index.js`](functions/index.js)), and native iOS StoreKit 2 / Android Google Play Billing v7 bridges (`EfnaiPurchasesPlugin`) are implemented and ready for production credentials.

---

## 1. Authorized Administrator Accounts & Tab-Lock Governance

All **9 workspace tabs are unlocked by default**. Signed-in Administrators get an **Admin** button in the top bar (and inside **Account & plan**) opening the **Administrator Governance Console**, plus automatic Pro entitlement bypass.

Authorized Administrator emails (case-insensitive; require `email_verified == true` in Firebase Auth):

- `B@pulselaw.me`
- `brian.kingbsk@gmail.com`
- `brianking00999@gmail.com`
- `brianking0099@gmail.com`
- `briansking@me.com`

In cloud mode, administrator privileges are also granted when **either** of the following is true:

- Firebase Auth ID token has custom claim `admin: true` (automatically synced by `syncAccountSession` when an allowlisted verified email signs in), **or**
- Firestore `users/{uid}.role == "admin"` (server-writable only; protected by [`firestore.rules`](firestore.rules)).

Additional admin emails (up to 25) can be added from the Admin Governance Console (`config/app.adminEmails`) or via `ADMIN_EMAILS` in `backend/functions/.env`.

### Tab Lock Modes
From the Admin Governance Console, you can apply bulk one-click policies or per-tab rules (`config/app`):
- **`unlocked` (default):** Full access to all tab controls; Welcome Tour & quizzes remain optional.
- **`quiz`:** Locks the tab behind its `≥85%` (11/12) certification quiz; guided tour stops spotlight only the active control until certified.
- **`hard`:** Locks the tab completely for non-admin users ("Locked by Administrator").
- **Preview locks as regular user:** Lets an Admin test lock overlays immediately without signing out.

---

## 2. Production Go-Live Checklist (Replacing Placeholders)

### Step A — Firebase Project & Auth
1. Create a Firebase project on the **Blaze** plan and enable **Firestore Database** and **Authentication**.
2. Enable Sign-In providers: **Email/Password**, **Google**, and **Apple**.
3. Under **Authentication → Settings → Authorized domains**, add `8ry8.github.io` (and any custom domain).

### Step B — Configure `window.EFNAI_CONFIG` in the Web/Mobile App
Replace the `YOUR_FIREBASE_*` placeholders in `ACCT_DEFAULTS` inside [`v9/index.html`](../v9/index.html) (or inject `window.EFNAI_CONFIG` before the main `<script>` tag — you can also click **Copy `window.EFNAI_CONFIG` Production Snippet** inside the Admin Console):

```html
<script>
window.EFNAI_CONFIG = {
  freeFileLimit: 15,
  trialDays: 7,
  firebase: {
    apiKey: "AIza...",
    authDomain: "your-project-id.firebaseapp.com",
    projectId: "your-project-id",
    appId: "1:1234567890:web:abcdef123456"
  }
};
</script>
```

### Step C — Stripe Web Checkout (Two Options)

- **Option 1 — Instant Stripe Payment Links (No Cloud Functions needed to start taking payments):**
  Create Payment Links (`https://buy.stripe.com/...`) in the Stripe Dashboard for Daily (`$0.99`), Weekly (`$3.99`), Monthly (`$9.99`), and Annual (`$79.99`), plus an optional Customer Portal link (`https://billing.stripe.com/p/login/...`), and paste them directly into **Admin Console → Section 2 → Stripe Payment Links**. The app automatically appends `client_reference_id=<uid>` and `prefilled_email=<email>`.

- **Option 2 — Full Automated Stripe Checkout + Webhooks (`backend/functions`):**
  1. Copy `backend/functions/.env.example` to `backend/functions/.env` and fill in your 4 recurring Stripe `price_...` IDs (`STRIPE_PRICE_DAILY`, `STRIPE_PRICE_WEEKLY`, `STRIPE_PRICE_MONTHLY`, `STRIPE_PRICE_ANNUAL`) and `ALLOWED_RETURN_ORIGINS`.
  2. Store secrets in Google Cloud Secret Manager via Firebase CLI:
     ```sh
     npx -y firebase-tools@latest functions:secrets:set STRIPE_SECRET_KEY --project <YOUR_PROJECT_ID>
     npx -y firebase-tools@latest functions:secrets:set STRIPE_WEBHOOK_SECRET --project <YOUR_PROJECT_ID>
     ```
  3. Deploy Firestore rules and Cloud Functions non-interactively:
     ```sh
     npm --prefix backend/functions ci
     npx -y firebase-tools@latest deploy --only firestore:rules,functions --project <YOUR_PROJECT_ID> --non-interactive
     ```
  4. In Stripe Dashboard → **Developers → Webhooks**, point an endpoint to the deployed `stripeWebhook` URL subscribing to:
     - `checkout.session.completed`
     - `customer.subscription.created`
     - `customer.subscription.updated`
     - `customer.subscription.deleted`

### Step D — Native iOS App Store & Google Play Subscriptions
Both native Capacitor bridges (`Capacitor.Plugins.EfnaiPurchases`) and server-side receipt verification (`verifyStorePurchase`) are pre-wired for the bundle/application ID **`org.efnai.indexengine`**:

| Plan | Product ID (App Store Connect & Play Console) | Default Price |
|---|---|---|
| Daily | `org.efnai.indexengine.daily` | `$0.99 / day` |
| Weekly | `org.efnai.indexengine.weekly` | `$3.99 / week` |
| Monthly | `org.efnai.indexengine.monthly` | `$9.99 / month` |
| Annual | `org.efnai.indexengine.annual` | `$79.99 / year` |

- **iOS (`mobile/capacitor/ios/App/App/AppDelegate.swift`):** Uses StoreKit 2 (`Product.products(for:)` + `product.purchase()`) and returns `signedTransactionInfo` JWS, verified cryptographically in `verifyStorePurchase` against Apple's x5c certificate chain and `APPLE_BUNDLE_ID=org.efnai.indexengine`.
- **Android (`mobile/capacitor/android/app/src/main/java/org/efnai/indexengine/EfnaiPurchasesPlugin.java`):** Uses Google Play Billing Library v7.1.1 (`BillingClient.ProductType.SUBS`), acknowledges the purchase, and returns `purchaseToken` + `productId`. Set the Google Play service-account JSON secret (`androidpublisher` scope) before enabling Android live verification:
  ```sh
  npx -y firebase-tools@latest functions:secrets:set GOOGLE_PLAY_SERVICE_ACCOUNT_JSON --project <YOUR_PROJECT_ID>
  ```

---

## 3. Security Model
- `users/{uid}` client writes are restricted by [`firestore.rules`](firestore.rules) strictly to `tour` (`<= 30` keys) and `profile` (`<= 25` keys). Clients **cannot** forge `entitlement`, `usage`, `billing`, or `role`.
- `config/app` is readable by signed-in users and writable **only** by verified Administrators (`isAdmin()`), with strict schema validation on `tabLockMode`, `lockedTabs`, `freeFileLimit`, `trialDays`, `adminEmails`, and `paymentLinks`.
- `promoCodes/{sha256}`, `storeTransactions/{txLockId}`, and `adminAudit/{eventId}` are locked down to Cloud Functions (Admin SDK) only, preventing promo enumeration or cross-account receipt replay.
