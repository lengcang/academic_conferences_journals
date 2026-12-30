import {
  getEnv,
  handleCors,
  jsonResponse,
  verifyTeamWriteAccess,
  type EdgeContext,
} from "./_shared";

function splitCsv(v: string): string[] {
  return v
    .replace(/;/g, ",")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

/**
 * Trigger a live test notification straight from the web Settings drawer to verify WeChat/IM/ntfy delivery.
 */
export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;
  if (context.request.method !== "POST") {
    return jsonResponse({ error: "Method Not Allowed" }, 405);
  }

  const authErr = verifyTeamWriteAccess(context);
  if (authErr) return authErr;

  const nowBjt = new Date(Date.now() + 8 * 3600 * 1000)
    .toISOString()
    .replace("T", " ")
    .slice(0, 16);
  const title = "🔔 【测试推送】软工与测试截稿提醒通道正常！";
  const body =
    `## ${title}\n` +
    `- **北京时间**：\`${nowBjt}\` (UTC+8)\n` +
    `- **说明**：您的手机/电脑原生消息推送已连通，后续截稿前 30 天、前 7 天及延期变动都会第一时间通知您。`;
  const siteUrl = new URL(context.request.url).origin;

  const results: Array<{ channel: string; ok: boolean; msg: string }> = [];

  // 1. WxPusher (App or SPT)
  const appToken = getEnv(context, "WXPUSHER_APP_TOKEN");
  const topicIds = splitCsv(getEnv(context, "WXPUSHER_TOPIC_IDS"))
    .map((x) => Number(x))
    .filter((n) => Number.isFinite(n) && n > 0);
  const uids = splitCsv(getEnv(context, "WXPUSHER_UIDS"));
  const spts = splitCsv(getEnv(context, "WXPUSHER_SPTS") || getEnv(context, "WXPUSHER_SPT"));

  if (appToken && (topicIds.length || uids.length)) {
    const r = await fetch("https://wxpusher.zjiecode.com/api/send/message", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        appToken,
        summary: title,
        content: body,
        contentType: 3,
        topicIds: topicIds.length ? topicIds : undefined,
        uids: uids.length ? uids : undefined,
        url: siteUrl,
      }),
    });
    const j: any = await r.json().catch(() => ({}));
    results.push({ channel: "WxPusher", ok: j.code === 1000, msg: j.msg || String(r.status) });
  } else if (spts.length) {
    const r = await fetch("https://wxpusher.zjiecode.com/api/send/message/simple-push", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        summary: title,
        content: body,
        contentType: 3,
        sptList: spts,
        url: siteUrl,
      }),
    });
    const j: any = await r.json().catch(() => ({}));
    results.push({ channel: "WxPusher(SPT)", ok: j.code === 1000, msg: j.msg || String(r.status) });
  }

  // 2. Feishu Webhook
  const feishu = getEnv(context, "FEISHU_WEBHOOK_URL");
  if (feishu) {
    const r = await fetch(feishu, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        msg_type: "interactive",
        card: {
          header: { title: { tag: "plain_text", content: title }, template: "blue" },
          elements: [{ tag: "markdown", content: body }],
        },
      }),
    });
    const j: any = await r.json().catch(() => ({}));
    results.push({ channel: "飞书机器人", ok: j.code === 0 || j.StatusCode === 0, msg: j.msg || "sent" });
  }

  // 3. ntfy
  const ntfyTopic = getEnv(context, "NTFY_TOPIC");
  if (ntfyTopic) {
    const ntfyServer = (getEnv(context, "NTFY_SERVER_URL") || "https://ntfy.sh").replace(/\/$/, "");
    const r = await fetch(ntfyServer, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topic: ntfyTopic,
        title,
        message: body,
        markdown: true,
        click: siteUrl,
      }),
    });
    results.push({ channel: "ntfy", ok: r.ok, msg: r.ok ? "ok" : String(r.status) });
  }

  if (!results.length) {
    return jsonResponse(
      {
        ok: false,
        message:
          "EdgeOne 环境变量中尚未配置推送密钥（可在 GitHub Actions 里直接跑测试通知，或在 EdgeOne 控制台补充 WXPUSHER_* 变量启用网页端一键测试）",
      },
      200
    );
  }

  const anyOk = results.some((r) => r.ok);
  return jsonResponse({
    ok: anyOk,
    results,
    message: anyOk
      ? `已向 ${results.filter((r) => r.ok).map((r) => r.channel).join(" / ")} 发送测试消息，请查收手机/电脑通知！`
      : `发送失败：${results.map((r) => `${r.channel}:${r.msg}`).join("; ")}`,
  });
}
