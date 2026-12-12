import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request
from typing import Any


class BinanceAPIError(RuntimeError):
    def __init__(self, status: int, payload: Any):
        super().__init__(f"Binance API error {status}: {payload}")
        self.status = status
        self.payload = payload


class BinanceClient:
    def __init__(self, api_key: str, api_secret: str, base_url: str, timeout: int = 15):
        self.api_key = api_key
        self.api_secret = (api_secret or "").encode("utf-8")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"X-MBX-APIKEY": self.api_key, "User-Agent": "ai-binance-trader/1.0"}

    def _sign(self, params: dict[str, Any]) -> str:
        query = urllib.parse.urlencode(params, doseq=True)
        return hmac.new(self.api_secret, query.encode("utf-8"), hashlib.sha256).hexdigest()

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None, signed: bool = False) -> Any:
        params = dict(params or {})
        if signed:
            params.setdefault("timestamp", int(time.time() * 1000))
            params.setdefault("recvWindow", 5000)
            params["signature"] = self._sign(params)

        query = urllib.parse.urlencode(params, doseq=True)
        url = f"{self.base_url}{path}"
        data = None
        if method.upper() in {"GET", "DELETE"}:
            if query:
                url = f"{url}?{query}"
        else:
            data = query.encode("utf-8")

        req = urllib.request.Request(url=url, data=data, method=method.upper(), headers=self._headers())
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
            except Exception:
                payload = body
            raise BinanceAPIError(e.code, payload) from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"Network error: {e}") from e

    # Public endpoints
    def ping(self) -> Any:
        return self._request("GET", "/api/v3/ping")

    def server_time(self) -> int:
        return int(self._request("GET", "/api/v3/time")["serverTime"])

    def exchange_info(self, symbol: str) -> dict[str, Any]:
        info = self._request("GET", "/api/v3/exchangeInfo", {"symbol": symbol})
        symbols = info.get("symbols", [])
        if not symbols:
            raise RuntimeError(f"Symbol not found: {symbol}")
        return symbols[0]

    def ticker_price(self, symbol: str) -> float:
        data = self._request("GET", "/api/v3/ticker/price", {"symbol": symbol})
        return float(data["price"])

    def klines(self, symbol: str, interval: str = "1h", limit: int = 100) -> list[dict[str, Any]]:
        """
        Public Spot klines.
        Returns list of dicts with open/high/low/close/volume/open_time/close_time.
        """
        raw = self._request("GET", "/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
        out = []
        for k in raw:
            out.append({
                "open_time": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "close_time": int(k[6]),
            })
        return out

    # Signed endpoints
    def account(self) -> dict[str, Any]:
        return self._request("GET", "/api/v3/account", signed=True)

    def get_balances(self) -> dict[str, float]:
        account = self.account()
        balances = {}
        for b in account.get("balances", []):
            free = float(b.get("free", 0) or 0)
            locked = float(b.get("locked", 0) or 0)
            total = free + locked
            if total > 0:
                balances[b["asset"]] = {"free": free, "locked": locked, "total": total}
        return balances

    def get_asset_balance(self, asset: str) -> dict[str, float]:
        balances = self.get_balances()
        return balances.get(asset.upper(), {"free": 0.0, "locked": 0.0, "total": 0.0})

    def create_market_buy_quote(self, symbol: str, quote_amount: float) -> dict[str, Any]:
        """
        Spot MARKET buy using quoteOrderQty (spend USDT amount).
        NOTE: This places a REAL order when called against production with trading permission.
        """
        params = {
            "symbol": symbol,
            "side": "BUY",
            "type": "MARKET",
            "quoteOrderQty": f"{quote_amount:.2f}",
            "newOrderRespType": "FULL",
        }
        return self._request("POST", "/api/v3/order", params=params, signed=True)

    def create_market_sell_qty(self, symbol: str, quantity: float, quantity_precision: int = 6) -> dict[str, Any]:
        """
        Spot MARKET sell by base-asset quantity.
        NOTE: This places a REAL order when called against production with trading permission.
        """
        qty_str = f"{quantity:.{quantity_precision}f}".rstrip('0').rstrip('.')
        params = {
            "symbol": symbol,
            "side": "SELL",
            "type": "MARKET",
            "quantity": qty_str,
            "newOrderRespType": "FULL",
        }
        return self._request("POST", "/api/v3/order", params=params, signed=True)

    def get_symbol_filters(self, symbol: str) -> dict[str, Any]:
        info = self.exchange_info(symbol)
        filters = {f["filterType"]: f for f in info.get("filters", [])}
        return {
            "baseAsset": info.get("baseAsset"),
            "quoteAsset": info.get("quoteAsset"),
            "status": info.get("status"),
            "filters": filters,
        }
