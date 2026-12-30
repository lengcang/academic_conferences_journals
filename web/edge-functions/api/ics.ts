import { KV_KEYS, getKv, handleCors, type EdgeContext } from "./_shared";

export async function onRequest(context: EdgeContext): Promise<Response> {
  const cors = handleCors(context.request);
  if (cors) return cors;

  const kv = getKv(context);
  let icsText: string | null = null;

  if (kv) {
    try {
      icsText = await kv.get(KV_KEYS.ICS, "text");
    } catch {
      // fallback
    }
  }

  if (!icsText) {
    try {
      const origin = new URL(context.request.url).origin;
      const resp = await fetch(`${origin}/data/deadlines.ics`);
      if (resp.ok) icsText = await resp.text();
    } catch {
      // ignore
    }
  }

  return new Response(icsText || "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n", {
    status: 200,
    headers: {
      "Content-Type": "text/calendar; charset=utf-8",
      "Content-Disposition": 'inline; filename="se-testing-deadlines.ics"',
      "Cache-Control": "no-cache",
    },
  });
}
