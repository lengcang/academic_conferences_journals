import fs from "node:fs";
import path from "node:path";
import type { IncomingMessage, ServerResponse } from "node:http";
import vue from "@vitejs/plugin-vue";
import { defineConfig, type Plugin } from "vite";

const DATA_DIR = path.resolve(__dirname, "../data");
const LOCAL_KV_FILE = path.join(DATA_DIR, "local_dev_kv.json");

interface LocalKvState {
  custom_venues: any[];
  subscriptions: Record<string, boolean>;
  policy: {
    remind_abstract_30d: boolean;
    remind_full_30d: boolean;
    remind_7d_sprint: boolean;
    remind_deadline_change: boolean;
  };
}

function readLocalKv(): LocalKvState {
  try {
    if (fs.existsSync(LOCAL_KV_FILE)) {
      return JSON.parse(fs.readFileSync(LOCAL_KV_FILE, "utf-8"));
    }
  } catch {
    // ignore
  }
  return {
    custom_venues: [],
    subscriptions: {},
    policy: {
      remind_abstract_30d: true,
      remind_full_30d: true,
      remind_7d_sprint: true,
      remind_deadline_change: true,
    },
  };
}

function writeLocalKv(state: LocalKvState) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  fs.writeFileSync(LOCAL_KV_FILE, JSON.stringify(state, null, 2), "utf-8");
}

function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve) => {
    let body = "";
    req.on("data", (chunk) => (body += chunk));
    req.on("end", () => resolve(body));
  });
}

function sendJson(res: ServerResponse, status: number, payload: unknown) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify(payload));
}

function normalizeBjtInput(val?: string | null): string | null {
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

function customToVenueItem(cv: any) {
  const abs = normalizeBjtInput(cv.abstract_deadline_bjt);
  const full = normalizeBjtInput(cv.full_deadline_bjt);
  const isTbd = !cv.is_rolling && !abs && !full;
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
    is_rolling: Boolean(cv.is_rolling),
    abstract_deadline_bjt: abs,
    abstract_deadline_raw: abs ? `${cv.abstract_deadline_bjt} (手动/预览)` : null,
    full_deadline_bjt: full,
    full_deadline_raw: full ? `${cv.full_deadline_bjt} (手动/预览)` : null,
    deadline_tbd: isTbd,
    estimated_month: null,
    time_estimated: false,
    conference_date: cv.conference_date || "",
    place: cv.place || "",
    comment: cv.comment || (isTbd ? "已加入自定义追踪队列，云端定时任务将自动尝试抓取该网址截稿日期" : ""),
    source: "custom_url",
    default_subscribed: cv.subscribed !== false,
    is_custom: true,
    parse_status: abs || full ? "manual" : "needs_review",
    last_checked_bjt: cv.added_at_bjt || new Date().toISOString(),
  };
}

/** Local dev mock plugin mirroring EdgeOne Pages Edge Functions */
function localEdgeApiPlugin(): Plugin {
  return {
    name: "local-edge-api",
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const urlObj = new URL(req.url || "/", "http://localhost");
        const pathname = urlObj.pathname;
        if (!pathname.startsWith("/api/")) return next();

        if (pathname === "/api/deadlines" && req.method === "GET") {
          const filePath = path.join(DATA_DIR, "deadlines.json");
          const base = fs.existsSync(filePath)
            ? JSON.parse(fs.readFileSync(filePath, "utf-8"))
            : { generated_at_bjt: new Date().toISOString(), timezone: "Asia/Shanghai (UTC+8)", total: 0, venues: [] };
          const kv = readLocalKv();
          const map = new Map<string, any>();
          for (const v of base.venues || []) map.set(v.id, v);
          for (const cv of kv.custom_venues) map.set(cv.id, customToVenueItem(cv));
          const venues = Array.from(map.values());
          return sendJson(res, 200, {
            ...base,
            total: venues.length,
            venues,
            kv_connected: true,
            mode: "local_dev",
          });
        }

        if (pathname === "/api/health" && req.method === "GET") {
          const filePath = path.join(DATA_DIR, "health.json");
          const data = fs.existsSync(filePath)
            ? JSON.parse(fs.readFileSync(filePath, "utf-8"))
            : { generated_at_bjt: new Date().toISOString(), sources: [] };
          return sendJson(res, 200, data);
        }

        if (pathname === "/api/custom-venues") {
          const kv = readLocalKv();
          if (req.method === "GET") {
            return sendJson(res, 200, { custom_venues: kv.custom_venues });
          }
          if (req.method === "POST" || req.method === "PUT") {
            const body = JSON.parse((await readBody(req)) || "{}");
            if (!body.name || !body.url) {
              return sendJson(res, 400, { error: "请填写会议/刊物名称与网址 URL" });
            }
            const id = body.id || `custom-${Date.now().toString(36)}`;
            const entry = {
              ...body,
              id,
              auto_parse: body.auto_parse !== false,
              subscribed: body.subscribed !== false,
              added_at_bjt: body.added_at_bjt || new Date().toISOString(),
            };
            const idx = kv.custom_venues.findIndex((x) => x.id === id);
            if (idx >= 0) kv.custom_venues[idx] = entry;
            else kv.custom_venues.unshift(entry);
            writeLocalKv(kv);
            return sendJson(res, 200, { ok: true, item: entry });
          }
          if (req.method === "DELETE") {
            const id = urlObj.searchParams.get("id");
            kv.custom_venues = kv.custom_venues.filter((x) => x.id !== id);
            writeLocalKv(kv);
            return sendJson(res, 200, { ok: true });
          }
        }

        if (pathname === "/api/subscriptions") {
          const kv = readLocalKv();
          if (req.method === "GET") {
            return sendJson(res, 200, {
              subscriptions: kv.subscriptions,
              policy: kv.policy,
            });
          }
          if (req.method === "PUT" || req.method === "POST") {
            const body = JSON.parse((await readBody(req)) || "{}");
            if (body.subscriptions) kv.subscriptions = { ...kv.subscriptions, ...body.subscriptions };
            if (body.policy) kv.policy = { ...kv.policy, ...body.policy };
            writeLocalKv(kv);
            return sendJson(res, 200, { ok: true, subscriptions: kv.subscriptions, policy: kv.policy });
          }
        }

        if (pathname === "/api/preview-url" && req.method === "POST") {
          const body = JSON.parse((await readBody(req)) || "{}");
          return sendJson(res, 200, {
            url: body.url || "",
            confidence: "none",
            note: "本地开发模式下若需深度解析海外网页，可运行 python -m collector.main --parse-url 测试，或部署到 EdgeOne 后在线实时抓取。",
          });
        }

        if (pathname === "/api/test-notify" && req.method === "POST") {
          return sendJson(res, 200, {
            ok: true,
            message: "本地预览模式模拟成功！部署到 EdgeOne 并配置 WxPusher 环境变量后，此处会直接向您的微信发送真实弹窗通知。",
          });
        }

        if (pathname === "/api/ics" && req.method === "GET") {
          const filePath = path.join(DATA_DIR, "deadlines.ics");
          res.statusCode = 200;
          res.setHeader("Content-Type", "text/calendar; charset=utf-8");
          res.setHeader("Content-Disposition", 'inline; filename="se-testing-deadlines.ics"');
          res.end(fs.existsSync(filePath) ? fs.readFileSync(filePath, "utf-8") : "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n");
          return;
        }

        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [vue(), localEdgeApiPlugin()],
  server: {
    port: 5173,
    host: true,
  },
});
