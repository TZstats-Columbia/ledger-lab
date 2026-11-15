# Before you reuse: Target-Aware Linear Regression

Built from the verified claim ledger. Every line ends with the ledger id it comes from, so you can look up the quote, the code line or the check behind it.

## 1. Check that these assumptions hold for you

- [ ] The conditional mean E[Y | X] is stable (identical) across the source and target distributions. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-stable_cond_mean`
- [ ] The target marginal distributions of covariates X and response Y are Gaussian. *(explicit in the paper; check it on your own data)* `A-TAR-gaussian_target_marginals`
- [ ] The target marginal distributions of covariates X and response Y are known or can be specified. *(explicit in the paper; from_target_data_only)* `A-TAR-known_target_marginals`
- [ ] The training data are i.i.d. samples from a source distribution. *(explicit in the paper; check it on your own data)* `A-TAR-iid_source`
- [ ] The training covariate satisfies EPs,x ∥X∥4 < ∞. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-finite_4th_moment`
- [ ] The training covariate is sub-Gaussian under Ps,x. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-subgaussian_covariate`
- [ ] All experiments were conducted on an Intel Core i7-14700KF (3.40GHz, 32GB RAM) and an NVIDIA GeForce RTX 4080 GPU (16GB). *(explicit in the paper; check it on your own data)* `A-TAR-hardware`
- [ ] The target distribution satisfies regularity conditions required for asymptotic normality of the OLS estimator. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-3.1`
- [ ] The covariate matrix has full rank and its second moment matrix Qs is positive definite. *(explicit in the paper; check your setup or pipeline for it)* `A-TAR-3.2`
- [ ] The empirical matrix An = Σk,x + M̂xx is positive definite. *(implicit in the paper; check your setup or pipeline for it)* `A-TAR-An_positive_definite`
- [ ] The test pair (X, Y) is independent of the training sample. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-indep_training`
- [ ] The data are normalized with mean zero and identity covariance (µ_{k,x}=0, Σ_{k,x}=I). *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-TAR-normalization`

## 2. Go / no-go gate

- [ ] Verify that the target marginal distributions are Gaussian or can be approximated as such [A-TAR-gaussian_target_marginals]
- [ ] Check that the empirical matrix An is positive definite to ensure the existence of a unique solution [A-TAR-An_positive_definite]
- [ ] Confirm that the signal-to-noise ratio is sufficient, as performance gains diminish when noise is high relative to the signal strength [C-TAR-two_stage_mm_coincide]

## 3. What you must have

- [ ] Training data must be i.i.d. samples from a source distribution with finite fourth moments [A-TAR-iid_source, A-TAR-finite_4th_moment]
- [ ] Target marginal distributions for covariates and response must be known or specifiable [A-TAR-known_target_marginals]
- [ ] The conditional mean of the response given covariates must be identical in source and target domains [A-TAR-stable_cond_mean]
- [ ] The source covariate matrix must have full rank and positive definite second moment [A-TAR-3.2]

## 4. What you can rely on

Established by a proof, the paper's own experiment, a passing check, or the code itself.

- **PROVEN** The OLS estimator satisfies n(θ̂OLS −θ) ⇒ N(0, σε2 Qs−1). `C-TAR-ols_asymptotic`
- **PROVEN** The OLS prediction error under the target distribution equals σε2 + ε1 + tr Σk,x Σs,x−1 + (µk,x−µs,x) Σs,x (µk,x−µs,x) + o(n). `C-TAR-ols_pred_error`
- **PROVEN** Under Assumptions 3.1–3.5, for any ω ≥ 0, as n → ∞, √n (θ̂ (ω) − θ) ⇒ N (0, ΣH (ω)) with ΣH (ω)=σe2 Q(ω)⁻¹ Ω(ω) Q(ω)⁻¹. `C-TAR-hybrid_asymptotic_normality`
- **PROVEN** Under Assumptions 3.1–3.5, if β ≠ 0, as n → ∞, √n (θ̂MM − θ) ⇒ N(0, ΣMM ) `C-TAR-theorem3.2`
- **PROVEN** Under the same assumptions, E[β̂MM] − β = ε tr(Qs|k⁻¹ Ω Qs|k⁻¹) / n + o(n⁻¹) `C-TAR-corollary3.2`
- **PROVEN** Under Assumptions 3.1–3.5 and the normalization of Remark 3.1, with β ≠ 0, E[β̂cali] − β = (tr Σs,x − 2∥β∥²)/(n∥β∥²) + o(n⁻¹) `C-TAR-theorem3.3`
- **PROVEN** The asymptotic MSE of target-aware estimators scales as O(1/d) relative improvement over OLS, converging to OLS as the covariate dimension d→∞. `C-TAR-asymptotic_mse_d_dependence`
- **PROVEN** The MM loss LMM(θ) attains its minimum value zero iff the quadratic qn(β)=0 has a real solution. `C-TAR-MM_zero_loss`
- **PROVEN** When Δn>0, there exists a unique λ̂≥ρn such that (λ̂An−Σk,x)β̂MM=λ̂m̂xy and qn(β̂MM)=0; if λ̂>ρn, then β̂MM=λ̂(λ̂An−Σk,x)^{-1}m̂xy. `C-TAR-MM_KKT`
- **PROVEN** Every element of \(\hat{\Theta}_{MM}\) has the form \((\beta_0(t),\beta(t))\) for some real \(t\) satisfying \((2t+u'_n(t))u_n(t)-\sigma_{k,y}^2 (u'_n(t))^2=0\). `C-TAR-lemma_S2`
- **PROVEN** Under Assumptions 3.1–3.5, \(V_H(\omega)=\operatorname{tr}\big(P_\beta Q^{-1}\!^T s P_\beta\big)+\frac{A_1\omega+A_2\omega^2+A_3\omega^3+A_4\omega^4}{\Delta_H(\omega)^2}\). `C-TAR-proposition_S2`
- **PROVEN** Under the normalization, the OLS estimator satisfies n^{1/2}(β̂_{OLS}-β) ⇒ Z and n^{1/2}(σ̂_ε^2-σ_ε^2) ⇒ W with Z∼N(0,σ_ε^2 Σ^{-1}) and W∼N(0,2σ_ε^2), independent. `C-TAR-ols_asymptotic_normality`
- **PROVEN** The required uniform integrability holds due to the sub‑Gaussian assumption on X and Gaussianity of ε. `C-TAR-uniform_integrability`
- **SHOWN** In the noise‑level experiment, the hybrid estimator achieves lower scaled coefficient error and scaled excess prediction error than both moment‑matching and two‑stage estimators across all tested noise levels. `C-TAR-hybrid_best_in_noise`
- **SHOWN** In the noise‑level experiment, the moment‑matching and two‑stage estimators produce identical scaled MSE curves and outperform OLS only when σε2 < 2∥β∥2 ≈ 6. `C-TAR-two_stage_mm_coincide`
- …and 25 more in the ledger.

## 5. Treat with care

Stated without support, contested, or weakened by a challenge.

- **ASSERTED** The hybrid-loss estimator, which jointly incorporates both target marginals, is identified as a benchmark target-aware estimator. *(claim narrowed: The claim is narrowed to require empirical comparison or theoretical justification; qualifier added: "subject to empirical validation showin)* `C-TAR-hybrid_benchmark`
- **ASSERTED** Two computationally tractable alternatives to the hybrid-loss estimator are developed: a constrained moment-matching estimator and a two-stage estimator. `C-TAR-tractable_alternatives`
- **ASSERTED** Closed-form asymptotic mean squared errors are derived and compared for the hybrid, constrained moment-matching, and two-stage estimators. `C-TAR-asymptotic_mse`
- **ASSERTED** Monte Carlo experiments across three controlled shift regimes validate the theoretical results and investigate accuracy-runtime tradeoffs. `C-TAR-monte_carlo_validation`
- **ASSERTED** The two-stage estimator nearly matches the hybrid benchmark in the high signal-to-noise regime at essentially no additional cost. `C-TAR-two_stage_high_snr`
- **ASSERTED** The hybrid-loss estimator uniformly dominates the tractable alternatives in terms of accuracy. *(claim narrowed: The claim is narrowed to "dominates the tractable alternatives in the studied asymptotic and Monte‑Carlo settings".)* `C-TAR-uniform_domination`
- **ASSERTED** Precise conditions are identified under which the tractable alternatives match or closely approximate the hybrid benchmark. *(claim narrowed: The claim is narrowed to "precise conditions are informally discussed"; qualifier added.)* `C-TAR-precise_conditions_match`
- **PROVEN** E∥β̂ OLS − β∥2 = (σε2 /n) tr(Σs,x−1) + o(n−1). *(to author: Author clarification needed on experimental setup and parameter values used in the check.)* `C-TAR-ols_mse`
- **ASSERTED** The hybrid estimator combines empirical risk with a penalty matching model‑implied output distribution to target marginals as defined in equation (2). `C-TAR-hybrid_estimator`
- **ASSERTED** The asymptotically optimal tuning parameter ω* is any non‑negative root minimizing VH (ω), the asymptotic variance function. *(claim downgraded: No supporting evidence found; claim remains asserted but unsubstantiated.)* `C-TAR-optimal_omega`
- **ASSERTED** The constrained moment‑matching estimator enforces target marginal constraints exactly via loss LMM (θ) defined in equation (5). `C-TAR-mm_estimator`
- **ASSERTED** Taking ω → ∞ in the hybrid loss recovers the moment‑matching objective, i.e., the hybrid estimator converges to the MM estimator. *(claim downgraded: No supporting evidence found; claim remains asserted but unsubstantiated.)* `C-TAR-hybrid_limit_mm`
- **ASSERTED** The computational cost of OLS, two-stage, and moment-matching (MM) estimators is essentially the same as OLS (matrix inversion plus a scalar rescaling or a simple root‑finding step), whereas the hybrid estimator requires tolerance‑dependent iterative optimization. `C-TAR-computational_costs`
- **ASSERTED** Theory predicts that two‑stage and moment‑matching achieve nearly the same accuracy as the hybrid estimator at a fraction of the computational cost. *(claim downgraded: No supporting evidence found; claim remains asserted but unsubstantiated.)* `C-TAR-theory_accuracy_cost_prediction`
- **ASSERTED** The qualitative benefits of target marginals and post hoc calibration extend to nonlinear models, as evidenced by neural network experiments. *(claim downgraded: No supporting evidence found; claim remains asserted but unsubstantiated.)* `C-TAR-generalization_to_nonlinear`
- **ASSERTED** With probability tending to one, \(\Delta_n>0\) when \(\beta\neq0\), so this case is asymptotically negligible. `C-TAR-n_positive_prob`
- **SHOWN** Across all noise levels and covariance geometries, the hybrid estimator uniformly outperforms OLS, MM, and two‑stage estimators. *(open: not settled in this round)* `C-TAR-hybrid_uniform_best`
- **ASSERTED** The function `hybrid_optimal_omega_star` computes the asymptotically optimal tuning parameter ω* by (1) returning 0 when β is near‑zero, (2) returning 2·σ_ky²/σ_ε² when the source‑mean score μ_sxᵀ Σ_sx⁻¹ μ_sx ≤ μ_zero_tol and σ_ε>0, otherwise (3) enumerating candidate ω values from a quartic polynomial via `_candidate_omegas_from_quartic` and selecting the ω that minimizes the hybrid variance V_H(ω) using a bounded scalar minimization. *(claim downgraded: Without a proof or empirical validation, the claim of asymptotic optimality cannot be substantiated; status downgraded to ASSERTED.)* `C-TAR-optimal_omega-CODE`
- **ASSERTED** The default Pareto hybrid configurations use four optimization settings: (1) method "Hybrid_full" with maxiter=1000, ftol=1e-12, gtol=1e-8; (2) "Hybrid_tol_5e-04_5e-01" with ftol=5e-4, gtol=5e-1; (3) "Hybrid_tol_5e-05_5e-02" with ftol=5e-5, gtol=5e-2; (4) "Hybrid_tol_5e-06_5e-03" with ftol=5e-6, gtol=5e-3. These settings are returned by default_pareto_hybrid_configs() and are used in Pareto‑shaped simulation experiments. *(claim downgraded: The code only defines the configs; it does not guarantee they are all exercised in the experiments. Claim downgraded to ASSERTED with qualif)* `C-TAR-default_pareto_hybrid_configs`
- **ASSERTED** The function `hybrid_theory` returns a `TheoryValues` object whose `omega` field is the optimal tuning parameter computed by `hybrid_optimal_omega_star`. *(claim downgraded: Optimality is not demonstrated; claim downgraded to ASSERTED.)* `C-TAR-hybrid_theory_returns_omega`

## 6. Where the code differs from the paper

- The function `hybrid_optimal_omega_star` computes the asymptotically optimal tuning parameter ω* by (1) returning 0 when β is near‑zero, (2) returning 2·σ_ky²/σ_ε² when the source‑mean score μ_sxᵀ Σ_sx⁻¹ μ_sx ≤ μ_zero_tol and σ_ε>0, otherwise (3) enumerating candidate ω values from a quartic polynomial via `_candidate_omegas_from_quartic` and selecting the ω that minimizes the hybrid variance V_H(ω) using a bounded scalar minimization. `C-TAR-optimal_omega-CODE`
- The moment‑matching estimator is implemented by first attempting to find a positive root of the quadratic form q(λ) using Brent's method with xtol=1e-12, rtol=1e-10, maxiter=500; if bracketing fails, a Powell‑method fallback optimization is used. `C-TAR-mm_estimator-CODE`
- The default training sample size is the constant DEFAULT_N imported from simulation. `C-CODE-default_n-CODE`
- The function sample_training_data generates n training covariates x ~ N(mu_sx, sigma_sx) and responses y = beta0 + x·beta + eps with eps ~ N(0, sigma_eps^2). `C-TAR-sample_training_data-CODE`
- When the standard hybrid estimator is included, the code uses default hyperparameters: maxiter=1000, ftol=1e-12, gtol=1e-8. `C-TAR-hybrid_default_hyperparams-CODE`

## 7. Open questions for the authors

- What accounts for the discrepancy between the theoretical MSE formula in Theorem C‑TAR‑ols_mse and the empirical MSE observed in check_ols_mse (0.00356 vs 0.01875)? `Q-OLS-MSE-1`

## 8. After you run it

- [ ] Compare the scaled coefficient error and excess prediction error of the hybrid estimator against OLS and moment-matching baselines [C-TAR-hybrid_empirical_advantage]
- [ ] Check the accuracy-runtime Pareto frontier to ensure the hybrid estimator offers better test MSE for a given computational cost [C-TAR-accuracy_runtime_pareto]
- [ ] Verify that the hybrid estimator maintains lower bias across different noise levels in mean-mismatch experiments [C-TAR-mean_mismatch_experiment]
