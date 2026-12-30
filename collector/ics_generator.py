"""RFC 5545 iCalendar (.ics) generator with Beijing Time & 30d/7d VALARM alerts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .models import VenueItem
from .timezone_utils import format_bjt_human, now_bjt, parse_iso_bjt


def _escape_ics(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold_line(line: str) -> str:
    """Fold lines exceeding 75 octets per RFC 5545."""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    chunks: list[str] = []
    cur = ""
    limit = 75
    for ch in line:
        if len((cur + ch).encode("utf-8")) > limit:
            chunks.append(cur)
            cur = " " + ch
            limit = 75
        else:
            cur += ch
    if cur:
        chunks.append(cur)
    return "\r\n".join(chunks)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def generate_ics(venues: list[VenueItem], calendar_name: str = "软工与测试会议/刊物截稿提醒") -> str:
    """Generate a standard .ics calendar containing upcoming abstract and full deadlines."""
    stamp = _fmt_utc(now_bjt())
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SE-Testing-Deadline-Tracker//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics(calendar_name)}",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]

    for v in venues:
        if v.is_rolling or v.deadline_tbd:
            continue

        entries = [
            ("abstract", "摘要截稿", v.abstract_deadline_bjt, v.abstract_deadline_raw),
            ("full", "全文截稿", v.full_deadline_bjt, v.full_deadline_raw),
        ]
        for kind, label, dl_iso, dl_raw in entries:
            dt = parse_iso_bjt(dl_iso)
            if dt is None:
                continue
            start_dt = dt - timedelta(hours=1)
            uid = f"{v.id}-{kind}@se-testing-deadlines"
            rank_txt = f" [CCF-{v.rank['ccf']}]" if v.rank.get("ccf") else ""
            summary = f"[{label}] {v.name}{rank_txt} ({v.track})"
            desc_parts = [
                f"{v.full_name or v.name}",
                f"{label}（北京时间）：{format_bjt_human(dl_iso)}",
            ]
            if dl_raw:
                desc_parts.append(f"原时区时间：{dl_raw}")
            if v.conference_date or v.place:
                desc_parts.append(f"举办信息：{v.conference_date} {v.place}".strip())
            if v.url:
                desc_parts.append(f"官网：{v.url}")

            event_lines = [
                "BEGIN:VEVENT",
                f"UID:{_escape_ics(uid)}",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{_fmt_utc(start_dt)}",
                f"DTEND:{_fmt_utc(dt)}",
                f"SUMMARY:{_escape_ics(summary)}",
                f"DESCRIPTION:{_escape_ics(chr(10).join(desc_parts))}",
                f"URL:{_escape_ics(v.url)}" if v.url else "",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_escape_ics(f'{v.name} {label}前30天提醒')}",
                "TRIGGER:-P30D",
                "END:VALARM",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_escape_ics(f'{v.name} {label}最后7天冲刺提醒')}",
                "TRIGGER:-P7D",
                "END:VALARM",
                "END:VEVENT",
            ]
            lines.extend([ln for ln in event_lines if ln])

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_line(ln) for ln in lines) + "\r\n"
