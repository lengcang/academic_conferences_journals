"""Open-source ntfy push notification adapter (Android native App + PC desktop/browser)."""

from __future__ import annotations

import os
from typing import Optional

import requests

from .base import BaseNotifier, NotifyResult


class NtfyNotifier(BaseNotifier):
    name = "ntfy"

    def __init__(self) -> None:
        self.server = os.getenv("NTFY_SERVER_URL", "https://ntfy.sh").rstrip("/")
        self.topic = os.getenv("NTFY_TOPIC", "").strip()
        self.token = os.getenv("NTFY_TOKEN", "").strip()

    def is_configured(self) -> bool:
        return bool(self.topic)

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        headers: dict[str, str] = {
            "Markdown": "yes",
            "Priority": "high" if "🚨" in title else "default",
            "Tags": "alarm_clock,books",
        }
        # ntfy supports UTF-8 titles via RFC 2047 or JSON publish endpoint;
        # using JSON publish to server root avoids ASCII header encoding limits for Chinese!
        payload: dict = {
            "topic": self.topic,
            "title": title[:120],
            "message": markdown_body,
            "markdown": True,
            "priority": 4 if "🚨" in title else 3,
            "tags": ["alarm_clock", "books"],
        }
        if url:
            payload["click"] = url

        req_headers = {"Content-Type": "application/json"}
        if self.token:
            req_headers["Authorization"] = f"Bearer {self.token}"

        resp = requests.post(self.server, json=payload, headers=req_headers, timeout=15)
        resp.raise_for_status()
        return NotifyResult(channel=self.name, success=True, message="ntfy 推送已发送")
