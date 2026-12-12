import os
from dataclasses import dataclass


def _load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader (no dependency). Does not override existing env vars."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def _env_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_float(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return float(val)


def _env_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return int(val)


@dataclass
class Config:
    api_key: str
    api_secret: str
    dry_run: bool
    use_testnet: bool
    symbol: str
    quote_asset: str
    buy_amount_usdt: float
    interval_seconds: int
    drop_pct_to_buy: float
    max_daily_spend_usdt: float
    min_usdt_reserve: float
    max_order_usdt: float
    max_consecutive_errors: int
    # Strategy / signals
    strategy_mode: str  # dca | signal
    signal_interval: str
    confirm_interval: str
    use_confirmation: bool
    # Exits
    stop_loss_pct: float
    take_profit_pct: float
    trailing_stop_pct: float
    # Backtest / realism
    fee_pct: float
    slippage_pct: float
    # Approval mode
    approval_mode: bool
    proposal_expires_minutes: int

    @property
    def base_url(self) -> str:
        if self.use_testnet:
            return "https://testnet.binance.vision"
        return "https://api.binance.com"


def load_config() -> Config:
    _load_dotenv()
    return Config(
        api_key=os.getenv("BINANCE_API_KEY", "").strip(),
        api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),
        dry_run=_env_bool("DRY_RUN", True),
        use_testnet=_env_bool("USE_TESTNET", False),
        symbol=os.getenv("SYMBOL", "BTCUSDT").strip().upper(),
        quote_asset=os.getenv("QUOTE_ASSET", "USDT").strip().upper(),
        buy_amount_usdt=_env_float("BUY_AMOUNT_USDT", 10.0),
        interval_seconds=_env_int("INTERVAL_SECONDS", 3600),
        drop_pct_to_buy=_env_float("DROP_PCT_TO_BUY", 0.0),
        max_daily_spend_usdt=_env_float("MAX_DAILY_SPEND_USDT", 20.0),
        min_usdt_reserve=_env_float("MIN_USDT_RESERVE", 50.0),
        max_order_usdt=_env_float("MAX_ORDER_USDT", 25.0),
        max_consecutive_errors=_env_int("MAX_CONSECUTIVE_ERRORS", 5),
        strategy_mode=os.getenv("STRATEGY_MODE", "dca").strip().lower(),
        signal_interval=os.getenv("SIGNAL_INTERVAL", "1h").strip(),
        confirm_interval=os.getenv("CONFIRM_INTERVAL", "15m").strip(),
        use_confirmation=_env_bool("USE_CONFIRMATION", True),
        stop_loss_pct=_env_float("STOP_LOSS_PCT", 2.0),
        take_profit_pct=_env_float("TAKE_PROFIT_PCT", 4.0),
        trailing_stop_pct=_env_float("TRAILING_STOP_PCT", 0.0),
        fee_pct=_env_float("FEE_PCT", 0.1),
        slippage_pct=_env_float("SLIPPAGE_PCT", 0.05),
        approval_mode=_env_bool("APPROVAL_MODE", True),
        proposal_expires_minutes=_env_int("PROPOSAL_EXPIRES_MINUTES", 30),
    )


def validate_config(cfg: Config) -> list[str]:
    errors = []
    if not cfg.api_key or cfg.api_key == "your_api_key_here":
        errors.append("BINANCE_API_KEY is missing.")
    if not cfg.api_secret or cfg.api_secret == "your_secret_here":
        errors.append("BINANCE_API_SECRET is missing.")
    if cfg.buy_amount_usdt <= 0:
        errors.append("BUY_AMOUNT_USDT must be > 0.")
    if cfg.buy_amount_usdt > cfg.max_order_usdt:
        errors.append("BUY_AMOUNT_USDT must be <= MAX_ORDER_USDT.")
    if cfg.max_order_usdt <= 0:
        errors.append("MAX_ORDER_USDT must be > 0.")
    if cfg.max_daily_spend_usdt < cfg.buy_amount_usdt:
        errors.append("MAX_DAILY_SPEND_USDT must be >= BUY_AMOUNT_USDT.")
    if cfg.interval_seconds < 10:
        errors.append("INTERVAL_SECONDS is too small (min 10).")
    if cfg.drop_pct_to_buy < 0:
        errors.append("DROP_PCT_TO_BUY must be >= 0.")
    if cfg.quote_asset != "USDT":
        errors.append("This starter bot supports USDT quote only (QUOTE_ASSET=USDT).")
    if not cfg.symbol.endswith(cfg.quote_asset):
        errors.append("SYMBOL must end with QUOTE_ASSET (e.g. BTCUSDT).")
    if cfg.strategy_mode not in {"dca", "signal"}:
        errors.append("STRATEGY_MODE must be 'dca' or 'signal'.")
    if cfg.stop_loss_pct < 0 or cfg.take_profit_pct < 0 or cfg.trailing_stop_pct < 0:
        errors.append("STOP_LOSS_PCT/TAKE_PROFIT_PCT/TRAILING_STOP_PCT must be >= 0.")
    if cfg.fee_pct < 0 or cfg.slippage_pct < 0:
        errors.append("FEE_PCT/SLIPPAGE_PCT must be >= 0.")
    return errors
