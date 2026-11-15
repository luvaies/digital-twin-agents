# Cross-check of the temporal experiment with the real JaCaMo agents

Patients: 200 (seeds [0, 1, 2, 3, 4], 40 each, 300 steps); traces: 200; missing: 0; runs with exit != 0, exceptions or dirty code: 0.

Alerts predicted by the Python transcription: 518; raised by the agents: 518; identical (step, biomarker, value, tier, risk score, trend state): 518; same alert but risk scored with the ambient 'unknown' (read before the ambient readings after a hand-over): 0. Patients with identical alerts: 200 of 200.

Severity of the stored episode vs Python severity without CBR: equal 518, raised urgent → critical by the CBR 0, other 0, alert without stored episode 0.

| Metric (these patients) | Python | JaCaMo |
|---|---|---|
| episodes | 104 | 104 |
| detected | 104 | 104 |
| detection_rate | 1.0000 | 1.0000 |
| delay_mean | 18.7788 | 18.7788 |
| delay_median | 20.0000 | 20.0000 |
| fa | 76 | 76 |
| fa_per_1000 | 1.3869 | 1.3869 |

## Differences

None.
