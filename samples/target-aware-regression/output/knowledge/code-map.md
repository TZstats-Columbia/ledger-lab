# Code map: Target-Aware Linear Regression

What the authors' code does, by file, as recorded in the ledger. Commit: ab25485.

## estimators.py

| lines | what the code does | id |
|---|---|---|
| 85-112 | The function _hybrid_loss_and_grad_normalized returns a tuple (loss, grad) where loss is the sum of sample MSE and omega-weighted squared deviations of the intercept and scale from mu_ky and sigma_ky, and grad is the gradient of this loss with respect to theta. **(differs from the paper)** | `C-REG-_hybrid_loss_and_grad_normalized-CODE` |
| 135-145 | The function hybrid_v_h returns a scalar float equal to the trace of p_beta @ (q_inv @ omega_matrix @ q_inv) @ p_beta.T, where q_inv is the inverse of q_matrix defined in the function. **(differs from the paper)** | `C-REG-hybrid_v_h-CODE` |
| 260-262 | hybrid_optimal_omega_star returns 0.0 whenever the input beta vector has norm ≤ 1e-14, i.e., a zero or near‑zero regression coefficient vector yields an optimal ω of zero. **(differs from the paper)** | `C-REG-hybrid-omega-star-zero-if-beta-zero-CODE` |
| 293-298 | If solving the quartic for candidate ω fails (LinAlgError) or yields no finite hybrid objective values, hybrid_optimal_omega_star falls back to a scalar bounded minimization over [0, upper] where upper is exponentially increased until the objective stops decreasing. **(differs from the paper)** | `C-REG-hybrid-omega-star-fallback-CODE` |
| 444-447 | The moment-matching estimator computes the slope beta as lambda_hat * (lambda_hat * (I + X^T X/n) - I)^{-1} * (X^T (y - mu_ky)/n) when delta_n > 0, where lambda_hat is the root of a specific scalar equation, and sets beta0 to mu_ky. | `C-REG-mm-formula-code` |
| 463-468 | If the scalar root-finding for the moment-matching estimator fails, the code falls back to a Powell minimization of the normalized moment-matching loss, starting from an initial guess with beta0=mu_ky and beta=0. | `C-REG-mm-fallback-code` |
| 548-558 | The hybrid_estimator uses default parameters maxiter=1000, ftol=1e-12, gtol=1e-8, fallback=False, and accepts non‑converged solutions by default. **(differs from the paper)** | `C-REG-hybrid-defaults-CODE` |
| 570-588 | When omega ≤ 1e-14 the hybrid_estimator returns the OLS solution directly, bypassing optimization. **(differs from the paper)** | `C-REG-hybrid-omega-zero-shortcut-CODE` |

## run_experiments.py

| lines | what the code does | id |
|---|---|---|
| 45-48 | When run_experiments.py is invoked with mode=pareto and no --output flag, the script writes results to results/pareto_results.csv. | `C-REG-run_pareto-defaults` |
| 90-97 | In standard mode, run_experiments.py passes the --repetitions value (or PAPER_REPETITIONS if --paper-repetitions is set) to run_standard_experiments. | `C-REG-run_standard-repetitions` |

## simulation.py

| lines | what the code does | id |
|---|---|---|
| 179-190 | The function `sample_training_data` generates training data by sampling X from a multivariate normal distribution with mean `mu_sx` and covariance `sigma_sx`, then produces responses y = β₀ + Xβ + ε where ε ~ N(0,σ_eps²). | `C-REG-sample_training_data` |
| 193-202 | The function `sample_test_data` generates test data by first creating an exact normalized test design via `exact_normalized_test_design`, then producing responses y_test = β₀ + X_testβ + ε_test with ε_test ~ N(0,σ_eps²). | `C-REG-sample_test_data` |
| 205-207 | The function `predict` implements the linear predictor $\hat y = \beta_0 + X\beta$ returning a NumPy array of predictions. | `C-CODE-predict-formula` |
| 209-211 | The function `mu_zero_tol_95_quantile` returns the 95 % quantile of the $\mu=0$ tolerance statistic, computed as $(d/(n-d))\,F_{0.95}(d, n-d)$ where $d$ is the dimension and $F_{0.95}$ is the 95 % quantile of the F‑distribution. | `C-CODE-mu-zero-tol-quantile` |
| 356-362 | The function default_pareto_hybrid_configs returns a list of four HybridConfig objects with method names 'Hybrid_full', 'Hybrid_tol_5e-04_5e-01', 'Hybrid_tol_5e-05_5e-02', and 'Hybrid_tol_5e-06_5e-03', and corresponding ftol and gtol values 1e-12/1e-8, 5e-4/5e-1, 5e-5/5e-2, and 5e-6/5e-3 respectively. **(differs from the paper)** | `C-REG-default_pareto_hybrid_configs-CODE` |
| 365-384 | The function update_estimator_stats updates RunningStats for fit_time, beta_l2_sq, scaled_beta_error, mse, and normalized_excess_mse using the estimator’s beta, beta0, and test data; it also records optimizer metrics if optimizer_extra is provided. **(differs from the paper)** | `C-REG-update_estimator_stats-CODE` |
| 521-533 | When `include_standard_hybrid` is true, the hybrid estimator is invoked with default optimizer settings `maxiter=1000`, `ftol=1e-12`, and `gtol=1e-8` unless a specific `hybrid_config` overrides them. | `C-CODE-hybrid-default-params` |
| 584-632 | The function `run_standard_experiments` returns a list of dictionaries, each containing the base configuration (regime, n, m, beta, sigma_eps_sq, etc.) plus per‑method statistics such as `fit_time_mean`, `beta_l2_sq_mean`, `mse_mean`, and theoretical values `theory_scaled_beta_error` and `theory_normalized_excess_mse`. | `C-CODE-returned-fields` |
| 624-631 | For hybrid methods, the returned rows include optimizer diagnostics: `optimizer_success_rate`, `accepted_nonconverged_rate`, `nit_mean`, `nfev_mean`, and `njev_mean`; these fields are empty strings for non‑hybrid methods. | `C-CODE-optimizer-success-recorded` |
| 644-660 | The function run_standard_experiments returns a list of dictionaries, each containing the results of a problem configuration run, by aggregating the outputs of run_problem_config over all configurations generated by standard_problem_configs. **(differs from the paper)** | `C-REG-run_standard_experiments-CODE` |
| 687-693 | The function write_result_csv writes each dictionary in the input list to a CSV file at the specified output_path, creating parent directories if necessary, using the column order defined by RESULT_COLUMNS. **(differs from the paper)** | `C-REG-write_result_csv-CODE` |

## theory.py

| lines | what the code does | id |
|---|---|---|
| 21-23 | The function target_marginal_y returns the target marginal mean and standard deviation of y given beta0, beta, and sigma_eps_sq. **(differs from the paper)** | `C-REG-target-marginal-y-CODE` |
| 25-27 | The function source_second_moment returns the second moment matrix of the source covariates as sigma_sx + mu_sx mu_sx^T. **(differs from the paper)** | `C-REG-source-second-moment-CODE` |
| 128-134 | The hybrid_theory function computes the optimal omega via hybrid_optimal_omega_star and returns it as the omega field in TheoryValues. **(differs from the paper)** | `C-REG-hybrid-theory-omega-CODE` |

