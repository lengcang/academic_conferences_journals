"""Pluggable non-email push notification adapters (PC + Android native alerts)."""

from .base import BaseNotifier, NotifyResult, dispatch_notifications

__all__ = ["BaseNotifier", "NotifyResult", "dispatch_notifications"]
