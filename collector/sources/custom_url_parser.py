"""3-Tier Smart Custom URL Parser for user-added conferences and journals.

Tier 1: Known academic platform templates (conf.researchr.org, wikicfp.com, jos.org.cn, etc.)
Tier 2: General bilingual (EN + CN) CFP deadline extractor (strikethrough-aware!)
Tier 3: Optional OpenAI-compatible LLM structured extraction fallback (when LLM_API_KEY is set)
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from ..models import CustomVenueInput, SourceHealth, VenueItem
from ..timezone_utils import now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_text, infer_sub_fields, slugify
from .researchr import parse_researchr_html

logger = logging.getLogger(__name__)

# Matches ISO, slash, dot, Chinese, and English dates
GENERAL_DATE_RE = re.compile(
    r"(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*[日号]?(?:\s*\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4})",
    re.IGNORECASE,
)

ABSTRACT_KEYWORDS = (
    "abstract submission",
    "abstract deadline",
    "abstract due",
    "abstract registration",
    "abstracts due",
    "摘要截稿",
    "摘要提交",
    "摘要截止",
)

FULL_PAPER_KEYWORDS = (
    "full paper",
    "paper submission",
    "submission deadline",
    "papers due",
    "manuscript submission",
    "manuscript due",
    "call for papers deadline",
    "cfp deadline",
    "cfp close",
    "proposal deadline",
    "submission due",
    "全文截稿",
    "论文截稿",
    "论文提交截止",
    "投稿截止",
    "征稿截止",
    "征文截止",
    "截稿日期",
    "截稿时间",
    "议题征集截止",
)

NEGATIVE_KEYWORDS = (
    "camera ready",
    "camera-ready",
    "notification",
    "author response",
    "rebuttal",
    "registration deadline",
    "early bird",
    "录用通知",
    "终稿",
    "注册截止",
)


@dataclass
class UrlExtractionResult:
    url: str
    page_title: str = ""
    abstract_deadline_bjt: Optional[str] = None
    abstract_deadline_raw: Optional[str] = None
    full_deadline_bjt: Optional[str] = None
    full_deadline_raw: Optional[str] = None
    detected_timezone: str = ""
    confidence: str = "none"  # high | medium | low | none
    method: str = ""
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def extract_deadlines_from_html(html: str, url: str = "") -> UrlExtractionResult:
    """Deterministic Tier 1 + Tier 2 HTML deadline extractor."""
    domain = urlparse(url).netloc.lower() if url else ""
    prefer_cn = domain.endswith(".cn") or any(
        k in domain for k in ("jos.org.cn", "ccf.org.cn", "testerhome", "qecon", "cjc.ict.ac.cn")
    )

    soup = BeautifulSoup(html, "html.parser")
    page_title = soup.title.get_text(" ", strip=True) if soup.title else ""

    # Tier 1: researchr.org dedicated parser
    if "researchr.org" in domain:
        res = parse_researchr_html(html, url=url)
        if res["abstract_deadline_bjt"] or res["full_deadline_bjt"]:
            return UrlExtractionResult(
                url=url,
                page_title=page_title,
                abstract_deadline_bjt=res["abstract_deadline_bjt"],
                abstract_deadline_raw=res["abstract_deadline_raw"],
                full_deadline_bjt=res["full_deadline_bjt"],
                full_deadline_raw=res["full_deadline_raw"],
                detected_timezone=res["timezone"] or "AoE",
                confidence="high",
                method="researchr_template",
                note="通过 researchr.org 官方结构自动提取",
            )

    # Remove crossed-out outdated dates (<del>, <s>, <strike>) & scripts/styles
    for noisy in soup.find_all(["script", "style", "noscript", "del", "s", "strike"]):
        noisy.decompose()

    full_text = soup.get_text("\n", strip=True)
    if re.search(r"[\u4e00-\u9fff]{6,}", full_text):
        prefer_cn = True

    # Detect page-level timezone hint
    tz_hint = "BJT" if prefer_cn else "AoE"
    tz_m = re.search(
        r"\b(AoE|Anywhere on Earth|UTC\s*[+-]\s*\d{1,2}|GMT\s*[+-]\s*\d{1,2}|EST|EDT|PST|PDT|CET|CEST|UTC|BJT)\b|北京时间",
        full_text,
        re.IGNORECASE,
    )
    if tz_m:
        tz_hint = "BJT" if "北京时间" in tz_m.group(0) else tz_m.group(1)

    abstract_raw: Optional[str] = None
    full_raw: Optional[str] = None

    # Scan concise DOM nodes first (table rows, list items, headings/paragraphs)
    lines: list[str] = []
    for el in soup.find_all(["tr", "li", "p", "dd", "dt", "div"]):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if 8 <= len(txt) <= 280:
            lines.append(txt)
    # Also include raw text lines for plain/markdown-like pages
    lines.extend([ln.strip() for ln in full_text.splitlines() if 8 <= len(ln.strip()) <= 280])

    for line in lines:
        lower = line.lower()
        if any(neg in lower for neg in NEGATIVE_KEYWORDS):
            continue

        dates = GENERAL_DATE_RE.findall(line)
        if not dates:
            continue
        # Prefer the latest/rightmost date on the same line (handles "Extended from X to Y")
        candidate_date = dates[-1]

        if abstract_raw is None and any(k in lower for k in ABSTRACT_KEYWORDS):
            abstract_raw = candidate_date
            continue

        if full_raw is None and any(k in lower for k in FULL_PAPER_KEYWORDS):
            full_raw = candidate_date
            continue

    abs_p = parse_deadline_to_bjt(abstract_raw, tz_hint=tz_hint, prefer_cn=prefer_cn) if abstract_raw else None
    full_p = parse_deadline_to_bjt(full_raw, tz_hint=tz_hint, prefer_cn=prefer_cn) if full_raw else None

    if (abs_p and abs_p.bjt_iso) or (full_p and full_p.bjt_iso):
        return UrlExtractionResult(
            url=url,
            page_title=page_title,
            abstract_deadline_bjt=abs_p.bjt_iso if abs_p else None,
            abstract_deadline_raw=abs_p.raw_display if abs_p else None,
            full_deadline_bjt=full_p.bjt_iso if full_p else None,
            full_deadline_raw=full_p.raw_display if full_p else None,
            detected_timezone=tz_hint,
            confidence="medium",
            method="general_bilingual_rules",
            note="通过中英文 CFP 关键词规则自动识别，建议核对原网页确认精确时刻",
        )

    return UrlExtractionResult(
        url=url,
        page_title=page_title,
        detected_timezone=tz_hint,
        confidence="none",
        method="general_bilingual_rules",
        note="未能从该网页自动识别到明确截稿日期（可能为图片海报、JS动态渲染或尚未公布），建议在网页中手动填写截稿日期",
    )


def _try_llm_extract(html: str, url: str) -> Optional[UrlExtractionResult]:
    """Optional Tier 3: OpenAI-compatible LLM extractor if LLM_API_KEY is configured."""
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return None

    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "deepseek-chat")

    soup = BeautifulSoup(html, "html.parser")
    for noisy in soup.find_all(["script", "style", "noscript", "del", "s", "strike"]):
        noisy.decompose()
    text_snippet = "\n".join(ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip())[:5000]

    prompt = (
        "Extract submission deadlines from the following academic conference/journal CFP webpage text. "
        "Return strict JSON ONLY with keys: abstract_deadline (string or null), full_deadline (string or null), "
        "timezone (string like 'AoE', 'UTC', 'BJT', or null). Ignore struck-through/old dates if extended.\n\n"
        f"URL: {url}\nTEXT:\n{text_snippet}"
    )

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=25,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        json_m = re.search(r"\{.*\}", content, re.DOTALL)
        if not json_m:
            return None
        parsed_json = json.loads(json_m.group(0))
        tz_hint = parsed_json.get("timezone") or "AoE"
        prefer_cn = tz_hint.upper() in {"BJT", "BEIJING", "CST"} or url.endswith(".cn")
        abs_p = (
            parse_deadline_to_bjt(parsed_json.get("abstract_deadline"), tz_hint=tz_hint, prefer_cn=prefer_cn)
            if parsed_json.get("abstract_deadline")
            else None
        )
        full_p = (
            parse_deadline_to_bjt(parsed_json.get("full_deadline"), tz_hint=tz_hint, prefer_cn=prefer_cn)
            if parsed_json.get("full_deadline")
            else None
        )
        if (abs_p and abs_p.bjt_iso) or (full_p and full_p.bjt_iso):
            return UrlExtractionResult(
                url=url,
                abstract_deadline_bjt=abs_p.bjt_iso if abs_p else None,
                abstract_deadline_raw=abs_p.raw_display if abs_p else None,
                full_deadline_bjt=full_p.bjt_iso if full_p else None,
                full_deadline_raw=full_p.raw_display if full_p else None,
                detected_timezone=tz_hint,
                confidence="medium",
                method="llm_fallback",
                note="通过 AI 辅助提取网页截稿时间，建议核对原网页确认",
            )
    except Exception as exc:
        logger.warning("Optional LLM URL extraction failed for %s: %s", url, exc)
    return None


def inspect_custom_url(url: str) -> UrlExtractionResult:
    """Fetch a user-supplied URL and extract deadlines across Tier 1 -> Tier 2 -> Tier 3."""
    try:
        html = http_get_text(url, timeout=18)
    except Exception as exc:
        return UrlExtractionResult(
            url=url,
            confidence="none",
            method="http_error",
            note=f"网页抓取失败（{str(exc)[:100]}），请检查网址或手动填写截稿日期",
        )

    res = extract_deadlines_from_html(html, url=url)
    if res.confidence == "none":
        llm_res = _try_llm_extract(html, url=url)
        if llm_res is not None:
            return llm_res
    return res


def process_custom_venues(
    custom_inputs: list[CustomVenueInput],
    fetch_network: bool = True,
) -> tuple[list[VenueItem], SourceHealth]:
    """Convert user-defined custom venues into normalized VenueItems, auto-parsing URLs when needed."""
    checked = now_bjt_iso()
    items: list[VenueItem] = []
    parsed_ok = 0
    needs_review = 0

    for cv in custom_inputs:
        abs_bjt = cv.abstract_deadline_bjt
        abs_raw = f"{cv.abstract_deadline_bjt} (手动填写)" if cv.abstract_deadline_bjt else None
        full_bjt = cv.full_deadline_bjt
        full_raw = f"{cv.full_deadline_bjt} (手动填写)" if cv.full_deadline_bjt else None

        # Normalize manual dates if provided in human format (e.g. '2027-05-15 23:59')
        if abs_bjt and "T" not in abs_bjt:
            p = parse_deadline_to_bjt(abs_bjt, tz_hint="BJT", prefer_cn=True)
            abs_bjt = p.bjt_iso
        if full_bjt and "T" not in full_bjt:
            p = parse_deadline_to_bjt(full_bjt, tz_hint="BJT", prefer_cn=True)
            full_bjt = p.bjt_iso

        parse_status = "manual" if (abs_bjt or full_bjt) else "needs_review"
        note = cv.comment

        if fetch_network and cv.auto_parse and cv.url and not cv.is_rolling:
            extracted = inspect_custom_url(cv.url)
            # Manual values always take precedence if already specified by the user;
            # otherwise populate from automatic URL extraction
            if not abs_bjt and extracted.abstract_deadline_bjt:
                abs_bjt = extracted.abstract_deadline_bjt
                abs_raw = extracted.abstract_deadline_raw
            if not full_bjt and extracted.full_deadline_bjt:
                full_bjt = extracted.full_deadline_bjt
                full_raw = extracted.full_deadline_raw

            if extracted.abstract_deadline_bjt or extracted.full_deadline_bjt:
                parsed_ok += 1
                if parse_status != "manual":
                    parse_status = "ok"
                if not note:
                    note = extracted.note
            elif parse_status != "manual":
                needs_review += 1
                parse_status = "needs_review"
                note = f"{note} | {extracted.note}".strip(" |")

        is_tbd = not cv.is_rolling and not abs_bjt and not full_bjt
        year_m = re.search(r"20\d{2}", f"{cv.name} {full_bjt or ''} {abs_bjt or ''}")
        year_int = int(year_m.group(0)) if year_m else None

        rank_dict = {"label": cv.rank_label} if cv.rank_label else {"label": "自定义追踪"}

        items.append(
            VenueItem(
                id=cv.id if cv.id.startswith("custom-") else f"custom-{slugify(cv.id or cv.name)}",
                slug=slugify(cv.name),
                name=cv.name,
                full_name=cv.full_name or cv.name,
                category=cv.category,
                url=cv.url,
                sub_fields=cv.sub_fields or infer_sub_fields(f"{cv.name} {cv.full_name}"),
                rank=rank_dict,
                year=year_int,
                track=cv.track or "自定义网址",
                is_rolling=cv.is_rolling,
                abstract_deadline_bjt=abs_bjt,
                abstract_deadline_raw=abs_raw,
                full_deadline_bjt=full_bjt,
                full_deadline_raw=full_raw,
                deadline_tbd=is_tbd,
                conference_date=cv.conference_date,
                place=cv.place,
                comment=note,
                source="custom_url",
                default_subscribed=cv.subscribed,
                is_custom=True,
                parse_status=parse_status,  # type: ignore[arg-type]
                last_checked_bjt=checked,
            )
        )

    health = SourceHealth(
        source="custom_url",
        label="用户自定义添加网址智能解析",
        status="ok" if needs_review == 0 else "warn",
        count=len(items),
        message=f"共处理 {len(items)} 条自定义网址（自动识别成功 {parsed_ok} 条，待人工确认 {needs_review} 条）",
        last_run_bjt=checked,
    )
    return items, health
