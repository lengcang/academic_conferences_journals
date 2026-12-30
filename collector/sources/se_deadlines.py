"""Collector for se-deadlines/se-deadlines.github.io (SE & Testing tracks & Journal-First)."""

from __future__ import annotations

import logging
from typing import Any

import yaml

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt, now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, infer_sub_fields, slugify

logger = logging.getLogger(__name__)

SE_DEADLINES_URLS = [
    "https://raw.githubusercontent.com/se-deadlines/se-deadlines.github.io/main/_data/conferences.yml",
    "https://raw.githubusercontent.com/se-deadlines/se-deadlines.github.io/master/_data/conferences.yml",
    "https://raw.githubusercontent.com/tdegueul/se-deadlines/main/_data/conferences.yml",
]


def _extract_se_deadlines(data: Any, min_year: int) -> list[VenueItem]:
    if not isinstance(data, list):
        return []

    checked = now_bjt_iso()
    items: list[VenueItem] = []

    for conf in data:
        if not isinstance(conf, dict):
            continue
        title = str(conf.get("title") or conf.get("name") or "").strip()
        if not title:
            continue
        year_val = conf.get("year")
        try:
            year_int = int(year_val) if year_val is not None else None
        except (TypeError, ValueError):
            year_int = None

        if year_int is not None and year_int < min_year:
            continue

        full_name = str(conf.get("full_name") or conf.get("description") or title).strip()
        link = str(conf.get("link") or conf.get("url") or "").strip()
        tz_hint = str(conf.get("timezone") or "AoE").strip()
        place = str(conf.get("place") or "").strip()
        date_str = str(conf.get("date") or "").strip()
        sub_raw = conf.get("sub") or []
        if isinstance(sub_raw, str):
            sub_raw = [sub_raw]
        sub_tags = [str(s) for s in sub_raw]

        is_jf = any("jf" in s.lower() or "journal" in s.lower() for s in sub_tags) or (
            "journal-first" in f"{title} {full_name}".lower()
        )
        category = "intl_journal_si" if is_jf else "intl_conf"
        track = "Journal-First" if is_jf else str(conf.get("track") or "Research Track")

        abs_parsed = parse_deadline_to_bjt(conf.get("abstract_deadline"), tz_hint=tz_hint)
        full_parsed = parse_deadline_to_bjt(conf.get("deadline"), tz_hint=tz_hint)
        both_tbd = abs_parsed.is_tbd and full_parsed.is_tbd

        venue_slug = slugify(title)
        track_slug = slugify(track)
        item_id = f"{venue_slug}-{year_int or 'tbd'}-{track_slug}"
        display_name = f"{title} {year_int}" if year_int and str(year_int) not in title else title

        sub_fields = infer_sub_fields(f"{title} {full_name} {' '.join(sub_tags)}")

        items.append(
            VenueItem(
                id=item_id,
                slug=venue_slug,
                name=display_name,
                full_name=full_name,
                category=category,
                url=link,
                sub_fields=sub_fields,
                rank={},
                year=year_int,
                track=track,
                is_rolling=False,
                abstract_deadline_bjt=abs_parsed.bjt_iso,
                abstract_deadline_raw=abs_parsed.raw_display,
                full_deadline_bjt=full_parsed.bjt_iso,
                full_deadline_raw=full_parsed.raw_display,
                deadline_tbd=both_tbd,
                time_estimated=(abs_parsed.time_estimated or full_parsed.time_estimated),
                conference_date=date_str,
                place=place,
                comment=str(conf.get("note") or "").strip(),
                source="se-deadlines",
                default_subscribed=True,
                is_custom=False,
                parse_status="ok" if not both_tbd else "estimated",
                last_checked_bjt=checked,
            )
        )
    return items


def fetch_se_deadlines() -> tuple[list[VenueItem], SourceHealth]:
    """Fetch SE & Software Testing specific tracks (including Journal-First)."""
    checked = now_bjt_iso()
    min_year = now_bjt().year
    last_err = ""

    for url in SE_DEADLINES_URLS:
        try:
            text = http_get_text(url, timeout=15)
            data = yaml.safe_load(text)
            items = _extract_se_deadlines(data, min_year=min_year)
            if items:
                return items, SourceHealth(
                    source="se-deadlines",
                    label="SE-Deadlines (软工/测试多轨道 & Journal-First)",
                    status="ok",
                    count=len(items),
                    message=f"成功拉取 {len(items)} 条软工与测试轨道记录",
                    last_run_bjt=checked,
                )
        except Exception as exc:
            last_err = str(exc)
            logger.debug("se-deadlines mirror failed (%s): %s", url, exc)

    return [], SourceHealth(
        source="se-deadlines",
        label="SE-Deadlines (软工/测试多轨道 & Journal-First)",
        status="warn",
        count=0,
        message=f"上游镜像暂不可达，已跳过（{last_err[:100]}）",
        last_run_bjt=checked,
    )
