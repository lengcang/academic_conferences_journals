"""Collector for ccfddl/ccf-deadlines (Software Engineering & Testing conferences)."""

from __future__ import annotations

import logging
import os
from typing import Any

import yaml

from ..models import SourceHealth, VenueItem
from ..timezone_utils import now_bjt, now_bjt_iso, parse_deadline_to_bjt
from .base import http_get_json, http_get_text, infer_sub_fields, slugify

logger = logging.getLogger(__name__)

# Core SE & Testing venues in ccfddl/ccf-deadlines (conference/SE/*.yml)
CORE_CCFDDL_SE_FILES = [
    "icse", "fse", "ase", "issta", "icsme", "saner", "msr", "esem", "issre",
    "icst", "icpc", "ease", "qrs", "apsec", "models", "fm", "cav", "tacas",
    "oopsla", "pldi", "popl", "sas", "internetware", "seke", "compsac", "sac",
    "ecoop", "icfp", "kbse", "re", "icsa", "fase", "rv", "spin", "icgse",
    "icsp", "scam", "wcre", "csmr",
]

# Additional top SE/Testing security/fuzzing venues in conference/SC
EXTRA_CCFDDL_SC_FILES = ["sp", "ccs", "ndss", "uss"]

RAW_BASE = "https://raw.githubusercontent.com/ccfddl/ccf-deadlines/main/conference"
API_SE_LIST = "https://api.github.com/repos/ccfddl/ccf-deadlines/contents/conference/SE"


def _discover_se_filenames() -> list[str]:
    """Try listing conference/SE directory via GitHub API, fallback to curated core list."""
    headers: dict[str, str] = {}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        listing = http_get_json(API_SE_LIST, timeout=15, headers=headers)
        if isinstance(listing, list):
            names = [
                item["name"][:-4]
                for item in listing
                if isinstance(item, dict) and str(item.get("name", "")).endswith(".yml")
            ]
            if names:
                return sorted(set(names) | set(CORE_CCFDDL_SE_FILES))
    except Exception as exc:
        logger.info("GitHub API listing for ccfddl skipped (%s); using curated SE list.", exc)
    return list(CORE_CCFDDL_SE_FILES)


def _parse_ccfddl_yaml(raw_yaml: str, filename_slug: str, min_year: int) -> list[VenueItem]:
    docs = yaml.safe_load(raw_yaml)
    if not docs:
        return []
    if isinstance(docs, dict):
        docs = [docs]

    items: list[VenueItem] = []
    checked_iso = now_bjt_iso()

    for entry in docs:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", filename_slug.upper())).strip()
        desc = str(entry.get("description", "")).strip()
        rank_raw = entry.get("rank") or {}
        rank: dict[str, str] = {}
        if isinstance(rank_raw, dict):
            if rank_raw.get("ccf"):
                rank["ccf"] = str(rank_raw["ccf"]).upper()
            if rank_raw.get("core"):
                rank["core"] = str(rank_raw["core"])
        elif isinstance(rank_raw, str):
            rank["ccf"] = rank_raw.upper()

        ccf_rank = rank.get("ccf", "")
        sub_fields = infer_sub_fields(f"{title} {desc}")
        is_core_testing = any(
            k in f"{title} {desc}".lower()
            for k in ("test", "issta", "icst", "issre", "ast", "qrs", "verify", "cav", "tacas")
        )
        default_sub = ccf_rank in {"A", "B"} or is_core_testing

        confs = entry.get("confs") or []
        if not isinstance(confs, list):
            continue

        # Sort by year descending and keep recent/upcoming editions
        for conf in confs:
            if not isinstance(conf, dict):
                continue
            year = conf.get("year")
            try:
                year_int = int(year) if year is not None else None
            except (TypeError, ValueError):
                year_int = None

            if year_int is not None and year_int < min_year:
                continue

            tz_hint = str(conf.get("timezone", "AoE") or "AoE").strip()
            link = str(conf.get("link", "")).strip()
            date_str = str(conf.get("date", "")).strip()
            place = str(conf.get("place", "")).strip()
            base_comment = str(conf.get("comment", "") or "").strip()

            timelines: list[dict[str, Any]] = []
            if isinstance(conf.get("timeline"), list) and conf["timeline"]:
                timelines = [t for t in conf["timeline"] if isinstance(t, dict)]
            else:
                timelines = [
                    {
                        "abstract_deadline": conf.get("abstract_deadline"),
                        "deadline": conf.get("deadline"),
                        "comment": base_comment,
                    }
                ]

            for idx, tl in enumerate(timelines, start=1):
                cycle_label = str(tl.get("comment") or "").strip()
                if len(timelines) > 1 and not cycle_label:
                    cycle_label = f"Cycle {idx}"

                abs_parsed = parse_deadline_to_bjt(tl.get("abstract_deadline"), tz_hint=tz_hint)
                full_parsed = parse_deadline_to_bjt(tl.get("deadline"), tz_hint=tz_hint)

                both_tbd = abs_parsed.is_tbd and full_parsed.is_tbd
                venue_slug = slugify(title)
                cycle_slug = f"-c{idx}" if len(timelines) > 1 else ""
                item_id = f"{venue_slug}-{year_int or 'tbd'}-research{cycle_slug}"
                display_name = f"{title} {year_int}" if year_int else title
                if cycle_label and len(timelines) > 1:
                    display_name = f"{display_name} ({cycle_label})"

                items.append(
                    VenueItem(
                        id=item_id,
                        slug=venue_slug,
                        name=display_name,
                        full_name=desc or title,
                        category="intl_conf",
                        url=link,
                        sub_fields=sub_fields,
                        rank=rank,
                        year=year_int,
                        track="Research Track",
                        cycle=cycle_label,
                        is_rolling=False,
                        abstract_deadline_bjt=abs_parsed.bjt_iso,
                        abstract_deadline_raw=abs_parsed.raw_display,
                        full_deadline_bjt=full_parsed.bjt_iso,
                        full_deadline_raw=full_parsed.raw_display,
                        deadline_tbd=both_tbd,
                        time_estimated=(abs_parsed.time_estimated or full_parsed.time_estimated),
                        conference_date=date_str,
                        place=place,
                        comment=cycle_label or base_comment,
                        source="ccfddl",
                        default_subscribed=default_sub,
                        is_custom=False,
                        parse_status="ok" if not both_tbd else "estimated",
                        last_checked_bjt=checked_iso,
                    )
                )

    return items


def fetch_ccfddl() -> tuple[list[VenueItem], SourceHealth]:
    """Fetch SE & Testing conference deadlines from ccfddl/ccf-deadlines."""
    checked = now_bjt_iso()
    min_year = now_bjt().year
    all_items: list[VenueItem] = []
    errors = 0

    se_names = _discover_se_filenames()
    for name in se_names:
        url = f"{RAW_BASE}/SE/{name}.yml"
        try:
            text = http_get_text(url, timeout=15)
            all_items.extend(_parse_ccfddl_yaml(text, name, min_year=min_year))
        except Exception as exc:
            errors += 1
            logger.debug("ccfddl fetch failed for %s: %s", name, exc)

    status = "ok" if all_items else "error"
    if all_items and errors > len(se_names) // 2:
        status = "warn"

    health = SourceHealth(
        source="ccfddl",
        label="CCF-Deadlines (国际软工/测试会议)",
        status=status,
        count=len(all_items),
        message=f"成功拉取 {len(all_items)} 条会议周期（跳过/失败 {errors} 个文件）",
        last_run_bjt=checked,
    )
    return all_items, health
