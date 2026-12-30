import type {
  CustomVenueForm,
  DeadlinesResponse,
  HealthResponse,
  ReminderPolicy,
  UrlPreviewResult,
} from "../types";

const PASSCODE_KEY = "se_deadlines_team_passcode";
const LOCAL_SUBS_KEY = "se_deadlines_local_subs";

export function getSavedPasscode(): string {
  return localStorage.getItem(PASSCODE_KEY) || "";
}

export function setSavedPasscode(code: string): void {
  if (code.trim()) localStorage.setItem(PASSCODE_KEY, code.trim());
  else localStorage.removeItem(PASSCODE_KEY);
}

function buildHeaders(): Record<string, string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const code = getSavedPasscode();
  if (code) headers["X-Team-Passcode"] = code;
  return headers;
}

export async function fetchDeadlines(): Promise<DeadlinesResponse> {
  try {
    const resp = await fetch(`/api/deadlines?_t=${Date.now()}`, { cache: "no-store" });
    if (resp.ok) return (await resp.json()) as DeadlinesResponse;
  } catch {
    // Fallback to bundled static JSON
  }
  const fallback = await fetch(`/data/deadlines.json?_t=${Date.now()}`, { cache: "no-store" });
  if (!fallback.ok) throw new Error("无法加载截稿数据，请检查网络连接");
  return (await fallback.json()) as DeadlinesResponse;
}

export async function fetchHealth(): Promise<HealthResponse> {
  try {
    const resp = await fetch(`/api/health?_t=${Date.now()}`, { cache: "no-store" });
    if (resp.ok) return (await resp.json()) as HealthResponse;
  } catch {
    // fallback
  }
  try {
    const fallback = await fetch(`/data/health.json?_t=${Date.now()}`, { cache: "no-store" });
    if (fallback.ok) return (await fallback.json()) as HealthResponse;
  } catch {
    // ignore
  }
  return { generated_at_bjt: "", sources: [] };
}

export async function fetchSubscriptions(): Promise<{
  subscriptions: Record<string, boolean>;
  policy: ReminderPolicy;
  kv_connected: boolean;
}> {
  const defaultPolicy: ReminderPolicy = {
    remind_abstract_30d: true,
    remind_full_30d: true,
    remind_7d_sprint: true,
    remind_deadline_change: true,
  };
  try {
    const resp = await fetch(`/api/subscriptions?_t=${Date.now()}`, { cache: "no-store" });
    if (resp.ok) {
      const data = await resp.json();
      return {
        subscriptions: data.subscriptions || {},
        policy: { ...defaultPolicy, ...(data.policy || {}) },
        kv_connected: data.kv_connected !== false,
      };
    }
  } catch {
    // fallback to localStorage
  }
  try {
    const cached = JSON.parse(localStorage.getItem(LOCAL_SUBS_KEY) || "{}");
    return { subscriptions: cached, policy: defaultPolicy, kv_connected: false };
  } catch {
    return { subscriptions: {}, policy: defaultPolicy, kv_connected: false };
  }
}

export async function saveSubscriptions(payload: {
  subscriptions?: Record<string, boolean>;
  policy?: ReminderPolicy;
}): Promise<{ ok: boolean; error?: string }> {
  if (payload.subscriptions) {
    try {
      const prev = JSON.parse(localStorage.getItem(LOCAL_SUBS_KEY) || "{}");
      localStorage.setItem(LOCAL_SUBS_KEY, JSON.stringify({ ...prev, ...payload.subscriptions }));
    } catch {
      // ignore
    }
  }
  const resp = await fetch("/api/subscriptions", {
    method: "PUT",
    headers: buildHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) return { ok: false, error: data.error || `保存失败 (${resp.status})` };
  return { ok: true };
}

export async function saveCustomVenue(form: CustomVenueForm): Promise<{ ok: boolean; error?: string }> {
  const resp = await fetch("/api/custom-venues", {
    method: form.id ? "PUT" : "POST",
    headers: buildHeaders(),
    body: JSON.stringify(form),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) return { ok: false, error: data.error || `提交失败 (${resp.status})` };
  return { ok: true };
}

export async function deleteCustomVenue(id: string): Promise<{ ok: boolean; error?: string }> {
  const resp = await fetch(`/api/custom-venues?id=${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers: buildHeaders(),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) return { ok: false, error: data.error || `删除失败 (${resp.status})` };
  return { ok: true };
}

export async function previewCustomUrl(url: string): Promise<UrlPreviewResult> {
  const resp = await fetch("/api/preview-url", {
    method: "POST",
    headers: buildHeaders(),
    body: JSON.stringify({ url }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    return { url, confidence: "none", note: data.error || "试抓取失败" };
  }
  return data as UrlPreviewResult;
}

export async function triggerTestNotification(): Promise<{ ok: boolean; message: string }> {
  const resp = await fetch("/api/test-notify", {
    method: "POST",
    headers: buildHeaders(),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    return { ok: false, message: data.error || `请求失败 (${resp.status})` };
  }
  return { ok: Boolean(data.ok), message: data.message || "已发送" };
}
