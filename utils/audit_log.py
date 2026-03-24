"""
Audit Log
Records every trade decision with full context for post-hoc analysis.
Answers: "Why was this trade opened/closed?"
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


class AuditLog:
    """JSON-lines audit log for all trade decisions."""

    def __init__(self, log_path: str = "./audit_log.jsonl"):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log_entry(
        self,
        action: str,
        market_question: str = "",
        market_id: str = "",
        side: str = "",
        price: float = 0.0,
        amount: float = 0.0,
        signals: list = None,
        combined_score: float = 0.0,
        confidence: float = 0.0,
        kelly_pct: float = 0.0,
        regime: str = "",
        in_recovery: bool = False,
        debate_verdict: str = "",
        ensemble_prob: float = 0.0,
        pnl: float = 0.0,
        pnl_pct: float = 0.0,
        close_reason: str = "",
        extra: dict = None,
    ):
        """Write a single audit log entry."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "market_question": market_question,
            "market_id": market_id,
            "side": side,
            "price": price,
            "amount": amount,
            "combined_score": combined_score,
            "confidence": confidence,
            "kelly_pct": kelly_pct,
            "regime": regime,
            "in_recovery": in_recovery,
        }

        if signals:
            entry["signals"] = [
                {
                    "source": s.source if hasattr(s, "source") else str(s),
                    "direction": s.direction if hasattr(s, "direction") else "",
                    "strength": s.strength if hasattr(s, "strength") else 0,
                    "reasoning": s.reasoning[:200] if hasattr(s, "reasoning") else "",
                }
                for s in signals[:10]
            ]

        if debate_verdict:
            entry["debate_verdict"] = debate_verdict
        if ensemble_prob > 0:
            entry["ensemble_probability"] = ensemble_prob
        if pnl != 0:
            entry["pnl"] = pnl
            entry["pnl_pct"] = pnl_pct
        if close_reason:
            entry["close_reason"] = close_reason
        if extra:
            entry["extra"] = extra

        try:
            with open(self.log_path, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.error(f"Audit log write failed: {e}")

    def log_trade_open(self, **kwargs):
        self.log_entry(action="TRADE_OPEN", **kwargs)

    def log_trade_close(self, **kwargs):
        self.log_entry(action="TRADE_CLOSE", **kwargs)

    def log_signal_rejected(self, **kwargs):
        self.log_entry(action="SIGNAL_REJECTED", **kwargs)

    def log_debate(self, **kwargs):
        self.log_entry(action="DEBATE", **kwargs)

    def read_recent(self, n: int = 50) -> list[dict]:
        """Read last N entries."""
        if not self.log_path.exists():
            return []
        try:
            with open(self.log_path, "r") as f:
                lines = f.readlines()
            return [json.loads(line) for line in lines[-n:]]
        except Exception:
            return []
