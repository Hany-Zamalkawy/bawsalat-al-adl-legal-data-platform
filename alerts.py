"""Pipeline notification module supporting Telegram and Slack webhooks via httpx."""

from __future__ import annotations

import logging
import os
from html import escape

import httpx

logger = logging.getLogger("alerts")


class AlertManager:
    """Send pipeline run notifications to Telegram and/or Slack when configured."""

    def __init__(
        self,
        telegram_token: str | None = None,
        telegram_chat_id: str | None = None,
        slack_webhook_url: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.telegram_token = (
            telegram_token if telegram_token is not None else os.getenv("TELEGRAM_BOT_TOKEN")
        )
        self.telegram_chat_id = (
            telegram_chat_id if telegram_chat_id is not None else os.getenv("TELEGRAM_CHAT_ID")
        )
        self.slack_webhook_url = (
            slack_webhook_url if slack_webhook_url is not None else os.getenv("SLACK_WEBHOOK_URL")
        )
        self.timeout = timeout

    def send_telegram(self, message: str) -> bool:
        if not self.telegram_token or not self.telegram_chat_id:
            logger.debug("Telegram credentials not configured; skipping notification.")
            return False

        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = {
            "chat_id": self.telegram_chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            response = httpx.post(url, json=payload, timeout=self.timeout)
            if response.status_code == 200:
                logger.info("Telegram notification sent.")
                return True
            logger.warning(
                "Telegram alert failed (%d): %s",
                response.status_code,
                response.text,
            )
            return False
        except httpx.HTTPError as exc:
            logger.warning("Telegram notification error: %s", exc)
            return False

    def send_slack(self, message: str) -> bool:
        if not self.slack_webhook_url:
            logger.debug("Slack webhook not configured; skipping notification.")
            return False

        try:
            response = httpx.post(
                self.slack_webhook_url,
                json={"text": message},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                logger.info("Slack notification sent.")
                return True
            logger.warning(
                "Slack alert failed (%d): %s",
                response.status_code,
                response.text,
            )
            return False
        except httpx.HTTPError as exc:
            logger.warning("Slack notification error: %s", exc)
            return False

    def notify_success(
        self,
        processed_count: int,
        synced_count: int,
        runtime_sec: float,
        rejected_count: int = 0,
    ) -> None:
        telegram_message = (
            "<b>Egyptian Legal Pipeline — Completed</b>\n"
            f"• <b>Laws Processed:</b> {processed_count}\n"
            f"• <b>Records Rejected:</b> {rejected_count}\n"
            f"• <b>Files Synced to Drive:</b> {synced_count}\n"
            f"• <b>Execution Time:</b> {runtime_sec:.1f}s"
        )
        slack_message = (
            "Egyptian Legal Pipeline — completed\n"
            f"Laws processed: {processed_count}\n"
            f"Records rejected: {rejected_count}\n"
            f"Files synced to Drive: {synced_count}\n"
            f"Execution time: {runtime_sec:.1f}s"
        )
        logger.info("Pipeline summary: %s", slack_message.replace("\n", " | "))
        self.send_telegram(telegram_message)
        self.send_slack(slack_message)

    def notify_failure(
        self,
        error_message: str,
        stage: str = "Pipeline Execution",
    ) -> None:
        safe_stage = escape(stage)
        safe_error = escape(error_message)
        telegram_message = (
            "<b>Egyptian Legal Pipeline — Failure</b>\n"
            f"• <b>Stage:</b> {safe_stage}\n"
            f"• <b>Error:</b> <code>{safe_error}</code>\n"
            "• <b>Action:</b> Review pipeline logs."
        )
        slack_message = (
            "Egyptian Legal Pipeline — failed\n"
            f"Stage: {stage}\n"
            f"Error: {error_message}\n"
            "Action: Review pipeline logs."
        )
        logger.error("Pipeline failed at %s: %s", stage, error_message)
        self.send_telegram(telegram_message)
        self.send_slack(slack_message)


def send_alert(message: str) -> None:
    """Send an ad-hoc plain alert through configured notification channels."""
    alerter = AlertManager()
    alerter.send_telegram(escape(message))
    alerter.send_slack(message)
