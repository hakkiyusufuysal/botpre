"""
LLM Ensemble Forecaster
Uses multiple LLM models to estimate probability, then averages.
Based on "Wisdom of the Silicon Crowd" (Science Advances) finding that
LLM ensembles rival human crowd accuracy.
"""
import asyncio
import json
import logging
import statistics as stats_module
from dataclasses import dataclass, field
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class ModelForecast:
    model: str
    probability: float  # 0.0 to 1.0
    confidence: float
    reasoning: str


@dataclass
class EnsembleForecast:
    question: str
    market_price: float
    ensemble_probability: float  # Median of all models
    spread: float               # Std dev across models (disagreement)
    edge: float                 # ensemble_prob - market_price
    models_agree: bool          # All models on same side of 0.5
    forecasts: list[ModelForecast] = field(default_factory=list)

    @property
    def has_edge(self) -> bool:
        """Meaningful edge exists if > 5% and models agree."""
        return abs(self.edge) > 0.05 and self.models_agree

    @property
    def direction(self) -> str:
        if self.edge > 0.05:
            return "long"
        elif self.edge < -0.05:
            return "short"
        return "neutral"


FORECAST_PROMPT = """You are an expert superforecaster. Estimate the probability
that the following prediction market question resolves YES.

Question: {question}
{context}

Use base rates, reference classes, inside view and outside view.
Form your estimate INDEPENDENTLY before considering any market prices.
Be well-calibrated: 70% predictions should resolve YES 70% of the time.

Respond in JSON:
{{
    "probability": <float 0.0 to 1.0>,
    "confidence": <float 0.0 to 1.0, how sure you are of your estimate>,
    "reasoning": "<2-3 sentences>"
}}"""


class LLMEnsemble:
    """Multi-model ensemble forecaster."""

    def __init__(self, openai_api_key: Optional[str] = None):
        self._openai_key = openai_api_key

        # Models to use (cheapest first)
        self.models = [
            {"provider": "openai", "model": "gpt-4o-mini", "weight": 1.0},
            {"provider": "openai", "model": "gpt-4o", "weight": 1.2},
            # Can add Anthropic/Google if API keys available
        ]

    async def forecast(
        self,
        question: str,
        market_price: float,
        context: str = "",
    ) -> EnsembleForecast:
        """Get ensemble probability estimate from multiple models."""
        # NOTE: Market price intentionally NOT shown to avoid anchoring bias
        # (Schoenegger et al. 2024, Mellers et al. 2014)
        prompt = FORECAST_PROMPT.format(
            question=question,
            context=f"\nAdditional context: {context}" if context else "",
        )

        # Query all models concurrently
        tasks = [
            self._query_model(m["provider"], m["model"], prompt)
            for m in self.models
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        forecasts = []
        for i, result in enumerate(results):
            if isinstance(result, ModelForecast):
                forecasts.append(result)
            else:
                logger.warning(f"Model {self.models[i]['model']} failed: {result}")

        if not forecasts:
            return EnsembleForecast(
                question=question, market_price=market_price,
                ensemble_probability=market_price, spread=0.5, edge=0.0,
                models_agree=False,
            )

        # Calculate ensemble stats
        probs = [f.probability for f in forecasts]
        weights = []
        for i, f in enumerate(forecasts):
            w = self.models[i]["weight"] if i < len(self.models) else 1.0
            weights.append(w * f.confidence)

        # Weighted average
        if sum(weights) > 0:
            ensemble_prob = sum(p * w for p, w in zip(probs, weights)) / sum(weights)
        else:
            ensemble_prob = stats_module.median(probs)

        spread = stats_module.stdev(probs) if len(probs) > 1 else 0.5
        edge = ensemble_prob - market_price

        # Check if all models agree on direction
        all_above = all(p > market_price for p in probs)
        all_below = all(p < market_price for p in probs)
        models_agree = all_above or all_below

        return EnsembleForecast(
            question=question,
            market_price=market_price,
            ensemble_probability=max(0.01, min(0.99, ensemble_prob)),
            spread=spread,
            edge=edge,
            models_agree=models_agree,
            forecasts=forecasts,
        )

    async def _query_model(self, provider: str, model: str, prompt: str) -> ModelForecast:
        """Query a single model."""
        from openai import OpenAI
        client = OpenAI(api_key=self._openai_key) if self._openai_key else OpenAI()

        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=300,
            )
            result = json.loads(response.choices[0].message.content)

            prob = max(0.01, min(0.99, float(result.get("probability", 0.5))))
            conf = max(0.0, min(1.0, float(result.get("confidence", 0.5))))

            return ModelForecast(
                model=model,
                probability=prob,
                confidence=conf,
                reasoning=str(result.get("reasoning", ""))[:300],
            )
        except Exception as e:
            raise RuntimeError(f"{model} forecast failed: {e}")
