import {
  DEFAULT_POLICY,
  KV_KEYS,
  getKv,
  handleCors,
  jsonResponse,
  verifyTeamWriteAccess,
  type EdgeContext,
} from "./_shared";

export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;

  const kv = getKv(context);
  if (!kv) {
    return jsonResponse({
      subscriptions: {},
      policy: DEFAULT_POLICY,
      kv_connected: false,
    });
  }

  const readState = async () => {
    const rawSub = await kv.get(KV_KEYS.SUBSCRIPTIONS, "text");
    const rawPol = await kv.get(KV_KEYS.POLICY, "text");
    return {
      subscriptions: rawSub ? JSON.parse(rawSub) : {},
      policy: rawPol ? { ...DEFAULT_POLICY, ...JSON.parse(rawPol) } : DEFAULT_POLICY,
    };
  };

  if (context.request.method === "GET") {
    const state = await readState();
    return jsonResponse({ ...state, kv_connected: true });
  }

  const authErr = verifyTeamWriteAccess(context);
  if (authErr) return authErr;

  if (context.request.method === "PUT" || context.request.method === "POST") {
    let body: any = {};
    try {
      body = await context.request.json();
    } catch {
      return jsonResponse({ error: "Invalid JSON" }, 400);
    }

    const current = await readState();
    const nextSubs =
      body.subscriptions && typeof body.subscriptions === "object"
        ? { ...current.subscriptions, ...body.subscriptions }
        : current.subscriptions;
    const nextPolicy =
      body.policy && typeof body.policy === "object"
        ? { ...current.policy, ...body.policy }
        : current.policy;

    await kv.put(KV_KEYS.SUBSCRIPTIONS, JSON.stringify(nextSubs));
    await kv.put(KV_KEYS.POLICY, JSON.stringify(nextPolicy));

    return jsonResponse({ ok: true, subscriptions: nextSubs, policy: nextPolicy });
  }

  return jsonResponse({ error: "Method Not Allowed" }, 405);
}
