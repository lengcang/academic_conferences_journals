/**
 * Shared helpers for Tencent EdgeOne Pages Edge Functions (also compatible with Cloudflare Pages).
 * Bind a free EdgeOne KV Namespace with variable name: DEADLINES_KV
 */

export interface KvNamespaceLike {
  get(key: string, type?: "text" | "json"): Promise<any>;
  put(key: string, value: string): Promise<void>;
  delete(key: string): Promise<void>;
}

export interface EdgeContext {
  request: Request;
  env?: Record<string, any>;
}

declare global {
  // EdgeOne Pages exposes bound KV namespaces as global variables
  // eslint-disable-next-line no-var
  var DEADLINES_KV: KvNamespaceLike | undefined;
}

export const KV_KEYS = {
  DEADLINES: "deadlines_json",
  HEALTH: "health_json",
  ICS: "deadlines_ics",
  CUSTOM_VENUES: "custom_venues_json",
  SUBSCRIPTIONS: "subscriptions_json",
  POLICY: "reminder_policy_json",
} as const;

export const DEFAULT_POLICY = {
  remind_abstract_30d: true,
  remind_full_30d: true,
  remind_7d_sprint: true,
  remind_deadline_change: true,
};

export function getKv(context: EdgeContext): KvNamespaceLike | null {
  if (typeof globalThis !== "undefined" && globalThis.DEADLINES_KV) {
    return globalThis.DEADLINES_KV;
  }
  if (context.env && context.env.DEADLINES_KV) {
    return context.env.DEADLINES_KV as KvNamespaceLike;
  }
  return null;
}

export function getEnv(context: EdgeContext, key: string): string {
  const fromCtx = context.env?.[key];
  if (typeof fromCtx === "string") return fromCtx.trim();
  const fromGlobal = (globalThis as any)?.[key];
  if (typeof fromGlobal === "string") return fromGlobal.trim();
  return "";
}

export function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Team-Passcode",
    },
  });
}

export function handleCors(request: Request): Response | null {
  if (request.method === "OPTIONS") {
    return new Response(null, {
      status: 204,
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Team-Passcode",
      },
    });
  }
  return null;
}

/** Verify lightweight team passcode for web UI write operations (optional if TEAM_PASSCODE not configured) */
export function verifyTeamWriteAccess(context: EdgeContext): Response | null {
  const expected = getEnv(context, "TEAM_PASSCODE");
  if (!expected) return null;
  const provided = (context.request.headers.get("X-Team-Passcode") || "").trim();
  if (provided !== expected) {
    return jsonResponse({ error: "团队操作口令不正确，请先在右上角设置中输入正确口令" }, 401);
  }
  return null;
}

/** Verify internal Bearer token for GitHub Actions sync */
export function verifySyncSecret(context: EdgeContext): Response | null {
  const expected = getEnv(context, "SYNC_SECRET");
  if (!expected) {
    return jsonResponse({ error: "服务端尚未配置 SYNC_SECRET 环境变量" }, 500);
  }
  const auth = context.request.headers.get("Authorization") || "";
  const token = auth.replace(/^Bearer\s+/i, "").trim();
  if (token !== expected) {
    return jsonResponse({ error: "SYNC_SECRET 认证失败" }, 401);
  }
  return null;
}

export function normalizeBjtInput(val?: string | null): string | null {
  if (!val || !val.trim()) return null;
  const s = val.trim();
  if (s.includes("T") && (s.includes("+") || s.endsWith("Z"))) return s;
  const m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$/);
  if (!m) return s;
  const yyyy = m[1];
  const mm = m[2].padStart(2, "0");
  const dd = m[3].padStart(2, "0");
  const hh = (m[4] ?? "23").padStart(2, "0");
  const mi = (m[5] ?? "59").padStart(2, "0");
  const ss = (m[6] ?? (m[4] ? "00" : "59")).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}+08:00`;
}

export function customVenueToItem(cv: Record<string, any>) {
  const abs = normalizeBjtInput(cv.abstract_deadline_bjt);
  const full = normalizeBjtInput(cv.full_deadline_bjt);
  const isRolling = Boolean(cv.is_rolling);
  const isTbd = !isRolling && !abs && !full;

  return {
    id: cv.id,
    slug: cv.id,
    name: cv.name,
    full_name: cv.full_name || cv.name,
    category: cv.category || "intl_conf",
    url: cv.url,
    sub_fields: Array.isArray(cv.sub_fields) && cv.sub_fields.length ? cv.sub_fields : ["软件工程"],
    rank: cv.rank_label ? { label: cv.rank_label } : { label: "自定义追踪" },
    year: null,
    track: cv.track || "自定义网址",
    cycle: "",
    is_rolling: isRolling,
    abstract_deadline_bjt: abs,
    abstract_deadline_raw: abs ? `${cv.abstract_deadline_bjt} (手动/预览)` : null,
    full_deadline_bjt: full,
    full_deadline_raw: full ? `${cv.full_deadline_bjt} (手动/预览)` : null,
    deadline_tbd: isTbd,
    estimated_month: null,
    time_estimated: false,
    conference_date: cv.conference_date || "",
    place: cv.place || "",
    comment:
      cv.comment ||
      (isTbd ? "已保存至云端，GitHub Actions 下次定时同步时将自动深度解析该网址截稿日期" : ""),
    source: "custom_url",
    default_subscribed: cv.subscribed !== false,
    is_custom: true,
    parse_status: abs || full ? "manual" : "needs_review",
    last_checked_bjt: cv.added_at_bjt || new Date().toISOString(),
  };
}
