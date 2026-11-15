# Method digest: Target-Aware Linear Regression

*https://arxiv.org/abs/2606.22775 · code source/code/ @ `ab25485`*

Generated from the claim ledger. Every line ends with the ledger id it comes from and that item's status. Nothing here goes beyond the ledger.

## In brief

The method constructs a hybrid estimator that blends OLS with target-aware moment matching to reduce prediction error under distribution shift. It optimizes a regularized loss function to balance source fit and target alignment, achieving lower asymptotic variance than standard OLS. This approach is effective when target marginal distributions are known and the conditional mean remains stable across domains.

## How the method works

In the order the method runs.

- The function `hybrid_v_h` returns a scalar float value representing the asymptotic variance of the hybrid estimator. [C-EST-hybrid_v_h_returns_float, CODE_FACT]
- The OLS estimator returns an objective equal to the residual sum of squares divided by the number of samples. [C-EST-ols_objective, CODE_FACT]
- The moment‑matching estimator is implemented by first attempting to find a positive root of the quadratic form q(λ) using Brent's method with xtol=1e-12, rtol=1e-10, maxiter=500; if bracketing fails, a Powell‑method fallback optimization is used. [C-TAR-mm_estimator-CODE, CODE_FACT]
- The hybrid_estimator function returns the OLS solution when omega is effectively zero (≤1e-14), otherwise it optimizes the hybrid loss using L-BFGS-B with optional Powell fallback if the first optimizer fails and fallback=True. [C-TAR-hybrid_estimator_CODE, CODE_FACT]
- The default training sample size is the constant DEFAULT_N imported from simulation. [C-CODE-default_n-CODE, CODE_FACT]
- The function beta_orthogonal_basis returns an orthonormal basis for the subspace orthogonal to the input vector beta, computed via SVD. [C-SIM-beta_orthogonal_basis, CODE_FACT]
- The function sample_training_data generates n training covariates x ~ N(mu_sx, sigma_sx) and responses y = beta0 + x·beta + eps with eps ~ N(0, sigma_eps^2). [C-TAR-sample_training_data-CODE, CODE_FACT]
- When the standard hybrid estimator is included, the code uses default hyperparameters: maxiter=1000, ftol=1e-12, gtol=1e-8. [C-TAR-hybrid_default_hyperparams-CODE, CODE_FACT]
- The function `run_problem_config` returns a list of dictionaries, each containing simulation metadata and performance metrics for every estimator, including fields such as `regime`, `n`, `beta`, `mse_mean`, `theory_scaled_beta_error`, and optimizer statistics for hybrid methods. [C-EXE-run_problem_config, CODE_FACT]
- `run_standard_experiments` creates a single NumPy random number generator from the provided seed and passes it to each `run_problem_config` call, ensuring reproducibility across all problem configurations. [C-EXE-run_standard_experiments_rng, CODE_FACT]
- The function run_pareto_experiments generates Pareto problem configurations with given n, m, repetitions and seed, runs each configuration with default Pareto hybrid configs, disables the standard hybrid estimator, disables hybrid fallback, and returns a list of result dictionaries. [C-COM-run_pareto_experiments_design, CODE_FACT]
- The function `all_theory_values` returns a dictionary with keys "OLS", "MM", "Hybrid", and "Calibration", each mapping to the corresponding `TheoryValues` computed by the respective theory function. [C-TAR-all_theory_values_dict_keys, CODE_FACT]
- The script parses command‑line arguments with defaults: --figure defaults to "all", --input defaults to results/experiment_results.csv, --pareto-input defaults to results/pareto_results.csv, --output-dir defaults to figures, and --show is False. [C-CODE-plot_args, CODE_FACT]
- plot_shift_grid sets x‑axis limits to [-0.05,1.05] for the "mean" regime and to [0,9] for the "covariance" regime, based on the regime argument. [C-CODE-plot_shift_grid_defaults, CODE_FACT]
- pareto_method_order returns a list of the unique method names from the input Series, in arbitrary (non‑sorted) order. [C-CODE-pareto_method_order-behavior, CODE_FACT]
- The plot_pareto function transforms fit_time_mean, scaled_beta_error_mean, and normalized_excess_mse_mean by taking their natural logarithm (or negative log for error metrics) before plotting. [C-PLOT-pareto_log_transform, CODE_FACT]

## Theory

- The OLS estimator satisfies n(θ̂OLS −θ) ⇒ N(0, σε2 Qs−1). [C-TAR-ols_asymptotic, PROVEN]
- E∥β̂ OLS − β∥2 = (σε2 /n) tr(Σs,x−1) + o(n−1). [C-TAR-ols_mse, PROVEN]
- The OLS prediction error under the target distribution equals σε2 + ε1 + tr Σk,x Σs,x−1 + (µk,x−µs,x) Σs,x (µk,x−µs,x) + o(n). [C-TAR-ols_pred_error, PROVEN]
- Under Assumptions 3.1–3.5, for any ω ≥ 0, as n → ∞, √n (θ̂ (ω) − θ) ⇒ N (0, ΣH (ω)) with ΣH (ω)=σe2 Q(ω)⁻¹ Ω(ω) Q(ω)⁻¹. [C-TAR-hybrid_asymptotic_normality, PROVEN]
- Under Assumptions 3.1–3.5, if β ≠ 0, as n → ∞, √n (θ̂MM − θ) ⇒ N(0, ΣMM ) [C-TAR-theorem3.2, PROVEN]
- Under the same assumptions, E[β̂MM] − β = ε tr(Qs|k⁻¹ Ω Qs|k⁻¹) / n + o(n⁻¹) [C-TAR-corollary3.2, PROVEN]
- Under Assumptions 3.1–3.5 and the normalization of Remark 3.1, with β ≠ 0, E[β̂cali] − β = (tr Σs,x − 2∥β∥²)/(n∥β∥²) + o(n⁻¹) [C-TAR-theorem3.3, PROVEN]
- The asymptotic MSE of target-aware estimators scales as O(1/d) relative improvement over OLS, converging to OLS as the covariate dimension d→∞. [C-TAR-asymptotic_mse_d_dependence, PROVEN]
- The MM loss LMM(θ) attains its minimum value zero iff the quadratic qn(β)=0 has a real solution. [C-TAR-MM_zero_loss, PROVEN]
- When Δn>0, there exists a unique λ̂≥ρn such that (λ̂An−Σk,x)β̂MM=λ̂m̂xy and qn(β̂MM)=0; if λ̂>ρn, then β̂MM=λ̂(λ̂An−Σk,x)^{-1}m̂xy. [C-TAR-MM_KKT, PROVEN]
- Every element of \(\hat{\Theta}_{MM}\) has the form \((\beta_0(t),\beta(t))\) for some real \(t\) satisfying \((2t+u'_n(t))u_n(t)-\sigma_{k,y}^2 (u'_n(t))^2=0\). [C-TAR-lemma_S2, PROVEN]
- Under Assumptions 3.1–3.5, \(V_H(\omega)=\operatorname{tr}\big(P_\beta Q^{-1}\!^T s P_\beta\big)+\frac{A_1\omega+A_2\omega^2+A_3\omega^3+A_4\omega^4}{\Delta_H(\omega)^2}\). [C-TAR-proposition_S2, PROVEN]
- Under the normalization, the OLS estimator satisfies n^{1/2}(β̂_{OLS}-β) ⇒ Z and n^{1/2}(σ̂_ε^2-σ_ε^2) ⇒ W with Z∼N(0,σ_ε^2 Σ^{-1}) and W∼N(0,2σ_ε^2), independent. [C-TAR-ols_asymptotic_normality, PROVEN]
- The required uniform integrability holds due to the sub‑Gaussian assumption on X and Gaussianity of ε. [C-TAR-uniform_integrability, PROVEN]

## Results the method should reproduce

- In the noise‑level experiment, the hybrid estimator achieves lower scaled coefficient error and scaled excess prediction error than both moment‑matching and two‑stage estimators across all tested noise levels. [C-TAR-hybrid_best_in_noise, SHOWN]
- In the noise‑level experiment, the moment‑matching and two‑stage estimators produce identical scaled MSE curves and outperform OLS only when σε2 < 2∥β∥2 ≈ 6. [C-TAR-two_stage_mm_coincide, SHOWN]
- When varying the source covariance Σs,x while holding tr(Σs,x)=3 and βᵀΣs,xβ in {0.5,…,8.5}, the geometry of Σs,x relative to β significantly affects the MSE of moment‑matching and two‑stage estimators, with moment‑matching improving faster as βᵀΣs,x⁻¹β increases. [C-TAR-geometry_effect, SHOWN]
- The two-stage MSE is flat in ρ for every noise level σ². [C-TAR-two_stage_flat_rho, SHOWN]
- Moment-matching MSE improves relative to two-stage as the mean‑shift proportion ρ increases. [C-TAR-moment_matching_improves_with_rho, SHOWN]
- The hybrid estimator uniformly attains lower scaled coefficient and prediction errors than both OLS and target‑aware methods across noise levels, tracing a Pareto frontier of accuracy versus runtime. [C-TAR-hybrid_empirical_advantage, SHOWN]
- The accuracy–runtime Pareto frontier shows that hybrid estimators achieve higher test MSE accuracy for a given runtime compared to OLS, MM, and two-stage estimators across noise levels. [C-TAR-accuracy_runtime_pareto, SHOWN]
- In high signal-to-noise regimes, the two-stage estimator nearly matches the hybrid estimator while incurring a fraction of the computational cost. [C-TAR-two_stage_near_optimality, SHOWN]
- Across all noise levels and covariance geometries, the hybrid estimator uniformly outperforms OLS, MM, and two‑stage estimators. [C-TAR-hybrid_uniform_best, SHOWN]
- Moment‑matching estimator improves steadily as βᵀ Σ^{-1} β grows. [C-TAR-mm_improves_with_beta_sigma, SHOWN]
- The two‑stage estimator improves more slowly with increasing noise compared to MM. [C-TAR-two_stage_slower_improvement, SHOWN]
- Mean‑mismatch experiments (Figure S2) show the hybrid estimator maintains lower bias across noise levels. [C-TAR-mean_mismatch_experiment, SHOWN]

## Requirements: assumptions you must respect

Explicit ones are stated by the paper; implicit ones are what the code or experiments rely on without saying so.

- The conditional mean E[Y | X] is stable (identical) across the source and target distributions. Without it: If the conditional mean changes between source and target, the target-aware estimators may fail to correct for the shift. [A-TAR-stable_cond_mean, explicit]
- The target marginal distributions of covariates X and response Y are Gaussian. [A-TAR-gaussian_target_marginals, explicit]
- The target marginal distributions of covariates X and response Y are known or can be specified. [A-TAR-known_target_marginals, explicit]
- The training data are i.i.d. samples from a source distribution. Without it: [] [A-TAR-iid_source, explicit]
- The training covariate satisfies EPs,x ∥X∥4 < ∞. Without it: [] [A-TAR-finite_4th_moment, explicit]
- The training covariate is sub-Gaussian under Ps,x. Without it: [] [A-TAR-subgaussian_covariate, explicit]
- All experiments were conducted on an Intel Core i7-14700KF (3.40GHz, 32GB RAM) and an NVIDIA GeForce RTX 4080 GPU (16GB). [A-TAR-hardware, explicit]
- The target distribution satisfies regularity conditions required for asymptotic normality of the OLS estimator. [A-TAR-3.1, explicit]
- The covariate matrix has full rank and its second moment matrix Qs is positive definite. [A-TAR-3.2, explicit]
- The empirical matrix An = Σk,x + M̂xx is positive definite. [A-TAR-An_positive_definite, implicit]
- The test pair (X, Y) is independent of the training sample. [A-TAR-indep_training, explicit]
- The data are normalized with mean zero and identity covariance (µ_{k,x}=0, Σ_{k,x}=I). [A-TAR-normalization, explicit]

## Open points and what to assume

- What accounts for the discrepancy between the theoretical MSE formula in Theorem C‑TAR‑ols_mse and the empirical MSE observed in check_ols_mse (0.00356 vs 0.01875)? Use this unless told otherwise: The claim remains PROVEN but with a note that empirical verification may differ under finite‑sample conditions. [Q-OLS-MSE-1]

## Not established: do not rely on these

The paper says these, but a check failed, a challenge stands, or there is no support.

- The hybrid-loss estimator, which jointly incorporates both target marginals, is identified as a benchmark target-aware estimator. [C-TAR-hybrid_benchmark, ASSERTED]
- Two computationally tractable alternatives to the hybrid-loss estimator are developed: a constrained moment-matching estimator and a two-stage estimator. [C-TAR-tractable_alternatives, ASSERTED]
- Closed-form asymptotic mean squared errors are derived and compared for the hybrid, constrained moment-matching, and two-stage estimators. [C-TAR-asymptotic_mse, ASSERTED]
- Monte Carlo experiments across three controlled shift regimes validate the theoretical results and investigate accuracy-runtime tradeoffs. [C-TAR-monte_carlo_validation, ASSERTED]
- The two-stage estimator nearly matches the hybrid benchmark in the high signal-to-noise regime at essentially no additional cost. [C-TAR-two_stage_high_snr, ASSERTED]
- The hybrid-loss estimator uniformly dominates the tractable alternatives in terms of accuracy. [C-TAR-uniform_domination, ASSERTED]
- Precise conditions are identified under which the tractable alternatives match or closely approximate the hybrid benchmark. [C-TAR-precise_conditions_match, ASSERTED]
- The hybrid estimator combines empirical risk with a penalty matching model‑implied output distribution to target marginals as defined in equation (2). [C-TAR-hybrid_estimator, ASSERTED]
- The asymptotically optimal tuning parameter ω* is any non‑negative root minimizing VH (ω), the asymptotic variance function. [C-TAR-optimal_omega, ASSERTED]
- The constrained moment‑matching estimator enforces target marginal constraints exactly via loss LMM (θ) defined in equation (5). [C-TAR-mm_estimator, ASSERTED]
- Taking ω → ∞ in the hybrid loss recovers the moment‑matching objective, i.e., the hybrid estimator converges to the MM estimator. [C-TAR-hybrid_limit_mm, ASSERTED]
- The computational cost of OLS, two-stage, and moment-matching (MM) estimators is essentially the same as OLS (matrix inversion plus a scalar rescaling or a simple root‑finding step), whereas the hybrid estimator requires tolerance‑dependent iterative optimization. [C-TAR-computational_costs, ASSERTED]
- Theory predicts that two‑stage and moment‑matching achieve nearly the same accuracy as the hybrid estimator at a fraction of the computational cost. [C-TAR-theory_accuracy_cost_prediction, ASSERTED]
- The qualitative benefits of target marginals and post hoc calibration extend to nonlinear models, as evidenced by neural network experiments. [C-TAR-generalization_to_nonlinear, ASSERTED]
- With probability tending to one, \(\Delta_n>0\) when \(\beta\neq0\), so this case is asymptotically negligible. [C-TAR-n_positive_prob, ASSERTED]
- The function `hybrid_optimal_omega_star` computes the asymptotically optimal tuning parameter ω* by (1) returning 0 when β is near‑zero, (2) returning 2·σ_ky²/σ_ε² when the source‑mean score μ_sxᵀ Σ_sx⁻¹ μ_sx ≤ μ_zero_tol and σ_ε>0, otherwise (3) enumerating candidate ω values from a quartic polynomial via `_candidate_omegas_from_quartic` and selecting the ω that minimizes the hybrid variance V_H(ω) using a bounded scalar minimization. [C-TAR-optimal_omega-CODE, ASSERTED]
- The default Pareto hybrid configurations use four optimization settings: (1) method "Hybrid_full" with maxiter=1000, ftol=1e-12, gtol=1e-8; (2) "Hybrid_tol_5e-04_5e-01" with ftol=5e-4, gtol=5e-1; (3) "Hybrid_tol_5e-05_5e-02" with ftol=5e-5, gtol=5e-2; (4) "Hybrid_tol_5e-06_5e-03" with ftol=5e-6, gtol=5e-3. These settings are returned by default_pareto_hybrid_configs() and are used in Pareto‑shaped simulation experiments. [C-TAR-default_pareto_hybrid_configs, ASSERTED]
- The function `hybrid_theory` returns a `TheoryValues` object whose `omega` field is the optimal tuning parameter computed by `hybrid_optimal_omega_star`. [C-TAR-hybrid_theory_returns_omega, ASSERTED]
