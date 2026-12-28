#!/usr/bin/env python3
"""Fast multi-signal screening on the 20-coin edge alpha dataset."""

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

def sig_momentum_trend(ts, cl, fd, idx, lookback=84):
    scores = {c: cl[c][idx] / cl[c][idx-lookback] - 1.0 for c in cl}
    ranked = sorted(scores, key=lambda c: scores[c])
    w = 1.0 / 6.0
    return {c: -w for c in ranked[:3]} | {c: w for c in ranked[-3:]}

def sig_mean_reversion(ts, cl, fd, idx, lookback=6):
    scores = {c: cl[c][idx] / cl[c][idx-lookback] - 1.0 for c in cl}
    ranked = sorted(scores, key=lambda c: scores[c])
    w = 1.0 / 6.0
    return {c: w for c in ranked[:3]} | {c: -w for c in ranked[-3:]}

def sig_vol_regime_long(ts, cl, fd, idx, vol_lb=18, pct_window=500):
    if idx < vol_lb + pct_window // 2: return {}
    vols_now = []
    for c in list(cl)[:5]:
        vals = cl[c]
        rets = [vals[i]/vals[i-1]-1.0 for i in range(idx-vol_lb+1,idx+1) if vals[i-1]!=0]
        vols_now.append(pstdev(rets) if len(rets)>1 else 0.0)
    cur = mean(vols_now)
    hist_start = max(vol_lb, idx - pct_window)
    step = max(1,(idx-hist_start)//40)
    hist = []
    for hi in range(hist_start, idx, step):
        if hi < vol_lb: continue
        vs=[]
        for c in list(cl)[:3]:
            vals=cl[c]
            rs=[vals[i]/vals[i-1]-1.0 for i in range(hi-vol_lb,hi) if vals[i-1]!=0]
            vs.append(pstdev(rs) if len(rs)>1 else 0.0)
        hist.append(mean(vs))
    if not hist or cur <= sorted(hist)[int(len(hist)*0.7)]: return {}
    n=len(cl); w=1.0/n
    return {c:w for c in cl}

def sig_ema_cross_trend(ts, cl, fd, idx, fast=21, slow=84):
    weights={}
    for c in cl:
        vals=cl[c]
        if idx<slow: continue
        sma_s=mean(vals[idx-slow:idx]); sma_f=mean(vals[idx-fast:idx])
        if sma_f>sma_s*1.01: weights[c]=1.0
        elif sma_f<sma_s*0.99: weights[c]=-1.0
    total=sum(abs(w) for w in weights.values())
    if total==0:return {}
    scale=0.5/total
    return {c:w*scale for c,w in weights.items()}

def sig_funding_carry(ts, cl, fd, idx, lookback=42):
    avg={c:mean(fd[c][max(0,idx-lookback):idx]) if idx>lookback else 0.0 for c in cl}
    ranked=sorted(avg,key=lambda c:avg[c]); w=1.0/6.0
    return {c:w for c in ranked[:3]} | {c:-w for c in ranked[-3:]}

SIGNALS={
    "momentum_trend":sig_momentum_trend,
    "mean_reversion":sig_mean_reversion,
    "vol_regime_long":sig_vol_regime_long,
    "ema_cross_trend":sig_ema_cross_trend,
    "funding_carry":sig_funding_carry,
}

def run_segment(fn,ts,cl,fd,start,end,rebalance=6):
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
    report={"schema_version":1,"research_id":"edge_alpha_signal_screening","execution_authorized":False,
            "universe_size":len(coins),"common_bars":total,"signals":{}}
    print(f"Universe: {len(coins)} coins | bars: {total}\n")
    for name,fn in SIGNALS.items():
        results=[run_segment(fn,ts,cl,fd,s,e)|{"segment":n} for n,s,e in segs]
        holdout=[r for r in results if "holdout" in r["segment"]][0]
        dev=[r for r in results if "fold" in r["segment"]]
        pos=sum(r["net_pnl_pct"]>0 for r in dev)
        ok=pos>=4 and holdout["net_pnl_pct"]>0 and holdout["max_drawdown_pct"]<=25
        report["signals"][name]={"segments":results,"positive_dev_folds":f"{pos}/5",
                                  "holdout_net_pct":holdout["net_pnl_pct"],
                                  "holdout_dd_pct":holdout["max_drawdown_pct"],"gate_passed":ok}
        print(f"{name:20s} | folds {pos}/5 | holdout {holdout['net_pnl_pct']:+7.2f}% DD {holdout['max_drawdown_pct']:5.1f}% | {'PASS' if ok else 'FAIL'}")
    out=ROOT/"data/research_artifacts/edge_alpha_signal_screening.json"
    out.write_text(json.dumps(report,indent=2)+"\n")
    print(f"\nOutput: {out}")

if __name__=="__main__":
    main()
