"""
TradingAgents Debate Engine
Bull vs Bear AI agents debate before each trade decision.
A Judge agent makes the final call based on the debate.
Inspired by TradingAgents (40K star) multi-agent architecture.
"""
import json
import logging
from dataclasses import dataclass
from typing import Optional

from openai import OpenAI

logger = logging.getLogger(__name__)


@dataclass
class DebateResult:
    """Result of a bull/bear debate."""
    final_verdict: str      # "strong_buy", "buy", "hold", "sell", "strong_sell"
    confidence: float       # 0.0 to 1.0
    bull_argument: str
    bear_argument: str
    judge_reasoning: str
    risk_assessment: str    # "aggressive", "moderate", "conservative"
    suggested_size_mult: float  # 0.0 to 1.5 position size multiplier


BULL_SYSTEM = """You are a BULLISH prediction market analyst. Your job is to argue
WHY this trade should be taken and WHY the market is likely to move in the signal's
direction. Be specific, cite data points, and make a compelling case.

Consider: historical precedent, momentum, information advantage, market inefficiency,
timing, and catalysts that support the trade.

Keep your argument to 3-5 concise bullet points."""

BEAR_SYSTEM = """You are a BEARISH/SKEPTICAL prediction market analyst. Your job is to
argue AGAINST taking this trade. Find weaknesses, risks, and reasons the signal might
be wrong. Be specific and challenge every assumption.

Consider: priced-in information, contrary evidence, timing risks, liquidity concerns,
base rates, and historical failure modes of similar signals.

Keep your argument to 3-5 concise bullet points."""

JUDGE_SYSTEM = """You are an experienced prediction market JUDGE evaluating a bull/bear
debate about a potential trade. You must decide whether to proceed.

Evaluate:
1. Which side has stronger evidence?
2. Is the edge large enough to overcome transaction costs and uncertainty?
3. What position size is appropriate given the risk?

Respond in this exact JSON format:
{
    "verdict": "<strong_buy|buy|hold|sell|strong_sell>",
    "confidence": <float 0.0 to 1.0>,
    "reasoning": "<2-3 sentences explaining your decision>",
    "risk_assessment": "<aggressive|moderate|conservative>",
    "size_multiplier": <float 0.0 to 1.5>
}"""


class DebateEngine:
    """Runs bull/bear debates before trade decisions."""

    def __init__(self, model: str = "gpt-4o-mini", api_key: Optional[str] = None):
        self.client = OpenAI(api_key=api_key) if api_key else OpenAI()
        self.model = model

    def debate(
        self,
        market_question: str,
        market_price: float,
        signal_direction: str,
        signal_score: float,
        signal_sources: str,
        signal_reasoning: str,
        current_context: str = "",
    ) -> DebateResult:
        """Run a full bull/bear/judge debate."""

        trade_context = (
            f"Market: {market_question}\n"
            f"Current Price: ${market_price:.3f}\n"
            f"Signal: {signal_direction.upper()} (score: {signal_score:.2f})\n"
            f"Sources: {signal_sources}\n"
            f"Reasoning: {signal_reasoning}\n"
        )
        if current_context:
            trade_context += f"World Context: {current_context}\n"

        # Round 1: Bull argues
        bull_arg = self._get_argument(BULL_SYSTEM, trade_context)

        # Round 2: Bear responds (sees bull's argument)
        bear_context = f"{trade_context}\n\nBull's argument:\n{bull_arg}"
        bear_arg = self._get_argument(BEAR_SYSTEM, bear_context)

        # Round 3: Bull rebuts (sees bear's argument)
        rebuttal_context = f"{trade_context}\n\nBear's counter:\n{bear_arg}"
        bull_rebuttal = self._get_argument(BULL_SYSTEM, rebuttal_context)

        # Judge evaluates full debate
        judge_context = (
            f"{trade_context}\n\n"
            f"=== BULL CASE ===\n{bull_arg}\n\n"
            f"=== BEAR CASE ===\n{bear_arg}\n\n"
            f"=== BULL REBUTTAL ===\n{bull_rebuttal}"
        )
        verdict = self._get_verdict(judge_context)

        return DebateResult(
            final_verdict=verdict.get("verdict", "hold"),
            confidence=max(0.0, min(1.0, float(verdict.get("confidence", 0.5)))),
            bull_argument=f"{bull_arg}\n\nRebuttal: {bull_rebuttal}",
            bear_argument=bear_arg,
            judge_reasoning=verdict.get("reasoning", ""),
            risk_assessment=verdict.get("risk_assessment", "moderate"),
            suggested_size_mult=max(0.0, min(1.5, float(verdict.get("size_multiplier", 1.0)))),
        )

    def quick_check(
        self,
        market_question: str,
        signal_direction: str,
        signal_score: float,
    ) -> tuple[bool, float]:
        """Quick yes/no check without full debate. For low-confidence signals.

        Returns: (should_trade: bool, size_multiplier: float)
        """
        prompt = (
            f"Should I {signal_direction} on '{market_question}' "
            f"(signal score: {signal_score:.2f})? "
            f"Reply with JSON: {{\"trade\": true/false, \"size\": 0.0-1.0, \"reason\": \"...\"}}"
        )
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a cautious prediction market trader. Be brief."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=150,
            )
            result = json.loads(response.choices[0].message.content)
            return result.get("trade", False), max(0.0, min(1.0, float(result.get("size", 0.5))))
        except Exception as e:
            logger.warning(f"Quick check failed: {e}")
            return False, 0.0  # Default: do NOT trade on failure

    def _get_argument(self, system_prompt: str, context: str) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": context},
                ],
                temperature=0.3,
                max_tokens=400,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Debate argument failed: {e}")
            return "Unable to generate argument."

    def _get_verdict(self, debate_transcript: str) -> dict:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": JUDGE_SYSTEM},
                    {"role": "user", "content": debate_transcript},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=300,
            )
            result = json.loads(response.choices[0].message.content)
            # Validate
            valid_verdicts = ("strong_buy", "buy", "hold", "sell", "strong_sell")
            if result.get("verdict") not in valid_verdicts:
                result["verdict"] = "hold"
            return result
        except Exception as e:
            logger.error(f"Judge verdict failed: {e}")
            return {"verdict": "hold", "confidence": 0.3, "reasoning": "Judge unavailable", "risk_assessment": "conservative", "size_multiplier": 0.5}
