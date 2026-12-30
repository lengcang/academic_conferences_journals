import { KV_KEYS, getKv, handleCors, jsonResponse, type EdgeContext } from "./_shared";

export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;
  if (context.request.method !== "GET") {
    return jsonResponse({ error: "Method Not Allowed" }, 405);
  }

  const kv = getKv(context);
  if (kv) {
    try {
      const raw = await kv.get(KV_KEYS.HEALTH, "text");
      if (raw) return jsonResponse(JSON.parse(raw));
    } catch {
      // fallback
    }
  }

  try {
    const origin = new URL(context.request.url).origin;
    const resp = await fetch(`${origin}/data/health.json`);
    if (resp.ok) return jsonResponse(await resp.json());
  } catch {
    // ignore
  }
  return jsonResponse({ generated_at_bjt: "", sources: [] });
}
