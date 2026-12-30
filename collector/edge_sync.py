"""Bi-directional sync client between GitHub Actions collector and EdgeOne Pages KV API."""

from __future__ import annotations

import logging
import os
from typing import Any, Optional

import requests

from .models import CustomVenueInput

logger = logging.getLogger(__name__)


class EdgeSyncClient:
    """Pulls user custom URLs / subscriptions from EdgeOne KV and pushes refreshed deadlines."""

    def __init__(self) -> None:
        self.base_url = os.getenv("EDGE_API_BASE_URL", "").rstrip("/")
        self.sync_secret = os.getenv("SYNC_SECRET", "").strip()

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.sync_secret)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.sync_secret}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def pull_remote_config(self) -> tuple[list[CustomVenueInput], dict[str, bool], dict[str, Any]]:
        """Fetch custom_venues, subscription overrides, and reminder policy stored in EdgeOne KV."""
        if not self.enabled:
            return [], {}, {}

        try:
            resp = requests.get(
                f"{self.base_url}/api/sync",
                headers=self._headers(),
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
            custom_list = [
                CustomVenueInput.from_dict(item)
                for item in (payload.get("custom_venues") or [])
                if isinstance(item, dict) and item.get("name") and item.get("url")
            ]
            sub_overrides = dict(payload.get("subscriptions") or {})
            policy_dict = dict(payload.get("policy") or {})
            logger.info(
                "Pulled from EdgeOne KV: %d custom venues, %d subscription overrides",
                len(custom_list),
                len(sub_overrides),
            )
            return custom_list, sub_overrides, policy_dict
        except Exception as exc:
            logger.warning("Failed to pull remote config from EdgeOne KV (%s); using local fallback.", exc)
            return [], {}, {}

    def push_synced_artifacts(
        self,
        deadlines_payload: dict[str, Any],
        health_payload: dict[str, Any],
        ics_content: str,
    ) -> bool:
        """Push freshly scraped deadlines.json, health.json, and deadlines.ics to EdgeOne KV."""
        if not self.enabled:
            return False

        try:
            resp = requests.post(
                f"{self.base_url}/api/sync",
                headers=self._headers(),
                json={
                    "deadlines": deadlines_payload,
                    "health": health_payload,
                    "ics": ics_content,
                },
                timeout=25,
            )
            resp.raise_for_status()
            logger.info("Successfully pushed synced data to EdgeOne KV.")
            return True
        except Exception as exc:
            logger.warning("Failed to push synced data to EdgeOne KV: %s", exc)
            return False
