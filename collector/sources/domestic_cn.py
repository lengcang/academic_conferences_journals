"""Collector for Chinese domestic SE/Testing conferences and core journal Special Issues."""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, infer_sub_fields, slugify

logger = logging.getLogger(__name__)

DOMESTIC_TARGETS = [
    {
        "slug": "jos",
        "name": "《软件学报》",
        "full_name": "软件学报 (Journal of Software) 专刊/专题征文",
        "rank": {"ccf": "中文A", "label": "CCF中文T1"},
        "url": "https://www.jos.org.cn/jos/news/view/20210104101627001",
        "fallback_urls": ["https://www.jos.org.cn/"],
        "track": "专刊征文",
    },
    {
        "slug": "chinasoft",
        "name": "ChinaSoft 中国软件大会",
        "full_name": "CCF 中国软件大会 (ChinaSoft)",
        "rank": {"label": "CCF国内旗舰软件大会"},
        "url": "https://chinasoft.ccf.org.cn/",
        "fallback_urls": [],
        "track": "大会/专刊征文",
    },
    {
        "slug": "cjc",
        "name": "《计算机学报》",
        "full_name": "计算机学报 (Chinese Journal of Computers) 专刊征文",
        "rank": {"ccf": "中文A", "label": "CCF中文T1"},
        "url": "http://cjc.ict.ac.cn/",
        "fallback_urls": [],
        "track": "专刊征文",
    },
]

CN_DATE_PAT = re.compile(
    r"(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})"
)

SE_TEST_CN_KEYWORDS = (
    "软件", "测试", "程序", "代码", "漏洞", "缺陷", "验证", "形式化",
    "大模型", "智能软件", "系统软件", "质量", "可信", "chinasoft", "nasac",
)


def parse_domestic_cn_html(html: str, meta: dict) -> list[VenueItem]:
    """Parse Chinese conference / core journal CFP notices with Beijing Time deadlines."""
    soup = BeautifulSoup(html, "html.parser")
    checked = now_bjt_iso()
    items: list[VenueItem] = []
    seen: set[str] = set()

    for tag in soup.find_all(["li", "tr", "div", "p", "a"]):
        text = " ".join(tag.get_text(" ", strip=True).split())
        if not text or len(text) < 12 or len(text) > 360:
            continue

        if not any(k in text for k in ("征文", "征稿", "截稿", "截止", "专刊", "专题")):
            continue
        if meta["slug"] != "chinasoft" and not any(k in text.lower() for k in SE_TEST_CN_KEYWORDS):
            continue

        dates = CN_DATE_PAT.findall(text)
        if not dates:
            continue

        parsed = parse_deadline_to_bjt(dates[-1], tz_hint="BJT", prefer_cn=True)
        if parsed.is_tbd or not parsed.bjt_iso:
            continue

        a_tag = tag if tag.name == "a" else tag.find("a", href=True)
        raw_title = a_tag.get_text(" ", strip=True) if a_tag else text[:60]
        raw_title = raw_title.strip()
        if not raw_title or raw_title in seen:
            continue
        seen.add(raw_title)

        href = a_tag.get("href") if a_tag and a_tag.get("href") else ""
        item_url = urljoin(meta["url"], str(href)) if href else meta["url"]
        year_m = re.search(r"20\d{2}", parsed.bjt_iso)
        year_int = int(year_m.group(0)) if year_m else None

        items.append(
            VenueItem(
                id=f"cn-{meta['slug']}-{slugify(raw_title)[:32]}",
                slug=meta["slug"],
                name=f"{meta['name']} · {raw_title[:34]}{'...' if len(raw_title) > 34 else ''}",
                full_name=f"{meta['full_name']} - {raw_title}",
                category="domestic_cn",
                url=item_url,
                sub_fields=infer_sub_fields(raw_title, default=["软件工程", "软件测试"]),
                rank=dict(meta["rank"]),
                year=year_int,
                track=meta["track"],
                is_rolling=False,
                full_deadline_bjt=parsed.bjt_iso,
                full_deadline_raw=parsed.raw_display,
                deadline_tbd=False,
                time_estimated=parsed.time_estimated,
                place="中国",
                comment="自动抓取自国内会议/核心期刊官网征文栏",
                source="domestic_cn",
                default_subscribed=True,
                is_custom=False,
                parse_status="ok",
                last_checked_bjt=checked,
            )
        )
        if len(items) >= 5:
            break

    return items


def fetch_domestic_cn() -> tuple[list[VenueItem], SourceHealth]:
    """Monitor domestic Chinese SE/Testing conferences and core journal Special Issues."""
    checked = now_bjt_iso()
    collected: list[VenueItem] = []
    ok_sites = 0

    for target in DOMESTIC_TARGETS:
        urls = [target["url"], *target.get("fallback_urls", [])]
        for u in urls:
            try:
                html = http_get_text(u, timeout=16)
                ok_sites += 1
                collected.extend(parse_domestic_cn_html(html, target))
                break
            except Exception as exc:
                logger.debug("Domestic CN fetch failed (%s): %s", u, exc)

    status = "ok" if ok_sites > 0 else "warn"
    health = SourceHealth(
        source="domestic_cn",
        label="国内会议与中文核心期刊 (ChinaSoft / 软件学报 / 计算机学报)",
        status=status,
        count=len(collected),
        message=f"巡检 {ok_sites}/{len(DOMESTIC_TARGETS)} 个国内站点，实时捕获 {len(collected)} 条征文（含预置名录兜底）",
        last_run_bjt=checked,
    )
    return collected, health
