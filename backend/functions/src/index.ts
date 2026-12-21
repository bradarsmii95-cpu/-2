import { initializeApp } from "firebase-admin/app";
import { getFirestore, FieldValue } from "firebase-admin/firestore";
import { getMessaging } from "firebase-admin/messaging";
import { setGlobalOptions } from "firebase-functions/v2";
import { HttpsError, onCall } from "firebase-functions/v2/https";

// Keep callable functions close to the eur3 Firestore multi-region.
setGlobalOptions({ region: "europe-west1" });

initializeApp();

const db = getFirestore();
const messaging = getMessaging();

const allowedCategories = new Set([
  "raids",
  "base",
  "world_events",
  "system",
]);

function requireAuth(uid: string | undefined): string {
  if (!uid) {
    throw new HttpsError("unauthenticated", "Authentication is required.");
  }
  return uid;
}

/**
 * Registers the current authenticated player's FCM token.
 * The player ID is always taken from Firebase Auth, never from client input.
 */
export const registerDevice = onCall(async (request) => {
  const uid = requireAuth(request.auth?.uid);
  const token = request.data?.token;

  if (typeof token !== "string" || token.length < 20 || token.length > 4096) {
    throw new HttpsError("invalid-argument", "A valid FCM token is required.");
  }

  const deviceId = Buffer.from(token).toString("base64url").slice(0, 120);
  await db.doc(`players/${uid}/devices/${deviceId}`).set({
    token,
    platform: "android",
    updatedAt: FieldValue.serverTimestamp(),
    enabled: true,
  }, { merge: true });

  return { ok: true };
});

export const unregisterDevice = onCall(async (request) => {
  const uid = requireAuth(request.auth?.uid);
  const token = request.data?.token;

  if (typeof token !== "string" || token.length < 20 || token.length > 4096) {
    throw new HttpsError("invalid-argument", "A valid FCM token is required.");
  }

  const deviceId = Buffer.from(token).toString("base64url").slice(0, 120);
  await db.doc(`players/${uid}/devices/${deviceId}`).delete();
  return { ok: true };
});

/**
 * Server-side event delivery.
 * Only callers with the custom admin claim may invoke this function.
 * Game servers should call it with Firebase Auth credentials; the app must
 * never receive the admin claim or invoke this as a normal player.
 */
export const sendPlayerEvent = onCall(async (request) => {
  if (request.auth?.token.admin !== true) {
    throw new HttpsError("permission-denied", "Server privileges are required.");
  }

  const playerId = request.data?.playerId;
  const category = request.data?.category;
  const title = request.data?.title;
  const body = request.data?.body;
  const eventId = request.data?.eventId;

  if (
    typeof playerId !== "string" || playerId.length < 1 || playerId.length > 128 ||
    typeof category !== "string" || !allowedCategories.has(category) ||
    typeof title !== "string" || title.length < 1 || title.length > 80 ||
    typeof body !== "string" || body.length < 1 || body.length > 240 ||
    typeof eventId !== "string" || eventId.length < 1 || eventId.length > 128
  ) {
    throw new HttpsError("invalid-argument", "Invalid event payload.");
  }

  const devices = await db.collection(`players/${playerId}/devices`)
    .where("enabled", "==", true).get();

  if (devices.empty) {
    return { ok: true, sent: 0 };
  }

  // FCM multicast accepts at most 500 registration tokens per request.
  // Keep the document reference beside each token so stale registrations can
  // be removed from the correct player/device record after every chunk.
  let sent = 0;
  let failed = 0;
  const validDevices = devices.docs.flatMap((doc) => {
    const token = doc.get("token");
    return typeof token === "string" ? [{ doc, token }] : [];
  });
  const staleDeviceRefs: Array<(typeof devices.docs)[number]["ref"]> = [];

  for (let offset = 0; offset < validDevices.length; offset += 500) {
    const deviceChunk = validDevices.slice(offset, offset + 500);
    const tokenChunk = deviceChunk.map((entry) => entry.token);

    if (tokenChunk.length === 0) continue;

    const response = await messaging.sendEachForMulticast({
      tokens: tokenChunk,
      notification: { title, body },
      data: {
        category,
        eventId,
        playerId,
      },
      android: {
        priority: "high",
        notification: {
          channelId: "corrode_events",
          sound: "default",
        },
      },
    });

    sent += response.successCount;
    failed += response.failureCount;

    response.responses.forEach((result, index) => {
      if (
        !result.success &&
        result.error?.code === "messaging/registration-token-not-registered"
      ) {
        staleDeviceRefs.push(deviceChunk[index].doc.ref);
      }
    });
  }

  if (staleDeviceRefs.length > 0) {
    const batch = db.batch();
    staleDeviceRefs.forEach((ref) => batch.delete(ref));
    await batch.commit();
  }

  return { ok: true, sent, failed };
});
