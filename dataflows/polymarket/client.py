"""
Polymarket Client Module
Wraps Polymarket CLOB and Gamma APIs for market data and order execution.
Includes market caching, slippage modeling, and order book depth checking.
"""
import ast
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# Retry configuration
MAX_RETRIES = 3
RETRY_BACKOFF = [1, 3, 10]  # seconds


@dataclass
class Market:
    id: str
    question: str
    description: str
    outcomes: list[str]
    outcome_prices: list[float]
    clob_token_ids: list[str]
    volume: float
    liquidity: float
    end_date: str
    active: bool
    slug: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class OrderResult:
    success: bool
    order_id: str = ""
    error: str = ""
    filled_size: float = 0.0
    filled_price: float = 0.0
    slippage: float = 0.0  # Actual vs expected price difference


class PolymarketClient:
    """Client for Polymarket API with caching, slippage model, and retries."""

    def __init__(self, private_key: Optional[str] = None, paper_mode: bool = True):
        self.gamma_url = "https://gamma-api.polymarket.com"
        self.clob_url = "https://clob.polymarket.com"
        self.paper_mode = paper_mode
        self.private_key = private_key or os.getenv("POLYGON_WALLET_PRIVATE_KEY")
        self._clob_client = None

        # Market cache with TTL
        self._market_cache: list[Market] = []
        self._cache_timestamp: float = 0
        self._cache_ttl: float = 300  # 5 minutes

        # Keyword index for fast search
        self._keyword_index: dict[str, list[Market]] = {}

        if not paper_mode and self.private_key:
            self._init_clob_client()

    def _init_clob_client(self):
        """Initialize CLOB client for live trading."""
        try:
            from py_clob_client.client import ClobClient
            self._clob_client = ClobClient(
                self.clob_url,
                key=self.private_key,
                chain_id=137,
            )
            creds = self._clob_client.create_or_derive_api_creds()
            self._clob_client.set_api_creds(creds)
            logger.info("CLOB client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to init CLOB client: {e}")
            self._clob_client = None

    def _http_get(self, url: str, params: dict = None, timeout: float = 15.0) -> Optional[httpx.Response]:
        """HTTP GET with retry and exponential backoff."""
        for attempt in range(MAX_RETRIES):
            try:
                resp = httpx.get(url, params=params, timeout=timeout)
                if resp.status_code == 429:
                    wait = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                    logger.warning(f"Rate limited, waiting {wait}s...")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    wait = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                    logger.warning(f"Request failed ({e}), retry {attempt+1}/{MAX_RETRIES} in {wait}s")
                    time.sleep(wait)
                else:
                    logger.error(f"Request failed after {MAX_RETRIES} attempts: {e}")
        return None

    # === Market Data (with caching) ===

    def _refresh_cache(self):
        """Refresh market cache if expired."""
        now = time.time()
        if now - self._cache_timestamp < self._cache_ttl and self._market_cache:
            return

        logger.info("Refreshing market cache...")
        markets = []
        offset = 0
        max_markets = 500

        while len(markets) < max_markets:
            params = {
                "limit": 100,
                "offset": offset,
                "active": True,
                "closed": False,
                "archived": False,
            }
            resp = self._http_get(f"{self.gamma_url}/markets", params=params)
            if not resp:
                break

            data = resp.json()
            if not data:
                break

            for m in data:
                try:
                    markets.append(self._parse_market(m))
                except Exception:
                    pass

            offset += len(data)
            if len(data) < 100:
                break

        self._market_cache = markets
        self._cache_timestamp = now
        self._build_keyword_index()
        logger.info(f"Market cache refreshed: {len(markets)} markets")

    def _build_keyword_index(self):
        """Build keyword index for fast market search."""
        self._keyword_index.clear()
        for market in self._market_cache:
            words = (market.question + " " + market.description).lower().split()
            for word in words:
                word = word.strip("?.,!\"'()[]")
                if len(word) > 2:
                    if word not in self._keyword_index:
                        self._keyword_index[word] = []
                    self._keyword_index[word].append(market)

    def get_markets(self, limit: int = 100, active_only: bool = True) -> list[Market]:
        """Get markets from cache."""
        self._refresh_cache()
        return self._market_cache[:limit]

    def search_markets(self, query: str, limit: int = 20) -> list[Market]:
        """Search markets using keyword index (fast, no API call)."""
        self._refresh_cache()

        query_words = query.lower().split()
        scored_markets: dict[str, tuple[int, Market]] = {}

        for word in query_words:
            word = word.strip("?.,!\"'()[]")
            matching = self._keyword_index.get(word, [])
            for market in matching:
                if market.id not in scored_markets:
                    scored_markets[market.id] = (0, market)
                count, m = scored_markets[market.id]
                scored_markets[market.id] = (count + 1, m)

        # Sort by match count (relevance), then liquidity
        results = sorted(
            scored_markets.values(),
            key=lambda x: (x[0], x[1].liquidity),
            reverse=True,
        )
        return [m for _, m in results[:limit]]

    def get_orderbook(self, token_id: str) -> dict:
        """Get orderbook for a token with retry."""
        if self._clob_client:
            try:
                return self._clob_client.get_order_book(token_id)
            except Exception as e:
                logger.error(f"CLOB orderbook failed: {e}")

        resp = self._http_get(f"{self.clob_url}/book", params={"token_id": token_id})
        if resp:
            return resp.json()
        return {"bids": [], "asks": []}

    def get_price(self, token_id: str) -> float:
        """Get current mid price for a token."""
        book = self.get_orderbook(token_id)
        bids = book.get("bids", [])
        asks = book.get("asks", [])

        if bids and asks:
            best_bid = float(bids[0].get("price", 0))
            best_ask = float(asks[0].get("price", 1))
            return (best_bid + best_ask) / 2
        return 0.0

    def estimate_slippage(self, token_id: str, side: str, size: float) -> tuple[float, float]:
        """Estimate execution price and slippage by walking the order book.

        Returns: (estimated_fill_price, slippage_pct)
        """
        book = self.get_orderbook(token_id)

        # If buying, we consume asks. If selling, we consume bids.
        orders = book.get("asks" if side == "BUY" else "bids", [])
        if not orders:
            return 0.0, 100.0  # No liquidity

        mid_price = self.get_price(token_id)
        remaining = size
        total_cost = 0.0

        for order in orders:
            order_price = float(order.get("price", 0))
            order_size = float(order.get("size", 0))

            fill_at_level = min(remaining, order_size)
            total_cost += fill_at_level * order_price
            remaining -= fill_at_level

            if remaining <= 0:
                break

        if remaining > 0:
            # Not enough liquidity
            logger.warning(f"Insufficient liquidity: {remaining:.2f} unfilled")
            return 0.0, 100.0

        avg_fill_price = total_cost / size
        slippage_pct = abs(avg_fill_price - mid_price) / max(mid_price, 0.001) * 100

        return avg_fill_price, slippage_pct

    # === Kelly Criterion for Binary Markets ===

    @staticmethod
    def kelly_size(
        estimated_prob: float,
        market_price: float,
        fraction: float = 0.25,
        shrinkage: float = 0.20,
    ) -> float:
        """Kelly criterion for binary prediction market with edge shrinkage.

        Args:
            estimated_prob: Our probability estimate for YES outcome (0-1)
            market_price: Current market price for the side we're BUYING (0-1)
            fraction: Kelly fraction (0.25 = quarter-Kelly)
            shrinkage: How much to trust our edge (0.2 = assume 80% is noise)

        Returns:
            Fraction of bankroll to bet (0-1), capped at 8%
        """
        if market_price <= 0.01 or market_price >= 0.99:
            return 0.0
        if estimated_prob <= 0.01 or estimated_prob >= 0.99:
            return 0.0

        # Apply shrinkage: assume most of our perceived edge is noise
        # Shrunk prob = market * (1 - shrinkage) + our_estimate * shrinkage
        shrunk_prob = market_price * (1 - shrinkage) + estimated_prob * shrinkage

        # Kelly for buying at price p: f = (shrunk_prob - price) / (1 - price)
        edge = shrunk_prob - market_price
        if edge <= 0:
            return 0.0

        kelly = edge / (1 - market_price)
        # Cap at 8% (not 20%) to prevent concentration
        return max(0.0, min(0.08, kelly * fraction))

    # === Order Execution ===

    def place_order(
        self,
        token_id: str,
        side: str,
        size: float,
        price: Optional[float] = None,
        max_slippage_pct: float = 3.0,
    ) -> OrderResult:
        """Place an order with slippage protection."""
        # Check slippage before executing
        if size > 0:
            est_price, slippage = self.estimate_slippage(token_id, side, size)
            if slippage > max_slippage_pct:
                return OrderResult(
                    success=False,
                    error=f"Slippage too high: {slippage:.1f}% > max {max_slippage_pct}%",
                    slippage=slippage,
                )

        if self.paper_mode:
            fill_price = price or self.get_price(token_id)
            # Add realistic slippage for paper trading (0.5-1.5%)
            import random
            paper_slippage = random.uniform(0.005, 0.015)
            if side == "BUY":
                fill_price *= (1 + paper_slippage)
            else:
                fill_price *= (1 - paper_slippage)

            return OrderResult(
                success=True,
                order_id=f"paper_{int(time.time())}",
                filled_size=size,
                filled_price=fill_price,
                slippage=paper_slippage * 100,
            )

        if not self._clob_client:
            return OrderResult(success=False, error="CLOB client not initialized")

        try:
            from py_clob_client.clob_types import OrderArgs
            order_args = OrderArgs(
                price=price or self.get_price(token_id),
                size=size,
                side=side,
                token_id=token_id,
            )
            signed = self._clob_client.create_order(order_args)
            resp = self._clob_client.post_order(signed)

            return OrderResult(
                success=True,
                order_id=str(resp.get("orderID", "")),
                filled_size=size,
                filled_price=price or 0.0,
            )
        except Exception as e:
            logger.error(f"Order failed: {e}")
            return OrderResult(success=False, error=str(e))

    def buy_yes(self, market: Market, size: float, price: Optional[float] = None) -> OrderResult:
        """Buy YES shares (LONG position)."""
        token_id = market.clob_token_ids[0] if market.clob_token_ids else ""
        return self.place_order(token_id, "BUY", size, price)

    def buy_no(self, market: Market, size: float, price: Optional[float] = None) -> OrderResult:
        """Buy NO shares (SHORT position)."""
        token_id = market.clob_token_ids[1] if len(market.clob_token_ids) > 1 else ""
        return self.place_order(token_id, "BUY", size, price)

    # === Helpers ===

    def _parse_market(self, data: dict) -> Market:
        """Parse API response into Market dataclass."""
        outcomes = data.get("outcomes", "[]")
        if isinstance(outcomes, str):
            try:
                outcomes = json.loads(outcomes) if outcomes else ["Yes", "No"]
            except (json.JSONDecodeError, ValueError):
                outcomes = ["Yes", "No"]

        prices = data.get("outcomePrices", "[]")
        if isinstance(prices, str):
            try:
                prices = json.loads(prices) if prices else [0.5, 0.5]
            except (json.JSONDecodeError, ValueError):
                prices = [0.5, 0.5]
        prices = [max(0.0, min(1.0, float(p))) for p in prices]

        token_ids = data.get("clobTokenIds", "[]")
        if isinstance(token_ids, str):
            try:
                token_ids = json.loads(token_ids) if token_ids else []
            except (json.JSONDecodeError, ValueError):
                token_ids = []

        return Market(
            id=str(data.get("id", "")),
            question=data.get("question", ""),
            description=data.get("description", ""),
            outcomes=outcomes,
            outcome_prices=prices,
            clob_token_ids=token_ids,
            volume=float(data.get("volume", 0)),
            liquidity=float(data.get("liquidity", 0)),
            end_date=data.get("endDate", ""),
            active=data.get("active", False),
            slug=data.get("slug", ""),
            tags=data.get("tags", []),
        )
