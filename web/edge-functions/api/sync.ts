import {
  DEFAULT_POLICY,
  KV_KEYS,
  getKv,
  handleCors,
  jsonResponse,
  verifySyncSecret,
  type EdgeContext,
} from "./_shared";

/**
 * Bi-directional sync endpoint used exclusively by GitHub Actions (Bearer SYNC_SECRET).
 * - GET: returns user custom_venues, subscriptions, and policy from EdgeOne KV.
 * - POST: writes freshly scraped deadlines.json, health.json, and deadlines.ics into EdgeOne KV.
 */
export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;

  const authErr = verifySyncSecret(context);
  if (authErr) return authErr;

  const kv = getKv(context);
  if (!kv) {
    return jsonResponse({ error: "DEADLINES_KV not bound" }, 503);
  }

  if (context.request.method === "GET") {
    const rawCustom = await kv.get(KV_KEYS.CUSTOM_VENUES, "text");
    const rawSubs = await kv.get(KV_KEYS.SUBSCRIPTIONS, "text");
    const rawPolicy = await kv.get(KV_KEYS.POLICY, "text");
    return jsonResponse({
      custom_venues: rawCustom ? JSON.parse(rawCustom) : [],
      subscriptions: rawSubs ? JSON.parse(rawSubs) : {},
      policy: rawPolicy ? { ...DEFAULT_POLICY, ...JSON.parse(rawPolicy) } : DEFAULT_POLICY,
    });
  }

  if (context.request.method === "POST") {
    let body: any = {};
    try {
      body = await context.request.json();
    } catch {
      return jsonResponse({ error: "Invalid JSON" }, 400);
    }

    if (body.deadlines) {
      await kv.put(KV_KEYS.DEADLINES, JSON.stringify(body.deadlines));
    }
    if (body.health) {
      await kv.put(KV_KEYS.HEALTH, JSON.stringify(body.health));
    }
    if (typeof body.ics === "string") {
      await kv.put(KV_KEYS.ICS, body.ics);
    }

    return jsonResponse({ ok: true, synced_at: new Date().toISOString() });
  }

  return jsonResponse({ error: "Method Not Allowed" }, 405);
}
