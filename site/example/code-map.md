# Code map: Target-Aware Linear Regression

What the authors' code does, by file, as recorded in the ledger. Commit: ab25485.

## estimators.py

| lines | what the code does | id |
|---|---|---|
| 115-145 | The function `hybrid_v_h` computes the variance‐inflation factor V_H(ω) for a given ω, beta, sigma_eps, mu_sx, sigma_sx, and sigma_ky according to the formula V_H(ω)=tr(P_β (q_s+ω(tilde_mu_k tilde_mu_k^T+v_sigma_theta v_sigma_theta^T/σ_ky^2))^{-1} (q_s+ω^2 σ_eps^2/(2σ_ky^4) v_sigma_theta v_sigma_theta^T) (q_s+ω(…))^{-1} P_β^T). | `C-EST-HYBRID_VH_CODE` |
| 148-154 | The helper `_candidate_omegas_from_quartic` returns a list of omega values that are roots of the quartic equation derived from the hybrid loss gradient condition, but the implementation is incomplete and currently returns an empty list. | `C-EST-CANDIDATE_OMEGAS_CODE` |
| 155-213 | `_candidate_omegas_from_quartic` builds a quartic polynomial from moments m₁,m₂,m₃ and n₁,n₂,n₃ derived from β, σ_ε, μ_sx, Σ_sx, σ_ky, solves for its real non‑negative roots, filters near‑duplicates, and returns the unique candidate ω values (including 0). **(differs from the paper)** | `C-EST-CANDIDATE_OMEGAS-CODE` |
| 240-270 | The function `hybrid_optimal_omega_star` returns 0.0 if the beta vector is near‑zero, returns 2·σ_ky²/σ_ε² when the mu‑zero score ≤ mu_zero_tol (default 0.1) and σ_ε>0, otherwise computes candidate ω values from a quartic and selects the one minimizing the hybrid V/H objective. **(differs from the paper)** | `C-EST-HYBRID_OMEGA_STAR-CODE` |
| 293-299 | The function returns the result of `_omega_star_fallback` with the given parameters. | `C-EST-OMEGA_STAR_FALLBACK` |
| 378-404 | The function `finalize` is defined with parameters beta0, beta, case_name, and extra arguments, returning an EstimatorResult. | `C-EST-MOMENT_MATCHING_EXTRA` |
| 413-449 | The moment‑matching estimator finds a positive root of the quadratic q(λ) using Brent's method with xtol=1e-12, rtol=1e-10, maxiter=500; if bracketing fails it falls back to a Powell‑based optimization of the normalized loss. | `C-EST-MM_ROOT_SOLVER` |
| 430-444 | The implementation does not guarantee that the MM loss attains zero; it raises an error when a positive root cannot be bracketed and otherwise returns the solution from Brent's method or a Powell fallback, contrary to the paper claim that the loss is zero iff the quadratic qn(β)=0. **(differs from the paper)** | `C-EST-MM_ZERO_LOSS-CODE` |
| 620-631 | When the primary L-BFGS-B optimizer fails to converge and the fallback flag is true, the hybrid estimator invokes a Powell optimizer starting from the best L-BFGS-B iterate; if the Powell run yields a lower objective, the returned parameters are those from Powell, otherwise the L-BFGS-B solution is retained. | `C-EST-HYBRID_FALLBACK_BEHAVIOR` |

## plot_figures.py

| lines | what the code does | id |
|---|---|---|
| 22-34 | The CLI defaults are: --figure all, --input results/experiment_results.csv, --pareto-input results/pareto_results.csv, --output-dir figures, and --show false. | `C-DES-PARSE_ARGS_DEFAULTS` |
| 69-76 | method_label returns "Hybrid full" for method "Hybrid_full" and "Hybrid <tol>/<tol2>" for methods starting with "Hybrid_tol_" followed by two underscore‑separated parts; otherwise it returns the method name unchanged. | `C-DES-METHOD_LABEL_BEHAVIOR` |
| 92-110 | draw_metric_series plots, for each method in METHOD_ORDER, a dashed line of the column given by theory_col (theoretical values) and scatter points of the column y_col (empirical values) against x_col. | `C-DES-DRAW_METRIC_SERIES_PLOTS_THEORY_LINE` |
| 172-231 | The function `plot_shift_grid` returns a list of `Path` objects pointing to the saved figure files. | `C-plot_shift_grid-returns` |
| 183-186 | If the input DataFrame contains no rows matching the specified `regime` and `sigma_levels`, `plot_shift_grid` raises a `ValueError` with a message indicating the missing rows. | `C-plot_shift_grid-raises` |
| 292-295 | The function `pareto_method_order` returns methods in the fixed order: OLS, Calibration, MM, Hybrid_full (if present), then any methods whose name starts with "Hybrid_tol_" sorted alphabetically, followed by all remaining methods sorted alphabetically. | `C-DES-ORDERED_METHODS` |
| 355-359 | When plotting the Pareto frontier, the code creates four derived columns: `log_fit_time_mean` = log of `fit_time_mean`; `neg_log_scaled_beta_error` = -log of `scaled_beta_error_mean`; `neg_log_normalized_excess_mse` = -log of `normalized_excess_mse_mean`; and `test_r_square_mean` = 1 - `mse_mean` / (`sigma_ky`²). These are used as the x‑axis and y‑axes for the two panels and for coloring points. | `C-DES-PARETO_METRICS` |
| 360-383 | The Pareto plot uses a viridis colormap normalized to the min/max of `test_r_square_mean`; the figure size is fixed at (9.2, 3.5) inches with two sub‑axes; markers are assigned from the global `MARKERS` list in order of the method ordering; the colorbar label is "$R_{\mathrm{test}}^2$" and the axes labels are "$-\log(n\/\hat{\beta}-\beta\/_2^2/\sigma_\varepsilon^2)$" and "$-\log(n(\mathrm{MSE}-\sigma_\varepsilon^2)/\sigma_\varepsilon^2)$". | `C-DES-PARETO_DEFAULTS` |

## run_experiments.py

| lines | what the code does | id |
|---|---|---|
| 35-40 | The experiment script defaults to training sample size n=DEFAULT_N, test sample size m=DEFAULT_M, and Monte‑Carlo repetitions=DEFAULT_REPETITIONS unless overridden by command‑line arguments. | `C-CODE-DEFAULTS` |
| 57-60 | When the flag --paper-repetitions is supplied, the script overrides the repetitions argument with the constant PAPER_REPETITIONS defined in the simulation module, matching the paper’s reported setting of 1 000 000 repetitions. **(differs from the paper)** | `C-CODE-PAPER_REPETITIONS-CODE` |

## simulation.py

| lines | what the code does | id |
|---|---|---|
| 160-162 | The function beta_orthogonal_basis(beta) returns an orthogonal basis for the subspace orthogonal to the vector beta, computed via SVD. | `C-EST-BETA_ORTHOGONAL_BASIS_CODE` |
| 165-170 | The function exact_normalized_test_design(rng, m, dimension) generates an m×dimension matrix of centered Gaussian rows and raises a ValueError if m <= dimension. | `C-EST-EXACT_NORMALIZED_TEST_DESIGN_CODE` |
| 188-190 | The function sample_training_data draws n training covariates from a multivariate normal with mean mu_sx and covariance sigma_sx, adds independent Gaussian noise with std sigma_eps, and returns (x, y) where y = beta0 + x·beta + eps. **(differs from the paper)** | `C-DES-SAMPLE_TRAINING_DATA-CODE` |
| 213-236 | The function covariance_geometry_grid returns a list of (x_value, Σ) pairs where Σ is a 3×3 symmetric matrix constructed from predefined upper‑triangle values via upper_triangle_to_symmetric. **(differs from the paper)** | `C-DES-COVARIANCE_GEOMETRY_GRID-CODE` |
| 356-362 | The function `default_pareto_hybrid_configs` returns a list of four `HybridConfig` objects with preset optimization tolerances and a maximum iteration count of 1000, corresponding to the methods "Hybrid_full", "Hybrid_tol_5e-04_5e-01", "Hybrid_tol_5e-05_5e-02", and "Hybrid_tol_5e-06_5e-03". | `C-EST-HYBRIDCONFIG_DEFAULTS` |
| 406-417 | The function hybrid_optimal_omega_star is called with mu_zero_tol computed as the 95% quantile of the zero‑mean tolerance, i.e., mu_zero_tol = mu_zero_tol_95_quantile(config.n, dim). **(differs from the paper)** | `C-COMP-HYBRID_OMEGA_STAR-CODE` |
| 445-451 | When the standard hybrid estimator is included, the code sets its optimization defaults to maxiter=1000, ftol=1e-12, and gtol=1e-8. **(differs from the paper)** | `C-DES-HYBRID_DEFAULTS-CODE` |
| 583-634 | The function run_problem_config returns a list of dictionaries, each containing simulation metadata and performance metrics for every estimator method, including fields such as regime, x_name, n, m, beta, sigma_eps_sq, method, fit_time_mean, mse_mean, theory_scaled_beta_error, optimizer_success_rate, etc. | `C-EST-RUN_PROBLEM_CONFIG_OUTPUT` |
| 670-677 | run_pareto_experiments creates a NumPy random Generator with the given seed (or nondeterministic if None) and passes it to each run_problem_config for reproducible randomness. | `C-CODE-PARETO_EXPERIMENTS_RNG` |
| 672-680 | run_pareto_experiments calls run_problem_config with hybrid_configs=default_pareto_hybrid_configs(), include_standard_hybrid=False and hybrid_fallback=False. | `C-CODE-DEFAULT_PARETO_HYBRID_CONFIGS` |
| 688-693 | write_result_csv writes a CSV file whose header is the constant RESULT_COLUMNS and writes each row, inserting empty strings for missing columns. | `C-CODE-WRITE_RESULT_COLUMNS` |

## theory.py

| lines | what the code does | id |
|---|---|---|
| 128-135 | The function hybrid_theory computes the optimal omega by calling hybrid_optimal_omega_star with mu_zero_tol=0.0 and returns this omega in the TheoryValues object. | `C-EST-HYBRID_OPTIMAL_OMEGA_CODE` |
| 161-169 | The function all_theory_values returns a dictionary with keys "OLS", "MM", "Hybrid", and "Calibration" mapping to their respective TheoryValues. | `C-EST-ALL_THEORY_VALUES_KEYS_CODE` |

