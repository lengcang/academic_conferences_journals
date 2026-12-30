import { handleCors, jsonResponse, type EdgeContext } from "./_shared";

const DATE_RE =
  /(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4})/gi;

const MONTHS: Record<string, number> = {
  jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
  jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12,
};

function parseDateToBjtString(raw: string, isCn: boolean, tzHint: string): string | null {
  let y = 0, m = 0, d = 0;
  const cnM = raw.match(/(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})/);
  const isoM = raw.match(/(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/);
  const en1 = raw.match(/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})/i);
  const en2 = raw.match(/(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+(\d{4})/i);

  if (cnM) {
    y = +cnM[1]; m = +cnM[2]; d = +cnM[3];
  } else if (isoM) {
    y = +isoM[1]; m = +isoM[2]; d = +isoM[3];
  } else if (en1) {
    m = MONTHS[en1[1].slice(0, 3).toLowerCase()]; d = +en1[2]; y = +en1[3];
  } else if (en2) {
    d = +en2[1]; m = MONTHS[en2[2].slice(0, 3).toLowerCase()]; y = +en2[3];
  } else {
    return null;
  }

  // Convert date-only deadline: BJT -> same day 23:59; AoE -> +20h (next day 19:59 BJT)
  if (isCn || tzHint.toUpperCase() === "BJT") {
    return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")} 23:59`;
  }
  const aoeUtcMs = Date.UTC(y, m - 1, d, 23, 59, 0) + 12 * 3600 * 1000; // AoE = UTC-12
  const bjtDate = new Date(aoeUtcMs + 8 * 3600 * 1000);
  const by = bjtDate.getUTCFullYear();
  const bm = String(bjtDate.getUTCMonth() + 1).padStart(2, "0");
  const bd = String(bjtDate.getUTCDate()).padStart(2, "0");
  const bh = String(bjtDate.getUTCHours()).padStart(2, "0");
  const bmi = String(bjtDate.getUTCMinutes()).padStart(2, "0");
  return `${by}-${bm}-${bd} ${bh}:${bmi}`;
}

export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;
  if (context.request.method !== "POST") {
    return jsonResponse({ error: "Method Not Allowed" }, 405);
  }

  let body: any = {};
  try {
    body = await context.request.json();
  } catch {
    return jsonResponse({ error: "Invalid JSON" }, 400);
  }

  const targetUrl = String(body.url || "").trim();
  if (!/^https?:\/\//i.test(targetUrl)) {
    return jsonResponse({ error: "请输入有效的 http:// 或 https:// 网址" }, 400);
  }

  try {
    const resp = await fetch(targetUrl, {
      headers: {
        "User-Agent": "Mozilla/5.0 SETestingDeadlineTracker/2.0",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
      },
    });
    if (!resp.ok) {
      return jsonResponse({
        url: targetUrl,
        confidence: "none",
        note: `该页面返回 HTTP ${resp.status}，您可先保存网址（交由云端重试）或手动填写截稿时间。`,
      });
    }

    let html = await resp.text();
    const titleM = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
    const pageTitle = titleM ? titleM[1].replace(/\s+/g, " ").trim() : "";

    // Strip scripts, styles, and struck-through old dates (<del>/<s>/<strike>)
    html = html
      .replace(/<(script|style|noscript|del|s|strike)\b[^>]*>[\s\S]*?<\/\1>/gi, " ")
      .replace(/<\/(tr|li|p|div|h\d|br)>/gi, "\n")
      .replace(/<[^>]+>/g, " ");

    const isCn = /[\u4e00-\u9fff]{6,}/.test(html) || /\.cn(\/|$)/i.test(targetUrl);
    const tzMatch = html.match(/\b(AoE|Anywhere on Earth|UTC|BJT)\b|北京时间/i);
    const tzHint = tzMatch ? (tzMatch[0].includes("北京") ? "BJT" : tzMatch[0]) : isCn ? "BJT" : "AoE";

    let abstractRaw: string | null = null;
    let fullRaw: string | null = null;

    for (const rawLine of html.split("\n")) {
      const line = rawLine.replace(/\s+/g, " ").trim();
      if (line.length < 8 || line.length > 260) continue;
      const lower = line.toLowerCase();
      if (/(camera[- ]?ready|notification|rebuttal|录用通知|终稿|注册截止)/i.test(lower)) continue;

      const dates = line.match(DATE_RE);
      if (!dates || !dates.length) continue;
      const chosen = dates[dates.length - 1];

      if (!abstractRaw && /(abstract\s*(submission|deadline|due|registration)|摘要截稿|摘要提交|摘要截止)/i.test(lower)) {
        abstractRaw = chosen;
      } else if (
        !fullRaw &&
        /(full\s*paper|paper\s*submission|submission\s*deadline|papers?\s*due|manuscript\s*due|cfp\s*deadline|全文截稿|论文截稿|投稿截止|征稿截止|征文截止|截稿日期|截稿时间)/i.test(
          lower
        )
      ) {
        fullRaw = chosen;
      }
    }

    const abstractBjt = abstractRaw ? parseDateToBjtString(abstractRaw, isCn, tzHint) : null;
    const fullBjt = fullRaw ? parseDateToBjtString(fullRaw, isCn, tzHint) : null;

    if (abstractBjt || fullBjt) {
      return jsonResponse({
        url: targetUrl,
        page_title: pageTitle,
        abstract_deadline_bjt: abstractBjt,
        full_deadline_bjt: fullBjt,
        detected_timezone: tzHint,
        confidence: "medium",
        note: "已从网页自动识别到候选截稿时间（已换算为北京时间），请核对后保存！",
      });
    }

    return jsonResponse({
      url: targetUrl,
      page_title: pageTitle,
      confidence: "none",
      note: "边缘快速试抓取未识别到明确截稿词（可能是动态网页或海报图），您可以直接手动填日期，或直接保存交由云端 GitHub Actions 定期尝试深度解析。",
    });
  } catch (err: any) {
    return jsonResponse({
      url: targetUrl,
      confidence: "none",
      note: `实时访问该网址超时或受限（${String(err?.message || err).slice(0, 80)}），您仍可保存网址交由海外云端定时采集或手动填写截稿时间。`,
    });
  }
}
