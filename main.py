"""
PolyTrader — Fully Autonomous Multi-Signal Prediction Market Trading Bot
Combines tweet sentiment, politician trades, geopolitical events,
and AI simulation to trade on Polymarket.

Fully autonomous: give it capital and it handles everything:
- Detects entry signals (LONG/SHORT)
- Detects exit signals (reversal, profit lock, trailing stop)
- Auto-reinvests profits
- Manages risk 24/7

Usage:
    python main.py                  # Run in paper trading mode
    python main.py --live           # Run in live mode (real money)
    python main.py --dashboard      # Show dashboard only
"""
import argparse
import asyncio
import logging
import os
import signal as signal_module
import sys
from datetime import datetime, timezone

from config.settings import DEFAULT_CONFIG, get_api_keys
from dataflows.twitter import TweetMonitor, TweetSentimentAnalyzer, TweetSignal, SignalDirection
from dataflows.twitter.scraper import Tweet
from dataflows.twitter.multi_source import ResilientTweetFetcher
from dataflows.capitol_trades import CapitolTradesTracker
from dataflows.news import GeopoliticalMonitor
from dataflows.polymarket import PolymarketClient, Market
from dataflows.sentiment import CrossPlatformSentiment
from signals.combiner import SignalCombiner, Signal, TradeDecision, TradeAction, OpenPositionInfo
from signals.attribution import PerformanceAttribution
from signals.risk_manager import (
    MarketRegime, VolatilityTracker, DrawdownRecovery,
    PositionScaler, check_orderbook_depth,
)
from paper_trading import PaperTradingEngine
from alerts import TelegramAlert
from agents import DebateEngine, LLMEnsemble
from arbitrage import ArbitrageEngine
from signals.timeframe import MultiTimeframe
from utils.audit_log import AuditLog
from utils.dedup import BoundedDedup
from utils.world_state import WorldState
from dataflows.financial import FinancialDataAggregator

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("polytrader")


class PolyTrader:
    """Fully autonomous multi-signal prediction market trading bot."""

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

        # === Advanced Risk ===
        self.regime = MarketRegime()
        self.volatility = VolatilityTracker()
        self.drawdown = DrawdownRecovery(self.paper_engine.initial_balance)
        self.scaler = PositionScaler(max_adds=2, add_threshold_pct=10.0)
        self.cross_sentiment = CrossPlatformSentiment(
            openai_api_key=api_keys.get("openai_api_key"),
        )
        self.resilient_fetcher = ResilientTweetFetcher(
            apify_token=os.environ.get("APIFY_TOKEN"),
        )

        # === AI Agents ===
        self.debate = DebateEngine(api_key=api_keys.get("openai_api_key"))
        self.ensemble = LLMEnsemble(openai_api_key=api_keys.get("openai_api_key"))
        self.arbitrage = ArbitrageEngine(min_spread_pct=5.0)

        # === Signal Analysis ===
        self.timeframe = MultiTimeframe()
        self.world_state = WorldState()
        self.audit_log = AuditLog(log_path="./audit_log.jsonl")

        # === Financial Data ===
        self.financial = FinancialDataAggregator(
            alpha_vantage_key=api_keys.get("alpha_vantage_key"),
        )

        # === Dedup (persistent, bounded) ===
        self.tweet_dedup = BoundedDedup(max_size=10_000, db_path="./dedup.db", table="tweets")
        self.news_dedup = BoundedDedup(max_size=10_000, db_path="./dedup.db", table="news")
        self.trade_dedup = BoundedDedup(max_size=5_000, db_path="./dedup.db", table="trades")

        # === Telegram Alerts ===
        self.telegram = TelegramAlert()

        # === Performance Attribution ===
        self.attribution = PerformanceAttribution()

        # === State ===
        self._daily_loss = 0.0
        self._daily_loss_reset_date = datetime.now(timezone.utc).date()
        self._halted = False
        self._shutdown = False

        logger.info(f"PolyTrader initialized | mode={'LIVE' if live_mode else 'PAPER'}")
        logger.info(f"Balance: ${self.paper_engine.balance:,.2f} | Open positions: {len(self.paper_engine.positions)}")

    async def run(self):
        """Main run loop — fully autonomous."""
        logger.info("=" * 60)
        logger.info("  POLYTRADER STARTING — FULLY AUTONOMOUS MODE")
        logger.info("=" * 60)
        self.paper_engine.print_dashboard()

        # Notify start
        mode = "LIVE" if self.live_mode else "PAPER"
        await self.telegram.bot_started(mode, self.paper_engine.balance)

        # Graceful shutdown handler
        loop = asyncio.get_event_loop()
        for sig in (signal_module.SIGINT, signal_module.SIGTERM):
            loop.add_signal_handler(sig, self._handle_shutdown)

        # Register tweet callback
        self.tweet_monitor.on_new_tweet(self._on_tweet)

        # Run all monitors concurrently
        try:
            await asyncio.gather(
                self.tweet_monitor.start(),
                self._capitol_trades_loop(),
                self._geopolitical_loop(),
                self._position_manager_loop(),
                self._market_scanner_loop(),
                self._cross_sentiment_loop(),
                self._financial_data_loop(),
                return_exceptions=True,
            )
        except asyncio.CancelledError:
            pass
        finally:
            self._graceful_exit()

    def _handle_shutdown(self):
        """Handle SIGINT/SIGTERM gracefully."""
        if self._shutdown:
            logger.warning("Force exit!")
            sys.exit(1)
        logger.info("Shutdown requested... finishing current operations")
        self._shutdown = True
        self.tweet_monitor.stop()

    def _graceful_exit(self):
        """Clean up on exit."""
        logger.info("Saving final state...")
        self.paper_engine._save_state()
        self.paper_engine.print_dashboard()
        self.attribution.print_report()
        stats = self.paper_engine.get_stats()
        # Fire-and-forget telegram notification (sync context)
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self.telegram.bot_stopped(self.paper_engine.balance, stats.total_pnl))
            else:
                loop.run_until_complete(self.telegram.bot_stopped(self.paper_engine.balance, stats.total_pnl))
        except Exception:
            pass
        logger.info("PolyTrader shut down cleanly.")

    # =========================================================
    # SIGNAL HANDLERS — Convert raw data to unified signals
    # =========================================================

    async def _on_tweet(self, tweet: Tweet):
        """Handle new tweet from monitored account."""
        logger.info(f"Processing tweet from @{tweet.username}")

        analysis = self.tweet_analyzer.analyze(tweet)

        if analysis.direction == SignalDirection.NEUTRAL:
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
        await self._process_signals()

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
                    )
                    self.signal_combiner.add_signal(signal)

                if trades:
                    await self._process_signals()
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
                for news in news_items[:5]:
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
                    )
                    self.signal_combiner.add_signal(signal)

                    # Update world state
                    impact = "negative" if analysis.impact_score < 0 else "positive"
                    for sector in analysis.affected_sectors[:2]:
                        self.world_state.add_event(news.title[:80], impact, sector)

                    # Update timeframe
                    self.timeframe.add_signal("geopolitical", direction, abs(analysis.impact_score))

                if news_items:
                    await self._process_signals()
            except Exception as e:
                logger.error(f"Geopolitical monitor error: {e}")

            await asyncio.sleep(interval)

    # =========================================================
    # POSITION MANAGEMENT — Autonomous exits and monitoring
    # =========================================================

    async def _position_manager_loop(self):
        """Manage open positions: update prices, auto-exit, trailing stop."""
        logger.info("Position manager started (runs every 60s)")

        while True:
            try:
                # Reset daily loss counter at midnight
                today = datetime.now(timezone.utc).date()
                if today != self._daily_loss_reset_date:
                    self._daily_loss = 0.0
                    self._daily_loss_reset_date = today
                    self._halted = False
                    logger.info("Daily loss counter reset")

                # Update prices + volatility tracking for all open positions
                for market_id, position in list(self.paper_engine.positions.items()):
                    try:
                        price = self.polymarket.get_price(market_id)
                        if price > 0:
                            self.paper_engine.update_prices({market_id: price})
                            self.volatility.update(market_id, price)
                    except Exception:
                        pass

                # Update drawdown recovery state
                equity = self.paper_engine.balance + sum(
                    p.current_value for p in self.paper_engine.positions.values()
                )
                self.drawdown.update(equity)

                # NOTE: Pyramiding removed — in binary prediction markets,
                # adding to winners means buying at WORSE edge (price moved toward our estimate).
                # Correct action is partial profit-taking, not adding.

                # Auto-exit checks: stop-loss, take-profit, trailing stop, near-resolution
                closed = self.paper_engine.check_auto_exits(
                    stop_loss_pct=self.config["risk"]["stop_loss_pct"],
                    take_profit_pct=self.config["risk"]["take_profit_pct"],
                    trailing_stop_pct=20.0,
                    trailing_activation_pct=15.0,
                )
                for trade in closed:
                    self._track_daily_loss(trade.pnl)
                    self.attribution.record_trade(trade.signal_source, trade.pnl, trade.pnl_pct)
                    self.scaler.reset(trade.market_id)
                    logger.info(
                        f"AUTO-EXIT: {trade.close_reason} | {trade.market_question[:40]} | "
                        f"P&L: ${trade.pnl:+.2f} ({trade.pnl_pct:+.1f}%)"
                    )
                    await self.telegram.trade_closed(
                        trade.side, trade.market_question, trade.pnl, trade.pnl_pct, trade.close_reason
                    )

                # Check resolved markets
                await self._check_resolved_markets()

                # Send daily summary every 6 hours
                now = datetime.now(timezone.utc)
                if now.hour % 6 == 0 and now.minute < 2:
                    stats = self.paper_engine.get_stats()
                    total_value = self.paper_engine.balance + sum(
                        p.current_value for p in self.paper_engine.positions.values()
                    )
                    await self.telegram.daily_summary(
                        balance=self.paper_engine.balance,
                        total_value=total_value,
                        daily_pnl=-self._daily_loss if self._daily_loss > 0 else stats.total_pnl,
                        open_positions=len(self.paper_engine.positions),
                        win_rate=stats.win_rate,
                        total_pnl=stats.total_pnl,
                        total_pnl_pct=stats.total_pnl_pct,
                        regime=self.regime.regime,
                        in_recovery=self.drawdown.in_recovery,
                    )

            except Exception as e:
                logger.error(f"Position manager error: {e}")

            await asyncio.sleep(60)  # Check every 60 seconds

    async def _check_resolved_markets(self):
        """Check if any open positions' markets have resolved."""
        for market_id, position in list(self.paper_engine.positions.items()):
            try:
                # Prices near 0 or 1 indicate resolution
                price = position.current_price
                if price >= 0.98:  # Market resolved YES
                    exit_price = 1.0 if position.side == "YES" else 0.0
                    self.paper_engine.close_position(market_id, exit_price, "market_resolved_yes")
                elif price <= 0.02:  # Market resolved NO
                    exit_price = 0.0 if position.side == "YES" else 1.0
                    self.paper_engine.close_position(market_id, exit_price, "market_resolved_no")
            except Exception:
                pass

    async def _cross_sentiment_loop(self):
        """Periodically check cross-platform sentiment for open positions."""
        logger.info("Cross-platform sentiment monitor started (runs every 15 min)")

        while not self._shutdown:
            try:
                # Get sentiment for keywords from open positions
                all_keywords = set()
                for pos in self.paper_engine.positions.values():
                    all_keywords.update(pos.keywords[:3])

                for keyword in list(all_keywords)[:5]:  # Max 5 queries
                    score, confidence = await self.cross_sentiment.get_aggregate_score(keyword)
                    if abs(score) > 0.3 and confidence > 0.3:
                        signal = Signal(
                            source="cross_sentiment",
                            direction="long" if score > 0 else "short",
                            strength=abs(score),
                            confidence=confidence,
                            polymarket_keywords=[keyword],
                            affected_sectors=[],
                            reasoning=f"Cross-platform sentiment for '{keyword}': {score:+.2f}",
                            urgency="hours",
                        )
                        self.signal_combiner.add_signal(signal)

                if all_keywords:
                    await self._process_signals()

            except Exception as e:
                logger.error(f"Cross-sentiment error: {e}")

            await asyncio.sleep(900)  # Every 15 minutes

    async def _financial_data_loop(self):
        """Monitor sector ETFs and macro data for prediction market signals."""
        logger.info("Financial data monitor started (runs every 30 min)")

        while not self._shutdown:
            try:
                # Sector ETF signals
                sector_signals = await self.financial.get_sector_signals()
                for ss in sector_signals:
                    signal = Signal(
                        source="financial_data",
                        direction=ss.signal_direction,
                        strength=ss.strength,
                        confidence=min(0.7, ss.strength),
                        polymarket_keywords=ss.related_keywords,
                        affected_sectors=[ss.sector],
                        reasoning=f"{ss.ticker} {ss.change_pct:+.1f}% (vol ratio: {ss.volume_ratio:.1f}x)",
                        urgency="hours",
                    )
                    self.signal_combiner.add_signal(signal)
                    self.timeframe.add_signal("financial_data", ss.signal_direction, ss.strength)

                # Fear & Greed index
                fg_score, fg_label = await self.financial.get_fear_greed_index()
                if fg_score < 25:  # Extreme fear
                    self.world_state.add_event(f"Fear & Greed: {fg_score} ({fg_label})", "negative", "market")
                elif fg_score > 75:  # Extreme greed
                    self.world_state.add_event(f"Fear & Greed: {fg_score} ({fg_label})", "positive", "market")

                if sector_signals:
                    await self._process_signals()

            except Exception as e:
                logger.error(f"Financial data error: {e}")

            await asyncio.sleep(1800)  # Every 30 min

    async def _market_scanner_loop(self):
        """Scan for arbitrage and market opportunities."""
        logger.info("Market scanner + arbitrage started (runs every 30 min)")

        while not self._shutdown:
            try:
                markets = self.polymarket.get_markets(limit=100, active_only=True)
                logger.info(f"Scanned {len(markets)} active markets")

                # Arbitrage scan
                arb_opportunities = await self.arbitrage.scan_all(markets)
                for opp in arb_opportunities[:3]:  # Top 3
                    if opp.is_profitable:
                        logger.info(
                            f"ARB: {opp.type} | {opp.market_question[:40]} | "
                            f"spread={opp.spread_pct:.1f}% | profit={opp.expected_profit_pct:.1f}%"
                        )
                        await self.telegram.send(
                            f"💎 <b>ARBITRAGE</b>\n{opp.market_question[:60]}\n"
                            f"Spread: {opp.spread_pct:.1f}% | Profit: {opp.expected_profit_pct:.1f}%\n"
                            f"Action: {opp.action}",
                            silent=True,
                        )

            except Exception as e:
                logger.error(f"Market scanner error: {e}")

            await asyncio.sleep(1800)

    # =========================================================
    # SIGNAL PROCESSING — Evaluate and execute
    # =========================================================

    async def _process_signals(self):
        """Evaluate all buffered signals → entry & exit decisions → execute."""
        # Check daily loss halt
        if self._halted:
            logger.warning("HALTED: Daily loss limit reached. No new trades until tomorrow.")
            self.signal_combiner._signal_buffer.clear()
            return

        # Build open position info for exit evaluation
        open_positions = [
            OpenPositionInfo(
                market_id=mid,
                market_question=pos.market_question,
                side=pos.side,
                entry_price=pos.entry_price,
                current_price=pos.current_price,
                unrealized_pnl_pct=pos.unrealized_pnl_pct,
                sectors=pos.sectors,
                keywords=pos.keywords,
                signal_source=pos.signal_source,
            )
            for mid, pos in self.paper_engine.positions.items()
        ]

        # Evaluate: produces both entry AND exit decisions
        decisions = self.signal_combiner.evaluate(open_positions=open_positions)

        for decision in decisions:
            await self._execute_decision(decision)

    async def _execute_decision(self, decision: TradeDecision):
        """Execute a single trade decision (entry or exit)."""

        # === EXIT DECISIONS ===
        if decision.action in (TradeAction.CLOSE_LONG, TradeAction.CLOSE_SHORT):
            await self._execute_exit(decision)
            return

        # === ENTRY DECISIONS ===
        await self._execute_entry(decision)

    async def _execute_exit(self, decision: TradeDecision):
        """Close an existing position based on signal reversal."""
        market_id = decision.market_id
        if market_id not in self.paper_engine.positions:
            return

        pos = self.paper_engine.positions[market_id]
        logger.info(
            f"SIGNAL EXIT: {decision.action.value} | {pos.market_question[:40]} | "
            f"reason: {decision.reasoning[:80]}"
        )

        # Execute sell on Polymarket (live mode)
        if self.live_mode:
            token_id = market_id
            self.polymarket.place_order(token_id, "SELL", pos.size, pos.current_price)

        # Close in paper trading
        trade = self.paper_engine.close_position(market_id, pos.current_price, "signal_reversal")
        if trade:
            self._track_daily_loss(trade.pnl)
            self.attribution.record_trade(trade.signal_source, trade.pnl, trade.pnl_pct)
            self.scaler.reset(trade.market_id)
            await self.telegram.signal_reversal(pos.market_question, pos.side, decision.reasoning[:150])
            await self.telegram.trade_closed(trade.side, trade.market_question, trade.pnl, trade.pnl_pct, "signal_reversal")

    async def _execute_entry(self, decision: TradeDecision):
        """Open a new position with debate, ensemble, and timeframe checks."""
        if self._halted:
            return

        logger.info(
            f"ENTRY SIGNAL: {decision.action.value.upper()} | "
            f"query='{decision.market_query}' | score={decision.combined_score:.2f}"
        )

        # Find matching Polymarket market
        markets = self.polymarket.search_markets(decision.market_query, limit=5)
        if not markets:
            logger.warning(f"No Polymarket market found for '{decision.market_query}'")
            return

        # Pick the most liquid market
        market = max(markets, key=lambda m: m.liquidity)
        logger.info(f"Matched: {market.question} (liquidity: ${market.liquidity:,.0f})")

        # === TIMEFRAME CHECK ===
        tf_mult = self.timeframe.get_confidence_multiplier()
        if tf_mult < 0.7:
            logger.info(f"Timeframe conflict (mult={tf_mult:.1f}), reducing confidence")

        # === LLM ENSEMBLE FORECAST ===
        ensemble_prob = 0.0
        try:
            forecast = await self.ensemble.forecast(
                market.question, market.outcome_prices[0] if market.outcome_prices else 0.5,
                context=self.world_state.get_summary(),
            )
            ensemble_prob = forecast.ensemble_probability
            if not forecast.has_edge:
                logger.info(f"Ensemble sees no edge (prob={ensemble_prob:.2f} vs market={forecast.market_price:.2f})")
                self.audit_log.log_signal_rejected(
                    market_question=market.question,
                    combined_score=decision.combined_score,
                    ensemble_prob=ensemble_prob,
                    extra={"reason": "ensemble_no_edge"},
                )
                return
        except Exception as e:
            logger.warning(f"Ensemble forecast failed: {e}")

        # === DEBATE (for high-value trades) ===
        debate_verdict = ""
        debate_size_mult = 1.0
        total_value = self.paper_engine.balance
        preliminary_amount = total_value * 0.03  # Rough estimate

        if preliminary_amount > 100:  # Only debate trades > $100
            try:
                result = self.debate.debate(
                    market_question=market.question,
                    market_price=market.outcome_prices[0] if market.outcome_prices else 0.5,
                    signal_direction=decision.action.value,
                    signal_score=decision.combined_score,
                    signal_sources=", ".join(s.source for s in decision.signals_used),
                    signal_reasoning=decision.reasoning[:300],
                    current_context=self.world_state.get_summary(),
                )
                debate_verdict = result.final_verdict
                debate_size_mult = result.suggested_size_mult

                if result.final_verdict in ("hold", "sell", "strong_sell") and decision.action == TradeAction.LONG:
                    logger.info(f"Debate rejected LONG: {result.judge_reasoning}")
                    self.audit_log.log_debate(
                        market_question=market.question, debate_verdict=debate_verdict,
                        extra={"reasoning": result.judge_reasoning, "action": "rejected"},
                    )
                    return
                if result.final_verdict in ("hold", "buy", "strong_buy") and decision.action == TradeAction.SHORT:
                    logger.info(f"Debate rejected SHORT: {result.judge_reasoning}")
                    self.audit_log.log_debate(
                        market_question=market.question, debate_verdict=debate_verdict,
                        extra={"reasoning": result.judge_reasoning, "action": "rejected"},
                    )
                    return

                self.audit_log.log_debate(
                    market_question=market.question, debate_verdict=debate_verdict,
                    confidence=result.confidence,
                    extra={"reasoning": result.judge_reasoning, "action": "approved"},
                )
            except Exception as e:
                logger.warning(f"Debate failed: {e}")

        # Calculate position size using proper Kelly with market price
        from dataflows.polymarket.client import PolymarketClient as PMC
        market_price = market.outcome_prices[0] if decision.action == TradeAction.LONG else (
            market.outcome_prices[1] if len(market.outcome_prices) > 1 else 0.5
        )

        # Use ensemble probability if available, otherwise signal-based estimate
        if ensemble_prob > 0:
            estimated_prob = ensemble_prob
            if decision.action == TradeAction.SHORT:
                estimated_prob = 1 - estimated_prob
                market_price = 1 - market_price
        else:
            estimated_prob = 0.5 + decision.combined_score / 2
            if decision.action == TradeAction.SHORT:
                estimated_prob = 1 - estimated_prob
                market_price = 1 - market_price

        # Determine side, price, token_id FIRST (needed by Kelly and volatility)
        if decision.action == TradeAction.LONG:
            side = "YES"
            price = market.outcome_prices[0] if market.outcome_prices else 0.5
            token_id = market.clob_token_ids[0] if market.clob_token_ids else market.id
        else:
            side = "NO"
            price = market.outcome_prices[1] if len(market.outcome_prices) > 1 else 0.5
            token_id = market.clob_token_ids[1] if len(market.clob_token_ids) > 1 else market.id

        # Time-to-expiry check: avoid markets resolving within 48 hours
        if market.end_date:
            try:
                from datetime import datetime, timezone
                end = datetime.fromisoformat(market.end_date.replace("Z", "+00:00"))
                hours_to_expiry = (end - datetime.now(timezone.utc)).total_seconds() / 3600
                if hours_to_expiry < 48:
                    logger.info(f"Skipping: market expires in {hours_to_expiry:.0f}h (<48h)")
                    return
            except Exception:
                pass

        # Kelly with edge shrinkage (assume 80% of perceived edge is noise)
        kelly_pct = PMC.kelly_size(estimated_prob, market_price, fraction=0.25, shrinkage=0.20)
        total_value = self.paper_engine.balance
        amount = total_value * kelly_pct
        max_amount = total_value * self.config["trading"]["max_position_pct"]
        amount = min(amount, max_amount)

        # Apply risk multipliers
        amount *= self.regime.position_size_multiplier       # Regime adjustment
        amount *= self.drawdown.size_multiplier              # Drawdown recovery
        amount *= tf_mult                                    # Timeframe alignment
        amount *= debate_size_mult                           # Debate adjustment
        vol_mult = self.volatility.get_size_multiplier(token_id)
        amount *= vol_mult                                   # Volatility adjustment

        # Update regime with this signal
        self.regime.update(decision.combined_score)

        if amount < 1.0:
            logger.warning("Position too small, skipping")
            return

        # Check limits
        if len(self.paper_engine.positions) >= self.config["risk"]["max_open_positions"]:
            logger.warning("Max open positions reached")
            return

        # Check sector concentration
        if not self._check_sector_limit(decision):
            logger.warning("Sector concentration limit reached")
            return

        # Check keyword correlation with existing positions
        if not self._check_correlation(decision):
            logger.warning("Position correlation too high with existing positions")
            return

        # Check orderbook depth before trading
        orderbook = self.polymarket.get_orderbook(token_id)
        has_depth, available = check_orderbook_depth(orderbook, "BUY", amount)
        if not has_depth:
            logger.warning(f"Insufficient depth: need ${amount:.0f}, available ${available:.0f}")
            amount = min(amount, available * 0.8)  # Use 80% of available
            if amount < 1:
                return

        # Execute on Polymarket (live mode)
        if self.live_mode:
            result = self.polymarket.place_order(token_id, "BUY", amount / price, price)
            if not result.success:
                logger.error(f"Live order failed: {result.error}")
                return

        # Collect sectors/keywords for exit signal matching
        sectors = list(set(
            s for sig in decision.signals_used for s in sig.affected_sectors
        ))
        keywords = list(set(
            k for sig in decision.signals_used for k in sig.polymarket_keywords
        ))

        # Record position
        self.paper_engine.open_position(
            market_id=token_id,
            market_question=market.question,
            side=side,
            price=price,
            amount=amount,
            signal_source=", ".join(s.source for s in decision.signals_used),
            signal_reasoning=decision.reasoning[:200],
            sectors=sectors,
            keywords=keywords,
        )

        # Audit log
        self.audit_log.log_trade_open(
            market_question=market.question, market_id=token_id, side=side,
            price=price, amount=amount, signals=decision.signals_used,
            combined_score=decision.combined_score, confidence=decision.confidence,
            kelly_pct=kelly_pct, regime=self.regime.regime,
            in_recovery=self.drawdown.in_recovery,
            debate_verdict=debate_verdict, ensemble_prob=ensemble_prob,
        )

        # Update timeframe tracker
        for sig in decision.signals_used:
            self.timeframe.add_signal(sig.source, sig.direction, sig.strength)

        # Telegram alert
        await self.telegram.trade_opened(
            side=side, question=market.question, price=price, amount=amount,
            signal_sources=", ".join(s.source for s in decision.signals_used),
            reasoning=decision.reasoning[:150],
        )

    # =========================================================
    # RISK MANAGEMENT
    # =========================================================

    def _track_daily_loss(self, pnl: float):
        """Track daily P&L and halt if limit breached."""
        if pnl < 0:
            self._daily_loss += abs(pnl)

        # Use CURRENT equity, not initial balance
        current_equity = self.paper_engine.balance + sum(
            p.current_value for p in self.paper_engine.positions.values()
        )
        daily_limit = current_equity * self.config["trading"]["daily_loss_limit_pct"]
        if self._daily_loss >= daily_limit and not self._halted:
            self._halted = True
            logger.warning(
                f"DAILY LOSS LIMIT HIT: ${self._daily_loss:.2f} >= ${daily_limit:.2f} | "
                f"Trading halted until tomorrow"
            )
            # Fire-and-forget telegram
            try:
                asyncio.ensure_future(self.telegram.daily_loss_halt(self._daily_loss, daily_limit))
            except Exception:
                pass

    def _check_correlation(self, decision: TradeDecision) -> bool:
        """Check keyword correlation with existing positions.
        Prevents concentrated bets on the same thesis.
        Max 15% total correlated exposure."""
        decision_keywords = set()
        for sig in decision.signals_used:
            decision_keywords.update(k.lower() for k in sig.polymarket_keywords)
            decision_keywords.update(s.lower() for s in sig.affected_sectors)

        if not decision_keywords:
            return True

        total_value = self.paper_engine.balance + sum(
            p.current_value for p in self.paper_engine.positions.values()
        )
        correlated_exposure = 0.0

        for pos in self.paper_engine.positions.values():
            pos_keywords = set(k.lower() for k in pos.keywords + pos.sectors)
            if not pos_keywords:
                continue
            overlap = len(decision_keywords & pos_keywords)
            total_kw = len(decision_keywords | pos_keywords)
            if total_kw > 0 and overlap / total_kw > 0.4:  # >40% keyword overlap
                correlated_exposure += pos.current_value

        max_correlated = total_value * 0.15  # 15% max correlated exposure
        if correlated_exposure >= max_correlated:
            return False
        return True

    def _check_sector_limit(self, decision: TradeDecision) -> bool:
        """Check if opening this position would exceed sector concentration."""
        max_pct = self.config["risk"]["max_sector_exposure_pct"]
        total_value = self.paper_engine.balance + sum(
            p.current_value for p in self.paper_engine.positions.values()
        )

        decision_sectors = set()
        for sig in decision.signals_used:
            decision_sectors.update(sig.affected_sectors)

        for sector in decision_sectors:
            sector_exposure = sum(
                p.current_value
                for p in self.paper_engine.positions.values()
                if sector in p.sectors
            )
            if sector_exposure / max(total_value, 1) >= max_pct:
                return False

        return True

    # =========================================================
    # DASHBOARD
    # =========================================================

    def print_status(self):
        """Print current bot status."""
        self.paper_engine.print_dashboard()
        self.attribution.print_report()
        stats = self.paper_engine.get_stats()
        logger.info(
            f"Win rate: {stats.win_rate:.1f}% | "
            f"Total P&L: ${stats.total_pnl:+,.2f} | "
            f"Sharpe: {stats.sharpe_ratio:.2f} | "
            f"Halted: {self._halted}"
        )

        # Suggest weight adjustments based on performance
        suggested = self.attribution.suggest_weights(self.config["signal_weights"])
        if suggested != self.config["signal_weights"]:
            logger.info(f"Suggested weight adjustment: {suggested}")


def main():
    parser = argparse.ArgumentParser(description="PolyTrader — Fully Autonomous Prediction Market Bot")
    parser.add_argument("--live", action="store_true", help="Run in live trading mode")
    parser.add_argument("--dashboard", action="store_true", help="Show dashboard and run bot with web UI")
    parser.add_argument("--dashboard-only", action="store_true", help="Show text dashboard only (no web)")
    parser.add_argument("--port", type=int, default=8501, help="Dashboard port (default: 8501)")
    args = parser.parse_args()

    if args.dashboard_only:
        engine = PaperTradingEngine(
            initial_balance=DEFAULT_CONFIG["paper_trading"]["initial_balance"],
            db_path=DEFAULT_CONFIG["paper_trading"]["db_path"],
        )
        engine.print_dashboard()
        return

    if args.live:
        logger.warning("LIVE MODE — Real money will be used!")
        confirm = input("Type 'YES' to confirm: ")
        if confirm != "YES":
            print("Cancelled.")
            return

    trader = PolyTrader(live_mode=args.live)

    # Web dashboard baslat
    if args.dashboard:
        try:
            from dashboard.server import start_dashboard, set_health_monitor
            from dashboard.health_monitor import HealthMonitor

            # Health monitor olustur
            health_monitor = HealthMonitor(telegram_alert=trader.telegram)
            set_health_monitor(health_monitor)
            trader._health_monitor = health_monitor

            # Web server baslat
            start_dashboard(trader, port=args.port)
            logger.info(f"Web Dashboard: http://localhost:{args.port}")
        except ImportError as e:
            logger.warning(f"Dashboard baslatilamadi (pip install fastapi uvicorn jinja2): {e}")
        except Exception as e:
            logger.error(f"Dashboard hatasi: {e}")

    asyncio.run(trader.run())


if __name__ == "__main__":
    main()
