"""WxPusher native WeChat notification adapter (PC + Android instant popup, free 500/day)."""

from __future__ import annotations

import os
from typing import Optional

import requests

from .base import BaseNotifier, NotifyResult

WXPUSHER_APP_API = "https://wxpusher.zjiecode.com/api/send/message"
WXPUSHER_SPT_API = "https://wxpusher.zjiecode.com/api/send/message/simple-push"


def _split_csv(val: str) -> list[str]:
    return [x.strip() for x in val.replace(";", ",").split(",") if x.strip()]


class WxPusherNotifier(BaseNotifier):
    name = "wxpusher"

    def __init__(self) -> None:
        self.app_token = os.getenv("WXPUSHER_APP_TOKEN", "").strip()
        self.uids = _split_csv(os.getenv("WXPUSHER_UIDS", ""))
        self.topic_ids = [
            int(t) for t in _split_csv(os.getenv("WXPUSHER_TOPIC_IDS", "")) if t.isdigit()
        ]
        # Simple Push Token (SPT) mode: single-step zero-app setup
        self.spts = _split_csv(os.getenv("WXPUSHER_SPTS", "") or os.getenv("WXPUSHER_SPT", ""))

    def is_configured(self) -> bool:
        has_app = bool(self.app_token and (self.uids or self.topic_ids))
        has_spt = bool(self.spts)
        return has_app or has_spt

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        summary = title[:95]
        # Prefer standard App + Topic/UID mode when configured (best for multi-person team)
        if self.app_token and (self.uids or self.topic_ids):
            payload: dict = {
                "appToken": self.app_token,
                "content": markdown_body,
                "summary": summary,
                "contentType": 3,  # 3 = Markdown
            }
            if self.topic_ids:
                payload["topicIds"] = self.topic_ids
            if self.uids:
                payload["uids"] = self.uids
            if url:
                payload["url"] = url

            resp = requests.post(WXPUSHER_APP_API, json=payload, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            ok = data.get("code") == 1000 or data.get("success") is True
            return NotifyResult(
                channel=self.name,
                success=ok,
                message=str(data.get("msg", "ok" if ok else "failed")),
            )

        # Fallback: Simple Push Token (SPT) mode
        payload = {
            "content": markdown_body,
            "summary": summary,
            "contentType": 3,
            "sptList": self.spts,
        }
        if url:
            payload["url"] = url
        resp = requests.post(WXPUSHER_SPT_API, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("code") == 1000 or data.get("success") is True
        return NotifyResult(
            channel=f"{self.name}_spt",
            success=ok,
            message=str(data.get("msg", "ok" if ok else "failed")),
        )
