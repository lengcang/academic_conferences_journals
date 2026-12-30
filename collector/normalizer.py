"""Multi-source deduplication, priority merging, rank enrichment, and sorting."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from .models import VenueItem
from .timezone_utils import now_bjt, parse_iso_bjt

# Higher number wins during merge for the same normalized venue key
SOURCE_PRIORITY: dict[str, int] = {
    "preset": 10,
    "wikicfp": 20,
    "industry_testing": 30,
    "journals_publisher": 40,
    "domestic_cn": 45,
    "ccfddl": 50,
    "se-deadlines": 60,
    "researchr": 75,
    "custom_url": 100,
}


def _merge_key(v: VenueItem) -> str:
    """Build canonical deduplication key across multiple upstream sources."""
    if v.is_custom or v.is_rolling or v.category == "intl_journal_si":
        return v.id
    return f"{v.slug}-{v.year or 'tbd'}-{v.track.lower()}-{v.cycle.lower()}"


def _merge_pair(base: VenueItem, incoming: VenueItem) -> VenueItem:
    """Merge two VenueItems representing the same event, keeping higher-priority fields."""
    p_base = SOURCE_PRIORITY.get(base.source, 10)
    p_inc = SOURCE_PRIORITY.get(incoming.source, 10)

    primary, secondary = (incoming, base) if p_inc >= p_base else (base, incoming)
    merged = VenueItem.from_dict(primary.to_dict())

    # Preserve non-empty rank metadata from both (e.g., CCF rank from ccfddl + track from se-deadlines)
    combined_rank = dict(secondary.rank)
    combined_rank.update({k: val for k, val in primary.rank.items() if val})
    merged.rank = combined_rank

    # Preserve sub_fields union
    merged.sub_fields = list(dict.fromkeys([*primary.sub_fields, *secondary.sub_fields]))

    # Fill missing deadlines from secondary if primary was TBD / incomplete
    if not merged.abstract_deadline_bjt and secondary.abstract_deadline_bjt:
        merged.abstract_deadline_bjt = secondary.abstract_deadline_bjt
        merged.abstract_deadline_raw = secondary.abstract_deadline_raw
    if not merged.full_deadline_bjt and secondary.full_deadline_bjt:
        merged.full_deadline_bjt = secondary.full_deadline_bjt
        merged.full_deadline_raw = secondary.full_deadline_raw

    merged.deadline_tbd = not merged.is_rolling and not merged.abstract_deadline_bjt and not merged.full_deadline_bjt

    if not merged.url and secondary.url:
        merged.url = secondary.url
    if not merged.full_name or merged.full_name == merged.name:
        merged.full_name = secondary.full_name or merged.full_name
    if not merged.conference_date and secondary.conference_date:
        merged.conference_date = secondary.conference_date
    if not merged.place and secondary.place:
        merged.place = secondary.place
    if not merged.estimated_month and secondary.estimated_month:
        merged.estimated_month = secondary.estimated_month

    merged.default_subscribed = primary.default_subscribed or secondary.default_subscribed
    return merged


def normalize_and_merge(
    venue_groups: list[list[VenueItem]],
    preset_rank_lookup: Optional[dict[str, dict]] = None,
    current_bjt: Optional[datetime] = None,
) -> list[VenueItem]:
    """Deduplicate, merge by source priority, enrich rank/sub_fields, and sort cleanly."""
    now = current_bjt or now_bjt()
    rank_lookup = preset_rank_lookup or {}
    merged_map: dict[str, VenueItem] = {}

    for group in venue_groups:
        for item in group:
            # Enrich rank / sub_fields from curated preset metadata by slug
            if item.slug in rank_lookup:
                meta = rank_lookup[item.slug]
                for rk, rv in (meta.get("rank") or {}).items():
                    item.rank.setdefault(rk, rv)
                for sf in meta.get("sub_fields") or []:
                    if sf not in item.sub_fields:
                        item.sub_fields.append(sf)
                if meta.get("default_subscribed") is True:
                    item.default_subscribed = True
                if not item.estimated_month and meta.get("estimated_month"):
                    item.estimated_month = meta["estimated_month"]

            key = _merge_key(item)
            if key in merged_map:
                merged_map[key] = _merge_pair(merged_map[key], item)
            else:
                merged_map[key] = item

    result = list(merged_map.values())

    def sort_key(v: VenueItem) -> tuple:
        if v.is_rolling:
            return (3, 9999999999.0, v.name)
        dl = parse_iso_bjt(v.primary_deadline_bjt)
        if dl is None:
            return (2, 9999999999.0, v.name)
        delta = (dl - now).total_seconds()
        if delta >= 0:
            # Upcoming: soonest first
            return (0, delta, v.name)
        # Past deadlines: most recently expired first
        return (1, -delta, v.name)

    result.sort(key=sort_key)
    return result
