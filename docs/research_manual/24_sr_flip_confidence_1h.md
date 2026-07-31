# S/R Flip Retest Confidence Segmentation, 1h

Status: research-only. `execution_authorized=false`.

Question:

> When is the base S/R Flip Retest setup already strong enough to trade without
> additional filters?

The study does not search for indicators or optimize parameters. Every event is
assigned a fixed confidence score from four signal-time checks:

- breakout quality: breakout range is at least 1 ATR and the directional close
  location is at least 75% of the candle range;
- retest depth: close displacement from the level is at most 0.5 breakout ATR;
- reaction speed: retest arrives within 3 bars;
- structure cleanliness: at least 75% of intervening closes hold beyond the
  breakout level plus the fixed 0.25 ATR tolerance.

Three or four checks is High, exactly two is Medium, and zero or one is Low.
The values are observed at the retest signal bar only. A next-bar-open replay
uses 4.5 bps fee, 2 bps slippage, fixed stop, and fixed 2R target.

Dynamic Reference is evaluated only for Medium events. It is defined without a
new indicator as direction-aligned existing regime context plus breadth of at
least 0.5. It is compared with the unfiltered Medium group using expectancy,
win rate, profit factor, drawdown, costs, OOS results, and symbol/month/regime
concentration.

Run:

```powershell
$env:PYTHONPATH = "src"
python backtest/sr_flip_confidence_study.py --data-path data/historical_prices/binance_1h_240d_live_38coins.json --output data/research_artifacts/sr_flip_confidence_1h.json
```
