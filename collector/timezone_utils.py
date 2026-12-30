"""Timezone conversion utilities ensuring strict Beijing Time (UTC+8) output."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from dateutil import parser as dateutil_parser

BJT = ZoneInfo("Asia/Shanghai")
AOE_TZ = timezone(timedelta(hours=-12))

# Fixed-offset timezone mapping commonly seen in academic CFPs
FIXED_TZ_MAP: dict[str, timezone] = {
    "AOE": AOE_TZ,
    "ANYWHERE ON EARTH": AOE_TZ,
    "UTC": timezone.utc,
    "GMT": timezone.utc,
    "Z": timezone.utc,
    "BJT": timezone(timedelta(hours=8)),
    "BEIJING": timezone(timedelta(hours=8)),
    "CHINA": timezone(timedelta(hours=8)),
    "HKT": timezone(timedelta(hours=8)),
    "SGT": timezone(timedelta(hours=8)),
    "JST": timezone(timedelta(hours=9)),
    "KST": timezone(timedelta(hours=9)),
    "EST": timezone(timedelta(hours=-5)),
    "EDT": timezone(timedelta(hours=-4)),
    "ET": timezone(timedelta(hours=-5)),
    "PST": timezone(timedelta(hours=-8)),
    "PDT": timezone(timedelta(hours=-7)),
    "PT": timezone(timedelta(hours=-8)),
    "MST": timezone(timedelta(hours=-7)),
    "MDT": timezone(timedelta(hours=-6)),
    "CDT": timezone(timedelta(hours=-5)),
    "CET": timezone(timedelta(hours=1)),
    "CEST": timezone(timedelta(hours=2)),
    "BST": timezone(timedelta(hours=1)),
    "WEST": timezone(timedelta(hours=1)),
    "EET": timezone(timedelta(hours=2)),
    "EEST": timezone(timedelta(hours=3)),
    "IST": timezone(timedelta(hours=5, minutes=30)),
    "AEST": timezone(timedelta(hours=10)),
    "AEDT": timezone(timedelta(hours=11)),
}

TBD_TOKENS = {"tbd", "tba", "n/a", "none", "unknown", "rolling", "待定", "常年"}


@dataclass
class ParsedDeadline:
    bjt_iso: Optional[str]
    raw_display: Optional[str]
    time_estimated: bool = False
    is_tbd: bool = False


def now_bjt() -> datetime:
    """Return current timezone-aware datetime in Beijing Time (Asia/Shanghai)."""
    return datetime.now(BJT)


def now_bjt_iso() -> str:
    return now_bjt().replace(microsecond=0).isoformat()


def format_bjt_human(iso_str: Optional[str]) -> str:
    """Format an ISO Beijing time string into 'YYYY-MM-DD HH:MM (北京时间)'."""
    if not iso_str:
        return "待定"
    dt = parse_iso_bjt(iso_str)
    if dt is None:
        return iso_str
    return dt.strftime("%Y-%m-%d %H:%M")


def parse_iso_bjt(iso_str: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-8601 datetime string and normalize to Asia/Shanghai."""
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BJT)
        return dt.astimezone(BJT)
    except ValueError:
        return None


def resolve_timezone(tz_str: Optional[str], prefer_cn: bool = False) -> timezone | ZoneInfo:
    """Resolve a timezone descriptor string into a tzinfo object."""
    if not tz_str:
        return BJT if prefer_cn else AOE_TZ

    cleaned = tz_str.strip()
    upper = cleaned.upper()

    # Handle ambiguous CST (China Standard Time vs US Central Standard Time)
    if upper == "CST":
        return BJT if prefer_cn else timezone(timedelta(hours=-6))

    if upper in FIXED_TZ_MAP:
        return FIXED_TZ_MAP[upper]

    # Handle UTC+8, UTC-12, UTC+05:30, GMT-7, +08:00, -1200
    m = re.match(
        r"^(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$",
        upper,
    )
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours = int(m.group(2))
        minutes = int(m.group(3) or "0")
        if 0 <= hours <= 14 and 0 <= minutes < 60:
            return timezone(timedelta(hours=sign * hours, minutes=sign * minutes))

    # Try IANA timezone names (e.g. America/New_York, Asia/Shanghai, Europe/Berlin)
    try:
        return ZoneInfo(cleaned)
    except Exception:
        return BJT if prefer_cn else AOE_TZ


def _normalize_chinese_date(raw: str) -> tuple[str, bool]:
    """Normalize Chinese date strings like '2027年3月15日 23:59' into standard form."""
    text = raw.strip()
    is_cn = bool(re.search(r"[\u4e00-\u9fff]", text))

    # Convert '2027年03月15日 24:00' -> '2027-03-15 23:59:59'
    text = re.sub(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", r"\1-\2-\3", text)
    text = re.sub(r"北京时间|中国时间|北京", " BJT ", text)
    text = re.sub(r"\b24:00(?::00)?\b", "23:59:59", text)
    return text.strip(), is_cn


def _extract_embedded_tz(text: str) -> tuple[str, Optional[str]]:
    """Extract trailing or embedded timezone marker like 'AoE', 'UTC-12', 'EST', 'BJT'."""
    # Check UTC/GMT offset first
    m_utc = re.search(r"\b((?:UTC|GMT)\s*[+-]\s*\d{1,2}(?::\d{2})?)\b", text, re.IGNORECASE)
    if m_utc:
        tz_token = m_utc.group(1)
        rest = (text[: m_utc.start()] + " " + text[m_utc.end() :]).strip()
        return rest, tz_token

    # Check common named timezone abbreviations
    tz_pattern = (
        r"\b(AoE|Anywhere\s+on\s+Earth|UTC|GMT|BJT|EST|EDT|PST|PDT|MST|MDT|CST|CDT|"
        r"CET|CEST|BST|JST|KST|IST|AEST|AEDT|PT|ET)\b"
    )
    m_abbr = re.search(tz_pattern, text, re.IGNORECASE)
    if m_abbr:
        tz_token = m_abbr.group(1)
        rest = (text[: m_abbr.start()] + " " + text[m_abbr.end() :]).strip()
        return rest, tz_token

    return text, None


def _has_explicit_time(text: str) -> bool:
    return bool(re.search(r"\b\d{1,2}:\d{2}(?::\d{2})?\b|\b\d{1,2}\s*(?:am|pm)\b", text, re.IGNORECASE))


def parse_deadline_to_bjt(
    raw_date: Optional[str],
    tz_hint: Optional[str] = None,
    prefer_cn: bool = False,
) -> ParsedDeadline:
    """Parse any date/time string + timezone hint and convert strictly to Beijing Time (UTC+8)."""
    if raw_date is None:
        return ParsedDeadline(bjt_iso=None, raw_display=None, is_tbd=True)

    original = str(raw_date).strip()
    if not original or original.lower() in TBD_TOKENS:
        return ParsedDeadline(bjt_iso=None, raw_display=original or "TBD", is_tbd=True)

    # Strip surrounding parentheses or trailing punctuation
    cleaned = re.sub(r"[()（）]", " ", original)
    cleaned, detected_cn = _normalize_chinese_date(cleaned)
    is_cn = prefer_cn or detected_cn

    # Fast path for exact ISO-8601 with explicit offset (e.g. 2027-08-22T19:59:59+08:00)
    iso_match = re.match(
        r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})$",
        cleaned,
    )
    if iso_match:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        bjt_dt = dt.astimezone(BJT)
        return ParsedDeadline(
            bjt_iso=bjt_dt.replace(microsecond=0).isoformat(),
            raw_display=original,
            time_estimated=False,
            is_tbd=False,
        )

    cleaned_no_tz, embedded_tz = _extract_embedded_tz(cleaned)
    effective_tz_str = embedded_tz or tz_hint
    tz_obj = resolve_timezone(effective_tz_str, prefer_cn=is_cn)

    has_time = _has_explicit_time(cleaned_no_tz)
    time_estimated = not has_time

    # Normalize slash/dot dates like 2027.03.15 -> 2027-03-15
    cleaned_no_tz = re.sub(r"(\d{4})[./](\d{1,2})[./](\d{1,2})", r"\1-\2-\3", cleaned_no_tz)
    cleaned_no_tz = re.sub(r"\s+", " ", cleaned_no_tz).strip(" ,;-")

    try:
        # Use 00:00:00 default so explicit HH:MM gets :00 seconds; date-only gets 23:59:59 below
        default_dt = datetime(2000, 1, 1, 0, 0, 0)
        parsed = dateutil_parser.parse(cleaned_no_tz, default=default_dt, fuzzy=True)
    except Exception:
        return ParsedDeadline(bjt_iso=None, raw_display=original, is_tbd=True)

    # Guard against accidental year=2000 fallback when input lacked a year
    if parsed.year == 2000 and "2000" not in cleaned_no_tz:
        return ParsedDeadline(bjt_iso=None, raw_display=original, is_tbd=True)

    if time_estimated:
        parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=0)

    if parsed.tzinfo is None:
        aware = parsed.replace(tzinfo=tz_obj)
    else:
        aware = parsed

    bjt_dt = aware.astimezone(BJT).replace(microsecond=0)

    # Build clear human-readable raw display string
    tz_label = effective_tz_str or ("北京时间" if is_cn else "AoE")
    if embedded_tz or "北京时间" in original:
        raw_display = original
    else:
        raw_display = f"{original} ({tz_label})"

    return ParsedDeadline(
        bjt_iso=bjt_dt.isoformat(),
        raw_display=raw_display,
        time_estimated=time_estimated,
        is_tbd=False,
    )
