"""Base notifier interface and multi-channel dispatcher."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class NotifyResult:
    channel: str
    success: bool
    message: str


class BaseNotifier(ABC):
    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required credentials/URLs exist in environment."""

    @abstractmethod
    def send(self, title: str, markdown_body: str, url: Optional[str] = None) -> NotifyResult:
        """Deliver a notification with title, markdown body, and optional click URL."""


def build_active_notifiers() -> list[BaseNotifier]:
    """Instantiate all configured non-email notification channels from env vars."""
    from .ntfy import NtfyNotifier
    from .pushplus import PushPlusNotifier
    from .webhook_im import DingTalkNotifier, FeishuNotifier, WeComNotifier
    from .wxpusher import WxPusherNotifier

    candidates: list[BaseNotifier] = [
        WxPusherNotifier(),
        PushPlusNotifier(),
        FeishuNotifier(),
        DingTalkNotifier(),
        WeComNotifier(),
        NtfyNotifier(),
    ]
    return [n for n in candidates if n.is_configured()]


def dispatch_notifications(
    title: str,
    markdown_body: str,
    url: Optional[str] = None,
    dry_run: bool = False,
) -> list[NotifyResult]:
    """Send a notification across all configured channels."""
    notifiers = build_active_notifiers()
    if dry_run:
        logger.info("[DRY-RUN] Would send notification:\nTitle: %s\n%s", title, markdown_body)
        return [
            NotifyResult(
                channel="dry-run",
                success=True,
                message=f"演练模式未实际发送（当前已配置 {len(notifiers)} 个外部渠道）",
            )
        ]

    if not notifiers:
        logger.warning("No notification channels configured. Set WXPUSHER_* / FEISHU_* / NTFY_* env vars.")
        return [
            NotifyResult(
                channel="none",
                success=False,
                message="尚未配置任何推送渠道环境变量（请参考 DEPLOY_GUIDE.md 配置 WxPusher 或其他渠道）",
            )
        ]

    results: list[NotifyResult] = []
    for notifier in notifiers:
        try:
            res = notifier.send(title, markdown_body, url=url)
            results.append(res)
            logger.info("Notifier [%s] -> success=%s: %s", notifier.name, res.success, res.message)
        except Exception as exc:
            logger.exception("Notifier [%s] raised unexpected error", notifier.name)
            results.append(NotifyResult(channel=notifier.name, success=False, message=str(exc)))
    return results
