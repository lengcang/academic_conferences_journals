"""4-node Beijing Time reminder engine with idempotent deduplication and deadline change detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from .models import ReminderAlert, VenueItem
from .timezone_utils import format_bjt_human, now_bjt, parse_iso_bjt


@dataclass
class ReminderPolicy:
    remind_abstract_30d: bool = True
    remind_full_30d: bool = True
    remind_7d_sprint: bool = True
    remind_deadline_change: bool = True
    monthly_days: int = 30
    sprint_days: int = 7


@dataclass
class NotificationState:
    sent_keys: dict[str, str] = field(default_factory=dict)  # dedup_key -> sent_bjt_iso
    deadline_snapshots: dict[str, dict[str, Optional[str]]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sent_keys": self.sent_keys,
            "deadline_snapshots": self.deadline_snapshots,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NotificationState":
        return cls(
            sent_keys=dict(data.get("sent_keys", {})),
            deadline_snapshots=dict(data.get("deadline_snapshots", {})),
        )


def is_venue_subscribed(
    venue: VenueItem,
    subscription_overrides: Optional[dict[str, bool]] = None,
    category_auto_subscribe: Optional[dict[str, bool]] = None,
) -> bool:
    """Determine if notifications are enabled for a venue."""
    if venue.is_rolling:
        return False

    overrides = subscription_overrides or {}
    if venue.id in overrides:
        return bool(overrides[venue.id])

    if venue.is_custom:
        return True

    cat_rules = category_auto_subscribe or {}
    if venue.category in cat_rules:
        return bool(cat_rules[venue.category])

    return bool(venue.default_subscribed)


def _format_rank_display(venue: VenueItem) -> str:
    parts: list[str] = []
    if venue.rank.get("ccf"):
        parts.append(f"CCF-{venue.rank['ccf']}")
    if venue.rank.get("core"):
        parts.append(f"CORE-{venue.rank['core']}")
    if venue.rank.get("cas"):
        parts.append(f"中科院{venue.rank['cas']}")
    if venue.rank.get("label"):
        parts.append(venue.rank["label"])
    if venue.sub_fields:
        parts.append(venue.sub_fields[0])
    return " · ".join(parts) if parts else venue.category


def _days_until(deadline_iso: Optional[str], current_bjt: datetime) -> Optional[float]:
    dl = parse_iso_bjt(deadline_iso)
    if dl is None:
        return None
    return (dl - current_bjt).total_seconds() / 86400.0


def evaluate_reminders(
    venues: list[VenueItem],
    state: NotificationState,
    policy: Optional[ReminderPolicy] = None,
    subscription_overrides: Optional[dict[str, bool]] = None,
    category_auto_subscribe: Optional[dict[str, bool]] = None,
    current_bjt: Optional[datetime] = None,
) -> tuple[list[ReminderAlert], dict[str, dict[str, Optional[str]]]]:
    """
    Evaluate all venues against the 4-node reminder rules:
      1. Abstract deadline <= 30 days
      2. Full paper deadline <= 30 days
      3. 7-day sprint reminder (abstract / full)
      4. Deadline extension or change detection

    Returns:
      - alerts: sorted list of new alerts not yet sent
      - updated_snapshots: new deadline snapshots to persist after successful delivery
    """
    pol = policy or ReminderPolicy()
    now = current_bjt or now_bjt()
    alerts: list[ReminderAlert] = []
    new_snapshots = dict(state.deadline_snapshots)

    for venue in venues:
        if venue.is_rolling or venue.deadline_tbd:
            continue

        prev_snap = state.deadline_snapshots.get(venue.id)
        curr_snap = {
            "abstract_deadline_bjt": venue.abstract_deadline_bjt,
            "full_deadline_bjt": venue.full_deadline_bjt,
        }
        new_snapshots[venue.id] = curr_snap

        if not is_venue_subscribed(venue, subscription_overrides, category_auto_subscribe):
            continue

        rank_str = _format_rank_display(venue)

        # Rule 4: Deadline change / extension detection
        if pol.remind_deadline_change and prev_snap is not None:
            for dl_kind, dl_label, field_name in [
                ("abstract", "摘要截稿", "abstract_deadline_bjt"),
                ("full", "全文截稿", "full_deadline_bjt"),
            ]:
                old_val = prev_snap.get(field_name)
                new_val = curr_snap.get(field_name)
                if old_val and new_val and old_val != new_val:
                    old_dt = parse_iso_bjt(old_val)
                    new_dt = parse_iso_bjt(new_val)
                    if old_dt and new_dt:
                        # Skip stale changes on long-past conferences (> 7 days expired)
                        if (now - old_dt).total_seconds() > 7 * 86400 and new_dt < now:
                            continue
                        dedup_key = f"{venue.id}|{dl_kind}|change|{old_val}->{new_val}"
                        if dedup_key not in state.sent_keys:
                            direction = "延期" if new_dt > old_dt else "提前"
                            delta_days = abs((new_dt - old_dt).total_seconds()) / 86400.0
                            delta_txt = (
                                f"{delta_days:.1f}天"
                                if delta_days >= 1
                                else f"{delta_days * 24:.1f}小时"
                            )
                            alerts.append(
                                ReminderAlert(
                                    dedup_key=dedup_key,
                                    venue_id=venue.id,
                                    venue_name=venue.name,
                                    category=venue.category,
                                    rank_display=rank_str,
                                    track=venue.track,
                                    url=venue.url,
                                    alert_type="change",
                                    priority=1,
                                    headline=(
                                        f"📢 【截稿时间{direction}{delta_txt}】{venue.name} "
                                        f"({dl_label}变更)"
                                    ),
                                    abstract_deadline_bjt=venue.abstract_deadline_bjt,
                                    abstract_deadline_raw=venue.abstract_deadline_raw,
                                    full_deadline_bjt=venue.full_deadline_bjt,
                                    full_deadline_raw=venue.full_deadline_raw,
                                    days_remaining=_days_until(new_val, now),
                                    old_deadline_bjt=old_val,
                                    new_deadline_bjt=new_val,
                                    change_direction=direction,
                                    conference_date=venue.conference_date,
                                    place=venue.place,
                                    source=venue.source,
                                )
                            )

        # Rules 1, 2, 3: 30-day reminders and 7-day sprint reminders
        venue_pending: list[ReminderAlert] = []
        check_targets = [
            ("abstract", "摘要截稿", venue.abstract_deadline_bjt, pol.remind_abstract_30d),
            ("full", "全文截稿", venue.full_deadline_bjt, pol.remind_full_30d),
        ]

        for dl_kind, dl_label, dl_iso, allow_30d in check_targets:
            if not dl_iso:
                continue
            days_left = _days_until(dl_iso, now)
            if days_left is None or days_left <= 0:
                continue

            # If within 7-day sprint window and sprint is enabled
            if pol.remind_7d_sprint and days_left <= pol.sprint_days:
                dedup_key = f"{venue.id}|{dl_kind}|7d|{dl_iso}"
                if dedup_key not in state.sent_keys:
                    day_int = max(1, int(days_left + 0.999)) if days_left >= 1 else 0
                    remain_txt = (
                        f"不足 {max(1, int(days_left * 24))} 小时"
                        if day_int == 0
                        else f"仅剩 {day_int} 天"
                    )
                    venue_pending.append(
                        ReminderAlert(
                            dedup_key=dedup_key,
                            venue_id=venue.id,
                            venue_name=venue.name,
                            category=venue.category,
                            rank_display=rank_str,
                            track=venue.track,
                            url=venue.url,
                            alert_type="abstract_7d" if dl_kind == "abstract" else "full_7d",
                            priority=1,
                            headline=f"🚨 【最后7天冲刺】{venue.name} {dl_label}{remain_txt}",
                            abstract_deadline_bjt=venue.abstract_deadline_bjt,
                            abstract_deadline_raw=venue.abstract_deadline_raw,
                            full_deadline_bjt=venue.full_deadline_bjt,
                            full_deadline_raw=venue.full_deadline_raw,
                            days_remaining=days_left,
                            conference_date=venue.conference_date,
                            place=venue.place,
                            source=venue.source,
                        )
                    )
                continue

            # Monthly (30-day) window
            if allow_30d and days_left <= pol.monthly_days:
                dedup_key = f"{venue.id}|{dl_kind}|30d|{dl_iso}"
                if dedup_key not in state.sent_keys:
                    day_int = max(1, int(days_left + 0.5))
                    venue_pending.append(
                        ReminderAlert(
                            dedup_key=dedup_key,
                            venue_id=venue.id,
                            venue_name=venue.name,
                            category=venue.category,
                            rank_display=rank_str,
                            track=venue.track,
                            url=venue.url,
                            alert_type="abstract_30d" if dl_kind == "abstract" else "full_30d",
                            priority=2,
                            headline=f"⏰ 【截稿前1个月提醒】{venue.name} {dl_label}剩 {day_int} 天",
                            abstract_deadline_bjt=venue.abstract_deadline_bjt,
                            abstract_deadline_raw=venue.abstract_deadline_raw,
                            full_deadline_bjt=venue.full_deadline_bjt,
                            full_deadline_raw=venue.full_deadline_raw,
                            days_remaining=days_left,
                            conference_date=venue.conference_date,
                            place=venue.place,
                            source=venue.source,
                        )
                    )

        # Merge simultaneous same-venue 30d alerts (e.g., first-time discovery where both abstract & full <= 30d)
        if len(venue_pending) == 2 and {a.alert_type for a in venue_pending} == {
            "abstract_30d",
            "full_30d",
        }:
            abs_alert = next(a for a in venue_pending if a.alert_type == "abstract_30d")
            full_alert = next(a for a in venue_pending if a.alert_type == "full_30d")
            abs_days = max(1, int((abs_alert.days_remaining or 1) + 0.5))
            full_days = max(1, int((full_alert.days_remaining or 1) + 0.5))
            abs_alert.headline = (
                f"⏰ 【截稿前1个月提醒】{venue.name}（摘要剩 {abs_days} 天 / 全文剩 {full_days} 天）"
            )
            abs_alert.extra_keys.append(full_alert.dedup_key)
            alerts.append(abs_alert)
        else:
            alerts.extend(venue_pending)

    # Sort: highest priority first (7d sprint & change), then fewest remaining days
    alerts.sort(
        key=lambda a: (
            a.priority,
            a.days_remaining if a.days_remaining is not None else 9999,
            a.venue_name,
        )
    )
    return alerts, new_snapshots


def render_alerts_markdown(alerts: list[ReminderAlert], generated_at_bjt: str) -> tuple[str, str]:
    """Render a list of alerts into a concise (title, markdown_body) pair for push channels."""
    if len(alerts) == 1:
        title = alerts[0].headline
    else:
        urgent = sum(1 for a in alerts if a.priority == 1)
        if urgent > 0:
            title = f"🚨 今日有 {len(alerts)} 条投稿截稿提醒（含 {urgent} 条紧急/变动）"
        else:
            title = f"⏰ 今日有 {len(alerts)} 条投稿截稿前1个月提醒"

    lines: list[str] = [
        f"## {title}",
        f"> 同步时间：{format_bjt_human(generated_at_bjt)} (北京时间 UTC+8)",
        "",
    ]

    for idx, a in enumerate(alerts, start=1):
        lines.append(f"### {idx}. {a.headline}")
        lines.append(f"- **级别/方向**：{a.rank_display} | **轨道**：{a.track}")
        if a.alert_type == "change":
            lines.append(
                f"- **时间变动**：`{format_bjt_human(a.old_deadline_bjt)}` → **`{format_bjt_human(a.new_deadline_bjt)}`** (北京时间)"
            )
        if a.abstract_deadline_bjt:
            raw_note = f" *(原：{a.abstract_deadline_raw})*" if a.abstract_deadline_raw else ""
            lines.append(
                f"- **摘要截稿**：`{format_bjt_human(a.abstract_deadline_bjt)}` (北京时间){raw_note}"
            )
        if a.full_deadline_bjt:
            raw_note = f" *(原：{a.full_deadline_raw})*" if a.full_deadline_raw else ""
            lines.append(
                f"- **全文截稿**：`{format_bjt_human(a.full_deadline_bjt)}` (北京时间){raw_note}"
            )
        if a.conference_date or a.place:
            info = " · ".join(p for p in [a.conference_date, a.place] if p)
            lines.append(f"- **时间/地点**：{info}")
        if a.url:
            lines.append(f"- **官网链接**：[{a.url}]({a.url})")
        lines.append("")

    return title, "\n".join(lines).strip()
