"""Shared HTTP client utilities and base helpers for data source adapters."""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 "
        "SETestingDeadlineTracker/2.0"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def http_get_text(
    url: str,
    timeout: int = 20,
    headers: Optional[dict[str, str]] = None,
) -> str:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    resp = requests.get(url, headers=merged, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    if resp.encoding is None or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding or "utf-8"
    return resp.text


def http_get_json(
    url: str,
    timeout: int = 20,
    headers: Optional[dict[str, str]] = None,
) -> Any:
    merged = dict(DEFAULT_HEADERS)
    merged["Accept"] = "application/json"
    if headers:
        merged.update(headers)
    resp = requests.get(url, headers=merged, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    return resp.json()


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-")
    return s or "venue"


# Software Engineering & Software Testing topic classification rules
TESTING_KEYWORDS = (
    "test", "issta", "icst", "issre", "ast", "mutation", "fuzz", "verify",
    "verification", "validation", "reliability", "quality", "bug", "fault",
    "debug", "repair", "program analysis", "static analysis", "dynamic analysis",
    "cav", "tacas", "spin", "stvr", "sqj", "测试", "质量", "验证", "可靠性", "缺陷", "调试",
)

AI4SE_KEYWORDS = (
    "llm", "large language", "ai4se", "ai for software", "generative ai",
    "foundation model", "agent", "intelligent", "大模型", "智能软件",
)

PROGRAM_ANALYSIS_KEYWORDS = (
    "program analysis", "static analysis", "compiler", "pldi", "popl", "oopsla",
    "sas", "esop", "icfp", "verification", "model checking", "formal", "程序分析", "形式化",
)


def infer_sub_fields(text: str, default: Optional[list[str]] = None) -> list[str]:
    lower = text.lower()
    fields: list[str] = []
    if any(k in lower for k in TESTING_KEYWORDS):
        fields.append("软件测试")
    if any(k in lower for k in PROGRAM_ANALYSIS_KEYWORDS):
        fields.append("程序分析与验证")
    if any(k in lower for k in AI4SE_KEYWORDS):
        fields.append("AI4SE")
    if not fields:
        fields.extend(default or ["软件工程"])
    elif "软件工程" not in fields and any(
        k in lower for k in ("software", "icse", "fse", "ase", "icsme", "saner", "msr", "esem", "软件")
    ):
        fields.insert(0, "软件工程")
    # Preserve order while deduplicating
    return list(dict.fromkeys(fields))
