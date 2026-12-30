"""Core data models for conferences, journals, custom URLs, and reminders."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Optional

CategoryType = Literal[
    "intl_conf",            # 国际学术会议
    "intl_journal_si",      # 国际期刊专刊 / Journal-First
    "intl_journal_rolling", # 常年征稿期刊（无固定截稿日）
    "domestic_cn",          # 国内学术会议与中文核心期刊专刊
    "industry_testing",     # 国内外软件测试行业大会
]

ParseStatusType = Literal["ok", "manual", "estimated", "needs_review", "failed"]


@dataclass
class VenueItem:
    id: str
    slug: str
    name: str
    full_name: str
    category: CategoryType
    url: str
    sub_fields: list[str] = field(default_factory=list)
    rank: dict[str, str] = field(default_factory=dict)
    year: Optional[int] = None
    track: str = "Research Track"
    cycle: str = ""
    is_rolling: bool = False
    abstract_deadline_bjt: Optional[str] = None
    abstract_deadline_raw: Optional[str] = None
    full_deadline_bjt: Optional[str] = None
    full_deadline_raw: Optional[str] = None
    deadline_tbd: bool = False
    estimated_month: Optional[str] = None
    time_estimated: bool = False
    conference_date: str = ""
    place: str = ""
    comment: str = ""
    source: str = "preset"
    default_subscribed: bool = True
    is_custom: bool = False
    parse_status: ParseStatusType = "ok"
    last_checked_bjt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VenueItem":
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    @property
    def primary_deadline_bjt(self) -> Optional[str]:
        """Return the earliest upcoming/available deadline (abstract preferred if present)."""
        return self.abstract_deadline_bjt or self.full_deadline_bjt


@dataclass
class CustomVenueInput:
    """User-added custom conference or journal URL entry."""

    id: str
    name: str
    url: str
    category: CategoryType = "intl_conf"
    full_name: str = ""
    sub_fields: list[str] = field(default_factory=lambda: ["软件工程"])
    rank_label: str = ""
    track: str = "Main"
    abstract_deadline_bjt: Optional[str] = None
    full_deadline_bjt: Optional[str] = None
    is_rolling: bool = False
    conference_date: str = ""
    place: str = ""
    comment: str = ""
    auto_parse: bool = True
    subscribed: bool = True
    added_at_bjt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CustomVenueInput":
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class SourceHealth:
    source: str
    label: str
    status: Literal["ok", "warn", "error", "skipped"]
    count: int = 0
    message: str = ""
    last_run_bjt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReminderAlert:
    dedup_key: str
    venue_id: str
    venue_name: str
    category: str
    rank_display: str
    track: str
    url: str
    alert_type: Literal["abstract_30d", "full_30d", "abstract_7d", "full_7d", "change"]
    priority: int  # 1 = highest (7d sprint / change), 2 = normal (30d)
    headline: str
    abstract_deadline_bjt: Optional[str] = None
    abstract_deadline_raw: Optional[str] = None
    full_deadline_bjt: Optional[str] = None
    full_deadline_raw: Optional[str] = None
    days_remaining: Optional[float] = None
    old_deadline_bjt: Optional[str] = None
    new_deadline_bjt: Optional[str] = None
    change_direction: str = ""  # "延期" or "提前"
    conference_date: str = ""
    place: str = ""
    source: str = ""
    extra_keys: list[str] = field(default_factory=list)

    def all_keys(self) -> list[str]:
        return [self.dedup_key, *self.extra_keys]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
