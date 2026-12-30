import type { VenueItem } from "../types";

const BJT_OFFSET_MS = 8 * 3600 * 1000;

/** Format any Date or ISO timestamp strictly in Beijing Time (UTC+8). */
export function formatBjtDateTime(input?: string | Date | null, withSeconds = false): string {
  if (!input) return "待定";
  const d = typeof input === "string" ? new Date(input) : input;
  if (Number.isNaN(d.getTime())) return String(input);

  const bjt = new Date(d.getTime() + BJT_OFFSET_MS);
  const y = bjt.getUTCFullYear();
  const m = String(bjt.getUTCMonth() + 1).padStart(2, "0");
  const day = String(bjt.getUTCDate()).padStart(2, "0");
  const hh = String(bjt.getUTCHours()).padStart(2, "0");
  const mm = String(bjt.getUTCMinutes()).padStart(2, "0");
  const ss = String(bjt.getUTCSeconds()).padStart(2, "0");
  return withSeconds ? `${y}-${m}-${day} ${hh}:${mm}:${ss}` : `${y}-${m}-${day} ${hh}:${mm}`;
}

/** Return the earliest upcoming deadline timestamp (or fallback to full/abstract) for sorting & countdown. */
export function getActiveDeadline(venue: VenueItem, nowMs: number): {
  iso: string | null;
  kind: "abstract" | "full" | null;
  label: string;
} {
  if (venue.is_rolling || venue.deadline_tbd) {
    return { iso: null, kind: null, label: "" };
  }
  const absMs = venue.abstract_deadline_bjt ? Date.parse(venue.abstract_deadline_bjt) : NaN;
  const fullMs = venue.full_deadline_bjt ? Date.parse(venue.full_deadline_bjt) : NaN;

  // If abstract is still upcoming, show abstract countdown first (critical for SE top venues!)
  if (!Number.isNaN(absMs) && absMs > nowMs) {
    return { iso: venue.abstract_deadline_bjt, kind: "abstract", label: "距摘要截稿" };
  }
  if (!Number.isNaN(fullMs) && fullMs > nowMs) {
    return { iso: venue.full_deadline_bjt, kind: "full", label: "距全文截稿" };
  }
  // Both passed: show the later one as expired
  if (!Number.isNaN(fullMs)) {
    return { iso: venue.full_deadline_bjt, kind: "full", label: "全文已截稿" };
  }
  if (!Number.isNaN(absMs)) {
    return { iso: venue.abstract_deadline_bjt, kind: "abstract", label: "摘要已截稿" };
  }
  return { iso: null, kind: null, label: "" };
}

export type UrgencyTier = "sprint" | "warn" | "normal" | "rolling" | "tbd" | "expired";

export interface CountdownInfo {
  tier: UrgencyTier;
  daysLeft: number | null;
  text: string;
  label: string;
  activeIso: string | null;
}

export function computeCountdown(venue: VenueItem, nowMs: number): CountdownInfo {
  if (venue.is_rolling) {
    return { tier: "rolling", daysLeft: null, text: "全年随时投稿", label: "常年征稿", activeIso: null };
  }
  const active = getActiveDeadline(venue, nowMs);
  if (!active.iso) {
    return {
      tier: "tbd",
      daysLeft: null,
      text: venue.estimated_month || "截稿日待官网公布",
      label: "TBD",
      activeIso: null,
    };
  }

  const targetMs = Date.parse(active.iso);
  const diffMs = targetMs - nowMs;
  if (diffMs <= 0) {
    const passedDays = Math.floor(Math.abs(diffMs) / 86400000);
    return {
      tier: "expired",
      daysLeft: -passedDays,
      text: passedDays === 0 ? "今日已截止" : `已截止 ${passedDays} 天`,
      label: active.label,
      activeIso: active.iso,
    };
  }

  const days = Math.floor(diffMs / 86400000);
  const hours = Math.floor((diffMs % 86400000) / 3600000);
  const mins = Math.floor((diffMs % 3600000) / 60000);
  const daysFloat = diffMs / 86400000;

  let tier: UrgencyTier = "normal";
  if (daysFloat <= 7) tier = "sprint";
  else if (daysFloat <= 30) tier = "warn";

  const text = days > 0 ? `${days}天 ${hours}时 ${mins}分` : `${hours}小时 ${mins}分钟`;
  return {
    tier,
    daysLeft: daysFloat,
    text,
    label: active.label,
    activeIso: active.iso,
  };
}

/** Generate and trigger download of a single venue's .ics calendar file with 30d & 7d alarms. */
export function downloadSingleVenueIcs(venue: VenueItem): void {
  const fmtUtc = (iso: string) =>
    new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  const esc = (s: string) =>
    s.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n");

  const stamp = fmtUtc(new Date().toISOString());
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//SE-Testing-Deadline-Tracker//CN",
    "X-WR-TIMEZONE:Asia/Shanghai",
  ];

  const entries: Array<[string, string, string | null]> = [
    ["abstract", "摘要截稿", venue.abstract_deadline_bjt],
    ["full", "全文截稿", venue.full_deadline_bjt],
  ];

  for (const [kind, label, iso] of entries) {
    if (!iso) continue;
    const endMs = Date.parse(iso);
    if (Number.isNaN(endMs)) continue;
    const startIso = new Date(endMs - 3600 * 1000).toISOString();
    lines.push(
      "BEGIN:VEVENT",
      `UID:${esc(`${venue.id}-${kind}@se-deadlines`)}`,
      `DTSTAMP:${stamp}`,
      `DTSTART:${fmtUtc(startIso)}`,
      `DTEND:${fmtUtc(iso)}`,
      `SUMMARY:${esc(`[${label}] ${venue.name} (${venue.track})`)}`,
      `DESCRIPTION:${esc(`${venue.full_name}\n${label}（北京时间）：${formatBjtDateTime(iso)}\n官网：${venue.url}`)}`,
      ...(venue.url ? [`URL:${esc(venue.url)}`] : []),
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${esc(`${venue.name} ${label}前30天提醒`)}`,
      "TRIGGER:-P30D",
      "END:VALARM",
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${esc(`${venue.name} ${label}最后7天冲刺提醒`)}`,
      "TRIGGER:-P7D",
      "END:VALARM",
      "END:VEVENT"
    );
  }

  lines.push("END:VCALENDAR");
  const blob = new Blob([lines.join("\r\n") + "\r\n"], { type: "text/calendar;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${venue.slug || venue.id}.ics`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(link.href);
}
