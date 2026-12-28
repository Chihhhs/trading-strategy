import os
import sys
import time
from datetime import datetime

from trading_strategy.positions import build_position_snapshots, build_position_status_counts
from trading_strategy.shared.state import get_state_path

from . import config
from .account import sync_state_with_hl_balance
from .engine.entries import check_entries
from .engine.positions import update_positions
from .engine.protection import cancel_orphan_orders, ensure_position_protection
from .engine.reporting import print_debug_account, print_report, verify_saved_orders
from .engine.summary import build_history_metrics, build_run_summary, build_strategy_snapshot, strategy_fingerprint
from .io import load_state, record_trade_event, save_state
from .market import completed_klines, get_current_prices, get_klines, is_kline_window_fresh, load_coin_list
from .observations import advance_signal_observations, summarize_signal_observations


def ensure_live_perp_balance(state):
    if config.MODE != "live":
        return
    perp_balance = state.get("_perp_account_value")
    if perp_balance is None:
        raise RuntimeError("Unable to determine Hyperliquid perp account value for live trading")
    if perp_balance <= 0:
        raise RuntimeError("Hyperliquid perp tradable balance is 0; fund perp margin before live trading")


def maybe_log_config_mismatch(state):
    saved_params = state.get("params")
    runtime_snapshot = build_strategy_snapshot()
    if not isinstance(saved_params, dict):
        return
    mismatches = {
        key: {"saved": saved_params.get(key), "runtime": runtime_snapshot.get(key)}
        for key in ("entry_order_type", "leverage", "risk_per_trade", "max_positions")
        if saved_params.get(key) != runtime_snapshot.get(key)
    }
    if mismatches:
        record_trade_event(
            "config_mismatch",
            saved_params=saved_params,
            strategy_snapshot=runtime_snapshot,
            mismatches=mismatches,
        )


def advance_paper_signal_observations(state, coins):
    """Resolve paper observations only after current-cycle signal collection."""
    if config.MODE != "paper" or not config.STRATEGY.get("signal_observation_enabled", False):
        return []
    symbols = {coin["name"]: coin["symbol"] for coin in coins}
    cache = state.setdefault("_data_cache", {})
    for observation in state.get("_signal_observations_pending", []):
        coin = observation.get("coin")
        if coin in cache or coin not in symbols:
            continue
        cache[coin] = get_klines(symbols[coin], 60) or []
    # Outcomes are anchored on completed bars and may only resolve on completed bars.
    return advance_signal_observations(state, {coin: completed_klines(bars) for coin, bars in cache.items()})


def load_paper_position_klines(state):
    """Give paper positions the bars their strategy exits need.

    Paper only: live strategy exits stay unwired until an explicit live review.
    """
    cache = state.setdefault("_data_cache", {})
    if config.MODE != "paper":
        return cache
    for pos in state.get("positions", []):
        coin = pos["coin"]
        klines = get_klines(f"{coin}USDT", 60)
        if is_kline_window_fresh(klines):
            cache[coin] = klines
        else:
            record_trade_event("paper_exit_klines_unavailable", coin=coin)
    return cache


def build_protection_blockers(protection_summary):
    blocker_fields = (
        ("ambiguous_protection", "ambiguous_protection_count"),
        ("verification_unknown", "verification_unknown_count"),
        ("protection_repair_failed", "protection_repair_failed_count"),
        ("protection_update_failed", "protection_update_failed_count"),
        ("missing_protection", "protection_missing_count"),
    )
    blockers = [
        {"reason": reason, "count": protection_summary.get(field, 0)}
        for reason, field in blocker_fields
        if protection_summary.get(field, 0)
    ]
    if blockers:
        return blockers
    return [
        {
            "reason": "unprotected_positions",
            "count": protection_summary.get("unprotected_positions_count", 0),
        }
    ]


def run_collector_once():
    """Refresh raw paper market data without producing decisions or positions."""
    state = load_state()
    try:
        coins = load_coin_list()
        prices = get_current_prices(coins)
        cache = state.setdefault("_data_cache", {})
        valid_klines = 0
        for coin in coins:
            klines = get_klines(coin["symbol"], 60) or []
            if klines:
                cache[coin["name"]] = klines
            if len(klines) >= 50:
                valid_klines += 1
        summary = {
            "paper_profile": config.get_paper_profile(),
            "coins_scanned": len(coins),
            "priced_coins": len(prices),
            "priced_ratio": round(len(prices) / len(coins), 4) if coins else 0.0,
            "valid_klines": valid_klines,
            "cached_coins": len(cache),
            "positions_opened": 0,
            "decisions_observed": 0,
        }
        record_trade_event("collector_summary", **summary)
        print(
            f'collector: {summary["coins_scanned"]} coins | '
            f'{summary["priced_coins"]} priced | {summary["valid_klines"]} with usable K-lines'
        )
        return state
    finally:
        save_state(state)


def run_once():
    state = load_state()
    history_start_index = len(state.get("history") or [])
    try:
        if config.MODE == "live":
            state = sync_state_with_hl_balance(state)
        ensure_live_perp_balance(state)
        maybe_log_config_mismatch(state)
        coins = load_coin_list()
        prices = get_current_prices(coins)
        for pos in state.get("positions", []):
            if pos.get("coin") in prices:
                pos["current_price"] = prices[pos["coin"]]
        cancel_summary = cancel_orphan_orders(state) if config.MODE == "live" else {
            "orphan_orders_detected_count": 0,
            "orphan_orders_canceled_count": 0,
            "orphan_order_cancel_failures": 0,
            "stale_positions_count": 0,
            "unknown_orders_count": 0,
        }
        protection_summary = ensure_position_protection(state) if config.MODE == "live" else {
            "adopted_positions_count": 0,
            "exchange_open_orders_count": 0,
            "managed_orders_count": 0,
            "orphan_orders_detected_count": 0,
            "orphan_orders_canceled_count": 0,
            "orphan_order_cancel_failures": 0,
            "sl_replaced_count": 0,
            "protection_missing_count": 0,
            "tpsl_missing_count": 0,
            "protection_repaired_count": 0,
            "tpsl_repaired_count": 0,
            "unprotected_positions_count": 0,
            "protection_checked_count": 0,
            "ambiguous_protection_count": 0,
            "verification_unknown_count": 0,
            "protection_repair_failed_count": 0,
            "protection_update_failed_count": 0,
        }

        strategy_snapshot = build_strategy_snapshot()
        runtime_fingerprint = strategy_fingerprint(strategy_snapshot)
        record_trade_event(
            "run_started",
            mode=config.MODE,
            entry_order_type=config.STRATEGY["entry_order_type"],
            balance=state.get("balance"),
            balance_source=state.get("_balance_source"),
            positions=len(state.get("positions", [])),
            strategy_snapshot=strategy_snapshot,
            strategy_fingerprint=runtime_fingerprint,
        )
        record_trade_event(
            "account_snapshot",
            mode=config.MODE,
            entry_order_type=config.STRATEGY["entry_order_type"],
            balance=state.get("balance"),
            balance_source=state.get("_balance_source"),
            perp_account_value=state.get("_perp_account_value"),
            spot_account_value=state.get("_spot_account_value"),
            balance_warning=state.get("_balance_warning"),
            positions=len(state.get("positions", [])),
            strategy_snapshot=strategy_snapshot,
            strategy_fingerprint=runtime_fingerprint,
        )

        print(
            f'\n[{datetime.now().strftime("%Y-%m-%d %H:%M")}] '
            f'balance: ${state["balance"]:.2f} | positions: {len(state["positions"])}'
        )
        print(f"  market data source: {config.get_market_data_source()}")
        print(f'  balance source: {state.get("_balance_source", "local_state")}')
        print(f'  perp account value: {state.get("_perp_account_value")}')
        print(f'  spot account value: {state.get("_spot_account_value")}')

        update_positions(state, prices, load_paper_position_klines(state))

        today = datetime.now().strftime("%Y-%m-%d")
        today_pnl = sum(
            h.get("pnl", 0)
            for h in state.get("history", [])
            if h.get("exit_time", "").startswith(today)
        )
        if today_pnl < -state["balance"] * 0.05:
            print(f"  daily loss limit hit: {today_pnl:.2f}")
            entry_summary = build_run_summary()
            entry_summary["daily_loss_limit_hit"] = True
            entry_summary["coins_scanned"] = len(coins)
            entry_summary["priced_coins"] = len(prices)
            if entry_summary["coins_scanned"]:
                entry_summary["priced_ratio"] = round(
                    entry_summary["priced_coins"] / entry_summary["coins_scanned"], 4
                )
            entry_summary["top_blockers"] = [{"reason": "daily_loss_limit", "count": 1}]
        elif protection_summary["unprotected_positions_count"] > 0:
            print("  unprotected positions detected; skipping new entries")
            entry_summary = build_run_summary()
            entry_summary["coins_scanned"] = len(coins)
            entry_summary["priced_coins"] = len(prices)
            if entry_summary["coins_scanned"]:
                entry_summary["priced_ratio"] = round(
                    entry_summary["priced_coins"] / entry_summary["coins_scanned"], 4
                )
            entry_summary["top_blockers"] = build_protection_blockers(protection_summary)
        else:
            entry_summary = check_entries(state, coins)

        # Keep snapshots and the human-readable report aligned with the prices
        # used by update_positions(). This also covers mocked update_positions
        # calls in diagnostics/tests.
        for pos in state["positions"]:
            if pos["coin"] in prices:
                pos["current_price"] = prices[pos["coin"]]

        for outcome in advance_paper_signal_observations(state, coins):
            record_trade_event("trend_signal_outcome_observed", mode=config.MODE, **outcome)
        if config.MODE == "paper" and config.STRATEGY.get("signal_observation_enabled", False):
            entry_summary.update(
                summarize_signal_observations(
                    state,
                    config.STRATEGY.get("signal_observation_min_samples", 30),
                )
            )

        entry_summary.setdefault("exchange_open_orders_count", state.get("_exchange_open_orders_count", 0))
        entry_summary.setdefault("managed_orders_count", len(state.get("managed_orders") or []))
        entry_summary.setdefault("daily_loss_limit_hit", False)
        entry_summary.update(cancel_summary)
        entry_summary.update(protection_summary)
        entry_summary["stale_positions_count"] = len(state.get("_stale_positions") or [])
        entry_summary["unknown_orders_count"] = sum(
            1
            for order in (state.get("managed_orders") or [])
            if order.get("order_role") in {"orphan_unknown", "orphan"}
        )
        positions = state.get("positions", [])
        entry_summary["positions_count"] = len(positions)
        entry_summary["protected_positions_count"] = sum(
            1 for position in positions if position.get("protection_status") == "protected"
        )
        entry_summary["has_unprotected_positions"] = bool(
            entry_summary.get("unprotected_positions_count", 0)
        ) or any(position.get("protection_status") == "repair_failed" for position in positions)
        entry_summary["max_positions"] = config.STRATEGY.get("max_positions")
        entry_summary["position_status_counts"] = build_position_status_counts(
            positions,
            mode=config.MODE,
        )
        entry_summary["position_snapshots"] = build_position_snapshots(
            positions,
            mode=config.MODE,
        )
        entry_summary.update(build_history_metrics(state.get("history"), history_start_index))
        entry_summary.update(
            {
                "strategy_fingerprint": runtime_fingerprint,
                "timeframe": config.STRATEGY.get("timeframe"),
                "coin_universe": strategy_snapshot.get("coin_universe"),
                "fee_bps_assumption": config.STRATEGY.get("fee_bps", 4.5),
                "slippage_bps_assumption": config.STRATEGY.get("slippage_bps", 2.0),
            }
        )

        record_trade_event("run_summary", strategy_snapshot=strategy_snapshot, **entry_summary)
        print_report(state)
        return state
    finally:
        save_state(state)


def run_loop(interval_minutes=5, max_runs=None):
    runs = 0
    while True:
        try:
            run_once()
            runs += 1
            if max_runs is not None and runs >= max_runs:
                record_trade_event("loop_completed", runs=runs)
                print(f"\nLoop completed after {runs} run(s)")
                break
        except KeyboardInterrupt:
            record_trade_event("loop_stopped", reason="keyboard_interrupt")
            print("\nLoop stopped")
            break
        except Exception as exc:
            record_trade_event("loop_error", reason=str(exc))
            print(f"\n[ERROR] {exc}")
        print(f"\nSleeping {interval_minutes} minute(s) before next run...")
        time.sleep(max(interval_minutes, 1) * 60)


def main():
    args = sys.argv[1:]
    interval_minutes = next(
        (int(arg.split("=", 1)[1]) for arg in args if arg.startswith("--interval-minutes=")),
        5,
    )
    loop_runs = next(
        (int(arg.split("=", 1)[1]) for arg in args if arg.startswith("--loop-runs=")),
        None,
    )
    if "--live" in args:
        config.set_mode("live")
        if not config.get_private_key():
            print("Missing HL_PRIVATE_KEY")
            sys.exit(1)
        if not config.get_account_address():
            print("Live mode requires HL_ACCOUNT_ADDRESS")
            sys.exit(1)
        print("Running in live mode")
    if "--collector" in args:
        if config.MODE != "paper" or config.get_paper_profile() != "collector":
            raise RuntimeError("--collector must be run through apps/runners/paper_collector.py")
        run_collector_once()
        return
    if "--reset" in args:
        path = get_state_path(config.get_state_dir())
        if os.path.exists(path):
            os.remove(path)
        print("State reset")
        return
    if "--report" in args:
        state = load_state()
        if config.MODE == "live":
            state = sync_state_with_hl_balance(state)
        print_report(state)
        return
    if "--debug-account" in args:
        print_debug_account()
        return
    if "--verify-orders" in args:
        verify_saved_orders()
        return
    if "--loop" in args:
        run_loop(interval_minutes, loop_runs)
    else:
        run_once()
