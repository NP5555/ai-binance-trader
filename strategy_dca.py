from dataclasses import dataclass


@dataclass
class StrategyDecision:
    should_buy: bool
    reason: str


def decide_dca(*, current_price: float, last_buy_price: float | None, drop_pct_to_buy: float) -> StrategyDecision:
    if current_price <= 0:
        return StrategyDecision(False, "Invalid current price.")

    if last_buy_price is None:
        return StrategyDecision(True, "No previous buy recorded. DCA entry allowed.")

    if drop_pct_to_buy <= 0:
        return StrategyDecision(True, f"DCA interval buy enabled (DROP_PCT_TO_BUY={drop_pct_to_buy}).")

    target_price = last_buy_price * (1 - (drop_pct_to_buy / 100.0))
    if current_price <= target_price:
        drop = ((last_buy_price - current_price) / last_buy_price) * 100
        return StrategyDecision(
            True,
            f"Price dropped {drop:.2f}% from last buy ({last_buy_price:.4f} -> {current_price:.4f}); target drop {drop_pct_to_buy:.2f}% reached.",
        )

    distance = ((current_price - target_price) / target_price) * 100
    return StrategyDecision(
        False,
        f"Price has not dropped enough. current={current_price:.4f}, last_buy={last_buy_price:.4f}, target<={target_price:.4f} (need {drop_pct_to_buy:.2f}% drop, {distance:.2f}% above target).",
    )
