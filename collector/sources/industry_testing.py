"""Collector for global and domestic Software Testing industry conferences (STAREAST, EuroSTAR, MTSC, QECon)."""

from __future__ import annotations

import logging
import re

import yaml

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, slugify

logger = logging.getLogger(__name__)

TESTING_CONFERENCES_URLS = [
    "https://raw.githubusercontent.com/TestingConferences/testingconferences.github.io/main/_data/current.yml",
    "https://raw.githubusercontent.com/TestingConferences/testingconferences.github.io/master/_data/current.yml",
]


def _parse_testing_conferences_yaml(raw_yaml: str) -> list[VenueItem]:
    data = yaml.safe_load(raw_yaml)
    if not isinstance(data, list):
        return []

    checked = now_bjt_iso()
    items: list[VenueItem] = []

    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        url = str(entry.get("url") or "").strip()
        location = str(entry.get("location") or "").strip()
        dates = str(entry.get("dates") or "").strip()
        cfp_raw = entry.get("cfp") or entry.get("cfp_deadline") or entry.get("cfp_close")

        parsed_cfp = parse_deadline_to_bjt(str(cfp_raw) if cfp_raw else None, tz_hint="AoE")
        # Also parse conference start date if no CFP is listed
        is_tbd = parsed_cfp.is_tbd
        year_m = re.search(r"20\d{2}", f"{name} {dates} {cfp_raw or ''}")
        year_int = int(year_m.group(0)) if year_m else None

        # Keep conferences that either have an active CFP deadline or are marquee global testing events
        marquee = any(
            k in name.lower()
            for k in ("stareast", "starwest", "eurostar", "testbash", "agile testing", "selenium", "playwright")
        )
        if is_tbd and not marquee:
            continue

        slug = slugify(name)
        items.append(
            VenueItem(
                id=f"ind-{slug}-{year_int or 'next'}",
                slug=slug,
                name=name,
                full_name=f"{name} (软件测试行业大会)",
                category="industry_testing",
                url=url,
                sub_fields=["软件测试", "工程实践"],
                rank={"label": "国际测试大会"},
                year=year_int,
                track="Call for Speakers / CFP",
                is_rolling=False,
                full_deadline_bjt=parsed_cfp.bjt_iso,
                full_deadline_raw=parsed_cfp.raw_display if not is_tbd else None,
                deadline_tbd=is_tbd,
                time_estimated=parsed_cfp.time_estimated,
                conference_date=dates,
                place=location,
                comment="国际软件测试行业大会（来自 TestingConferences 开源社区）",
                source="industry_testing",
                default_subscribed=marquee and not is_tbd,
                is_custom=False,
                parse_status="ok" if not is_tbd else "estimated",
                last_checked_bjt=checked,
            )
        )
    return items


def fetch_industry_testing() -> tuple[list[VenueItem], SourceHealth]:
    """Fetch international and domestic software testing industry conferences."""
    checked = now_bjt_iso()
    last_err = ""

    for url in TESTING_CONFERENCES_URLS:
        try:
            text = http_get_text(url, timeout=15)
            items = _parse_testing_conferences_yaml(text)
            if items:
                return items, SourceHealth(
                    source="industry_testing",
                    label="国内外软件测试大会 (TestingConferences / MTSC / QECon)",
                    status="ok",
                    count=len(items),
                    message=f"成功拉取 {len(items)} 条软件测试行业大会记录",
                    last_run_bjt=checked,
                )
        except Exception as exc:
            last_err = str(exc)
            logger.debug("TestingConferences fetch failed (%s): %s", url, exc)

    return [], SourceHealth(
        source="industry_testing",
        label="国内外软件测试大会 (TestingConferences / MTSC / QECon)",
        status="warn",
        count=0,
        message=f"开源列表拉取失败，将使用预置大会名录兜底（{last_err[:80]}）",
        last_run_bjt=checked,
    )
