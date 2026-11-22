# Method digest: Target-Aware Linear Regression

*https://arxiv.org/abs/2606.22775 · code source/code/ @ `ab25485`*

Generated from the claim ledger. Every line ends with the ledger id it comes from and that item's status. Nothing here goes beyond the ledger.

## In brief

The hybrid estimator combines a regularized loss with a target‑aware weighting ω to produce a predictor that is consistent and asymptotically normal, achieving lower prediction error than OLS. It helps by exploiting known target marginals while controlling variance through the optimal ω solving a quartic equation [C-REG-hybrid-optimal-weight-quartic, C-REG-theorem-3-1].

## How the method works

In the order the method runs.

- The gradient of the hybrid loss function is given by a specific expression involving the data matrices and the regularization parameter. (None) [C-REG-hybrid-gradient-form, PROVEN]
- The function hybrid_v_h returns a scalar float equal to the trace of p_beta @ (q_inv @ omega_matrix @ q_inv) @ p_beta.T, where q_inv is the inverse of q_matrix defined in the function. [C-REG-hybrid_v_h-CODE, CODE_FACT]
- The function _hybrid_loss_and_grad_normalized returns a tuple (loss, grad) where loss is the sum of sample MSE and omega-weighted squared deviations of the intercept and scale from mu_ky and sigma_ky, and grad is the gradient of this loss with respect to theta. [C-REG-_hybrid_loss_and_grad_normalized-CODE, CODE_FACT]
- hybrid_optimal_omega_star returns 0.0 whenever the input beta vector has norm ≤ 1e-14, i.e., a zero or near‑zero regression coefficient vector yields an optimal ω of zero. [C-REG-hybrid-omega-star-zero-if-beta-zero-CODE, CODE_FACT]
- If solving the quartic for candidate ω fails (LinAlgError) or yields no finite hybrid objective values, hybrid_optimal_omega_star falls back to a scalar bounded minimization over [0, upper] where upper is exponentially increased until the objective stops decreasing. [C-REG-hybrid-omega-star-fallback-CODE, CODE_FACT]
- The moment-matching estimator computes the slope beta as lambda_hat * (lambda_hat * (I + X^T X/n) - I)^{-1} * (X^T (y - mu_ky)/n) when delta_n > 0, where lambda_hat is the root of a specific scalar equation, and sets beta0 to mu_ky. (Applies only when delta_n > delta_tol.) [C-REG-mm-formula-code, CODE_FACT]
- If the scalar root-finding for the moment-matching estimator fails, the code falls back to a Powell minimization of the normalized moment-matching loss, starting from an initial guess with beta0=mu_ky and beta=0. (Triggered on LinAlgError or RuntimeError during root finding.) [C-REG-mm-fallback-code, CODE_FACT]
- The hybrid_estimator uses default parameters maxiter=1000, ftol=1e-12, gtol=1e-8, fallback=False, and accepts non‑converged solutions by default. [C-REG-hybrid-defaults-CODE, CODE_FACT]
- When omega ≤ 1e-14 the hybrid_estimator returns the OLS solution directly, bypassing optimization. [C-REG-hybrid-omega-zero-shortcut-CODE, CODE_FACT]
- When run_experiments.py is invoked with mode=pareto and no --output flag, the script writes results to results/pareto_results.csv. [C-REG-run_pareto-defaults, CODE_FACT]
- In standard mode, run_experiments.py passes the --repetitions value (or PAPER_REPETITIONS if --paper-repetitions is set) to run_standard_experiments. [C-REG-run_standard-repetitions, CODE_FACT]
- The function `sample_training_data` generates training data by sampling X from a multivariate normal distribution with mean `mu_sx` and covariance `sigma_sx`, then produces responses y = β₀ + Xβ + ε where ε ~ N(0,σ_eps²). [C-REG-sample_training_data, CODE_FACT]
- The function `sample_test_data` generates test data by first creating an exact normalized test design via `exact_normalized_test_design`, then producing responses y_test = β₀ + X_testβ + ε_test with ε_test ~ N(0,σ_eps²). [C-REG-sample_test_data, CODE_FACT]
- The function `predict` implements the linear predictor $\hat y = \beta_0 + X\beta$ returning a NumPy array of predictions. [C-CODE-predict-formula, CODE_FACT]
- The function `mu_zero_tol_95_quantile` returns the 95 % quantile of the $\mu=0$ tolerance statistic, computed as $(d/(n-d))\,F_{0.95}(d, n-d)$ where $d$ is the dimension and $F_{0.95}$ is the 95 % quantile of the F‑distribution. [C-CODE-mu-zero-tol-quantile, CODE_FACT]
- The function default_pareto_hybrid_configs returns a list of four HybridConfig objects with method names 'Hybrid_full', 'Hybrid_tol_5e-04_5e-01', 'Hybrid_tol_5e-05_5e-02', and 'Hybrid_tol_5e-06_5e-03', and corresponding ftol and gtol values 1e-12/1e-8, 5e-4/5e-1, 5e-5/5e-2, and 5e-6/5e-3 respectively. [C-REG-default_pareto_hybrid_configs-CODE, CODE_FACT]
- The function update_estimator_stats updates RunningStats for fit_time, beta_l2_sq, scaled_beta_error, mse, and normalized_excess_mse using the estimator’s beta, beta0, and test data; it also records optimizer metrics if optimizer_extra is provided. [C-REG-update_estimator_stats-CODE, CODE_FACT]
- When `include_standard_hybrid` is true, the hybrid estimator is invoked with default optimizer settings `maxiter=1000`, `ftol=1e-12`, and `gtol=1e-8` unless a specific `hybrid_config` overrides them. [C-CODE-hybrid-default-params, CODE_FACT]
- The function `run_standard_experiments` returns a list of dictionaries, each containing the base configuration (regime, n, m, beta, sigma_eps_sq, etc.) plus per‑method statistics such as `fit_time_mean`, `beta_l2_sq_mean`, `mse_mean`, and theoretical values `theory_scaled_beta_error` and `theory_normalized_excess_mse`. [C-CODE-returned-fields, CODE_FACT]
- For hybrid methods, the returned rows include optimizer diagnostics: `optimizer_success_rate`, `accepted_nonconverged_rate`, `nit_mean`, `nfev_mean`, and `njev_mean`; these fields are empty strings for non‑hybrid methods. [C-CODE-optimizer-success-recorded, CODE_FACT]
- The function run_standard_experiments returns a list of dictionaries, each containing the results of a problem configuration run, by aggregating the outputs of run_problem_config over all configurations generated by standard_problem_configs. [C-REG-run_standard_experiments-CODE, CODE_FACT]
- The function write_result_csv writes each dictionary in the input list to a CSV file at the specified output_path, creating parent directories if necessary, using the column order defined by RESULT_COLUMNS. [C-REG-write_result_csv-CODE, CODE_FACT]
- The function target_marginal_y returns the target marginal mean and standard deviation of y given beta0, beta, and sigma_eps_sq. [C-REG-target-marginal-y-CODE, CODE_FACT]
- The function source_second_moment returns the second moment matrix of the source covariates as sigma_sx + mu_sx mu_sx^T. [C-REG-source-second-moment-CODE, CODE_FACT]
- The hybrid_theory function computes the optimal omega via hybrid_optimal_omega_star and returns it as the omega field in TheoryValues. [C-REG-hybrid-theory-omega-CODE, CODE_FACT]

## Theory

- For each of the three estimators (hybrid, constrained moment-matching, two-stage) the paper derives the asymptotic distribution, mean squared error, and prediction error under the target distribution. (none) [C-REG-asymptotic-distribution, PROVEN]
- In the high signal-to-noise regime, the two-stage estimator nearly matches the hybrid benchmark in terms of mean squared error. (high SNR) [C-REG-two-stage-nearly-matches-hybrid, PROVEN]
- Under Assumptions 3.1–3.5, the moment‑matching estimator satisfies √n(θ̂MM−θ)⇒N(0,ΣMM) with ΣMM=σε²JµkQ⁻¹s|kΩQs|kJµk. [C-REG-MM-asymptotic-normality, PROVEN]
- The asymptotic mean‑squared error of the moment‑matching estimator is ε tr Q⁻¹s|kΩQ⁻¹s|k + o(n⁻¹). [C-REG-MM-asymptotic-mse, PROVEN]
- Under normalization µk,x=0 and Σk,x=I, the OLS estimator satisfies √ n(β̂OLS − β) ⇒ N(0, σ^2 (I+ββ^T)^{-1}). [C-REG-theorem-3-3, PROVEN]
- The optimal weight ω* for the hybrid estimator satisfies a quartic equation derived from the rational form of the asymptotic variance. (Under Assumptions 3.1–3.5) [C-REG-hybrid-optimal-weight-quartic, PROVEN]
- The prediction error of the hybrid estimator under the target distribution is given by a trace expression involving the covariance matrices and the weight ω. (Asymptotic result) [C-REG-hybrid-prediction-error-formula, PROVEN]
- The hybrid estimator δ̂H(ω) is consistent and asymptotically normal with covariance σ^2 Q(ω)^{-1} Ω(ω) Q(ω)^{-1}. [C-REG-theorem-3-1, PROVEN]
- The MM estimator δ̂MM satisfies √ n(β̂MM − β) ⇒ N(0, σ^2 Q^{-1}_{s|k} Ω Q^{-1}_{s|k}) with Ω defined in the theorem. [C-REG-theorem-3-2, PROVEN]
- Conditional on the design, the OLS coefficients and the residual variance estimator are independent, and (n−d−1)σ̂ε2/σε2 follows a chi-square distribution with n−d−1 degrees of freedom. [C-REG-ols-independence, PROVEN]
- The limiting second moment of the calibrated OLS estimator satisfies E[‖β̂_cali−β‖^2] = σε^2 tr(Σ^{-1}) + (σ^2/ n)‖β‖^2 + o(n^{-1}). [C-REG-limiting-second-moment, PROVEN]

## Results the method should reproduce

- Two‑stage and moment‑matching achieve nearly the same accuracy as the hybrid at a fraction of the computational cost. [C-REG-accuracy-runtime-tradeoffs, SHOWN]
- In the noise‑level experiments, the hybrid estimator consistently attains lower scaled excess prediction error than moment‑matching and two‑stage, matching the theoretical predictions. [C-REG-noise-level-results, SHOWN]
- When varying the source covariance geometry, the hybrid estimator outperforms OLS and moment‑matching across βᵀΣ_s⁻¹β values, confirming the theoretical dependence on alignment. [C-REG-covariance-geometry-results, SHOWN]
- The two‑stage estimator’s mean‑squared error is flat in the mean‑shift direction ρ for all noise levels σε². [C-REG-two-stage-mse-flat, SHOWN]
- Moment‑matching achieves lower MSE than two‑stage as the mean shift moves into the β⊥ direction (larger ρ). [C-REG-MM-improves-with-, SHOWN]
- All target‑aware estimators achieve lower scaled prediction error than ordinary least squares for the tested settings. [C-REG-target-aware-better-OLS, SHOWN]
- Across all simulation regimes, incorporating target marginals consistently reduces test mean squared error for predicting Y [C-REG-simulation-reduction, SHOWN]
- Empirically, the hybrid estimator is uniformly best across all noise levels and geometry configurations. [C-REG-hybrid-uniformly-best-experiment, SHOWN]
- At higher noise levels, the ordering of estimators by mean mismatch error is hybrid < moment‑matching < two‑stage. [C-REG-mean-mismatch-ordering, SHOWN]

## Requirements: assumptions you must respect

Explicit ones are stated by the paper; implicit ones are what the code or experiments rely on without saying so.

- The conditional mean E[Y | X] is stable (identical) across source and target distributions. Without it: If conditional mean shifts, target-aware estimators may be biased. [A-REG-stable-conditional, explicit]
- The target marginals of covariates X and response Y are Gaussian. Without it: Non-Gaussian marginals may invalidate closed-form asymptotic MSEs. [A-REG-gaussian-marginals, explicit]
- The target response marginal distribution P_t,y is known exactly. Without it: [] [A-REG-known-target-marginals, explicit]
- Let X ∈ ℝ^d be a covariate vector and Y = β0 + Xᵀβ + ε with ε ∼ N(0,σ_ε²) and X ⟂ ε. Without it: [] [A-REG-linear-model, explicit]
- We observe i.i.d. data {(X_i , Y_i)} generated from the source distribution with X_i ∼ P_{s,x}, E[X]=μ_{s,x}, Cov(X)=Σ_{s,x} positive definite. Without it: [] [A-REG-iid-data, explicit]
- The training covariate satisfies E_{P_{s,x}}[‖X‖⁴] < ∞. Without it: [] [A-REG-finite-4th-moment, explicit]
- The training covariate is sub‑Gaussian under the source distribution. Without it: [] [A-REG-subgaussian, explicit]
- The normalization of Remark 3.1 holds. Without it: [] [A-REG-normalization-remark, explicit]
- the isotropic, zero‑shift setting [A-REG-isotropic-zero-shift, explicit]
- Test covariates have empirical mean zero and empirical covariance equal to the identity matrix. [A-REG-test-zero-mean, explicit]

## Where it fails

- If the asymptotic variance formula is incorrect [C-REG-hybrid-optimal-weight-quartic]
- If the asymptotic normality of the hybrid estimator fails [C-REG-hybrid-prediction-error-formula]
- delta_n <= delta_tol [C-REG-mm-formula-code]
- Root finding succeeds [C-REG-mm-fallback-code]
- n <= dimension [C-CODE-mu-zero-tol-quantile]

## Not established: do not rely on these

The paper says these, but a check failed, a challenge stands, or there is no support.

- The hybrid-loss estimator, which jointly incorporates both target marginals, is identified as a benchmark target-aware estimator. [C-REG-hybrid-benchmark, ASSERTED]
- Two computationally tractable alternatives are developed: a constrained moment-matching estimator and a two-stage estimator (OLS plus calibration). [C-REG-tractable-alternatives, ASSERTED]
- Importance-weighting estimators do not improve upon OLS and are less favorable in the regimes analyzed. [C-REG-importance-weighting-less-favorable, ASSERTED]
- Under Assumptions 3.1–3.5, for any ω ≥ 0, as n → ∞, √n (θ̂_H(ω) – θ) ⇒ N(0, Σ_H(ω)) with Σ_H(ω)=σ_ε² Q(ω)^{-1} Ω(ω) Q(ω)^{-1}. [C-REG-asymptotic-normality, ASSERTED]
- Under the same assumptions, the asymptotic mean‑squared error of the hybrid estimator is E[‖β̂_H(ω) – β‖²] = (1/n) V_H(ω) + o(n^{-1}) where V_H(ω)=tr(P_β Q(ω) Ω(ω) Q(ω) P_β). [C-REG-asymptotic-mse, ASSERTED]
- The OLS estimator’s prediction error under the target distribution grows with source‑target mismatch as σ_ε² + (μ_k,x−μ_s,x)ᵀ Σ_{s,x}^{-1} (μ_k,x−μ_s,x) + tr(Σ_{k,x} Σ_{s,x}^{-1}) + o(1). [C-REG-ols-prediction-error, ASSERTED]
- The moment‑matching estimator improves over OLS when σ_ε² ≤ 2βᵀQ⁻¹_{s|k}β. [C-REG-MM-improves-OLS, ASSERTED]
- The hybrid estimator requires tolerance‑dependent iterative optimization, unlike OLS, two‑stage and moment‑matching which have essentially the same computational cost as OLS. [C-REG-hybrid-complexity, ASSERTED]
- Across all noise levels and mean‑shift directions, the hybrid estimator uniformly outperforms the other target‑aware estimators. [C-REG-hybrid-uniformly-best, ASSERTED]
- Whether the hybrid estimator attains the semiparametric efficiency bound remains an open question. [C-REG-efficiency-bound-open, ASSERTED]
- Hybrid estimators achieve higher accuracy at higher runtime, forming an accuracy–runtime Pareto frontier (Figure 4). [C-REG-hybrid-runtime-tradeoff, ASSERTED]
- Moment‑matching estimator improves over OLS when σ_e^2 < 2 β^⊤ Q_{s|k}^{-1} s|k β (Corollary 3.2) [C-REG-mm-improvement-condition, ASSERTED]
- Two‑stage estimator improves when σ_e^2 < 2 β^⊤ Σ^{-1}_{s,x} β (Theorem 3.3) [C-REG-two-stage-improvement-condition, ASSERTED]
- When the base predictor is accurate, post‑hoc rescaling captures most benefit from distributional information, making hybrid optimization yield only small gains. [C-REG-base-model-rule, ASSERTED]
- In the isotropic, zero‑shift setting, scaled coefficient MSE is d for OLS and d‑1+σ_e^2/(2‖β‖^2) for moment‑matching and two‑stage estimators [C-REG-asymptotic-mse-formula, ASSERTED]
