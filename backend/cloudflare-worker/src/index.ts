interface Env {
  FIREBASE_PROJECT_ID: string;
  FIREBASE_WEB_API_KEY: string;
  GOOGLE_SERVICE_ACCOUNT_EMAIL: string;
  GOOGLE_PRIVATE_KEY: string;
  CORRODE_ADMIN_TOKEN: string;
}

let cachedGoogleToken: string | null = null;
let cachedGoogleTokenExpiresAt = 0;

const MAX_DEVICES_PER_SEND = 40;
const ALLOWED_CATEGORIES = new Set(["raids", "base", "world_events", "system"]);

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function base64Url(value: string | Uint8Array): string {
  const bytes = typeof value === "string" ? new TextEncoder().encode(value) : value;
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
}

function pemToBytes(pem: string): Uint8Array {
  const body = pem.replace(/-----BEGIN PRIVATE KEY-----/g, "")
    .replace(/-----END PRIVATE KEY-----/g, "")
    .replace(/\s/g, "");
  const binary = atob(body);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

async function googleAccessToken(env: Env): Promise<string> {
  if (cachedGoogleToken && Date.now() < cachedGoogleTokenExpiresAt - 60_000) {
    return cachedGoogleToken;
  }

  const now = Math.floor(Date.now() / 1000);
  const header = base64Url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const claims = base64Url(JSON.stringify({
    iss: env.GOOGLE_SERVICE_ACCOUNT_EMAIL,
    scope: "https://www.googleapis.com/auth/datastore https://www.googleapis.com/auth/firebase.messaging",
    aud: "https://oauth2.googleapis.com/token",
    iat: now,
    exp: now + 3600,
  }));
  const unsigned = header + "." + claims;
  const key = await crypto.subtle.importKey(
    "pkcs8",
    pemToBytes(env.GOOGLE_PRIVATE_KEY.replace(/\\n/g, "\n")),
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign(
    "RSASSA-PKCS1-v1_5",
    key,
    new TextEncoder().encode(unsigned),
  );
  const assertion = unsigned + "." + base64Url(new Uint8Array(signature));

  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
      assertion,
    }),
  });
  if (!response.ok) throw new Error("Google OAuth token request failed");
  const result = await response.json() as { access_token: string; expires_in: number };
  cachedGoogleToken = result.access_token;
  cachedGoogleTokenExpiresAt = Date.now() + result.expires_in * 1000;
  return result.access_token;
}

async function verifyPlayerToken(request: Request, env: Env): Promise<string | null> {
  const authorization = request.headers.get("authorization") ?? "";
  if (!authorization.startsWith("Bearer ")) return null;
  const idToken = authorization.slice(7).trim();
  if (!idToken || idToken.length > 8192) return null;

  const response = await fetch(
    "https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=" +
      encodeURIComponent(env.FIREBASE_WEB_API_KEY),
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ idToken }),
    },
  );
  if (!response.ok) return null;
  const result = await response.json() as { users?: Array<{ localId?: string }> };
  const uid = result.users?.[0]?.localId;
  return typeof uid === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(uid) ? uid : null;
}

async function deviceDocumentId(token: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function firestoreDocumentUrl(env: Env, uid: string, documentId: string): string {
  return "https://firestore.googleapis.com/v1/projects/" +
    encodeURIComponent(env.FIREBASE_PROJECT_ID) +
    "/databases/(default)/documents/players/" + encodeURIComponent(uid) +
    "/devices/" + encodeURIComponent(documentId);
}

async function registerDevice(request: Request, env: Env, uid: string): Promise<Response> {
  const data = await request.json() as { token?: unknown };
  if (typeof data.token !== "string" || data.token.length < 20 || data.token.length > 4096) {
    return json({ error: "invalid-token" }, 400);
  }

  const accessToken = await googleAccessToken(env);
  const documentId = await deviceDocumentId(data.token);
  const response = await fetch(firestoreDocumentUrl(env, uid, documentId), {
    method: "PATCH",
    headers: {
      authorization: "Bearer " + accessToken,
      "content-type": "application/json",
    },
    body: JSON.stringify({
      fields: {
        token: { stringValue: data.token },
        platform: { stringValue: "android" },
        updatedAt: { timestampValue: new Date().toISOString() },
        enabled: { booleanValue: true },
      },
    }),
  });
  if (!response.ok) throw new Error("Firestore device registration failed");
  return json({ ok: true });
}

async function unregisterDevice(request: Request, env: Env, uid: string): Promise<Response> {
  const data = await request.json() as { token?: unknown };
  if (typeof data.token !== "string" || data.token.length < 20 || data.token.length > 4096) {
    return json({ error: "invalid-token" }, 400);
  }

  const accessToken = await googleAccessToken(env);
  const documentId = await deviceDocumentId(data.token);
  const response = await fetch(firestoreDocumentUrl(env, uid, documentId), {
    method: "DELETE",
    headers: { authorization: "Bearer " + accessToken },
  });
  if (!response.ok && response.status !== 404) {
    throw new Error("Firestore device unregistration failed");
  }
  return json({ ok: true });
}

async function sendPlayerEvent(request: Request, env: Env): Promise<Response> {
  const authorization = request.headers.get("authorization") ?? "";
  if (!env.CORRODE_ADMIN_TOKEN || authorization !== "Bearer " + env.CORRODE_ADMIN_TOKEN) {
    return json({ error: "unauthorized" }, 401);
  }

  const data = await request.json() as {
    playerId?: unknown; category?: unknown; title?: unknown; body?: unknown; eventId?: unknown;
  };
  if (
    typeof data.playerId !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(data.playerId) ||
    typeof data.category !== "string" || !ALLOWED_CATEGORIES.has(data.category) ||
    typeof data.title !== "string" || data.title.length < 1 || data.title.length > 80 ||
    typeof data.body !== "string" || data.body.length < 1 || data.body.length > 240 ||
    typeof data.eventId !== "string" || data.eventId.length < 1 || data.eventId.length > 128
  ) {
    return json({ error: "invalid-event" }, 400);
  }

  const accessToken = await googleAccessToken(env);
  const listUrl = "https://firestore.googleapis.com/v1/projects/" +
    encodeURIComponent(env.FIREBASE_PROJECT_ID) +
    "/databases/(default)/documents/players/" + encodeURIComponent(data.playerId) +
    "/devices?pageSize=" + MAX_DEVICES_PER_SEND;
  const listResponse = await fetch(listUrl, {
    headers: { authorization: "Bearer " + accessToken },
  });
  if (!listResponse.ok) throw new Error("Firestore device lookup failed");

  const result = await listResponse.json() as {
    documents?: Array<{ name: string; fields?: { token?: { stringValue?: string }; enabled?: { booleanValue?: boolean } } }>;
  };
  const devices = (result.documents ?? []).filter((doc) =>
    doc.fields?.enabled?.booleanValue === true &&
    typeof doc.fields?.token?.stringValue === "string"
  );

  const sends = await Promise.all(devices.map(async (device) => {
    const token = device.fields?.token?.stringValue;
    if (!token) return false;
    const response = await fetch(
      "https://fcm.googleapis.com/v1/projects/" +
        encodeURIComponent(env.FIREBASE_PROJECT_ID) + "/messages:send",
      {
        method: "POST",
        headers: {
          authorization: "Bearer " + accessToken,
          "content-type": "application/json",
        },
        body: JSON.stringify({
          message: {
            token,
            notification: { title: data.title, body: data.body },
            data: {
              category: data.category,
              eventId: data.eventId,
              playerId: data.playerId,
            },
            android: {
              priority: "HIGH",
              notification: { channel_id: "corrode_events", sound: "default" },
            },
          },
        }),
      },
    );
    return response.ok;
  }));

  const sent = sends.filter(Boolean).length;
  return json({ ok: true, sent, failed: sends.length - sent, considered: devices.length, capped: devices.length === MAX_DEVICES_PER_SEND });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    if (request.method !== "POST") return json({ error: "method-not-allowed" }, 405);
    try {
      const url = new URL(request.url);
      if (url.pathname === "/send") return await sendPlayerEvent(request, env);
      if (url.pathname !== "/register" && url.pathname !== "/unregister") {
        return json({ error: "not-found" }, 404);
      }

      const uid = await verifyPlayerToken(request, env);
      if (!uid) return json({ error: "unauthenticated" }, 401);
      return url.pathname === "/register"
        ? await registerDevice(request, env, uid)
        : await unregisterDevice(request, env, uid);
    } catch {
      return json({ error: "backend-error" }, 500);
    }
  },
};
