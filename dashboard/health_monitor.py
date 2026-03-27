"""
Sinyal Kaynagi Saglik Izleme + Telegram Uyari
Bir kaynak coktugunde veya sinyal gelmediginde Telegram'dan bildirim atar.
Boylece hatali islemlerle para kaybetmeyi engeller.
"""
import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class SourceStatus:
    """Tek bir sinyal kaynaginin durumu."""

    def __init__(self, name: str, max_silence_minutes: int = 30):
        self.name = name
        self.max_silence_minutes = max_silence_minutes
        self.consecutive_failures = 0
        self.total_requests = 0
        self.total_failures = 0
        self.last_success_time: float = time.time()
        self.last_failure_time: float = 0
        self.last_signal_time: float = time.time()
        self.last_error_message: str = ""
        self.alert_sent_for_down: bool = False
        self.alert_sent_for_silence: bool = False

    def record_success(self):
        self.consecutive_failures = 0
        self.total_requests += 1
        self.last_success_time = time.time()
        self.alert_sent_for_down = False

    def record_signal(self):
        self.last_signal_time = time.time()
        self.alert_sent_for_silence = False

    def record_failure(self, error: str = ""):
        self.consecutive_failures += 1
        self.total_requests += 1
        self.total_failures += 1
        self.last_failure_time = time.time()
        self.last_error_message = error

    @property
    def is_down(self) -> bool:
        return self.consecutive_failures >= 5

    @property
    def is_degraded(self) -> bool:
        return 2 <= self.consecutive_failures < 5

    @property
    def is_silent(self) -> bool:
        """Son X dakikadir sinyal gelmedi mi?"""
        elapsed = (time.time() - self.last_signal_time) / 60
        return elapsed > self.max_silence_minutes

    @property
    def status(self) -> str:
        if self.is_down:
            return "down"
        if self.is_degraded:
            return "degraded"
        if self.is_silent:
            return "silent"
        return "healthy"

    @property
    def failure_rate(self) -> float:
        if self.total_requests == 0:
            return 0
        return self.total_failures / self.total_requests

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "consecutive_failures": self.consecutive_failures,
            "failure_rate": round(self.failure_rate * 100, 1),
            "last_success": self.last_success_time,
            "last_signal": self.last_signal_time,
            "minutes_since_signal": round((time.time() - self.last_signal_time) / 60, 1),
            "last_error": self.last_error_message[:100],
        }


class HealthMonitor:
    """
    Tum sinyal kaynaklarini izler.
    Sorun tespit ederse Telegram'dan bildirim atar.
    """

    def __init__(self, telegram_alert=None):
        self.telegram = telegram_alert

        # Sinyal kaynaklari
        self.sources = {
            "twitter": SourceStatus("Twitter", max_silence_minutes=30),
            "geopolitical": SourceStatus("Jeopolitik Haber", max_silence_minutes=60),
            "capitol_trades": SourceStatus("Capitol Trades", max_silence_minutes=120),
            "financial_data": SourceStatus("Finansal Veri", max_silence_minutes=60),
            "cross_sentiment": SourceStatus("Sentiment", max_silence_minutes=120),
        }

        # Bot durumu
        self.bot_halted = False
        self.bot_halted_alerted = False
        self.drawdown_alerted = False
        self.last_check = time.time()

    def record_success(self, source: str):
        if source in self.sources:
            self.sources[source].record_success()

    def record_signal(self, source: str):
        if source in self.sources:
            self.sources[source].record_signal()

    def record_failure(self, source: str, error: str = ""):
        if source in self.sources:
            self.sources[source].record_failure(error)
            # Dashboard hata loguna da ekle
            from dashboard.server import log_error
            log_error(source, error, "error" if self.sources[source].is_down else "warning")

    async def check_and_alert(self, bot=None):
        """
        Tum kaynaklari kontrol et, sorun varsa Telegram'dan bildir.
        Her 60 saniyede bir cagirilmali.
        """
        if not self.telegram:
            return

        for name, source in self.sources.items():
            # Kaynak coktu
            if source.is_down and not source.alert_sent_for_down:
                await self.telegram.send(
                    f"🚨 <b>SINYAL KAYNAGI COKTU!</b>\n"
                    f"Kaynak: <b>{source.name}</b>\n"
                    f"Ard ard {source.consecutive_failures} hata!\n"
                    f"Son hata: {source.last_error_message[:100]}\n\n"
                    f"⚠️ Bu kaynaktan sinyal gelmiyor!\n"
                    f"Hatali islem riski var — kontrol et!"
                )
                source.alert_sent_for_down = True
                logger.error(f"ALERT: {source.name} is DOWN ({source.consecutive_failures} failures)")

            # Uzun suredir sinyal yok
            if source.is_silent and not source.alert_sent_for_silence:
                minutes = (time.time() - source.last_signal_time) / 60
                await self.telegram.send(
                    f"⚠️ <b>SINYAL SESSIZLIGI</b>\n"
                    f"Kaynak: <b>{source.name}</b>\n"
                    f"{minutes:.0f} dakikadir sinyal yok!\n"
                    f"Baglanti kopmus olabilir."
                )
                source.alert_sent_for_silence = True

        # Bot halted
        if bot and hasattr(bot, "_halted") and bot._halted:
            if not self.bot_halted_alerted:
                daily_loss = getattr(bot, "_daily_loss", 0)
                await self.telegram.send(
                    f"🛑 <b>BOT DURDU!</b>\n"
                    f"Gunluk kayip limiti asildi: ${daily_loss:.2f}\n"
                    f"Yeni trade acilmiyor!\n"
                    f"Yarin otomatik devam edecek."
                )
                self.bot_halted_alerted = True
        else:
            self.bot_halted_alerted = False

        # Drawdown uyarisi
        if bot and hasattr(bot, "drawdown"):
            dd_pct = bot.drawdown.drawdown_pct * 100
            if dd_pct >= 15 and not self.drawdown_alerted:
                await self.telegram.send(
                    f"📉 <b>YUKSEK DRAWDOWN!</b>\n"
                    f"Drawdown: %{dd_pct:.1f}\n"
                    f"Recovery mode: {'AKTIF' if bot.drawdown.in_recovery else 'KAPALI'}\n"
                    f"Pozisyon boyutlari kucultuldu."
                )
                self.drawdown_alerted = True
            elif dd_pct < 5:
                self.drawdown_alerted = False

    def get_report(self) -> dict:
        """Dashboard icin saglik raporu."""
        sources = {}
        overall = "healthy"
        for name, source in self.sources.items():
            sources[name] = source.to_dict()
            if source.is_down:
                overall = "critical"
            elif source.is_degraded and overall != "critical":
                overall = "degraded"
            elif source.is_silent and overall == "healthy":
                overall = "warning"

        return {
            "sources": sources,
            "overall": overall,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def monitoring_loop(self, bot=None, interval: int = 60):
        """Surekli izleme dongusu. main.py'den cagirilir."""
        while True:
            try:
                await self.check_and_alert(bot)
            except Exception as e:
                logger.error(f"Health monitor error: {e}")
            await asyncio.sleep(interval)
