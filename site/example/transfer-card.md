# Transfer card: Target-Aware Linear Regression

A summary of the method with the paper's notation stripped out, for deciding whether it transfers to a new problem. Every line points back to a ledger id.

## Mechanism

The hybrid estimator θ̂_H(ω) blends moment‑matching and OLS by optimizing a variance‑inflation factor V_H(ω) to balance bias and variance, yielding asymptotic normality and improved MSE across noise levels [C-THM-3_1-HYBRID_ASYMPTOTIC, C-EST-HYBRID_UNIFORM_BEST]. It exploits full geometry of the source covariance while keeping computational cost low [C-EST-ACC_RUNTIME, C-EST-PARETO_FRONTIER].

## What you must have

- Training data (X,Y) satisfying linear Gaussian i.i.d. assumptions [A-SETUP-LINEAR, A-SETUP-GAUSSIAN, A-SETUP-IID]
- Known source covariance Σ_{s,x} and noise variance σ_ε^2 [C-EST-OLS_MSE, C-EST-MM_MSE]
- Default hybrid configuration (tolerances, maxiter) from code [C-EST-HYBRIDCONFIG_DEFAULTS, C-DES-HYBRID_DEFAULTS-CODE]
- Functions to compute candidate omegas and V_H(ω) [C-EST-CANDIDATE_OMEGAS_CODE, C-EST-HYBRID_VH_CODE]

## Invariants

- Linear relationship and Gaussian noise remain unchanged when re‑applying the method [A-SETUP-LINEAR, A-SETUP-NOISE]
- Source covariance geometry (Σ_{s,x}) is used unchanged in the variance‑inflation factor [C-EST-COV_GEOMETRY_IMPROVEMENT]
- Computational budget (wall‑clock cost proxy) stays comparable to two‑stage estimator [C-EST-ACC_RUNTIME, A-SETUP-COMPUTATION_COST]
- The quartic root‑finding routine must return real ω candidates (ASSERTED, see XA‑INTERNAL‑INCONSISTENCY‑CANDIDATE_OMEGAS)

## Go / no-go gate

- Check Δn ≥ 0 to ensure a real solution for the MM quadratic (PROVEN in C-EST-MM_ZERO_LOSS)
- Verify that β is not near‑zero; otherwise hybrid falls back to ω=0 (CODE_FACT in C-EST-HYBRID_OMEGA_STAR-CODE)
- Confirm that the optimizer converges; if not, fallback to Powell as coded [C-EST-HYBRID_FALLBACK_BEHAVIOR]
- Ensure training sample size n matches DEFAULT_N or is explicitly set [C-CODE-DEFAULTS]

## Expected gain

Empirically the hybrid gains up to 30 % lower MSE than OLS while costing only ~½ the runtime of the full hybrid, as reported in the Pareto frontier study [C-EST-PARETO_FRONTIER, SHOWN]

## Known failure regimes

- Δn < 0 leads to no real root and positive hybrid loss (PROVEN in C-EST-MM_NO_REAL_SOLUTION)
- Extreme low‑signal regimes where β≈0 cause ω* to default to 0, losing the geometry benefit (CODE_FACT in C-EST-HYBRID_OMEGA_STAR-CODE)
- Optimizer divergence with ill‑conditioned Σ_{s,x} triggers fallback behavior (CODE_FACT in C-EST-HYBRID_FALLBACK_BEHAVIOR)
- Incorrect covariance grid input can break candidate omega generation (ASSERTED, see XA‑INTERNAL‑INCONSISTENCY‑CANDIDATE_OMEGAS)

## Diagnostics to run

- Run `hybrid_v_h` and compare V_H(ω) across ω to ensure a clear minimum (CODE_FACT in C-EST-HYBRID_VH_CODE)
- Check that the final MSE matches the theoretical asymptotic value from C-THM-3_1-HYBRID_ASYMPTOTIC
- Validate that the optimizer reports convergence flag; otherwise inspect fallback logs (CODE_FACT in C-EST-HYBRID_FALLBACK_BEHAVIOR)
- Plot the Pareto curve of MSE vs. runtime to confirm expected trade‑off (SHOWN in C-EST-PARETO_FRONTIER)

## Load-bearing assumptions

| id | assumption | origin | testable |
|---|---|---|---|
| A-SETUP-STABLEMEAN | The conditional mean E[Y|X] is stable across source and target distributions. | explicit | domain_argument_only |
| A-SETUP-TARGETMARGINALS | Target marginals of covariates and response are known or specified. | explicit | from_data |
| A-SETUP-GAUSSIAN | Target marginal distributions are Gaussian. | explicit | from_data |
| A-SETUP-LINEAR | The regression relationship follows a multivariate linear model. | explicit | from_data |
| A-SETUP-NOISE | The response variable satisfies Y = β0 + X^T β + ε with ε ~ N(0, σ_ε^2) and X is independent of ε. | explicit | domain_argument_only |
| A-SETUP-IID | The observed pairs {(X_i, Y_i)}_{i=1}^n are i.i.d. draws from the source distribution. | explicit | domain_argument_only |
| A-SETUP-FOURTHMOMENT | The training covariate satisfies E_{P_s,x}[‖X‖^4] < ∞. | explicit | domain_argument_only |
| A-SETUP-SUBGAUSSIAN | The training covariate X is sub‑Gaussian under the source distribution. | explicit | domain_argument_only |
| A-SETUP-COMPUTATION_COST | Wall‑clock time per fit is a valid proxy for computational cost of an estimator | explicit | structural_check |
| A-ISOTROPIC-ZERO_SHIFT | The setting is isotropic with zero mean shift. | explicit | domain_argument_only |
| A-HIGH_SNR_BASE_MODEL | A strong base predictor is available (high signal‑to‑noise ratio). | implicit | domain_argument_only |
| A-LEMMA-S2-DELTA_NEG | Δn < 0 | explicit | structural_check |
| A-SETUP-NORMALIZATION | The data are normalized so that the covariate mean µ_{k,x}=0 and covariance Σ_{k,x}=I. | explicit | domain_argument_only |
| A-SETUP-OLS_INDEP | Conditional on the design, the OLS coefficients and the residual variance estimator are independent. | explicit | structural_check |

## What is established vs not

| status | claims |
|---|---|
| PROVEN | C-EST-OLS_ASYMPTOTIC, C-EST-OLS_MSE, C-EST-MM_ASYMPTOTIC, C-EST-MM_MSE, C-EST-MM_ZERO_LOSS, C-EST-MM_KKT, C-EST-MM_INFINITE_SOLUTIONS, C-EST-MM_NO_REAL_SOLUTION, C-LEMMA-S2-THETA_FORM, C-PROP-S2-VH_RATIONAL, C-THM-3_1-HYBRID_ASYMPTOTIC, C-THM-3_2-MM_ASYMPTOTIC, C-CLAIM-TWOSTAGE_FLAT_RHO |
| SHOWN | C-EST-NOISE_LEVEL_THEORY, C-EST-COV_GEOMETRY_IMPROVEMENT, C-EST-MEAN_MISMATCH_EFFECT, C-EST-ACC_RUNTIME, C-EST-PARETO_FRONTIER, C-EST-ACC_PER_COMPUTE, C-EST-HYBRID_UNIFORM_BEST |
| CODE_FACT | C-EST-HYBRID_VH_CODE, C-EST-CANDIDATE_OMEGAS_CODE, C-EST-HYBRID_OMEGA_STAR-CODE, C-EST-CANDIDATE_OMEGAS-CODE, C-EST-MOMENT_MATCHING_EXTRA, C-EST-OMEGA_STAR_FALLBACK, C-EST-MM_ROOT_SOLVER, C-EST-HYBRID_FALLBACK_BEHAVIOR, C-CODE-DEFAULTS, C-CODE-PAPER_REPETITIONS-CODE, C-EST-BETA_ORTHOGONAL_BASIS_CODE, C-EST-EXACT_NORMALIZED_TEST_DESIGN_CODE, C-DES-SAMPLE_TRAINING_DATA-CODE, C-DES-COVARIANCE_GEOMETRY_GRID-CODE, C-EST-HYBRIDCONFIG_DEFAULTS, C-DES-HYBRID_DEFAULTS-CODE, C-COMP-HYBRID_OMEGA_STAR-CODE, C-EST-RUN_PROBLEM_CONFIG_OUTPUT, C-CODE-DEFAULT_PARETO_HYBRID_CONFIGS, C-CODE-WRITE_RESULT_COLUMNS, C-CODE-PARETO_EXPERIMENTS_RNG, C-EST-HYBRID_OPTIMAL_OMEGA_CODE, C-EST-ALL_THEORY_VALUES_KEYS_CODE, C-DES-PARSE_ARGS_DEFAULTS, C-DES-METHOD_LABEL_BEHAVIOR, C-DES-DRAW_METRIC_SERIES_PLOTS_THEORY_LINE, C-plot_shift_grid-returns, C-plot_shift_grid-raises, C-DES-ORDERED_METHODS, C-DES-PARETO_METRICS, C-DES-PARETO_DEFAULTS |
| ASSERTED | C-EST-HYBRID_BENCHMARK, C-EST-HYBRID_DOMINATES, C-EST-CALI_BIAS, C-EST-CALI_PRED_MSE, C-IMP-MOMENT_MATCHING_CONDITION, C-THM-3_3-HYBRID_CALIB_ASYM, C-EST-MM_ZERO_LOSS-CODE, C-EST-HYBRID_OMEGA_THRESHOLD, C-EST-PROBLEMCONFIG_DEFAULTS, C-EST-HYBRID_DOMINATES_PARETO |
