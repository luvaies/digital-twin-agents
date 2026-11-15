# Temporal experiment — POST HOC analyses

> **POST HOC.** Defined after inspecting the main temporal results (tools/temporal_results.md), which remain the primary analysis. Rules, thresholds, weights and confirmations are unchanged.

Values: mean ± SD across 30 seeds (200 patients × 300 steps each).

## Consistency check

Scenario `iid` reproduces the main-analysis metrics exactly: **True**.

Generator check (20 000 steps, seed 42; original iid SDs: HR 10.19, SpO2 1.319, noise 5.00):

| rho | HR SD | HR lag-1 | SpO2 SD | SpO2 lag-1 | noise SD (σ=5) | noise lag-1 |
|---|---|---|---|---|---|---|
| 0.00 | 10.14 | 0.001 | 1.326 | -0.002 | 5.01 | -0.009 |
| 0.50 | 10.14 | 0.497 | 1.325 | 0.495 | 5.00 | 0.496 |
| 0.80 | 10.18 | 0.800 | 1.320 | 0.796 | 5.00 | 0.799 |
| 0.95 | 10.36 | 0.952 | 1.327 | 0.950 | 4.94 | 0.949 |

## POST HOC 1 — % of steps alerting outside detection windows (no refractory)

### Context: all

| Variant | iid | ar_rho_0.00 | ar_rho_0.50 | ar_rho_0.80 | ar_rho_0.95 |
|---|---|---|---|---|---|
| baseline | 20.27 ± 0.20 | 20.32 ± 0.15 | 20.33 ± 0.23 | 20.34 ± 0.31 | 20.39 ± 0.58 |
| single | 4.32 ± 0.09 | 4.28 ± 0.08 | 4.29 ± 0.11 | 4.32 ± 0.15 | 4.35 ± 0.26 |
| confirm | 0.15 ± 0.02 | 0.14 ± 0.02 | 0.43 ± 0.02 | 0.65 ± 0.02 | 0.60 ± 0.04 |

### Context: controlled

| Variant | iid | ar_rho_0.00 | ar_rho_0.50 | ar_rho_0.80 | ar_rho_0.95 |
|---|---|---|---|---|---|
| baseline | 11.32 ± 0.19 | 11.34 ± 0.16 | 11.36 ± 0.22 | 11.34 ± 0.31 | 11.32 ± 0.49 |
| single | 0.16 ± 0.02 | 0.15 ± 0.02 | 0.15 ± 0.02 | 0.15 ± 0.03 | 0.18 ± 0.04 |
| confirm | 0.16 ± 0.02 | 0.15 ± 0.02 | 0.14 ± 0.02 | 0.11 ± 0.02 | 0.06 ± 0.01 |

### Context: noncontrolled

| Variant | iid | ar_rho_0.00 | ar_rho_0.50 | ar_rho_0.80 | ar_rho_0.95 |
|---|---|---|---|---|---|
| baseline | 29.96 ± 0.32 | 30.04 ± 0.23 | 30.04 ± 0.34 | 30.09 ± 0.49 | 30.20 ± 0.80 |
| single | 8.82 ± 0.18 | 8.74 ± 0.17 | 8.76 ± 0.23 | 8.84 ± 0.31 | 8.86 ± 0.54 |
| confirm | 0.13 ± 0.02 | 0.13 ± 0.02 | 0.73 ± 0.03 | 1.23 ± 0.05 | 1.18 ± 0.08 |

## POST HOC 2 — chance-detection control (fictitious windows on patients without deterioration)

### Scenario: iid

| Variant | Context | Windows/seed | Chance 'detection' rate | Delay mean | Delay median |
|---|---|---|---|---|---|
| baseline | all | 98.3 ± 7.1 | 1.000 ± 0.000 | 4.51 ± 0.58 | 2.78 ± 0.61 |
| baseline | controlled | 50.7 ± 5.5 | 1.000 ± 0.000 | 5.88 ± 0.71 | 4.42 ± 0.93 |
| baseline | noncontrolled | 47.6 ± 5.4 | 1.000 ± 0.000 | 3.05 ± 0.75 | 1.65 ± 0.63 |
| single | all | 98.3 ± 7.1 | 0.892 ± 0.023 | 16.86 ± 1.38 | 14.72 ± 2.14 |
| single | controlled | 50.7 ± 5.5 | 0.881 ± 0.045 | 17.95 ± 1.52 | 16.90 ± 1.73 |
| single | noncontrolled | 47.6 ± 5.4 | 0.903 ± 0.035 | 15.73 ± 2.53 | 9.88 ± 4.60 |
| confirm | all | 98.3 ± 7.1 | 0.074 ± 0.023 | 22.89 ± 4.93 | 21.18 ± 6.95 |
| confirm | controlled | 50.7 ± 5.5 | 0.078 ± 0.039 | 21.47 ± 10.42 | 20.67 ± 11.30 |
| confirm | noncontrolled | 47.6 ± 5.4 | 0.070 ± 0.038 | 23.40 ± 6.76 | 22.28 ± 7.95 |

### Scenario: ar_rho_0.00

| Variant | Context | Windows/seed | Chance 'detection' rate | Delay mean | Delay median |
|---|---|---|---|---|---|
| baseline | all | 98.3 ± 7.1 | 1.000 ± 0.000 | 4.42 ± 0.35 | 2.68 ± 0.46 |
| baseline | controlled | 50.7 ± 5.5 | 1.000 ± 0.000 | 5.98 ± 0.73 | 4.70 ± 0.94 |
| baseline | noncontrolled | 47.6 ± 5.4 | 1.000 ± 0.000 | 2.77 ± 0.52 | 1.50 ± 0.57 |
| single | all | 98.3 ± 7.1 | 0.895 ± 0.029 | 16.68 ± 1.05 | 14.92 ± 1.57 |
| single | controlled | 50.7 ± 5.5 | 0.867 ± 0.040 | 18.03 ± 1.01 | 17.10 ± 1.21 |
| single | noncontrolled | 47.6 ± 5.4 | 0.926 ± 0.044 | 15.28 ± 2.04 | 8.68 ± 3.22 |
| confirm | all | 98.3 ± 7.1 | 0.066 ± 0.022 | 22.61 ± 4.54 | 23.22 ± 7.69 |
| confirm | controlled | 50.7 ± 5.5 | 0.067 ± 0.025 | 21.44 ± 7.15 | 21.03 ± 8.75 |
| confirm | noncontrolled | 47.6 ± 5.4 | 0.066 ± 0.025 | 22.89 ± 10.75 | 23.90 ± 12.91 |

### Scenario: ar_rho_0.50

| Variant | Context | Windows/seed | Chance 'detection' rate | Delay mean | Delay median |
|---|---|---|---|---|---|
| baseline | all | 98.3 ± 7.1 | 1.000 ± 0.002 | 6.28 ± 0.61 | 3.93 ± 0.77 |
| baseline | controlled | 50.7 ± 5.5 | 0.999 ± 0.004 | 7.94 ± 0.86 | 6.45 ± 1.11 |
| baseline | noncontrolled | 47.6 ± 5.4 | 1.000 ± 0.000 | 4.52 ± 1.02 | 2.17 ± 0.94 |
| single | all | 98.3 ± 7.1 | 0.811 ± 0.030 | 18.59 ± 1.38 | 16.73 ± 1.92 |
| single | controlled | 50.7 ± 5.5 | 0.789 ± 0.053 | 19.32 ± 1.44 | 18.22 ± 1.55 |
| single | noncontrolled | 47.6 ± 5.4 | 0.836 ± 0.050 | 17.80 ± 2.29 | 12.72 ± 6.09 |
| confirm | all | 98.3 ± 7.1 | 0.200 ± 0.039 | 23.23 ± 3.38 | 23.10 ± 5.66 |
| confirm | controlled | 50.7 ± 5.5 | 0.196 ± 0.057 | 23.26 ± 4.90 | 22.80 ± 6.18 |
| confirm | noncontrolled | 47.6 ± 5.4 | 0.203 ± 0.060 | 23.21 ± 4.84 | 24.27 ± 9.48 |

### Scenario: ar_rho_0.80

| Variant | Context | Windows/seed | Chance 'detection' rate | Delay mean | Delay median |
|---|---|---|---|---|---|
| baseline | all | 98.3 ± 7.1 | 0.980 ± 0.013 | 9.84 ± 1.16 | 6.12 ± 1.50 |
| baseline | controlled | 50.7 ± 5.5 | 0.975 ± 0.020 | 11.20 ± 1.38 | 8.95 ± 1.91 |
| baseline | noncontrolled | 47.6 ± 5.4 | 0.986 ± 0.016 | 8.45 ± 1.83 | 3.42 ± 1.37 |
| single | all | 98.3 ± 7.1 | 0.614 ± 0.046 | 20.35 ± 1.95 | 19.00 ± 2.63 |
| single | controlled | 50.7 ± 5.5 | 0.575 ± 0.081 | 20.86 ± 2.17 | 19.32 ± 2.23 |
| single | noncontrolled | 47.6 ± 5.4 | 0.657 ± 0.068 | 19.91 ± 2.90 | 17.85 ± 7.65 |
| confirm | all | 98.3 ± 7.1 | 0.255 ± 0.042 | 24.19 ± 2.78 | 24.28 ± 4.92 |
| confirm | controlled | 50.7 ± 5.5 | 0.238 ± 0.064 | 23.87 ± 3.60 | 22.63 ± 3.95 |
| confirm | noncontrolled | 47.6 ± 5.4 | 0.272 ± 0.064 | 24.48 ± 4.40 | 25.37 ± 7.99 |

### Scenario: ar_rho_0.95

| Variant | Context | Windows/seed | Chance 'detection' rate | Delay mean | Delay median |
|---|---|---|---|---|---|
| baseline | all | 98.3 ± 7.1 | 0.793 ± 0.037 | 13.42 ± 1.47 | 8.63 ± 2.09 |
| baseline | controlled | 50.7 ± 5.5 | 0.765 ± 0.059 | 14.39 ± 2.03 | 12.23 ± 2.76 |
| baseline | noncontrolled | 47.6 ± 5.4 | 0.822 ± 0.046 | 12.57 ± 2.60 | 5.00 ± 2.79 |
| single | all | 98.3 ± 7.1 | 0.365 ± 0.035 | 19.88 ± 2.51 | 17.88 ± 4.19 |
| single | controlled | 50.7 ± 5.5 | 0.338 ± 0.048 | 20.54 ± 3.82 | 18.68 ± 4.24 |
| single | noncontrolled | 47.6 ± 5.4 | 0.392 ± 0.068 | 19.43 ± 3.02 | 18.87 ± 9.13 |
| confirm | all | 98.3 ± 7.1 | 0.209 ± 0.041 | 22.99 ± 3.53 | 22.68 ± 5.72 |
| confirm | controlled | 50.7 ± 5.5 | 0.208 ± 0.046 | 21.64 ± 3.76 | 20.85 ± 3.69 |
| confirm | noncontrolled | 47.6 ± 5.4 | 0.209 ± 0.065 | 23.51 ± 6.50 | 25.27 ± 9.81 |

## POST HOC 3 — AR(1) sensitivity: main metrics per scenario

### Context: all

| Scenario | Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) |
|---|---|---|---|---|---|
| iid | baseline | 1.000 ± 0.000 | 2.76 ± 0.29 | 2.33 ± 0.48 | 7.09 ± 0.21 |
| iid | single | 1.000 ± 0.000 | 10.48 ± 0.59 | 9.88 ± 0.87 | 19.40 ± 0.25 |
| iid | confirm | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 |
| ar_rho_0.00 | baseline | 1.000 ± 0.000 | 2.71 ± 0.24 | 2.15 ± 0.35 | 7.05 ± 0.21 |
| ar_rho_0.00 | single | 1.000 ± 0.000 | 10.66 ± 0.67 | 9.83 ± 0.92 | 19.28 ± 0.31 |
| ar_rho_0.00 | confirm | 0.990 ± 0.011 | 18.19 ± 0.81 | 19.20 ± 0.95 | 1.35 ± 0.15 |
| ar_rho_0.50 | baseline | 1.000 ± 0.000 | 3.42 ± 0.25 | 2.95 ± 0.36 | 10.74 ± 0.28 |
| ar_rho_0.50 | single | 1.000 ± 0.000 | 11.75 ± 0.69 | 11.43 ± 1.01 | 16.95 ± 0.29 |
| ar_rho_0.50 | confirm | 0.995 ± 0.007 | 17.65 ± 0.80 | 18.40 ± 1.19 | 3.82 ± 0.20 |
| ar_rho_0.80 | baseline | 1.000 ± 0.000 | 4.46 ± 0.37 | 3.98 ± 0.65 | 15.36 ± 0.28 |
| ar_rho_0.80 | single | 0.995 ± 0.006 | 13.83 ± 0.70 | 14.13 ± 1.14 | 12.26 ± 0.31 |
| ar_rho_0.80 | confirm | 0.979 ± 0.014 | 17.82 ± 0.72 | 18.53 ± 1.21 | 5.14 ± 0.22 |
| ar_rho_0.95 | baseline | 1.000 ± 0.000 | 5.71 ± 0.43 | 5.63 ± 0.66 | 12.39 ± 0.28 |
| ar_rho_0.95 | single | 0.944 ± 0.021 | 16.08 ± 0.86 | 17.17 ± 1.06 | 6.51 ± 0.22 |
| ar_rho_0.95 | confirm | 0.914 ± 0.023 | 18.34 ± 0.70 | 18.97 ± 0.61 | 4.12 ± 0.29 |

### Context: controlled

| Scenario | Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) |
|---|---|---|---|---|---|
| iid | baseline | 1.000 ± 0.000 | 3.57 ± 0.37 | 3.47 ± 0.67 | 8.17 ± 0.25 |
| iid | single | 1.000 ± 0.000 | 12.60 ± 0.82 | 12.10 ± 1.35 | 0.78 ± 0.16 |
| iid | confirm | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 |
| ar_rho_0.00 | baseline | 1.000 ± 0.000 | 3.47 ± 0.32 | 3.35 ± 0.51 | 8.15 ± 0.23 |
| ar_rho_0.00 | single | 1.000 ± 0.000 | 12.58 ± 0.81 | 12.20 ± 1.24 | 0.77 ± 0.16 |
| ar_rho_0.00 | confirm | 0.985 ± 0.018 | 19.51 ± 1.49 | 19.72 ± 1.86 | 1.48 ± 0.19 |
| ar_rho_0.50 | baseline | 1.000 ± 0.000 | 4.15 ± 0.41 | 4.03 ± 0.63 | 9.59 ± 0.33 |
| ar_rho_0.50 | single | 1.000 ± 0.000 | 13.49 ± 0.91 | 13.27 ± 1.52 | 0.81 ± 0.18 |
| ar_rho_0.50 | confirm | 0.993 ± 0.012 | 18.79 ± 1.46 | 19.18 ± 2.15 | 1.30 ± 0.18 |
| ar_rho_0.80 | baseline | 1.000 ± 0.000 | 5.12 ± 0.45 | 5.00 ± 0.81 | 10.73 ± 0.56 |
| ar_rho_0.80 | single | 0.995 ± 0.009 | 15.09 ± 1.18 | 15.13 ± 1.71 | 0.61 ± 0.12 |
| ar_rho_0.80 | confirm | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.84 ± 0.15 |
| ar_rho_0.95 | baseline | 1.000 ± 0.000 | 6.39 ± 0.63 | 6.38 ± 0.80 | 6.40 ± 0.43 |
| ar_rho_0.95 | single | 0.945 ± 0.030 | 17.06 ± 1.48 | 17.22 ± 1.63 | 0.17 ± 0.07 |
| ar_rho_0.95 | confirm | 0.924 ± 0.033 | 19.64 ± 1.37 | 19.75 ± 1.36 | 0.27 ± 0.09 |

### Context: noncontrolled

| Scenario | Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) |
|---|---|---|---|---|---|
| iid | baseline | 1.000 ± 0.000 | 1.96 ± 0.29 | 1.35 ± 0.48 | 5.93 ± 0.37 |
| iid | single | 1.000 ± 0.000 | 8.43 ± 1.05 | 6.30 ± 1.55 | 39.55 ± 0.50 |
| iid | confirm | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.30 ± 0.24 |
| ar_rho_0.00 | baseline | 1.000 ± 0.000 | 1.96 ± 0.27 | 1.33 ± 0.46 | 5.87 ± 0.41 |
| ar_rho_0.00 | single | 1.000 ± 0.000 | 8.79 ± 1.07 | 6.68 ± 1.19 | 39.32 ± 0.67 |
| ar_rho_0.00 | confirm | 0.994 ± 0.010 | 16.89 ± 0.85 | 18.23 ± 1.61 | 1.20 ± 0.19 |
| ar_rho_0.50 | baseline | 1.000 ± 0.000 | 2.71 ± 0.33 | 1.83 ± 0.59 | 11.99 ± 0.54 |
| ar_rho_0.50 | single | 1.000 ± 0.000 | 10.04 ± 1.14 | 8.57 ± 1.83 | 34.42 ± 0.59 |
| ar_rho_0.50 | confirm | 0.997 ± 0.008 | 16.51 ± 1.12 | 17.43 ± 1.87 | 6.55 ± 0.35 |
| ar_rho_0.80 | baseline | 1.000 ± 0.000 | 3.82 ± 0.61 | 2.87 ± 1.24 | 20.38 ± 0.54 |
| ar_rho_0.80 | single | 0.996 ± 0.008 | 12.57 ± 1.14 | 12.58 ± 2.21 | 24.88 ± 0.65 |
| ar_rho_0.80 | confirm | 0.981 ± 0.015 | 16.79 ± 1.14 | 17.58 ± 1.47 | 9.80 ± 0.44 |
| ar_rho_0.95 | baseline | 1.000 ± 0.000 | 5.06 ± 0.74 | 4.45 ± 1.42 | 18.88 ± 0.67 |
| ar_rho_0.95 | single | 0.943 ± 0.030 | 15.11 ± 1.23 | 16.57 ± 1.94 | 13.37 ± 0.48 |
| ar_rho_0.95 | confirm | 0.905 ± 0.037 | 17.04 ± 0.90 | 18.00 ± 0.98 | 8.29 ± 0.60 |

## confirm alerts with trend 'indeterminate' per scenario

The alert is sent; the trend weight goes to the deviation term (since the review of 2026-11-07..11; before, these alerts failed).

| Scenario | Indeterminate | Confirm alerts | Fraction |
|---|---|---|---|
| iid | 546 | 14908 | 3.66 % |
| ar_rho_0.00 | 597 | 14774 | 4.04 % |
| ar_rho_0.50 | 716 | 17253 | 4.15 % |
| ar_rho_0.80 | 773 | 18415 | 4.20 % |
| ar_rho_0.95 | 409 | 15253 | 2.68 % |

## Implementation choices

- - Same 30 seeds and same patients: the patient structure (deterioration
    flag, onset, biomarker, context sequence) is taken from the ORIGINAL
    simulate_patient(Random(seed)) stream, so every scenario sees identical
    patients, onsets and context switches.
- AR(1) physiology: latent z_t = rho*z_{t-1} + sqrt(1-rho^2)*e_t, z_0~N(0,1),
    mapped through the inverse CDF of the original truncated normal
    (Gaussian copula).  The marginal distribution — hence the marginal SD —
    is exactly the original truncated N(80,12)[55,100] / N(97,1.5)[94,100].
- AR(1) sensor noise: n_t = sigma_ctx * z_t with z_t a unit-variance AR(1);
    marginal SD = 2.0 (controlled) / 5.0 (noncontrolled); then clamped and
    rounded as in the original.
- Four independent latent chains per patient (HR physio, SpO2 physio,
    HR noise, SpO2 noise).  Values use a common random-number stream
    Random(1_000_000 + seed) for every rho, so scenarios differ only in rho.
- Scenario 'ar_rho_0.00' (same AR generator with rho=0) is included only as
    a generator sanity check against the original i.i.d. design.
- Fictitious windows use a separate stream Random(2_000_000 + seed), fixed
    across scenarios.
