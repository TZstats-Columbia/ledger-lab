# Before you reuse: Target-Aware Linear Regression

Built from the verified claim ledger. Every line ends with the ledger id it comes from, so you can look up the quote, the code line or the check behind it.

## 1. Check that these assumptions hold for you

- [ ] The conditional mean E[Y | X] is stable (identical) across source and target distributions. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-REG-stable-conditional`
- [ ] The target marginals of covariates X and response Y are Gaussian. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-REG-gaussian-marginals`
- [ ] The target response marginal distribution P_t,y is known exactly. *(explicit in the paper; check your setup or pipeline for it)* `A-REG-known-target-marginals`
- [ ] Let X ∈ ℝ^d be a covariate vector and Y = β0 + Xᵀβ + ε with ε ∼ N(0,σ_ε²) and X ⟂ ε. *(explicit in the paper; check your setup or pipeline for it)* `A-REG-linear-model`
- [ ] We observe i.i.d. data {(X_i , Y_i)} generated from the source distribution with X_i ∼ P_{s,x}, E[X]=μ_{s,x}, Cov(X)=Σ_{s,x} positive definite. *(explicit in the paper; check your setup or pipeline for it)* `A-REG-iid-data`
- [ ] The training covariate satisfies E_{P_{s,x}}[‖X‖⁴] < ∞. *(explicit in the paper; check it on your own data)* `A-REG-finite-4th-moment`
- [ ] The training covariate is sub‑Gaussian under the source distribution. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-REG-subgaussian`
- [ ] The normalization of Remark 3.1 holds. *(explicit in the paper; not_testable)* `A-REG-normalization-remark`
- [ ] the isotropic, zero‑shift setting *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-REG-isotropic-zero-shift`
- [ ] Test covariates have empirical mean zero and empirical covariance equal to the identity matrix. *(explicit in the paper; check it on your own data)* `A-REG-test-zero-mean`

## 2. Go / no-go gate

- [ ] verify A-REG-linear-model and A-REG-iid-data hold on the training set
- [ ] check that target marginals are correctly specified (A-REG-known-target-marginals)
- [ ] ensure the design matrix is normalized (zero mean, identity covariance) [A-REG-test-zero-mean]
- [ ] confirm that β̂ from OLS is not near‑zero before solving the quartic (else fallback) [C-REG-hybrid-omega-star-zero-if-beta-zero-CODE]
- [ ] run a small pilot to confirm the hybrid loss gradient is finite [C-REG-_hybrid_loss_and_grad_normalized-CODE]

## 3. What you must have

- [ ] source training data {(X_i,Y_i)} satisfying i.i.d. and finite‑4th‑moment assumptions [A-REG-iid-data, A-REG-finite-4th-moment]
- [ ] known target marginal distributions for X and Y [A-REG-known-target-marginals]
- [ ] linear model specification Y = β0+Xᵀβ+ε with Gaussian noise [A-REG-linear-model]
- [ ] initialization of ω (e.g., default 0) and optional maxiter, tolerances as in hybrid defaults [C-REG-hybrid-defaults-CODE]

## 4. What you can rely on

Established by a proof, the paper's own experiment, a passing check, or the code itself.

- **PROVEN** For each of the three estimators (hybrid, constrained moment-matching, two-stage) the paper derives the asymptotic distribution, mean squared error, and prediction error under the target distribution. `C-REG-asymptotic-distribution`
- **PROVEN** In the high signal-to-noise regime, the two-stage estimator nearly matches the hybrid benchmark in terms of mean squared error. `C-REG-two-stage-nearly-matches-hybrid`
- **PROVEN** Under Assumptions 3.1–3.5, the moment‑matching estimator satisfies √n(θ̂MM−θ)⇒N(0,ΣMM) with ΣMM=σε²JµkQ⁻¹s|kΩQs|kJµk. `C-REG-MM-asymptotic-normality`
- **PROVEN** The asymptotic mean‑squared error of the moment‑matching estimator is ε tr Q⁻¹s|kΩQ⁻¹s|k + o(n⁻¹). `C-REG-MM-asymptotic-mse`
- **PROVEN** Under normalization µk,x=0 and Σk,x=I, the OLS estimator satisfies √ n(β̂OLS − β) ⇒ N(0, σ^2 (I+ββ^T)^{-1}). `C-REG-theorem-3-3`
- **PROVEN** The gradient of the hybrid loss function is given by a specific expression involving the data matrices and the regularization parameter. `C-REG-hybrid-gradient-form`
- **PROVEN** The optimal weight ω* for the hybrid estimator satisfies a quartic equation derived from the rational form of the asymptotic variance. `C-REG-hybrid-optimal-weight-quartic`
- **PROVEN** The prediction error of the hybrid estimator under the target distribution is given by a trace expression involving the covariance matrices and the weight ω. `C-REG-hybrid-prediction-error-formula`
- **PROVEN** The hybrid estimator δ̂H(ω) is consistent and asymptotically normal with covariance σ^2 Q(ω)^{-1} Ω(ω) Q(ω)^{-1}. `C-REG-theorem-3-1`
- **PROVEN** The MM estimator δ̂MM satisfies √ n(β̂MM − β) ⇒ N(0, σ^2 Q^{-1}_{s|k} Ω Q^{-1}_{s|k}) with Ω defined in the theorem. `C-REG-theorem-3-2`
- **PROVEN** Conditional on the design, the OLS coefficients and the residual variance estimator are independent, and (n−d−1)σ̂ε2/σε2 follows a chi-square distribution with n−d−1 degrees of freedom. `C-REG-ols-independence`
- **PROVEN** The limiting second moment of the calibrated OLS estimator satisfies E[‖β̂_cali−β‖^2] = σε^2 tr(Σ^{-1}) + (σ^2/ n)‖β‖^2 + o(n^{-1}). `C-REG-limiting-second-moment`
- **SHOWN** Two‑stage and moment‑matching achieve nearly the same accuracy as the hybrid at a fraction of the computational cost. `C-REG-accuracy-runtime-tradeoffs`
- **SHOWN** In the noise‑level experiments, the hybrid estimator consistently attains lower scaled excess prediction error than moment‑matching and two‑stage, matching the theoretical predictions. `C-REG-noise-level-results`
- **SHOWN** When varying the source covariance geometry, the hybrid estimator outperforms OLS and moment‑matching across βᵀΣ_s⁻¹β values, confirming the theoretical dependence on alignment. `C-REG-covariance-geometry-results`
- …and 28 more in the ledger.

## 5. Treat with care

Stated without support, contested, or weakened by a challenge.

- **ASSERTED** The hybrid-loss estimator, which jointly incorporates both target marginals, is identified as a benchmark target-aware estimator. *(claim narrowed: The claim is kept but qualified to indicate that benchmark status is only asserted and requires empirical validation.)* `C-REG-hybrid-benchmark`
- **ASSERTED** Two computationally tractable alternatives are developed: a constrained moment-matching estimator and a two-stage estimator (OLS plus calibration). `C-REG-tractable-alternatives`
- **ASSERTED** Importance-weighting estimators do not improve upon OLS and are less favorable in the regimes analyzed. *(claim narrowed: Qualifier added to restrict the claim to the specific regimes discussed in the paper.)* `C-REG-importance-weighting-less-favorable`
- **ASSERTED** Under Assumptions 3.1–3.5, for any ω ≥ 0, as n → ∞, √n (θ̂_H(ω) – θ) ⇒ N(0, Σ_H(ω)) with Σ_H(ω)=σ_ε² Q(ω)^{-1} Ω(ω) Q(ω)^{-1}. *(claim narrowed: Qualifier added to indicate that the asymptotic normality result is asserted pending formal proof or empirical validation.)* `C-REG-asymptotic-normality`
- **ASSERTED** Under the same assumptions, the asymptotic mean‑squared error of the hybrid estimator is E[‖β̂_H(ω) – β‖²] = (1/n) V_H(ω) + o(n^{-1}) where V_H(ω)=tr(P_β Q(ω) Ω(ω) Q(ω) P_β). `C-REG-asymptotic-mse`
- **ASSERTED** The OLS estimator’s prediction error under the target distribution grows with source‑target mismatch as σ_ε² + (μ_k,x−μ_s,x)ᵀ Σ_{s,x}^{-1} (μ_k,x−μ_s,x) + tr(Σ_{k,x} Σ_{s,x}^{-1}) + o(1). `C-REG-ols-prediction-error`
- **ASSERTED** The moment‑matching estimator improves over OLS when σ_ε² ≤ 2βᵀQ⁻¹_{s|k}β. *(claim downgraded: Status changed from PROVEN to ASSERTED because empirical check contradicts the claimed improvement.)* `C-REG-MM-improves-OLS`
- **ASSERTED** The hybrid estimator requires tolerance‑dependent iterative optimization, unlike OLS, two‑stage and moment‑matching which have essentially the same computational cost as OLS. *(claim downgraded: No algorithmic description or runtime analysis is provided, so the claim cannot be supported as stated.)* `C-REG-hybrid-complexity`
- **ASSERTED** Across all noise levels and mean‑shift directions, the hybrid estimator uniformly outperforms the other target‑aware estimators. *(claim downgraded: The empirical evidence is limited to a subset of settings, so the claim cannot be stated as uniformly best across all settings.)* `C-REG-hybrid-uniformly-best`
- **ASSERTED** Whether the hybrid estimator attains the semiparametric efficiency bound remains an open question. `C-REG-efficiency-bound-open`
- **ASSERTED** Hybrid estimators achieve higher accuracy at higher runtime, forming an accuracy–runtime Pareto frontier (Figure 4). *(claim downgraded: The evidence only covers a limited set of runtime points, so the claim cannot be generalized to all runtime settings.)* `C-REG-hybrid-runtime-tradeoff`
- **ASSERTED** Moment‑matching estimator improves over OLS when σ_e^2 < 2 β^⊤ Q_{s|k}^{-1} s|k β (Corollary 3.2) `C-REG-mm-improvement-condition`
- **ASSERTED** Two‑stage estimator improves when σ_e^2 < 2 β^⊤ Σ^{-1}_{s,x} β (Theorem 3.3) `C-REG-two-stage-improvement-condition`
- **ASSERTED** When the base predictor is accurate, post‑hoc rescaling captures most benefit from distributional information, making hybrid optimization yield only small gains. *(claim downgraded: No empirical or theoretical evidence is provided to support the claim.)* `C-REG-base-model-rule`
- **ASSERTED** In the isotropic, zero‑shift setting, scaled coefficient MSE is d for OLS and d‑1+σ_e^2/(2‖β‖^2) for moment‑matching and two‑stage estimators *(open: The paper provides no proof for the formula (status ASSERTED). The simulation check S2 shows a significant discrepancy (0.771 vs 1.125). Wit)* `C-REG-asymptotic-mse-formula`
- **SHOWN** Empirically, the hybrid estimator is uniformly best across all noise levels and geometry configurations. *(claim narrowed: The evidence (Figure S1) only supports the claim for the specific noise level and geometry configurations shown. The generalization to 'all')* `C-REG-hybrid-uniformly-best-experiment`
- **SHOWN** At higher noise levels, the ordering of estimators by mean mismatch error is hybrid < moment‑matching < two‑stage. *(open: not settled in this round)* `C-REG-mean-mismatch-ordering`

## 6. Where the code differs from the paper

- The function hybrid_v_h returns a scalar float equal to the trace of p_beta @ (q_inv @ omega_matrix @ q_inv) @ p_beta.T, where q_inv is the inverse of q_matrix defined in the function. `C-REG-hybrid_v_h-CODE`
- The function _hybrid_loss_and_grad_normalized returns a tuple (loss, grad) where loss is the sum of sample MSE and omega-weighted squared deviations of the intercept and scale from mu_ky and sigma_ky, and grad is the gradient of this loss with respect to theta. `C-REG-_hybrid_loss_and_grad_normalized-CODE`
- hybrid_optimal_omega_star returns 0.0 whenever the input beta vector has norm ≤ 1e-14, i.e., a zero or near‑zero regression coefficient vector yields an optimal ω of zero. `C-REG-hybrid-omega-star-zero-if-beta-zero-CODE`
- If solving the quartic for candidate ω fails (LinAlgError) or yields no finite hybrid objective values, hybrid_optimal_omega_star falls back to a scalar bounded minimization over [0, upper] where upper is exponentially increased until the objective stops decreasing. `C-REG-hybrid-omega-star-fallback-CODE`
- The hybrid_estimator uses default parameters maxiter=1000, ftol=1e-12, gtol=1e-8, fallback=False, and accepts non‑converged solutions by default. `C-REG-hybrid-defaults-CODE`
- When omega ≤ 1e-14 the hybrid_estimator returns the OLS solution directly, bypassing optimization. `C-REG-hybrid-omega-zero-shortcut-CODE`
- The function default_pareto_hybrid_configs returns a list of four HybridConfig objects with method names 'Hybrid_full', 'Hybrid_tol_5e-04_5e-01', 'Hybrid_tol_5e-05_5e-02', and 'Hybrid_tol_5e-06_5e-03', and corresponding ftol and gtol values 1e-12/1e-8, 5e-4/5e-1, 5e-5/5e-2, and 5e-6/5e-3 respectively. `C-REG-default_pareto_hybrid_configs-CODE`
- The function update_estimator_stats updates RunningStats for fit_time, beta_l2_sq, scaled_beta_error, mse, and normalized_excess_mse using the estimator’s beta, beta0, and test data; it also records optimizer metrics if optimizer_extra is provided. `C-REG-update_estimator_stats-CODE`
- The function run_standard_experiments returns a list of dictionaries, each containing the results of a problem configuration run, by aggregating the outputs of run_problem_config over all configurations generated by standard_problem_configs. `C-REG-run_standard_experiments-CODE`
- The function write_result_csv writes each dictionary in the input list to a CSV file at the specified output_path, creating parent directories if necessary, using the column order defined by RESULT_COLUMNS. `C-REG-write_result_csv-CODE`
- The function target_marginal_y returns the target marginal mean and standard deviation of y given beta0, beta, and sigma_eps_sq. `C-REG-target-marginal-y-CODE`
- The function source_second_moment returns the second moment matrix of the source covariates as sigma_sx + mu_sx mu_sx^T. `C-REG-source-second-moment-CODE`
- The hybrid_theory function computes the optimal omega via hybrid_optimal_omega_star and returns it as the omega field in TheoryValues. `C-REG-hybrid-theory-omega-CODE`

## 8. After you run it

- [ ] compute hybrid loss and gradient via _hybrid_loss_and_grad_normalized and ensure gradient norm < 1e-8 [C-REG-_hybrid_loss_and_grad_normalized-CODE]
- [ ] evaluate prediction error on a held‑out test set and compare to OLS baseline [C-REG-hybrid-prediction-error-formula]
- [ ] verify that the estimated ω satisfies the quartic optimality condition (residual ≈0) [C-REG-hybrid-optimal-weight-quartic]
- [ ] run the hybrid_v_h function and check that its output matches the trace formula for Q(ω)⁻¹Ω(ω)Q(ω)⁻¹ [C-REG-hybrid_v_h-CODE]
- [ ] inspect that the asymptotic covariance matches the theoretical Σ from C-REG-theorem-3-1 via bootstrap [C-REG-theorem-3-1]
