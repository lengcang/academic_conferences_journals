"""Direct parser for conf.researchr.org (hosts ICSE, FSE, ASE, ISSTA, ICST, ICSME, SANER, etc.)."""

from __future__ import annotations

import logging
import re
from typing import Optional

from bs4 import BeautifulSoup

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text

logger = logging.getLogger(__name__)

# Matches English dates like "21 Aug 2026", "August 21, 2026", "2026-08-21"
DATE_RE = re.compile(
    r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4})",
    re.IGNORECASE,
)


def parse_researchr_html(html: str, url: str = "") -> dict[str, Optional[str]]:
    """
    Extract abstract_deadline and full_deadline (ignoring struck-through <del>/<s> dates)
    from a conf.researchr.org page.
    """
    soup = BeautifulSoup(html, "html.parser")
    # Remove crossed-out outdated dates so deadline extensions win automatically!
    for struck in soup.find_all(["del", "s", "strike"]):
        struck.decompose()

    abstract_raw: Optional[str] = None
    full_raw: Optional[str] = None
    tz_hint = "AoE"

    page_text = soup.get_text(" ", strip=True)
    tz_match = re.search(r"\b(AoE|Anywhere on Earth|UTC[+-]\d{1,2}|EST|PST|CET|UTC)\b", page_text, re.I)
    if tz_match:
        tz_hint = tz_match.group(1)

    # Scan tables and list items commonly used by researchr Important Dates blocks
    candidates = soup.find_all(["tr", "li", "p", "div"])
    for el in candidates:
        # Skip overly large container divs
        text = " ".join(el.get_text(" ", strip=True).split())
        if not text or len(text) > 260:
            continue

        lower = text.lower()
        dates = DATE_RE.findall(text)
        if not dates:
            continue
        # Take the last date in the line (extensions often write "Old -> New")
        chosen_date = dates[-1]

        if abstract_raw is None and any(
            k in lower for k in ("abstract submission", "abstract deadline", "abstract due", "abstract registration")
        ):
            abstract_raw = chosen_date
        elif full_raw is None and any(
            k in lower
            for k in (
                "full paper",
                "paper submission",
                "submission deadline",
                "papers due",
                "manuscript due",
                "research paper",
            )
        ):
            # Avoid matching rebuttal/camera-ready/notification lines
            if not any(neg in lower for neg in ("camera", "notification", "rebuttal", "review", "artifact")):
                full_raw = chosen_date

    abs_p = parse_deadline_to_bjt(abstract_raw, tz_hint=tz_hint) if abstract_raw else None
    full_p = parse_deadline_to_bjt(full_raw, tz_hint=tz_hint) if full_raw else None

    return {
        "abstract_deadline_bjt": abs_p.bjt_iso if abs_p else None,
        "abstract_deadline_raw": abs_p.raw_display if abs_p else None,
        "full_deadline_bjt": full_p.bjt_iso if full_p else None,
        "full_deadline_raw": full_p.raw_display if full_p else None,
        "timezone": tz_hint,
        "url": url,
    }


def enrich_from_researchr(existing_venues: list[VenueItem]) -> tuple[list[VenueItem], SourceHealth]:
    """Check official conf.researchr.org pages for top venues to detect latest dates & extensions."""
    checked = now_bjt_iso()
    enriched: list[VenueItem] = []
    targets = [
        v
        for v in existing_venues
        if v.url and "conf.researchr.org" in v.url and not v.is_rolling
    ]
    # Limit to top 20 unique researchr URLs per run to keep Actions fast & polite
    seen_urls: set[str] = set()
    checked_count = 0
    updated_count = 0

    for v in targets:
        if v.url in seen_urls or checked_count >= 20:
            continue
        seen_urls.add(v.url)
        checked_count += 1
        try:
            html = http_get_text(v.url, timeout=15)
            parsed = parse_researchr_html(html, url=v.url)
            if parsed["abstract_deadline_bjt"] or parsed["full_deadline_bjt"]:
                updated_count += 1
                cloned = VenueItem.from_dict(v.to_dict())
                if parsed["abstract_deadline_bjt"]:
                    cloned.abstract_deadline_bjt = parsed["abstract_deadline_bjt"]
                    cloned.abstract_deadline_raw = parsed["abstract_deadline_raw"]
                if parsed["full_deadline_bjt"]:
                    cloned.full_deadline_bjt = parsed["full_deadline_bjt"]
                    cloned.full_deadline_raw = parsed["full_deadline_raw"]
                cloned.deadline_tbd = False
                cloned.source = "researchr"
                cloned.last_checked_bjt = checked
                enriched.append(cloned)
        except Exception as exc:
            logger.debug("researchr check skipped for %s: %s", v.url, exc)

    status = "ok" if checked_count == 0 or updated_count > 0 else "warn"
    health = SourceHealth(
        source="researchr",
        label="conf.researchr.org (顶会官网直抓校验)",
        status=status,
        count=updated_count,
        message=f"核验 {checked_count} 个 researchr 官网，成功解析 {updated_count} 个",
        last_run_bjt=checked,
    )
    return enriched, health
