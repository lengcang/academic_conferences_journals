"""Collector for international SE & Software Testing journal Special Issues (CFP pages)."""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, infer_sub_fields, slugify

logger = logging.getLogger(__name__)

# Official publisher Special Issue / Call for Papers pages for premier SE & Testing journals
JOURNAL_CFP_TARGETS = [
    {
        "slug": "tse",
        "name": "IEEE TSE",
        "full_name": "IEEE Transactions on Software Engineering",
        "rank": {"ccf": "A", "cas": "1区"},
        "url": "https://www.computer.org/digital-library/journals/ts/call-for-papers",
        "sub_fields": ["软件工程", "软件测试"],
    },
    {
        "slug": "tosem",
        "name": "ACM TOSEM",
        "full_name": "ACM Transactions on Software Engineering and Methodology",
        "rank": {"ccf": "A", "cas": "1区"},
        "url": "https://dl.acm.org/journal/tosem/calls-for-papers",
        "sub_fields": ["软件工程", "软件测试"],
    },
    {
        "slug": "jss",
        "name": "JSS",
        "full_name": "Journal of Systems and Software",
        "rank": {"ccf": "B", "cas": "2区"},
        "url": "https://www.sciencedirect.com/journal/journal-of-systems-and-software/about/call-for-papers",
        "sub_fields": ["软件工程", "软件测试"],
    },
    {
        "slug": "ist",
        "name": "IST",
        "full_name": "Information and Software Technology",
        "rank": {"ccf": "B", "cas": "2区"},
        "url": "https://www.sciencedirect.com/journal/information-and-software-technology/about/call-for-papers",
        "sub_fields": ["软件工程", "软件测试"],
    },
    {
        "slug": "emse",
        "name": "EMSE",
        "full_name": "Empirical Software Engineering",
        "rank": {"ccf": "B", "cas": "2区"},
        "url": "https://link.springer.com/journal/10664/collections",
        "sub_fields": ["软件工程", "软件测试"],
    },
    {
        "slug": "asej",
        "name": "ASEJ",
        "full_name": "Automated Software Engineering",
        "rank": {"ccf": "B", "cas": "2区"},
        "url": "https://link.springer.com/journal/10515/collections",
        "sub_fields": ["软件工程", "软件测试", "AI4SE"],
    },
    {
        "slug": "stvr",
        "name": "STVR",
        "full_name": "Software Testing, Verification and Reliability",
        "rank": {"ccf": "B", "cas": "3区"},
        "url": "https://onlinelibrary.wiley.com/journal/10991689",
        "sub_fields": ["软件测试", "程序分析与验证"],
    },
    {
        "slug": "sqj",
        "name": "SQJ",
        "full_name": "Software Quality Journal",
        "rank": {"ccf": "C", "cas": "3区"},
        "url": "https://link.springer.com/journal/11219/collections",
        "sub_fields": ["软件测试", "软件工程"],
    },
]

DATE_PAT = re.compile(
    r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4})",
    re.IGNORECASE,
)


def parse_journal_cfp_page(html: str, meta: dict) -> list[VenueItem]:
    """Extract open Special Issue CFPs with clear submission deadlines from publisher pages."""
    soup = BeautifulSoup(html, "html.parser")
    checked = now_bjt_iso()
    found: list[VenueItem] = []
    seen_titles: set[str] = set()

    for block in soup.find_all(["article", "li", "div", "section"]):
        text = " ".join(block.get_text(" ", strip=True).split())
        if not text or len(text) < 30 or len(text) > 700:
            continue
        lower = text.lower()
        if not any(
            k in lower for k in ("submission deadline", "deadline", "closes", "due", "manuscript")
        ):
            continue

        dates = DATE_PAT.findall(text)
        if not dates:
            continue

        heading = block.find(["h2", "h3", "h4", "a"])
        title = heading.get_text(" ", strip=True) if heading else ""
        if not title or len(title) < 10 or len(title) > 180:
            continue
        if title.lower() in seen_titles:
            continue

        # Parse the most relevant deadline date found in the block
        parsed = parse_deadline_to_bjt(dates[-1], tz_hint="AoE")
        if parsed.is_tbd or not parsed.bjt_iso:
            continue

        seen_titles.add(title.lower())
        href = heading.get("href") if heading and heading.name == "a" else None
        if not href:
            a_tag = block.find("a", href=True)
            href = a_tag.get("href") if a_tag else None
        item_url = urljoin(meta["url"], str(href)) if href else meta["url"]

        year_m = re.search(r"20\d{2}", parsed.bjt_iso)
        year_int = int(year_m.group(0)) if year_m else None
        si_slug = slugify(title)[:40]

        found.append(
            VenueItem(
                id=f"si-{meta['slug']}-{si_slug}",
                slug=meta["slug"],
                name=f"{meta['name']} 专刊: {title[:42]}{'...' if len(title) > 42 else ''}",
                full_name=f"{meta['full_name']} — Special Issue: {title}",
                category="intl_journal_si",
                url=item_url,
                sub_fields=infer_sub_fields(title, default=meta["sub_fields"]),
                rank=dict(meta["rank"]),
                year=year_int,
                track="Special Issue",
                is_rolling=False,
                full_deadline_bjt=parsed.bjt_iso,
                full_deadline_raw=parsed.raw_display,
                deadline_tbd=False,
                time_estimated=parsed.time_estimated,
                comment="自动监测自期刊官方 Special Issue / CFP 页面",
                source="journals_publisher",
                default_subscribed=True,
                is_custom=False,
                parse_status="ok",
                last_checked_bjt=checked,
            )
        )
        if len(found) >= 6:
            break

    return found


def fetch_journal_special_issues() -> tuple[list[VenueItem], SourceHealth]:
    """Scan top SE & Testing publisher pages for active Special Issues."""
    checked = now_bjt_iso()
    items: list[VenueItem] = []
    ok_sites = 0
    failed_sites = 0

    for target in JOURNAL_CFP_TARGETS:
        try:
            html = http_get_text(target["url"], timeout=16)
            ok_sites += 1
            items.extend(parse_journal_cfp_page(html, target))
        except Exception as exc:
            failed_sites += 1
            logger.debug("Publisher SI fetch skipped for %s: %s", target["name"], exc)

    status = "ok" if ok_sites > 0 else "warn"
    health = SourceHealth(
        source="journals_publisher",
        label="国际顶刊官方专刊页 (TSE/TOSEM/JSS/IST/EMSE/STVR)",
        status=status,
        count=len(items),
        message=f"巡检 {ok_sites}/{len(JOURNAL_CFP_TARGETS)} 个出版商页，发现 {len(items)} 个在征专刊（反爬/超时 {failed_sites} 个）",
        last_run_bjt=checked,
    )
    return items, health
