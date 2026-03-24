"""
Polymarket Client Module
Wraps Polymarket CLOB and Gamma APIs for market data and order execution.
Adapted from polymarket-agents repo.
"""
import ast
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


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


class PolymarketClient:
    """Client for Polymarket API interactions."""

    def __init__(self, private_key: Optional[str] = None, paper_mode: bool = True):
        self.gamma_url = "https://gamma-api.polymarket.com"
        self.clob_url = "https://clob.polymarket.com"
        self.paper_mode = paper_mode
        self.private_key = private_key or os.getenv("POLYGON_WALLET_PRIVATE_KEY")
        self._clob_client = None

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

    # === Market Data (works in both paper and live mode) ===

    def get_markets(self, limit: int = 100, active_only: bool = True) -> list[Market]:
        """Fetch current markets from Gamma API."""
        markets = []
        offset = 0

        while len(markets) < limit:
            params = {
                "limit": min(100, limit - len(markets)),
                "offset": offset,
                "active": active_only,
                "closed": False,
                "archived": False,
            }
            try:
                resp = httpx.get(
                    f"{self.gamma_url}/markets",
                    params=params,
                    timeout=15.0,
                )
                resp.raise_for_status()
                data = resp.json()

                if not data:
                    break

                for m in data:
                    try:
                        markets.append(self._parse_market(m))
                    except Exception as e:
                        logger.debug(f"Skipping market: {e}")

                offset += len(data)
            except Exception as e:
                logger.error(f"Failed to fetch markets: {e}")
                break

        return markets

    def get_market_by_slug(self, slug: str) -> Optional[Market]:
        """Find a market by its slug."""
        try:
            resp = httpx.get(
                f"{self.gamma_url}/markets",
                params={"slug": slug},
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()
            if data:
                return self._parse_market(data[0])
        except Exception as e:
            logger.error(f"Failed to fetch market by slug: {e}")
        return None

    def search_markets(self, query: str, limit: int = 20) -> list[Market]:
        """Search markets by keyword."""
        all_markets = self.get_markets(limit=500)
        query_lower = query.lower()
        return [
            m for m in all_markets
            if query_lower in m.question.lower() or query_lower in m.description.lower()
        ][:limit]

    def get_orderbook(self, token_id: str) -> dict:
        """Get orderbook for a token."""
        try:
            if self._clob_client:
                return self._clob_client.get_order_book(token_id)
            else:
                resp = httpx.get(
                    f"{self.clob_url}/book",
                    params={"token_id": token_id},
                    timeout=10.0,
                )
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            logger.error(f"Failed to get orderbook: {e}")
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

    # === Order Execution (live mode only) ===

    def place_order(
        self,
        token_id: str,
        side: str,  # "BUY" or "SELL"
        size: float,
        price: Optional[float] = None,
    ) -> OrderResult:
        """Place an order on Polymarket."""
        if self.paper_mode:
            return OrderResult(
                success=True,
                order_id=f"paper_{int(time.time())}",
                filled_size=size,
                filled_price=price or self.get_price(token_id),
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
            outcomes = ast.literal_eval(outcomes) if outcomes else ["Yes", "No"]

        prices = data.get("outcomePrices", "[]")
        if isinstance(prices, str):
            prices = ast.literal_eval(prices) if prices else [0.5, 0.5]
        prices = [float(p) for p in prices]

        token_ids = data.get("clobTokenIds", "[]")
        if isinstance(token_ids, str):
            token_ids = ast.literal_eval(token_ids) if token_ids else []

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
