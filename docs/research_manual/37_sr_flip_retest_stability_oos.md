# S/R Flip Retest OOS Stability Audit

Research-only. Fixed event definition, execution model, fees/slippage, stop/TP and OOS split.

Best symbol removed: `TAO`

## base_oos
- trade count: 332
- expectancy R: 0.07951182402720541 (95% CI [-0.09419640875404477, 0.25174939692585135])
- profit factor: 1.1335452698936945
- win rate: 0.39457831325301207
- MFE/MAE: 1.1580494360244389 / -0.8866862203799756
- net R: 26.397925577032197
- concentration: {'best_symbol': 'TAO', 'best_symbol_net_r': 12.397551345486082, 'best_symbol_share_of_positive_r': 0.15457832230896618, 'best_month': '2026-06', 'best_month_net_r': 52.66125552437212, 'best_month_share_of_positive_r': 1.0}

## remove_2026_06
- trade count: 129
- expectancy R: -0.20359170501813909 (95% CI [-0.41507335836455406, 0.020560342178127976])
- profit factor: 0.6954417054210121
- win rate: 0.3023255813953488
- MFE/MAE: 0.9574346075521257 / -0.9556575845571389
- net R: -26.26332994733994
- concentration: {'best_symbol': 'HYPE', 'best_symbol_net_r': 3.969523659298317, 'best_symbol_share_of_positive_r': 0.15543320480879522, 'best_month': '2026-05', 'best_month_net_r': -7.527539028809457, 'best_month_share_of_positive_r': None}

## remove_best_symbol
- trade count: 325
- expectancy R: 0.04307807455860342 (95% CI [-0.1166610789039903, 0.19498743252102288])
- profit factor: 1.0708269197103613
- win rate: 0.38153846153846155
- MFE/MAE: 1.1384861945739757 / -0.8964992818543656
- net R: 14.000374231546113
- concentration: {'best_symbol': 'ATOM', 'best_symbol_net_r': 7.916810039572889, 'best_symbol_share_of_positive_r': 0.11675877199413684, 'best_month': '2026-06', 'best_month_net_r': 42.246042577831915, 'best_month_share_of_positive_r': 1.0}

## non_overlapping
- trade count: 332
- expectancy R: 0.07951182402720541 (95% CI [-0.09419640875404477, 0.25174939692585135])
- profit factor: 1.1335452698936945
- win rate: 0.39457831325301207
- MFE/MAE: 1.1580494360244389 / -0.8866862203799756
- net R: 26.397925577032197
- concentration: {'best_symbol': 'TAO', 'best_symbol_net_r': 12.397551345486082, 'best_symbol_share_of_positive_r': 0.15457832230896618, 'best_month': '2026-06', 'best_month_net_r': 52.66125552437212, 'best_month_share_of_positive_r': 1.0}

## global_portfolio_non_overlapping_diagnostic
- trade count: 9
- expectancy R: 1.145589096180006 (95% CI [0.47406642521734393, 1.7960065815769275])
- profit factor: 6.050183278066037
- win rate: 0.7777777777777778
- MFE/MAE: 1.7168785148427588 / -0.450812253756683
- net R: 10.310301865620053
- concentration: {'best_symbol': 'ETH', 'best_symbol_net_r': 2.428917465887447, 'best_symbol_share_of_positive_r': 0.21457064971795833, 'best_month': '2026-05', 'best_month_net_r': 4.898672495083431, 'best_month_share_of_positive_r': 0.4751240612477283}

## Base OOS breakdown
### by_direction
- long: n=151, expectancy=-0.14585450913700618, PF=0.7861685045058713, net R=-22.02403087968793
- short: n=181, expectancy=0.26752462130784604, PF=1.5114647406020376, net R=48.42195645672013
### by_regime
- bear: n=111, expectancy=0.3846298871342562, PF=1.856231438633631, net R=42.69391747190244
- bull: n=108, expectancy=-0.03815434052771342, PF=0.9400811626945187, net R=-4.12066877699305
- sideways: n=113, expectancy=-0.10774622228209903, PF=0.8459537631722265, net R=-12.17532311787719
### by_month
- 2026-05: n=72, expectancy=-0.10454915317790915, PF=0.8527447838666495, net R=-7.527539028809459
- 2026-06: n=203, expectancy=0.2594150518441977, PF=1.4725691837017907, net R=52.66125552437214
- 2026-07: n=57, expectancy=-0.3286980862900084, PF=0.46644732876169726, net R=-18.73579091853048

Decision: `SR_RETEST_EDGE_IS_CONCENTRATED`
