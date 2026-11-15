# Code map: Target-Aware Linear Regression

What the authors' code does, by file, as recorded in the ledger. Commit: ab25485.

## estimators.py

| lines | what the code does | id |
|---|---|---|
| 115-145 | The function `hybrid_v_h` returns a scalar float value representing the asymptotic variance of the hybrid estimator. | `C-EST-hybrid_v_h_returns_float` |
| 240-270 | The function `hybrid_optimal_omega_star` computes the asymptotically optimal tuning parameter ω* by (1) returning 0 when β is near‑zero, (2) returning 2·σ_ky²/σ_ε² when the source‑mean score μ_sxᵀ Σ_sx⁻¹ μ_sx ≤ μ_zero_tol and σ_ε>0, otherwise (3) enumerating candidate ω values from a quartic polynomial via `_candidate_omegas_from_quartic` and selecting the ω that minimizes the hybrid variance V_H(ω) using a bounded scalar minimization. **(differs from the paper)** | `C-TAR-optimal_omega-CODE` |
| 308-324 | The OLS estimator returns an objective equal to the residual sum of squares divided by the number of samples. | `C-EST-ols_objective` |
| 413-449 | The moment‑matching estimator is implemented by first attempting to find a positive root of the quadratic form q(λ) using Brent's method with xtol=1e-12, rtol=1e-10, maxiter=500; if bracketing fails, a Powell‑method fallback optimization is used. **(differs from the paper)** | `C-TAR-mm_estimator-CODE` |
| 548-662 | The hybrid_estimator function returns the OLS solution when omega is effectively zero (≤1e-14), otherwise it optimizes the hybrid loss using L-BFGS-B with optional Powell fallback if the first optimizer fails and fallback=True. | `C-TAR-hybrid_estimator_CODE` |

## plot_figures.py

| lines | what the code does | id |
|---|---|---|
| 22-34 | The script parses command‑line arguments with defaults: --figure defaults to "all", --input defaults to results/experiment_results.csv, --pareto-input defaults to results/pareto_results.csv, --output-dir defaults to figures, and --show is False. | `C-CODE-plot_args` |
| 218-225 | plot_shift_grid sets x‑axis limits to [-0.05,1.05] for the "mean" regime and to [0,9] for the "covariance" regime, based on the regime argument. | `C-CODE-plot_shift_grid_defaults` |
| 290-291 | pareto_method_order returns a list of the unique method names from the input Series, in arbitrary (non‑sorted) order. | `C-CODE-pareto_method_order-behavior` |
| 355-359 | The plot_pareto function transforms fit_time_mean, scaled_beta_error_mean, and normalized_excess_mse_mean by taking their natural logarithm (or negative log for error metrics) before plotting. | `C-PLOT-pareto_log_transform` |

## run_experiments.py

| lines | what the code does | id |
|---|---|---|
| 35-36 | The default training sample size is the constant DEFAULT_N imported from simulation. **(differs from the paper)** | `C-CODE-default_n-CODE` |

## simulation.py

| lines | what the code does | id |
|---|---|---|
| 160-162 | The function beta_orthogonal_basis returns an orthonormal basis for the subspace orthogonal to the input vector beta, computed via SVD. | `C-SIM-beta_orthogonal_basis` |
| 179-190 | The function sample_training_data generates n training covariates x ~ N(mu_sx, sigma_sx) and responses y = beta0 + x·beta + eps with eps ~ N(0, sigma_eps^2). **(differs from the paper)** | `C-TAR-sample_training_data-CODE` |
| 445-451 | When the standard hybrid estimator is included, the code uses default hyperparameters: maxiter=1000, ftol=1e-12, gtol=1e-8. **(differs from the paper)** | `C-TAR-hybrid_default_hyperparams-CODE` |
| 583-635 | The function `run_problem_config` returns a list of dictionaries, each containing simulation metadata and performance metrics for every estimator, including fields such as `regime`, `n`, `beta`, `mse_mean`, `theory_scaled_beta_error`, and optimizer statistics for hybrid methods. | `C-EXE-run_problem_config` |
| 637-652 | `run_standard_experiments` creates a single NumPy random number generator from the provided seed and passes it to each `run_problem_config` call, ensuring reproducibility across all problem configurations. | `C-EXE-run_standard_experiments_rng` |
| 663-682 | The function run_pareto_experiments generates Pareto problem configurations with given n, m, repetitions and seed, runs each configuration with default Pareto hybrid configs, disables the standard hybrid estimator, disables hybrid fallback, and returns a list of result dictionaries. | `C-COM-run_pareto_experiments_design` |

## theory.py

| lines | what the code does | id |
|---|---|---|
| 154-180 | The function `all_theory_values` returns a dictionary with keys "OLS", "MM", "Hybrid", and "Calibration", each mapping to the corresponding `TheoryValues` computed by the respective theory function. | `C-TAR-all_theory_values_dict_keys` |

