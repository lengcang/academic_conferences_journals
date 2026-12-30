"""Comprehensive unit tests for timezone conversion, 4-node reminders, URL parsing, merging, and ICS."""

from __future__ import annotations

from datetime import datetime

from collector.ics_generator import generate_ics
from collector.models import CustomVenueInput, VenueItem
from collector.normalizer import normalize_and_merge
from collector.reminder_engine import (
    NotificationState,
    ReminderPolicy,
    evaluate_reminders,
    render_alerts_markdown,
)
from collector.sources.custom_url_parser import extract_deadlines_from_html, process_custom_venues
from collector.timezone_utils import BJT, parse_deadline_to_bjt


# ---------------------------------------------------------------------------
# 1. Timezone -> Beijing Time (UTC+8) Tests
# ---------------------------------------------------------------------------


def test_aoe_to_beijing_time_cross_day() -> None:
    """AoE (UTC-12) 23:59:59 is +20 hours -> next day 19:59:59 Beijing Time."""
    res = parse_deadline_to_bjt("2027-08-21 23:59:59", tz_hint="AoE")
    assert not res.is_tbd
    assert not res.time_estimated
    assert res.bjt_iso == "2027-08-22T19:59:59+08:00"


def test_aoe_to_beijing_time_cross_year() -> None:
    """AoE Dec 31 23:59:59 crosses into Jan 1 19:59:59 next year in Beijing Time."""
    res = parse_deadline_to_bjt("2026-12-31 23:59:59", tz_hint="AoE")
    assert res.bjt_iso == "2027-01-01T19:59:59+08:00"


def test_utc_and_est_conversions() -> None:
    utc_res = parse_deadline_to_bjt("2027-03-10 16:00:00", tz_hint="UTC")
    assert utc_res.bjt_iso == "2027-03-11T00:00:00+08:00"

    est_res = parse_deadline_to_bjt("2027-03-10 23:59:00 EST")
    assert est_res.bjt_iso == "2027-03-11T12:59:00+08:00"


def test_chinese_date_and_cst_disambiguation() -> None:
    cn_res = parse_deadline_to_bjt("2027年3月15日 24:00", prefer_cn=True)
    assert cn_res.bjt_iso == "2027-03-15T23:59:59+08:00"

    cn_date_only = parse_deadline_to_bjt("2027年5月20日", prefer_cn=True)
    assert cn_date_only.bjt_iso == "2027-05-20T23:59:59+08:00"
    assert cn_date_only.time_estimated is True

    cst_cn = parse_deadline_to_bjt("2027-04-01 18:00:00", tz_hint="CST", prefer_cn=True)
    assert cst_cn.bjt_iso == "2027-04-01T18:00:00+08:00"

    cst_us = parse_deadline_to_bjt("2027-04-01 18:00:00", tz_hint="CST", prefer_cn=False)
    assert cst_us.bjt_iso == "2027-04-02T08:00:00+08:00"


def test_tbd_handling() -> None:
    res = parse_deadline_to_bjt("TBD")
    assert res.is_tbd is True
    assert res.bjt_iso is None


# ---------------------------------------------------------------------------
# 2. 4-Node Reminder Engine & Idempotency Tests
# ---------------------------------------------------------------------------


def _sample_venue(
    vid: str = "issta-2027-research",
    abs_bjt: str | None = "2027-01-30T19:59:59+08:00",
    full_bjt: str | None = "2027-02-06T19:59:59+08:00",
    is_rolling: bool = False,
) -> VenueItem:
    return VenueItem(
        id=vid,
        slug="issta",
        name="ISSTA 2027",
        full_name="International Symposium on Software Testing and Analysis",
        category="intl_conf",
        url="https://conf.researchr.org/home/issta-2027",
        sub_fields=["软件测试"],
        rank={"ccf": "A"},
        year=2027,
        track="Research Track",
        is_rolling=is_rolling,
        abstract_deadline_bjt=abs_bjt,
        abstract_deadline_raw="2027-01-29 23:59:59 AoE",
        full_deadline_bjt=full_bjt,
        full_deadline_raw="2027-02-05 23:59:59 AoE",
        default_subscribed=True,
    )


def test_reminder_abstract_30d_then_full_30d_and_idempotency() -> None:
    venue = _sample_venue()
    state = NotificationState()
    policy = ReminderPolicy()

    # Day 1: 2027-01-01 09:00 BJT -> abstract is 29.45 days away (<= 30), full is 36.45 days (> 30)
    t1 = datetime(2027, 1, 1, 9, 0, 0, tzinfo=BJT)
    alerts1, snap1 = evaluate_reminders([venue], state, policy, current_bjt=t1)
    assert len(alerts1) == 1
    assert alerts1[0].alert_type == "abstract_30d"

    # Mark sent and persist snapshot
    for a in alerts1:
        for k in a.all_keys():
            state.sent_keys[k] = t1.isoformat()
    state.deadline_snapshots = snap1

    # Next day: 2027-01-02 -> abstract already sent, full is still 35.45 days away -> 0 alerts
    t2 = datetime(2027, 1, 2, 9, 0, 0, tzinfo=BJT)
    alerts2, snap2 = evaluate_reminders([venue], state, policy, current_bjt=t2)
    assert len(alerts2) == 0
    state.deadline_snapshots = snap2

    # 2027-01-08 -> full paper is now 29.45 days away -> triggers full_30d!
    t3 = datetime(2027, 1, 8, 9, 0, 0, tzinfo=BJT)
    alerts3, snap3 = evaluate_reminders([venue], state, policy, current_bjt=t3)
    assert len(alerts3) == 1
    assert alerts3[0].alert_type == "full_30d"

    for a in alerts3:
        for k in a.all_keys():
            state.sent_keys[k] = t3.isoformat()
    state.deadline_snapshots = snap3

    # 2027-01-24 -> abstract is 6.45 days away -> triggers abstract_7d sprint!
    t4 = datetime(2027, 1, 24, 9, 0, 0, tzinfo=BJT)
    alerts4, _ = evaluate_reminders([venue], state, policy, current_bjt=t4)
    assert len(alerts4) == 1
    assert alerts4[0].alert_type == "abstract_7d"
    assert alerts4[0].priority == 1


def test_reminder_deadline_extension_and_retrigger() -> None:
    venue_old = _sample_venue(
        abs_bjt="2027-01-20T19:59:59+08:00",
        full_bjt="2027-01-27T19:59:59+08:00",
    )
    t_initial = datetime(2027, 1, 1, 9, 0, 0, tzinfo=BJT)
    state = NotificationState()
    alerts_init, snap_init = evaluate_reminders([venue_old], state, current_bjt=t_initial)
    # Both <= 30d at discovery -> merged into a single clean alert covering both keys!
    assert len(alerts_init) == 1
    assert len(alerts_init[0].all_keys()) == 2
    for k in alerts_init[0].all_keys():
        state.sent_keys[k] = t_initial.isoformat()
    state.deadline_snapshots = snap_init

    # Conference announces 1-week extension on full paper!
    venue_ext = _sample_venue(
        abs_bjt="2027-01-20T19:59:59+08:00",
        full_bjt="2027-02-03T19:59:59+08:00",
    )
    t_ext = datetime(2027, 1, 10, 9, 0, 0, tzinfo=BJT)
    alerts_ext, _ = evaluate_reminders([venue_ext], state, current_bjt=t_ext)
    types = {a.alert_type for a in alerts_ext}
    assert "change" in types
    change_alert = next(a for a in alerts_ext if a.alert_type == "change")
    assert change_alert.change_direction == "延期"
    title, md = render_alerts_markdown(alerts_ext, t_ext.isoformat())
    assert "ISSTA 2027" in md
    assert "延期" in md
    assert title


def test_rolling_journal_and_unsubscribed_skipped() -> None:
    rolling = _sample_venue(vid="journal-tse", is_rolling=True)
    muted = _sample_venue(vid="muted-conf")
    state = NotificationState()
    t = datetime(2027, 1, 5, 9, 0, 0, tzinfo=BJT)
    alerts, _ = evaluate_reminders(
        [rolling, muted],
        state,
        subscription_overrides={"muted-conf": False},
        current_bjt=t,
    )
    assert alerts == []


# ---------------------------------------------------------------------------
# 3. Custom URL Smart Parser Tests (Strikethrough + Bilingual EN/CN)
# ---------------------------------------------------------------------------


def test_custom_url_parser_researchr_ignores_struck_dates() -> None:
    html = """
    <html><head><title>ISSTA 2027</title></head><body>
      <h3>Important Dates (All deadlines are 23:59 AoE)</h3>
      <table>
        <tr><td>Abstract Submission</td><td><del>Jan 5, 2027</del> Jan 12, 2027</td></tr>
        <tr><td>Full Paper Submission</td><td><s>Jan 10, 2027</s> Jan 19, 2027</td></tr>
        <tr><td>Author Notification</td><td>Apr 15, 2027</td></tr>
      </table>
    </body></html>
    """
    res = extract_deadlines_from_html(html, url="https://conf.researchr.org/home/issta-2027")
    assert res.confidence == "high"
    # Jan 12, 2027 23:59:59 AoE -> Jan 13, 2027 19:59:59 BJT
    assert res.abstract_deadline_bjt == "2027-01-13T19:59:59+08:00"
    assert res.full_deadline_bjt == "2027-01-20T19:59:59+08:00"


def test_custom_url_parser_chinese_journal_special_issue() -> None:
    html = """
    <html><head><title>《软件学报》“大模型与软件测试”专刊征文通知</title></head><body>
      <ul>
        <li>摘要提交截止：2027年5月10日</li>
        <li>全文截稿日期：2027年5月25日</li>
        <li>录用通知日期：2027年8月15日</li>
      </ul>
    </body></html>
    """
    res = extract_deadlines_from_html(html, url="https://www.jos.org.cn/special/llm-testing")
    assert res.confidence == "medium"
    assert res.abstract_deadline_bjt == "2027-05-10T23:59:59+08:00"
    assert res.full_deadline_bjt == "2027-05-25T23:59:59+08:00"


def test_custom_venue_manual_override_offline() -> None:
    cv = CustomVenueInput(
        id="custom-lab-cfp",
        name="Lab Testing Workshop 2027",
        url="https://example.org/cfp",
        full_deadline_bjt="2027-06-15 23:59",
    )
    items, health = process_custom_venues([cv], fetch_network=False)
    assert len(items) == 1
    assert items[0].is_custom is True
    assert items[0].full_deadline_bjt == "2027-06-15T23:59:00+08:00"
    assert health.status == "ok"


# ---------------------------------------------------------------------------
# 4. Normalizer Priority Merge & ICS Generator Tests
# ---------------------------------------------------------------------------


def test_normalizer_priority_and_rank_enrichment() -> None:
    from_ccfddl = VenueItem(
        id="ase-2027-research",
        slug="ase",
        name="ASE 2027",
        full_name="Automated Software Engineering",
        category="intl_conf",
        url="https://conf.researchr.org/home/ase-2027",
        rank={"ccf": "A"},
        year=2027,
        track="Research Track",
        full_deadline_bjt="2027-03-10T19:59:59+08:00",
        source="ccfddl",
    )
    from_researchr = VenueItem(
        id="ase-2027-research",
        slug="ase",
        name="ASE 2027",
        full_name="Automated Software Engineering",
        category="intl_conf",
        url="https://conf.researchr.org/home/ase-2027",
        rank={},
        year=2027,
        track="Research Track",
        full_deadline_bjt="2027-03-17T19:59:59+08:00",  # Extended on official site!
        source="researchr",
    )
    merged = normalize_and_merge(
        [[from_ccfddl], [from_researchr]],
        current_bjt=datetime(2027, 1, 1, 9, 0, tzinfo=BJT),
    )
    assert len(merged) == 1
    # Official researchr date wins, while CCF-A rank from ccfddl is preserved!
    assert merged[0].full_deadline_bjt == "2027-03-17T19:59:59+08:00"
    assert merged[0].rank["ccf"] == "A"


def test_ics_generation_contains_valarms() -> None:
    ics = generate_ics([_sample_venue()])
    assert "BEGIN:VCALENDAR" in ics
    assert "X-WR-TIMEZONE:Asia/Shanghai" in ics
    assert "TRIGGER:-P30D" in ics
    assert "TRIGGER:-P7D" in ics
    assert "ISSTA 2027" in ics
