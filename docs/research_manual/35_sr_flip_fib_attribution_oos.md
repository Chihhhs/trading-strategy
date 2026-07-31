# S/R Retest vs Fib Attribution (OOS only)

Research-only; no paper/live/execution authorization.

## retest_all
- trades: 337
- net R: 22.542175291241225 (positive R 225.30603822868335, negative R -202.76386293744213)
- expectancy R: 0.06689072786718464
- median R: -1.0072894194015705
- win rate: 0.3887240356083086
- profit factor: 1.1111745207685062
- MFE/MAE R: 1.1435400388494747 / -0.8875996141808972
- 1R/2R hit rate: 0.49554896142433236 / 0.31750741839762614
- mean entry delay / risk: 1.5311572700296736 bars / 0.05945021375342906
- depth correlation (R/MFE/MAE): {'expectancy_r': -0.07107023103709899, 'mfe_r': -0.02190251327843699, 'mae_r': -0.18332771192715155}
- continuous depth distribution: {'count': 337, 'min': 0.010928961748634195, 'p10': 0.10294117647058831, 'p25': 0.1607142857142869, 'median': 0.23684210526316082, 'p75': 0.33538461538461645, 'p90': 0.4203821656050933, 'max': 0.6739130434782621, 'mean': 0.2519068474596482}
- concentration: {'top_symbol': 'TAO', 'top_symbol_net_r': 12.397551345486082, 'top_symbol_share_of_positive_r': 0.15617165120216617, 'top_period': '2026-06', 'top_period_net_r': 49.82833937438838, 'top_period_share_of_positive_r': 1.0}

## retest_and_fib
- trades: 447
- net R: -37.844866891929136 (positive R 267.4474770057174, negative R -305.2923438976465)
- expectancy R: -0.08466413174928218
- median R: -1.0152413054791802
- win rate: 0.3243847874720358
- profit factor: 0.8760372880342616
- MFE/MAE R: 1.0995145860941216 / -0.9904381363957088
- 1R/2R hit rate: 0.436241610738255 / 0.2975391498881432
- mean entry delay / risk: 1.7270693512304252 bars / 0.03309824544315002
- depth correlation (R/MFE/MAE): {'expectancy_r': 0.05363585323603298, 'mfe_r': 0.1288259290975818, 'mae_r': 0.0182747910906255}
- continuous depth distribution: {'count': 447, 'min': 0.08823529411764783, 'p10': 0.2658772874058134, 'p25': 0.3411764705882355, 'median': 0.41477272727273, 'p75': 0.4782608695652177, 'p90': 0.5868686868686868, 'max': 2.1809851088202654, 'mean': 0.4240276685822676}
- concentration: {'top_symbol': 'NEAR', 'top_symbol_net_r': 7.307737671841786, 'top_symbol_share_of_positive_r': 0.1854427077625978, 'top_period': '2026-05', 'top_period_net_r': -7.689994807682791, 'top_period_share_of_positive_r': None}

## retest_rejected_by_fib
- trades: 315
- net R: 25.495920319613372 (positive R 212.3930478705216, negative R -186.8971275509082)
- expectancy R: 0.0809394295860742
- median R: -1.0058154931984962
- win rate: 0.3904761904761905
- profit factor: 1.1364168655436861
- MFE/MAE R: 1.1343850446664303 / -0.8774802613558408
- 1R/2R hit rate: 0.49206349206349204 / 0.32063492063492066
- mean entry delay / risk: 1.415873015873016 bars / 0.06248809874803829
- depth correlation (R/MFE/MAE): {'expectancy_r': -0.03369584670255081, 'mfe_r': -0.002910335211064013, 'mae_r': -0.14269757596595728}
- continuous depth distribution: {'count': 315, 'min': 0.010928961748634195, 'p10': 0.09632446134347049, 'p25': 0.14788732394366097, 'median': 0.20969147638138308, 'p75': 0.2735493594574228, 'p90': 0.33070866141732147, 'max': 0.38095238095238304, 'mean': 0.21155074199855858}
- concentration: {'top_symbol': 'ATOM', 'top_symbol_net_r': 11.02001581255378, 'top_symbol_share_of_positive_r': 0.1641733477529354, 'top_period': '2026-06', 'top_period_net_r': 35.532060229585774, 'top_period_share_of_positive_r': 1.0}

## Existing execution model: retest_and_fib
- trades: 429
- expectancy R: -0.074312982736649
- mean entry delay / risk: 2.344988344988345 bars / 0.03382566004000815

Decision: `INCONCLUSIVE_DUE_TO_SAMPLE_OR_CONCENTRATION`
