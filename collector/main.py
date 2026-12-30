"""Main CLI entrypoint for collecting deadlines, evaluating 4-node reminders, and syncing outputs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import yaml

from .edge_sync import EdgeSyncClient
from .ics_generator import generate_ics
from .models import CustomVenueInput, SourceHealth, VenueItem
from .normalizer import normalize_and_merge
from .notifiers import dispatch_notifications
from .reminder_engine import (
    NotificationState,
    ReminderPolicy,
    evaluate_reminders,
    render_alerts_markdown,
)
from .sources.ccfddl import fetch_ccfddl
from .sources.custom_url_parser import inspect_custom_url, process_custom_venues
from .sources.domestic_cn import fetch_domestic_cn
from .sources.industry_testing import fetch_industry_testing
from .sources.journals import fetch_journal_special_issues
from .sources.researchr import enrich_from_researchr
from .sources.se_deadlines import fetch_se_deadlines
from .sources.wikicfp import fetch_wikicfp
from .timezone_utils import format_bjt_human, now_bjt, now_bjt_iso, parse_deadline_to_bjt

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("collector.main")

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
WEB_PUBLIC_DATA_DIR = ROOT_DIR / "web" / "public" / "data"


def load_preset_venues(path: Path) -> tuple[list[VenueItem], dict[str, dict]]:
    """Load curated preset conferences, rolling journals, domestic venues, and testing summits."""
    if not path.exists():
        return [], {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    checked = now_bjt_iso()
    items: list[VenueItem] = []
    rank_lookup: dict[str, dict] = {}

    for entry in raw.get("venues") or []:
        if not isinstance(entry, dict):
            continue
        slug = str(entry.get("slug") or "").strip().lower()
        rank_lookup[slug] = {
            "rank": entry.get("rank") or {},
            "sub_fields": entry.get("sub_fields") or [],
            "default_subscribed": entry.get("default_subscribed", True),
            "estimated_month": entry.get("estimated_month"),
        }

        is_rolling = bool(entry.get("is_rolling", False))
        prefer_cn = entry.get("category") == "domestic_cn"
        tz_hint = str(entry.get("timezone") or ("BJT" if prefer_cn else "AoE"))

        abs_p = (
            parse_deadline_to_bjt(entry.get("abstract_deadline"), tz_hint=tz_hint, prefer_cn=prefer_cn)
            if entry.get("abstract_deadline")
            else None
        )
        full_p = (
            parse_deadline_to_bjt(entry.get("full_deadline"), tz_hint=tz_hint, prefer_cn=prefer_cn)
            if entry.get("full_deadline")
            else None
        )

        abs_iso = abs_p.bjt_iso if abs_p else None
        full_iso = full_p.bjt_iso if full_p else None
        is_tbd = (not is_rolling) and (not abs_iso) and (not full_iso)

        items.append(
            VenueItem(
                id=str(entry["id"]),
                slug=slug,
                name=str(entry["name"]),
                full_name=str(entry.get("full_name") or entry["name"]),
                category=entry["category"],
                url=str(entry.get("url") or ""),
                sub_fields=list(entry.get("sub_fields") or ["软件工程"]),
                rank=dict(entry.get("rank") or {}),
                year=entry.get("year"),
                track=str(entry.get("track") or ("Regular" if is_rolling else "Research Track")),
                cycle=str(entry.get("cycle") or ""),
                is_rolling=is_rolling,
                abstract_deadline_bjt=abs_iso,
                abstract_deadline_raw=abs_p.raw_display if abs_p else None,
                full_deadline_bjt=full_iso,
                full_deadline_raw=full_p.raw_display if full_p else None,
                deadline_tbd=is_tbd,
                estimated_month=entry.get("estimated_month"),
                time_estimated=bool((abs_p and abs_p.time_estimated) or (full_p and full_p.time_estimated)),
                conference_date=str(entry.get("conference_date") or ""),
                place=str(entry.get("place") or ""),
                comment=str(entry.get("comment") or ""),
                source="preset",
                default_subscribed=bool(entry.get("default_subscribed", True)),
                is_custom=False,
                parse_status="ok" if not is_tbd else "estimated",
                last_checked_bjt=checked,
            )
        )
    return items, rank_lookup


def load_local_custom_venues(path: Path) -> list[CustomVenueInput]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: list[CustomVenueInput] = []
    for item in raw.get("custom_venues") or []:
        if isinstance(item, dict) and item.get("name") and item.get("url"):
            out.append(CustomVenueInput.from_dict(item))
    return out


def load_notification_state(path: Path) -> NotificationState:
    if not path.exists():
        return NotificationState()
    try:
        return NotificationState.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return NotificationState()


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_test_notification() -> int:
    now_str = now_bjt_iso()
    title = "🔔 【测试通知】软工与测试截稿提醒工具已连通！"
    body = (
        f"## {title}\n"
        f"- **当前北京时间**：`{format_bjt_human(now_str)}` (UTC+8)\n"
        "- **已启用提醒节点**：摘要截稿前 30 天 / 全文截稿前 30 天 / 截稿前 7 天冲刺 / 截稿延期变动\n"
        "- **状态**：恭喜！您的手机/电脑原生推送通道已正常工作。"
    )
    site_url = os.getenv("EDGE_API_BASE_URL") or None
    results = dispatch_notifications(title, body, url=site_url, dry_run=False)
    for r in results:
        print(f"[{r.channel}] success={r.success} | {r.message}")
    return 0 if any(r.success for r in results) else 1


def run_pipeline(dry_run: bool = False, offline: bool = False) -> int:
    current_bjt = now_bjt()
    generated_iso = current_bjt.replace(microsecond=0).isoformat()
    edge = EdgeSyncClient()

    # 1. Load curated presets + local custom URLs + remote EdgeOne KV custom URLs
    preset_items, rank_lookup = load_preset_venues(CONFIG_DIR / "preset_venues.yml")
    local_custom = load_local_custom_venues(CONFIG_DIR / "custom_venues.yml")
    remote_custom, sub_overrides, remote_policy = ([], {}, {})
    if not offline and edge.enabled:
        remote_custom, sub_overrides, remote_policy = edge.pull_remote_config()

    # Merge custom venues by ID (remote web UI takes precedence over static yaml)
    custom_map: dict[str, CustomVenueInput] = {c.id: c for c in local_custom}
    for rc in remote_custom:
        custom_map[rc.id] = rc
    merged_custom = list(custom_map.values())

    venue_groups: list[list[VenueItem]] = [preset_items]
    health_list: list[SourceHealth] = [
        SourceHealth(
            source="preset",
            label="内置精选名录 (国际/国内会议、顶刊与行业大会)",
            status="ok",
            count=len(preset_items),
            message=f"已加载 {len(preset_items)} 条预置精选条目",
            last_run_bjt=generated_iso,
        )
    ]

    # 2. Fetch live sources unless offline mode
    if not offline:
        live_fetchers = [
            fetch_ccfddl,
            fetch_se_deadlines,
            fetch_wikicfp,
            fetch_journal_special_issues,
            fetch_domestic_cn,
            fetch_industry_testing,
        ]
        live_collected: list[VenueItem] = []
        for fn in live_fetchers:
            try:
                items, health = fn()
                venue_groups.append(items)
                live_collected.extend(items)
                health_list.append(health)
                logger.info("Source %s: %s (%d items)", health.source, health.status, health.count)
            except Exception as exc:
                logger.exception("Fetcher %s crashed unexpectedly", fn.__name__)
                health_list.append(
                    SourceHealth(
                        source=fn.__name__,
                        label=fn.__name__,
                        status="error",
                        count=0,
                        message=str(exc)[:150],
                        last_run_bjt=generated_iso,
                    )
                )

        # Direct conf.researchr.org verification for top conferences
        researchr_items, researchr_health = enrich_from_researchr(live_collected + preset_items)
        venue_groups.append(researchr_items)
        health_list.append(researchr_health)
    else:
        logger.info("Offline mode enabled: skipping remote HTTP scrapers.")

    # 3. Process user-defined custom URLs
    custom_items, custom_health = process_custom_venues(merged_custom, fetch_network=not offline)
    venue_groups.append(custom_items)
    health_list.append(custom_health)

    # 4. Normalize, deduplicate, and sort all venues
    all_venues = normalize_and_merge(
        venue_groups,
        preset_rank_lookup=rank_lookup,
        current_bjt=current_bjt,
    )
    logger.info("Total normalized venues: %d", len(all_venues))

    # 5. Evaluate 4-node Beijing Time reminder engine
    state_path = DATA_DIR / "sent_notifications.json"
    state = load_notification_state(state_path)
    policy = ReminderPolicy(
        remind_abstract_30d=bool(remote_policy.get("remind_abstract_30d", True)),
        remind_full_30d=bool(remote_policy.get("remind_full_30d", True)),
        remind_7d_sprint=bool(remote_policy.get("remind_7d_sprint", True)),
        remind_deadline_change=bool(remote_policy.get("remind_deadline_change", True)),
    )
    alerts, new_snapshots = evaluate_reminders(
        all_venues,
        state=state,
        policy=policy,
        subscription_overrides=sub_overrides,
        current_bjt=current_bjt,
    )

    logger.info("Evaluated reminders: %d new alert(s) to dispatch.", len(alerts))

    if alerts:
        title, md_body = render_alerts_markdown(alerts, generated_at_bjt=generated_iso)
        site_url = os.getenv("EDGE_API_BASE_URL") or (alerts[0].url if len(alerts) == 1 else None)
        results = dispatch_notifications(title, md_body, url=site_url, dry_run=dry_run)
        if not dry_run and any(r.success for r in results):
            for a in alerts:
                for k in a.all_keys():
                    state.sent_keys[k] = generated_iso
    else:
        logger.info("No new reminders triggered in this cycle.")

    # Always update deadline snapshots (even when no alerts fired) so future extensions can be detected!
    state.deadline_snapshots = new_snapshots
    if not dry_run:
        save_json(state_path, state.to_dict())

    # 6. Check for critical source failures and optionally alert admin
    failed_sources = [h for h in health_list if h.status == "error"]
    if failed_sources and not dry_run and not offline:
        err_key = f"sys|source_error|{current_bjt.strftime('%Y-%m-%d')}|{'_'.join(h.source for h in failed_sources)}"
        if err_key not in state.sent_keys:
            err_lines = [f"- **{h.label}**：{h.message}" for h in failed_sources]
            err_title = f"⚠️ 数据源抓取异常提醒（{len(failed_sources)} 项）"
            err_body = f"## {err_title}\n时间：{format_bjt_human(generated_iso)} (北京时间)\n\n" + "\n".join(err_lines)
            res = dispatch_notifications(err_title, err_body, dry_run=False)
            if any(r.success for r in res):
                state.sent_keys[err_key] = generated_iso
                save_json(state_path, state.to_dict())

    # 7. Write standardized JSON & .ics outputs (both data/ and web/public/data/)
    deadlines_payload = {
        "generated_at_bjt": generated_iso,
        "timezone": "Asia/Shanghai (UTC+8)",
        "total": len(all_venues),
        "venues": [v.to_dict() for v in all_venues],
    }
    health_payload = {
        "generated_at_bjt": generated_iso,
        "sources": [h.to_dict() for h in health_list],
    }
    ics_text = generate_ics(all_venues)

    save_json(DATA_DIR / "deadlines.json", deadlines_payload)
    save_json(DATA_DIR / "health.json", health_payload)
    (DATA_DIR / "deadlines.ics").write_text(ics_text, encoding="utf-8")

    # Mirror into web/public/data so static build works out-of-the-box without KV
    WEB_PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
    save_json(WEB_PUBLIC_DATA_DIR / "deadlines.json", deadlines_payload)
    save_json(WEB_PUBLIC_DATA_DIR / "health.json", health_payload)
    (WEB_PUBLIC_DATA_DIR / "deadlines.ics").write_text(ics_text, encoding="utf-8")

    # 8. Push synced outputs into EdgeOne KV when configured
    if not offline and not dry_run and edge.enabled:
        edge.push_synced_artifacts(deadlines_payload, health_payload, ics_text)

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SE & Software Testing Deadlines Collector & Notifier")
    parser.add_argument("--dry-run", action="store_true", help="运行抓取和判定，但只打印提醒而不实际发送")
    parser.add_argument("--offline", action="store_true", help="离线模式：仅加载预置和本地配置，跳过网络抓取")
    parser.add_argument("--test-notify", action="store_true", help="立即发送一条测试通知验证推送渠道")
    parser.add_argument("--parse-url", type=str, default="", help="测试智能解析指定网址的截稿日期")
    args = parser.parse_args(argv)

    if args.parse_url:
        res = inspect_custom_url(args.parse_url)
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.test_notify:
        return run_test_notification()

    return run_pipeline(dry_run=args.dry_run, offline=args.offline)


if __name__ == "__main__":
    sys.exit(main())
