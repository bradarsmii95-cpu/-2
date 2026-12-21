# CORRODE Push Backend

This folder contains the first server-side foundation for CORRODE push notifications.

## Architecture

- Firebase Authentication identifies a player.
- Cloud Functions register and remove that player's Android FCM tokens.
- Firestore stores device tokens; direct client reads and writes are denied by rules.
- A trusted game server calls `sendPlayerEvent` using an account with the Firebase custom claim `admin: true`.
- Firebase Cloud Messaging delivers the notification to Android.

## Current status

This is infrastructure scaffolding, not a deployed service. It does not send real notifications until a Firebase project is configured and deployed, the Android app is connected to Firebase, and a trusted game-event source exists.

**Billing requirement:** deploying Cloud Functions for Firebase requires the Firebase `Blaze` plan and a linked Cloud Billing account, even though Cloud Functions has a monthly no-cost usage tier. Build/deployment infrastructure and usage beyond free allowances can still incur charges. Do not enable billing until the project owner has reviewed the payment method, pricing, and budget alerts with an authorized adult/account owner.

## Setup

1. Create a Firebase project and register an Android app using the exact Android application ID from the CORRODE Gradle configuration.
2. Enable Firebase Authentication (Anonymous sign-in is suitable as an initial player identity for the current offline-first prototype).
3. Create the Cloud Firestore database in `eur3` (Europe).
4. Cloud Functions are configured for `europe-west1` (Belgium), within the Firestore European multi-region.
5. Install Node.js 22, Firebase CLI, and dependencies in `functions`.
6. The repository's `.firebaserc` targets project `corrode-7483`; `.firebaserc.example` is retained as a template. Do not commit credentials or service-account JSON files.
7. Install Node.js 22, Firebase CLI, and dependencies: `npm --prefix functions install`, then `npm --prefix functions run build`.
8. Before deploying Cloud Functions, confirm the project is intentionally on the `Blaze` plan with billing safeguards configured. From this directory, deploy with `firebase deploy --only functions,firestore:rules`.

## Security notes

- The player ID is derived from Firebase Authentication for device registration.
- The admin-only event function must never be exposed to ordinary game clients.
- Never put service-account keys, FCM server credentials, or admin claims in the APK or repository.
- Configure App Check and production abuse controls before public rollout.
- Add rate limiting, event idempotency, player notification preferences, and delivery audit records before production use.

## Event categories

- `raids`
- `base`
- `world_events`
- `system`

Event IDs should be unique per logical event. A future backend revision should persist processed IDs to prevent duplicate sends.
