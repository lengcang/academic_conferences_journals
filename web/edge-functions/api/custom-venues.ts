import {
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
    return jsonResponse(
      { error: "未绑定 EdgeOne KV 命名空间 (DEADLINES_KV)，请按部署指南完成绑定" },
      503
    );
  }

  const loadList = async (): Promise<any[]> => {
    const raw = await kv.get(KV_KEYS.CUSTOM_VENUES, "text");
    if (!raw) return [];
    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  };

  if (context.request.method === "GET") {
    return jsonResponse({ custom_venues: await loadList() });
  }

  const authErr = verifyTeamWriteAccess(context);
  if (authErr) return authErr;

  if (context.request.method === "POST" || context.request.method === "PUT") {
    let body: any = {};
    try {
      body = await context.request.json();
    } catch {
      return jsonResponse({ error: "请求体 JSON 格式不正确" }, 400);
    }

    const name = String(body.name || "").trim();
    const url = String(body.url || "").trim();
    if (!name || !url) {
      return jsonResponse({ error: "名称与官网网址 (URL) 不能为空" }, 400);
    }
    if (!/^https?:\/\//i.test(url)) {
      return jsonResponse({ error: "网址必须以 http:// 或 https:// 开头" }, 400);
    }

    const list = await loadList();
    const id =
      typeof body.id === "string" && body.id.trim()
        ? body.id.trim()
        : `custom-${Date.now().toString(36)}`;

    const record = {
      id,
      name,
      full_name: String(body.full_name || name).trim(),
      url,
      category: body.category || "intl_conf",
      sub_fields: Array.isArray(body.sub_fields) && body.sub_fields.length ? body.sub_fields : ["软件工程"],
      rank_label: String(body.rank_label || "").trim(),
      track: String(body.track || "自定义追踪").trim(),
      abstract_deadline_bjt: body.abstract_deadline_bjt || null,
      full_deadline_bjt: body.full_deadline_bjt || null,
      is_rolling: Boolean(body.is_rolling),
      conference_date: String(body.conference_date || "").trim(),
      place: String(body.place || "").trim(),
      comment: String(body.comment || "").trim(),
      auto_parse: body.auto_parse !== false,
      subscribed: body.subscribed !== false,
      added_at_bjt: body.added_at_bjt || new Date().toISOString(),
    };

    const idx = list.findIndex((item) => item.id === id);
    if (idx >= 0) list[idx] = record;
    else list.unshift(record);

    await kv.put(KV_KEYS.CUSTOM_VENUES, JSON.stringify(list));
    return jsonResponse({ ok: true, item: record, total: list.length });
  }

  if (context.request.method === "DELETE") {
    const reqUrl = new URL(context.request.url);
    const id = reqUrl.searchParams.get("id");
    if (!id) return jsonResponse({ error: "缺少要删除的 id 参数" }, 400);
    const list = await loadList();
    const next = list.filter((item) => item.id !== id);
    await kv.put(KV_KEYS.CUSTOM_VENUES, JSON.stringify(next));
    return jsonResponse({ ok: true, total: next.length });
  }

  return jsonResponse({ error: "Method Not Allowed" }, 405);
}
