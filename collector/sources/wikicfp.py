"""Collector for WikiCFP (Software Engineering & Software Testing conferences and Special Issues)."""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, infer_sub_fields, slugify

logger = logging.getLogger(__name__)

WIKICFP_QUERIES = [
    ("software testing", "http://www.wikicfp.com/cfp/call?conference=software%20testing"),
    ("software engineering", "http://www.wikicfp.com/cfp/call?conference=software%20engineering"),
    ("program analysis", "http://www.wikicfp.com/cfp/call?conference=program%20analysis"),
]

SPECIAL_ISSUE_HINTS = (
    "special issue", "special section", "special topic", "journal",
    "transactions", "tosem", "tse", "emse", "jss", "ist", "stvr", "sqj", "asej",
)


def parse_wikicfp_table(html: str, max_items: int = 35) -> list[VenueItem]:
    """Parse WikiCFP category listing HTML table into normalized VenueItem records."""
    soup = BeautifulSoup(html, "html.parser")
    checked = now_bjt_iso()
    items: list[VenueItem] = []

    # WikiCFP renders each CFP as two consecutive <tr> rows inside the main listing table
    rows = soup.find_all("tr")
    i = 0
    while i < len(rows) - 1 and len(items) < max_items:
        tr1 = rows[i]
        tds1 = tr1.find_all("td")
        link_el = tr1.find("a", href=re.compile(r"/cfp/servlet/event\.showcfp\?eventid=\d+"))
        if link_el and len(tds1) >= 2:
            short_name = link_el.get_text(" ", strip=True)
            href = str(link_el.get("href") or "")
            url = f"http://www.wikicfp.com{href}" if href.startswith("/") else href
            full_name = tds1[1].get_text(" ", strip=True) if len(tds1) > 1 else short_name

            tr2 = rows[i + 1]
            tds2 = tr2.find_all("td")
            when_str = tds2[0].get_text(" ", strip=True) if len(tds2) > 0 else ""
            where_str = tds2[1].get_text(" ", strip=True) if len(tds2) > 1 else ""
            dl_str = tds2[2].get_text(" ", strip=True) if len(tds2) > 2 else ""

            # WikiCFP sometimes shows "Aug 1, 2026 (Jul 20, 2026)" for extension
            dl_primary = dl_str.split("(")[0].strip() if dl_str else ""
            parsed_dl = parse_deadline_to_bjt(dl_primary, tz_hint="AoE")
            if not parsed_dl.is_tbd and parsed_dl.bjt_iso:
                combined = f"{short_name} {full_name}".lower()
                is_si = any(h in combined for h in SPECIAL_ISSUE_HINTS)
                year_m = re.search(r"20\d{2}", f"{short_name} {when_str} {dl_primary}")
                year_int = int(year_m.group(0)) if year_m else None

                slug = slugify(short_name)
                ev_m = re.search(r"eventid=(\d+)", href)
                ev_id = ev_m.group(1) if ev_m else slug
                items.append(
                    VenueItem(
                        id=f"wikicfp-{ev_id}",
                        slug=slug,
                        name=short_name,
                        full_name=full_name,
                        category="intl_journal_si" if is_si else "intl_conf",
                        url=url,
                        sub_fields=infer_sub_fields(f"{short_name} {full_name}"),
                        rank={"label": "Special Issue"} if is_si else {},
                        year=year_int,
                        track="Special Issue" if is_si else "CFP",
                        is_rolling=False,
                        full_deadline_bjt=parsed_dl.bjt_iso,
                        full_deadline_raw=parsed_dl.raw_display,
                        deadline_tbd=False,
                        time_estimated=parsed_dl.time_estimated,
                        conference_date=when_str,
                        place=where_str,
                        comment="来自 WikiCFP 征稿聚合（建议点击官网核对精确时刻）",
                        source="wikicfp",
                        default_subscribed=is_si,  # Default subscribe journal special issues, avoid noisy workshops
                        is_custom=False,
                        parse_status="ok",
                        last_checked_bjt=checked,
                    )
                )
            i += 2
            continue
        i += 1
    return items


def fetch_wikicfp() -> tuple[list[VenueItem], SourceHealth]:
    """Fetch SE & Software Testing CFPs and Special Issues from WikiCFP."""
    checked = now_bjt_iso()
    seen_ids: set[str] = set()
    collected: list[VenueItem] = []
    errors = 0

    for _, url in WIKICFP_QUERIES:
        try:
            html = http_get_text(url, timeout=18)
            for item in parse_wikicfp_table(html, max_items=25):
                if item.id not in seen_ids:
                    seen_ids.add(item.id)
                    collected.append(item)
        except Exception as exc:
            errors += 1
            logger.debug("WikiCFP fetch failed for %s: %s", url, exc)

    status = "ok" if collected else ("warn" if errors < len(WIKICFP_QUERIES) else "error")
    health = SourceHealth(
        source="wikicfp",
        label="WikiCFP (国际会议 & 期刊专刊 CFP)",
        status=status,
        count=len(collected),
        message=f"成功解析 {len(collected)} 条 CFP（{errors} 个分类拉取异常）",
        last_run_bjt=checked,
    )
    return collected, health
