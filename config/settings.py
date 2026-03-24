"""
PolyTrader Configuration
Multi-signal prediction market trading bot
"""
import os
from dotenv import load_dotenv

load_dotenv()

DEFAULT_CONFIG = {
    # === LLM Settings ===
    "llm_provider": "openai",  # "openai", "anthropic", "google"
    "deep_think_llm": "gpt-4o",
    "quick_think_llm": "gpt-4o-mini",

    # === Polymarket ===
    "polymarket": {
        "clob_url": "https://clob.polymarket.com",
        "gamma_url": "https://gamma-api.polymarket.com",
        "chain_id": 137,  # Polygon
        "polygon_rpc": "https://polygon-rpc.com",
    },

    # === Paper Trading ===
    "paper_trading": {
        "enabled": True,  # Start in paper mode
        "initial_balance": 10_000.0,  # $10K demo
        "db_path": "./paper_trades.db",
    },

    # === Tweet Monitoring ===
    "twitter": {
        "tracked_accounts": [
            "elonmusk",
            "realDonaldTrump",
            "JeromePowell",       # Fed Chair (unofficial)
            "SecYellen",          # Treasury Secretary
            "GaryGensler",        # SEC Chair
            "CathieDWood",        # ARK Invest
            "saborman",           # Michael Saylor
            "jamie_dimon_fan",    # JPM tracking
        ],
        "poll_interval_seconds": 30,
        "sentiment_threshold": 0.3,  # Min abs sentiment to trigger
    },

    # === Capitol Trades ===
    "capitol_trades": {
        "poll_interval_seconds": 3600,  # Check every hour
        "min_trade_amount": 50_000,  # Only track trades > $50K
        "track_committees": True,
        "important_committees": [
            "Armed Services",
            "Energy and Commerce",
            "Financial Services",
            "Intelligence",
            "Foreign Affairs",
        ],
    },

    # === News / Geopolitical ===
    "news": {
        "sources": ["newsapi", "rss"],
        "geopolitical_keywords": [
            "iran", "war", "sanctions", "tariff", "nato",
            "china", "taiwan", "oil", "opec", "hormuz",
            "nuclear", "fed", "interest rate", "inflation",
        ],
        "poll_interval_seconds": 120,
    },

    # === Signal Weights ===
    # Keys MUST match signal source names exactly
    # Capitol trades downweighted: 30-45 day disclosure lag makes info stale
    "signal_weights": {
        "tweet": 0.25,
        "capitol_trades": 0.10,          # Stale info (30-45d lag), low weight
        "geopolitical": 0.25,
        "mirofish": 0.15,
        "financial_data": 0.10,          # Sector ETFs, Fear&Greed
        "cross_sentiment": 0.05,         # Reddit/HN, low predictive power
        "ensemble": 0.10,                # LLM ensemble forecast
    },

    # === Trading ===
    "trading": {
        "min_signal_score": 0.6,   # Min combined score to trade
        "max_position_pct": 0.05,  # Max 5% of capital per trade
        "daily_loss_limit_pct": 0.10,  # Stop trading at 10% daily loss
        "kelly_fraction": 0.25,    # Quarter Kelly for safety
    },

    # === Risk Management ===
    "risk": {
        "max_open_positions": 10,
        "max_sector_exposure_pct": 0.20,  # Max 20% in one sector
        "stop_loss_pct": 0.15,  # Exit at 15% loss
        "take_profit_pct": 0.40,  # Exit at 40% gain
        "correlation_check": True,
    },
}


def get_api_keys():
    """Load API keys from environment."""
    return {
        "openai_api_key": os.getenv("OPENAI_API_KEY"),
        "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY"),
        "polygon_private_key": os.getenv("POLYGON_WALLET_PRIVATE_KEY"),
        "newsapi_key": os.getenv("NEWSAPI_API_KEY"),
        "alpha_vantage_key": os.getenv("ALPHA_VANTAGE_API_KEY"),
    }
