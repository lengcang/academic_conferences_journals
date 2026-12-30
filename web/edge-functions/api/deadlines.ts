import {
  KV_KEYS,
  customVenueToItem,
  getKv,
  handleCors,
  jsonResponse,
  type EdgeContext,
} from "./_shared";

export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;
  if (context.request.method !== "GET") {
    return jsonResponse({ error: "Method Not Allowed" }, 405);
  }

  const kv = getKv(context);
  let baseData: any = null;
  let customVenues: any[] = [];

  if (kv) {
    try {
      const rawDeadlines = await kv.get(KV_KEYS.DEADLINES, "text");
      if (rawDeadlines) baseData = JSON.parse(rawDeadlines);
      const rawCustom = await kv.get(KV_KEYS.CUSTOM_VENUES, "text");
      if (rawCustom) customVenues = JSON.parse(rawCustom);
    } catch {
      // fallback to static asset below
    }
  }

  // Fallback to static bundled deadlines.json when KV has not yet been seeded
  if (!baseData) {
    try {
      const origin = new URL(context.request.url).origin;
      const staticResp = await fetch(`${origin}/data/deadlines.json`);
      if (staticResp.ok) {
        baseData = await staticResp.json();
      }
    } catch {
      // ignore
    }
  }

  if (!baseData) {
    baseData = {
      generated_at_bjt: new Date().toISOString(),
      timezone: "Asia/Shanghai (UTC+8)",
      total: 0,
      venues: [],
    };
  }

  // Live merge newly added KV custom venues so they appear immediately before next Actions sync
  const venueMap = new Map<string, any>();
  for (const v of baseData.venues || []) {
    venueMap.set(v.id, v);
  }
  for (const cv of customVenues) {
    const existing = venueMap.get(cv.id);
    if (!existing) {
      venueMap.set(cv.id, customVenueToItem(cv));
    } else {
      // Preserve cloud-parsed deadlines if user didn't manually overwrite them
      const merged = customVenueToItem(cv);
      if (!merged.abstract_deadline_bjt && existing.abstract_deadline_bjt) {
        merged.abstract_deadline_bjt = existing.abstract_deadline_bjt;
        merged.abstract_deadline_raw = existing.abstract_deadline_raw;
      }
      if (!merged.full_deadline_bjt && existing.full_deadline_bjt) {
        merged.full_deadline_bjt = existing.full_deadline_bjt;
        merged.full_deadline_raw = existing.full_deadline_raw;
      }
      merged.deadline_tbd = !merged.is_rolling && !merged.abstract_deadline_bjt && !merged.full_deadline_bjt;
      merged.parse_status = existing.parse_status || merged.parse_status;
      venueMap.set(cv.id, merged);
    }
  }

  const venues = Array.from(venueMap.values());
  return jsonResponse({
    ...baseData,
    total: venues.length,
    venues,
    kv_connected: Boolean(kv),
  });
}
