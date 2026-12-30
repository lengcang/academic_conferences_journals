"""PushPlus WeChat push notification adapter."""

from __future__ import annotations

import os
from typing import Optional

import requests

from .base import BaseNotifier, NotifyResult

PUSHPLUS_API = "https://www.pushplus.plus/send"


class PushPlusNotifier(BaseNotifier):
    name = "pushplus"

    def __init__(self) -> None:
        self.token = os.getenv("PUSHPLUS_TOKEN", "").strip()
        self.topic = os.getenv("PUSHPLUS_TOPIC", "").strip()

    def is_configured(self) -> bool:
        return bool(self.token)

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        payload: dict = {
            "token": self.token,
            "title": title[:100],
            "content": markdown_body,
            "template": "markdown",
        }
        if self.topic:
            payload["topic"] = self.topic
        resp = requests.post(PUSHPLUS_API, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("code") == 200
        return NotifyResult(
            channel=self.name,
            success=ok,
            message=str(data.get("msg", "ok" if ok else "failed")),
        )
