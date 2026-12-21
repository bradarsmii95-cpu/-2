# CORRODE push backend — Cloudflare Workers

This is an alternative host for the small HTTP backend used by CORRODE push notifications. It is separate from Firebase Cloud Functions and does not require enabling Firebase Blaze. Cloudflare Workers Free currently includes 100,000 requests/day and a 10 ms CPU limit per request; check the current limits before public launch.

## What stays in Firebase

- Firebase Authentication (anonymous player identity).
- Cloud Firestore (device-token records).
- Firebase Cloud Messaging (Android notification delivery).

## What moves to Cloudflare

- \`POST /register\`: verifies a Firebase ID token through Firebase Authentication and stores the caller's FCM token in Firestore.
- \`POST /unregister\`: verifies the Firebase ID token and removes that device token.
- \`POST /send\`: accepts a server-only bearer secret, looks up a player's registered devices, and sends FCM HTTP v1 messages.

The Worker never trusts a player ID supplied to registration endpoints. It obtains the UID from Firebase's token lookup response. The admin send endpoint is protected by a separate secret that must exist only on a trusted game server, never in the Android app.

## Required secrets

Set these as Cloudflare Worker secrets, not in source control:

- \`FIREBASE_WEB_API_KEY\`: the Firebase project's Android/web API key (this key is designed to be included in client configuration; still store it as a Worker variable for configuration clarity).
- \`GOOGLE_SERVICE_ACCOUNT_EMAIL\`: a dedicated Google service account email.
- \`GOOGLE_PRIVATE_KEY\`: that service account's private key.
- \`CORRODE_ADMIN_TOKEN\`: a long random secret used only by the trusted game-event server.

The Google service account needs narrowly scoped access to read/write the CORRODE Firestore device-token documents and send Firebase Cloud Messaging messages. Do not grant broad project Owner access. Do not upload or paste the private key into GitHub, an APK, or this chat. Rotate it immediately if it is ever exposed.

## Deploy

1. Create a Cloudflare account and use the Workers Free plan; do not select a paid plan.
2. Install Wrangler on a trusted computer, or use the Cloudflare dashboard editor if available.
3. From this directory, install dependencies and run \`npm run build\`.
4. Add the four values above as Worker secrets/environment variables in Cloudflare.
5. Deploy with Wrangler.
6. Test the health/registration flow only after the Android client is migrated to call the Worker endpoint.

## Current limitations

- The Android app still calls Firebase callable functions. It has not yet been switched to the Worker.
- The Worker currently sends to at most 40 registered devices per request to remain comfortably within the Workers Free external-subrequest limit.
- The \`/send\` endpoint is not yet connected to a live CORRODE game-event source.
- Add rate limiting, idempotency, audit logging, notification preferences, and App Check/abuse controls before a public rollout.
- A Google service-account credential is still required for privileged Firestore and FCM operations. Hosting is free; credentials and access must still be configured securely.
