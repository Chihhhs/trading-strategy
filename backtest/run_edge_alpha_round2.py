#!/usr/bin/env python3
"""Round 2: momentum variants with filters and hybrid signals."""

from __future__ import annotations
import json, math, sys
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.independent_lab import _aligned_closes, _aligned_funding, load_fixture, load_funding_fixture

FOLD_BARS = 720
HOLDOUT_BARS = 720
BARS_PER_YEAR = math.sqrt(2190.0)
COST_RATE = 6.5 / 10_000.0

def load_data():
    fixture = load_fixture(ROOT / "data/clean_room/edge_alpha_20coin_4h.json")
    data = {c.upper(): bars for c, bars in fixture["data"].items()}
    funding_raw = {}
    for mp in ("data/clean_room/hyperliquid_4h_funding.json",
               "data/clean_room/cross_sectional_momentum_unseen_4h_funding.json"):
        manifest = json.loads((ROOT / mp).read_text())
        dd = Path(manifest["data_directory"].replace("\\", "/"))
        if not dd.is_dir():
            dd = (ROOT / mp).parent / dd.name
        for coin in manifest["completed_coins"]:
            funding_raw[coin.upper()] = json.loads((dd / f"{coin}.json").read_text())
    timestamps, closes = _aligned_closes(data)
    funding = _aligned_funding(timestamps, closes, funding_raw)
    return timestamps, closes, funding, sorted(closes)

def sharpe(returns):
    if len(returns) < 2: return 0.0
    s = pstdev(returns)
    return mean(returns) / s * BARS_PER_YEAR if s > 0 else 0.0

def max_dd(equity_curve):
    peak = equity_curve[0] if equity_curve else 1.0
    mdd = 0.0
    for e in equity_curve:
        if e > peak: peak = e
        dd = (peak - e) / peak
        if dd > mdd: mdd = dd
    return mdd * 100.0

# --- Variant signals ---

def sig_momentum_btc_regime(ts, cl, fd, idx, lookback=84, btc_lb=42):
    """Cross-sectional momentum but only when BTC trend is up."""
    btc_ret = cl["BTC"][idx] / cl["BTC"][idx - btc_lb] - 1.0
    if btc_ret < 0:
        return {}
    scores = {c: cl[c][idx] / cl[c][idx-lookback] - 1.0 for c in cl}
    ranked = sorted(scores, key=lambda c: scores[c])
    w = 1.0/6
    return {c: -w for c in ranked[:3]} | {c: w for c in ranked[-3:]}

def sig_momentum_low_vol_filter(ts, cl, fd, idx, lookback=84, vol_lb=18):
    """Momentum top/bottom 3, but skip coins with vol above the universe median * 2."""
    scores = {}
    vols = {}
    for c in cl:
        scores[c] = cl[c][idx] / cl[c][idx-lookback] - 1.0
        vals = cl[c]
        rets = [vals[i]/vals[i-1]-1.0 for i in range(idx-vol_lb+1, idx+1) if vals[i-1]!=0]
        vols[c] = pstdev(rets) if len(rets)>1 else 999.0
    med_vol = sorted(vols.values())[len(vols)//2]
    eligible = [c for c in cl if vols[c] <= med_vol * 2.0]
    if len(eligible) < 6:
        return {}
    ranked = sorted(eligible, key=lambda c: scores[c])
    w = 1.0/6
    return {c: -w for c in ranked[:3]} | {c: w for c in ranked[-3:]}

def sig_momentum_carry_hybrid(ts, cl, fd, idx, lookback=84):
    """Score = momentum rank + carry bonus (negative funding gets boost)."""
    mom_scores = {c: cl[c][idx]/cl[c][idx-lookback] - 1.0 for c in cl}
    fund_scores = {}
    for c in cl:
        window = fd[c][max(0,idx-42):idx]
        fund_scores[c] = mean(window) if window else 0.0
    # Normalize each to z-score.
    def zscore(d):
        vals = list(d.values())
        m = mean(vals); s = pstdev(vals) if len(vals)>1 else 1.0
        return {k:(v-m)/max(s,1e-9) for k,v in d.items()}
    zm = zscore(mom_scores); zf = zscore(fund_scores)
    combined = {c: zm.get(c,0)*0.7 - zf.get(c,0)*0.3 for c in cl}
    ranked = sorted(combined, key=lambda c: combined[c])
    w=1.0/6
    return {c:-w for c in ranked[:3]} | {c:w for c in ranked[-3:]}

def sig_momentum_fast_rebalance(ts, cl, fd, idx, lookback=42, top_n=5):
    """Faster lookback, more coins, more diversification."""
    scores = {c: cl[c][idx]/cl[c][idx-lookback] - 1.0 for c in cl}
    ranked = sorted(scores, key=lambda c: scores[c])
    w = 1.0/(top_n*2)
    weights = {c:-w for c in ranked[:top_n]}
    weights.update({c:w for c in ranked[-top_n:]})
    return weights

def sig_dual_momentum(ts, cl, fd, idx, lookback=84):
    """Only long coins with positive absolute momentum; only short negative ones."""
    scores = {c: cl[c][idx]/cl[c][idx-lookback] - 1.0 for c in cl}
    ranked = sorted(scores, key=lambda c: scores[c], reverse=True)
    w = 1.0/6
    weights = {}
    longs = [c for c in ranked if scores[c] > 0][:3]
    shorts = [c for c in reversed(ranked) if scores[c] < 0][:3]
    n_legs = len(longs) + len(shorts)
    if n_legs == 0: return {}
    per_leg = 0.5 / max(len(longs), len(shorts), 1)
    for c in longs: weights[c] = per_leg
    for c in shorts: weights[c] = -per_leg
    return weights

VARIANTS = {
    "mom_btc_regime": sig_momentum_btc_regime,
    "mom_vol_filter": sig_momentum_low_vol_filter,
    "mom_carry_hybrid": sig_momentum_carry_hybrid,
    "mom_fast_diversified": sig_momentum_fast_rebalance,
    "dual_momentum": sig_dual_momentum,
}

def run_segment(fn, ts, cl, fd, start, end, rebalance=6):
    equity=1.0;returns=[];equity_curve=[];weights={}
    for idx in range(start,end):
        bar_ret=sum(w*(cl[c][idx]/cl[c][idx-1]-1.0) for c,w in weights.items() if idx>0 and cl[c][idx-1]!=0)
        fund_cost=-sum(w*fd[c][idx] for c,w in weights.items())
        net=bar_ret+fund_cost
        equity*=(1.0+net);returns.append(net)
        if (idx-start+1)%rebalance==0 and idx<end-1:
            nw=fn(ts,cl,fd,idx)
            turn=sum(abs(nw.get(c,0)-weights.get(c,0)) for c in set(weights)|set(nw))
            equity*=max(1-turn*COST_RATE,0)
            weights=nw
        equity_curve.append(equity)
    return {"net_pnl_pct":round((equity-1)*100,2),"max_drawdown_pct":round(max_dd(equity_curve),2),"sharpe":round(sharpe(returns),3)}

def main():
    ts,cl,fd,coins=load_data()
    total=len(ts);dev_end=total-HOLDOUT_BARS
    starts=[max(100,dev_end-FOLD_BARS*i) for i in range(5,0,-1)]
    segs=[(f"fold_{i}",s,min(s+FOLD_BARS,dev_end)) for i,s in enumerate(starts,1)]
    segs.append(("locked_holdout",dev_end,total))
    report={"schema_version":1,"research_id":"edge_alpha_round2_variants","execution_authorized":False,"signals":{}}
    print(f"Universe: {len(coins)} | bars: {total}\n")
    for name,fn in VARIANTS.items():
        results=[run_segment(fn,ts,cl,fd,s,e)|{"segment":n} for n,s,e in segs]
        holdout=[r for r in results if "holdout" in r["segment"]][0]
        dev=[r for r in results if "fold" in r["segment"]]
        pos=sum(r["net_pnl_pct"]>0 for r in dev)
        ok=pos>=4 and holdout["net_pnl_pct"]>0 and holdout["max_drawdown_pct"]<=25
        report["signals"][name]={"segments":results,"positive_dev_folds":f"{pos}/5",
                                  "holdout_net_pct":holdout["net_pnl_pct"],
                                  "holdout_dd_pct":holdout["max_drawdown_pct"],"gate_passed":ok}
        status="PASS" if ok else "FAIL"
        print(f"{name:24s} | folds {pos}/5 | holdout {holdout['net_pnl_pct']:+7.2f}% DD {holdout['max_drawdown_pct']:5.1f}% Sharpe {holdout['sharpe']:+.2f} | {status}")
    out=ROOT/"data/research_artifacts/edge_alpha_round2_screening.json"
    out.write_text(json.dumps(report,indent=2)+"\n")
    print(f"\nOutput: {out}")

if __name__=="__main__":
    main()
