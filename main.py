"""
PolyTrader — Multi-Signal Prediction Market Trading Bot
Combines tweet sentiment, politician trades, geopolitical events,
and AI simulation to trade on Polymarket.

Usage:
    python main.py                  # Run in paper trading mode
    python main.py --live           # Run in live mode (real money)
    python main.py --dashboard      # Show dashboard only
    python main.py --backtest       # Run backtest on historical data
"""
import argparse
import asyncio
import logging
import sys
from datetime import datetime, timezone

from config.settings import DEFAULT_CONFIG, get_api_keys
from dataflows.twitter import TweetMonitor, TweetSentimentAnalyzer, TweetSignal, SignalDirection
from dataflows.twitter.scraper import Tweet
from dataflows.capitol_trades import CapitolTradesTracker
from dataflows.news import GeopoliticalMonitor
from dataflows.polymarket import PolymarketClient, Market
from signals import SignalCombiner, Signal, TradeDecision, TradeAction
from paper_trading import PaperTradingEngine

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("polytrader")


class PolyTrader:
    """Main orchestrator for the multi-signal trading bot."""

    def __init__(self, config: dict = None, live_mode: bool = False):
        self.config = config or DEFAULT_CONFIG
        self.live_mode = live_mode
        api_keys = get_api_keys()

        # === Data Sources ===
        self.tweet_monitor = TweetMonitor(
            tracked_accounts=self.config["twitter"]["tracked_accounts"],
            poll_interval=self.config["twitter"]["poll_interval_seconds"],
        )
        self.tweet_analyzer = TweetSentimentAnalyzer(
            openai_api_key=api_keys.get("openai_api_key"),
        )
        self.capitol_tracker = CapitolTradesTracker(
            min_trade_amount=self.config["capitol_trades"]["min_trade_amount"],
        )
        self.geo_monitor = GeopoliticalMonitor(
            keywords=self.config["news"]["geopolitical_keywords"],
            openai_api_key=api_keys.get("openai_api_key"),
        )

        # === Polymarket Client ===
        self.polymarket = PolymarketClient(
            private_key=api_keys.get("polygon_private_key"),
            paper_mode=not live_mode,
        )

        # === Signal Engine ===
        self.signal_combiner = SignalCombiner(
            weights=self.config["signal_weights"],
            min_score=self.config["trading"]["min_signal_score"],
        )

        # === Paper Trading ===
        self.paper_engine = PaperTradingEngine(
            initial_balance=self.config["paper_trading"]["initial_balance"],
            db_path=self.config["paper_trading"]["db_path"],
        )

        logger.info(f"PolyTrader initialized | mode={'LIVE' if live_mode else 'PAPER'}")

    async def run(self):
        """Main run loop."""
        logger.info("Starting PolyTrader...")
        self.paper_engine.print_dashboard()

        # Register tweet callback
        self.tweet_monitor.on_new_tweet(self._on_tweet)

        # Run all monitors concurrently
        await asyncio.gather(
            self.tweet_monitor.start(),
            self._capitol_trades_loop(),
            self._geopolitical_loop(),
            self._position_manager_loop(),
            return_exceptions=True,
        )

    async def _on_tweet(self, tweet: Tweet):
        """Handle new tweet from monitored account."""
        logger.info(f"Processing tweet from @{tweet.username}")

        analysis = self.tweet_analyzer.analyze(tweet)

        if analysis.direction == SignalDirection.NEUTRAL:
            logger.debug(f"Tweet from @{tweet.username} is neutral, skipping")
            return

        signal = Signal(
            source="tweet",
            direction=analysis.direction.value,
            strength=abs(analysis.sentiment_score),
            confidence=analysis.confidence,
            polymarket_keywords=analysis.affected_markets,
            affected_sectors=analysis.affected_sectors,
            reasoning=f"@{tweet.username}: {analysis.reasoning}",
            urgency=analysis.urgency,
            raw_data={"tweet_text": tweet.text, "username": tweet.username},
        )

        self.signal_combiner.add_signal(signal)
        await self._try_execute_trades()

    async def _capitol_trades_loop(self):
        """Periodically check for new politician trades."""
        interval = self.config["capitol_trades"]["poll_interval_seconds"]
        logger.info(f"Capitol Trades monitor started (interval: {interval}s)")

        while True:
            try:
                trades = await self.capitol_tracker.fetch_recent_trades(limit=20)
                for trade in trades:
                    analysis = self.capitol_tracker.analyze_trade(trade)

                    if analysis.signal_strength < 0.3:
                        continue

                    keywords = self.capitol_tracker.get_polymarket_keywords(analysis)

                    signal = Signal(
                        source="capitol_trades",
                        direction=analysis.direction,
                        strength=analysis.signal_strength,
                        confidence=analysis.signal_strength,
                        polymarket_keywords=keywords,
                        affected_sectors=analysis.related_sectors,
                        reasoning=f"{trade.politician} ({trade.party}) {trade.trade_type} ${trade.midpoint_amount:,.0f} in {trade.asset}",
                        urgency="days",
                        raw_data={
                            "politician": trade.politician,
                            "asset": trade.asset,
                            "amount": trade.midpoint_amount,
                        },
                    )
                    self.signal_combiner.add_signal(signal)

                if trades:
                    await self._try_execute_trades()

            except Exception as e:
                logger.error(f"Capitol trades error: {e}")

            await asyncio.sleep(interval)

    async def _geopolitical_loop(self):
        """Periodically check for geopolitical news."""
        interval = self.config["news"]["poll_interval_seconds"]
        logger.info(f"Geopolitical monitor started (interval: {interval}s)")

        while True:
            try:
                news_items = await self.geo_monitor.fetch_news()
                for news in news_items[:5]:  # Process top 5
                    analysis = self.geo_monitor.analyze_news(news)

                    if abs(analysis.impact_score) < 0.2:
                        continue

                    direction = "long" if analysis.impact_score > 0 else "short"

                    signal = Signal(
                        source="geopolitical",
                        direction=direction,
                        strength=abs(analysis.impact_score),
                        confidence=analysis.confidence,
                        polymarket_keywords=analysis.polymarket_keywords,
                        affected_sectors=analysis.affected_sectors,
                        reasoning=analysis.reasoning,
                        urgency=analysis.urgency,
                        raw_data={"title": news.title, "source": news.source},
                    )
                    self.signal_combiner.add_signal(signal)

                if news_items:
                    await self._try_execute_trades()

            except Exception as e:
                logger.error(f"Geopolitical monitor error: {e}")

            await asyncio.sleep(interval)

    async def _position_manager_loop(self):
        """Manage open positions: update prices, check stop-loss/take-profit."""
        logger.info("Position manager started")

        while True:
            try:
                # Update prices for open positions
                for market_id, position in self.paper_engine.positions.items():
                    try:
                        token_id = market_id  # In paper mode, market_id is token_id
                        price = self.polymarket.get_price(token_id)
                        if price > 0:
                            self.paper_engine.update_prices({market_id: price})
                    except Exception:
                        pass

                # Check stop-loss and take-profit
                stop_loss = self.config["risk"]["stop_loss_pct"]
                take_profit = self.config["risk"]["take_profit_pct"]
                closed = self.paper_engine.check_stop_loss_take_profit(stop_loss, take_profit)

                if closed:
                    for trade in closed:
                        logger.info(f"Auto-closed: {trade.close_reason} | P&L: ${trade.pnl:.2f}")

                # Print dashboard every 10 minutes
                self.paper_engine.print_dashboard()

            except Exception as e:
                logger.error(f"Position manager error: {e}")

            await asyncio.sleep(600)  # Every 10 minutes

    async def _try_execute_trades(self):
        """Evaluate signals and execute trades."""
        decisions = self.signal_combiner.evaluate()

        for decision in decisions:
            await self._execute_decision(decision)

    async def _execute_decision(self, decision: TradeDecision):
        """Execute a single trade decision."""
        logger.info(
            f"TRADE SIGNAL: {decision.action.value.upper()} | "
            f"query='{decision.market_query}' | score={decision.combined_score:.2f} | "
            f"confidence={decision.confidence:.2f}"
        )

        # Find matching Polymarket market
        markets = self.polymarket.search_markets(decision.market_query, limit=5)
        if not markets:
            logger.warning(f"No Polymarket market found for '{decision.market_query}'")
            return

        # Pick the most liquid market
        market = max(markets, key=lambda m: m.liquidity)
        logger.info(f"Matched market: {market.question} (liquidity: ${market.liquidity:,.0f})")

        # Calculate position size
        total_value = self.paper_engine.balance
        amount = total_value * decision.position_size_pct
        max_amount = total_value * self.config["trading"]["max_position_pct"]
        amount = min(amount, max_amount)

        if amount < 1.0:
            logger.warning("Position too small, skipping")
            return

        # Check max open positions
        if len(self.paper_engine.positions) >= self.config["risk"]["max_open_positions"]:
            logger.warning("Max open positions reached, skipping")
            return

        # Determine side and price
        if decision.action == TradeAction.LONG:
            side = "YES"
            price = market.outcome_prices[0] if market.outcome_prices else 0.5
            token_id = market.clob_token_ids[0] if market.clob_token_ids else market.id
        else:  # SHORT
            side = "NO"
            price = market.outcome_prices[1] if len(market.outcome_prices) > 1 else 0.5
            token_id = market.clob_token_ids[1] if len(market.clob_token_ids) > 1 else market.id

        # Execute trade
        if self.live_mode:
            result = self.polymarket.place_order(token_id, "BUY", amount / price, price)
            if not result.success:
                logger.error(f"Live order failed: {result.error}")
                return

        # Record in paper trading
        self.paper_engine.open_position(
            market_id=token_id,
            market_question=market.question,
            side=side,
            price=price,
            amount=amount,
            signal_source=", ".join(s.source for s in decision.signals_used),
            signal_reasoning=decision.reasoning[:200],
        )


def main():
    parser = argparse.ArgumentParser(description="PolyTrader — Multi-Signal Prediction Market Bot")
    parser.add_argument("--live", action="store_true", help="Run in live trading mode")
    parser.add_argument("--dashboard", action="store_true", help="Show dashboard only")
    args = parser.parse_args()

    if args.dashboard:
        engine = PaperTradingEngine(
            initial_balance=DEFAULT_CONFIG["paper_trading"]["initial_balance"],
            db_path=DEFAULT_CONFIG["paper_trading"]["db_path"],
        )
        engine.print_dashboard()
        return

    if args.live:
        logger.warning("⚠ LIVE MODE — Real money will be used!")
        confirm = input("Type 'YES' to confirm: ")
        if confirm != "YES":
            print("Cancelled.")
            return

    trader = PolyTrader(live_mode=args.live)
    asyncio.run(trader.run())


if __name__ == "__main__":
    main()
