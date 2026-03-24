"""
Telegram Alert Module
Sends real-time notifications for trades, P&L, halts, and daily summaries.

Setup:
1. Talk to @BotFather on Telegram, create a bot, get the token
2. Talk to @userinfobot to get your chat_id
3. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env
"""
import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


class TelegramAlert:
    """Sends trading alerts via Telegram bot."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ):
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self._enabled = bool(self.bot_token and self.chat_id)

        if not self._enabled:
            logger.warning("Telegram alerts disabled: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def send(self, message: str, silent: bool = False):
        """Send a message to Telegram."""
        if not self._enabled:
            return

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self.base_url}/sendMessage",
                    json={
                        "chat_id": self.chat_id,
                        "text": message,
                        "parse_mode": "HTML",
                        "disable_notification": silent,
                    },
                )
                if resp.status_code != 200:
                    logger.warning(f"Telegram send failed: {resp.status_code}")
        except Exception as e:
            logger.warning(f"Telegram error: {e}")

    # === Trade Alerts ===

    async def trade_opened(
        self,
        side: str,
        question: str,
        price: float,
        amount: float,
        signal_sources: str,
        reasoning: str,
    ):
        """Alert when a new position is opened."""
        emoji = "🟢" if side == "YES" else "🔴"
        msg = (
            f"{emoji} <b>NEW TRADE</b>\n"
            f"<b>{side}</b> | {question[:80]}\n"
            f"Price: ${price:.3f} | Size: ${amount:.2f}\n"
            f"Signals: {signal_sources}\n"
            f"<i>{reasoning[:150]}</i>"
        )
        await self.send(msg)

    async def trade_closed(
        self,
        side: str,
        question: str,
        pnl: float,
        pnl_pct: float,
        reason: str,
    ):
        """Alert when a position is closed."""
        emoji = "💰" if pnl >= 0 else "💸"
        color = "+" if pnl >= 0 else ""
        msg = (
            f"{emoji} <b>TRADE CLOSED</b> ({reason})\n"
            f"{side} | {question[:80]}\n"
            f"P&L: <b>{color}${pnl:.2f} ({color}{pnl_pct:.1f}%)</b>"
        )
        await self.send(msg)

    # === Risk Alerts ===

    async def daily_loss_halt(self, daily_loss: float, limit: float):
        """Alert when daily loss limit is hit."""
        msg = (
            f"🚨 <b>TRADING HALTED</b>\n"
            f"Daily loss: ${daily_loss:.2f} >= limit ${limit:.2f}\n"
            f"No new trades until tomorrow."
        )
        await self.send(msg)

    async def drawdown_alert(self, drawdown_pct: float, mode: str):
        """Alert when entering/exiting drawdown recovery."""
        if mode == "enter":
            msg = (
                f"⚠️ <b>DRAWDOWN RECOVERY MODE</b>\n"
                f"Drawdown: {drawdown_pct:.1f}%\n"
                f"Position sizes reduced."
            )
        else:
            msg = f"✅ <b>Recovery complete</b> — back to normal sizing"
        await self.send(msg)

    async def source_down(self, source_name: str):
        """Alert when a data source goes down."""
        msg = (
            f"⚠️ <b>DATA SOURCE DOWN</b>\n"
            f"Source: {source_name}\n"
            f"5 consecutive failures. Signals from this source paused."
        )
        await self.send(msg)

    async def slippage_rejected(self, market: str, slippage_pct: float):
        """Alert when a trade is rejected due to high slippage."""
        msg = (
            f"🔶 <b>TRADE REJECTED</b> (slippage)\n"
            f"Market: {market[:60]}\n"
            f"Slippage: {slippage_pct:.1f}% > max 3%"
        )
        await self.send(msg, silent=True)

    # === Daily Summary ===

    async def daily_summary(
        self,
        balance: float,
        total_value: float,
        daily_pnl: float,
        open_positions: int,
        win_rate: float,
        total_pnl: float,
        total_pnl_pct: float,
        regime: str,
        in_recovery: bool,
    ):
        """Send daily performance summary."""
        pnl_emoji = "📈" if daily_pnl >= 0 else "📉"
        recovery_str = " | ⚠️ RECOVERY MODE" if in_recovery else ""
        c = "+" if daily_pnl >= 0 else ""
        tc = "+" if total_pnl >= 0 else ""

        msg = (
            f"📊 <b>DAILY SUMMARY</b>\n"
            f"{'─' * 30}\n"
            f"Balance: ${balance:,.2f}\n"
            f"Portfolio: ${total_value:,.2f}\n"
            f"{pnl_emoji} Today: <b>{c}${daily_pnl:.2f}</b>\n"
            f"Total P&L: <b>{tc}${total_pnl:.2f} ({tc}{total_pnl_pct:.1f}%)</b>\n"
            f"Win Rate: {win_rate:.1f}%\n"
            f"Open Positions: {open_positions}\n"
            f"Regime: {regime}{recovery_str}"
        )
        await self.send(msg)

    # === Position Update ===

    async def pyramid_alert(self, question: str, add_amount: float, total_pnl_pct: float):
        """Alert when adding to a winning position."""
        msg = (
            f"📐 <b>PYRAMID</b>\n"
            f"{question[:60]}\n"
            f"Added: ${add_amount:.2f} (position +{total_pnl_pct:.1f}%)"
        )
        await self.send(msg, silent=True)

    async def signal_reversal(self, question: str, old_side: str, reason: str):
        """Alert on signal reversal exit."""
        msg = (
            f"🔄 <b>SIGNAL REVERSAL EXIT</b>\n"
            f"Was: {old_side} | {question[:60]}\n"
            f"<i>{reason[:150]}</i>"
        )
        await self.send(msg)

    # === Bot Status ===

    async def bot_started(self, mode: str, balance: float):
        """Alert when bot starts."""
        msg = (
            f"🤖 <b>POLYTRADER STARTED</b>\n"
            f"Mode: {mode}\n"
            f"Balance: ${balance:,.2f}\n"
            f"Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
        )
        await self.send(msg)

    async def bot_stopped(self, balance: float, total_pnl: float):
        """Alert when bot stops."""
        c = "+" if total_pnl >= 0 else ""
        msg = (
            f"🛑 <b>POLYTRADER STOPPED</b>\n"
            f"Balance: ${balance:,.2f}\n"
            f"Total P&L: {c}${total_pnl:.2f}"
        )
        await self.send(msg)
