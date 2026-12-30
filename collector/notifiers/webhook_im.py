"""Webhook robot adapters for Feishu, DingTalk, and WeCom (PC + Android native alerts)."""

from __future__ import annotations

import os
from typing import Optional

import requests

from .base import BaseNotifier, NotifyResult


class FeishuNotifier(BaseNotifier):
    name = "feishu"

    def __init__(self) -> None:
        self.webhook = os.getenv("FEISHU_WEBHOOK_URL", "").strip()

    def is_configured(self) -> bool:
        return bool(self.webhook)

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        elements: list[dict] = [{"tag": "markdown", "content": markdown_body}]
        if url:
            elements.append(
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "打开截稿看板 / 官网"},
                            "type": "primary",
                            "url": url,
                        }
                    ],
                }
            )
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": title[:100]},
                    "template": "red" if "🚨" in title else "blue",
                },
                "elements": elements,
            },
        }
        resp = requests.post(self.webhook, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("code", data.get("StatusCode", -1)) == 0
        return NotifyResult(channel=self.name, success=ok, message=str(data.get("msg", "ok")))


class DingTalkNotifier(BaseNotifier):
    name = "dingtalk"

    def __init__(self) -> None:
        self.webhook = os.getenv("DINGTALK_WEBHOOK_URL", "").strip()

    def is_configured(self) -> bool:
        return bool(self.webhook)

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title[:100], "text": markdown_body},
        }
        resp = requests.post(self.webhook, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("errcode") == 0
        return NotifyResult(channel=self.name, success=ok, message=str(data.get("errmsg", "ok")))


class WeComNotifier(BaseNotifier):
    name = "wecom"

    def __init__(self) -> None:
        self.webhook = os.getenv("WECOM_WEBHOOK_URL", "").strip()

    def is_configured(self) -> bool:
        return bool(self.webhook)

    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        payload = {
            "msgtype": "markdown",
            "markdown": {"content": markdown_body[:4000]},
        }
        resp = requests.post(self.webhook, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("errcode") == 0
        return NotifyResult(channel=self.name, success=ok, message=str(data.get("errmsg", "ok")))
