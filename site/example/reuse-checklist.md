# Before you reuse: Target-Aware Linear Regression

Built from the verified claim ledger. Every line ends with the ledger id it comes from, so you can look up the quote, the code line or the check behind it.

## 1. Check that these assumptions hold for you

- [ ] The conditional mean E[Y|X] is stable across source and target distributions. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-STABLEMEAN`
- [ ] Target marginals of covariates and response are known or specified. *(explicit in the paper; check it on your own data)* `A-SETUP-TARGETMARGINALS`
- [ ] Target marginal distributions are Gaussian. *(explicit in the paper; check it on your own data)* `A-SETUP-GAUSSIAN`
- [ ] The regression relationship follows a multivariate linear model. *(explicit in the paper; check it on your own data)* `A-SETUP-LINEAR`
- [ ] The response variable satisfies Y = β0 + X^T β + ε with ε ~ N(0, σ_ε^2) and X is independent of ε. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-NOISE`
- [ ] The observed pairs {(X_i, Y_i)}_{i=1}^n are i.i.d. draws from the source distribution. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-IID`
- [ ] The training covariate satisfies E_{P_s,x}[‖X‖^4] < ∞. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-FOURTHMOMENT`
- [ ] The training covariate X is sub‑Gaussian under the source distribution. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-SUBGAUSSIAN`
- [ ] Wall‑clock time per fit is a valid proxy for computational cost of an estimator *(explicit in the paper; check your setup or pipeline for it)* `A-SETUP-COMPUTATION_COST`
- [ ] The setting is isotropic with zero mean shift. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-ISOTROPIC-ZERO_SHIFT`
- [ ] A strong base predictor is available (high signal‑to‑noise ratio). *(implicit in the paper; no test exists; argue it from what you know about your domain)* `A-HIGH_SNR_BASE_MODEL`
- [ ] Δn < 0 *(explicit in the paper; check your setup or pipeline for it)* `A-LEMMA-S2-DELTA_NEG`
- [ ] The data are normalized so that the covariate mean µ_{k,x}=0 and covariance Σ_{k,x}=I. *(explicit in the paper; no test exists; argue it from what you know about your domain)* `A-SETUP-NORMALIZATION`
- [ ] Conditional on the design, the OLS coefficients and the residual variance estimator are independent. *(explicit in the paper; check your setup or pipeline for it)* `A-SETUP-OLS_INDEP`

## 2. Go / no-go gate

- [ ] Check Δn ≥ 0 to ensure a real solution for the MM quadratic (PROVEN in C-EST-MM_ZERO_LOSS)
- [ ] Verify that β is not near‑zero; otherwise hybrid falls back to ω=0 (CODE_FACT in C-EST-HYBRID_OMEGA_STAR-CODE)
- [ ] Confirm that the optimizer converges; if not, fallback to Powell as coded [C-EST-HYBRID_FALLBACK_BEHAVIOR]
- [ ] Ensure training sample size n matches DEFAULT_N or is explicitly set [C-CODE-DEFAULTS]

## 3. What you must have

- [ ] Training data (X,Y) satisfying linear Gaussian i.i.d. assumptions [A-SETUP-LINEAR, A-SETUP-GAUSSIAN, A-SETUP-IID]
- [ ] Known source covariance Σ_{s,x} and noise variance σ_ε^2 [C-EST-OLS_MSE, C-EST-MM_MSE]
- [ ] Default hybrid configuration (tolerances, maxiter) from code [C-EST-HYBRIDCONFIG_DEFAULTS, C-DES-HYBRID_DEFAULTS-CODE]
- [ ] Functions to compute candidate omegas and V_H(ω) [C-EST-CANDIDATE_OMEGAS_CODE, C-EST-HYBRID_VH_CODE]

## 4. What you can rely on

Established by a proof, the paper's own experiment, a passing check, or the code itself.

- **PROVEN** Under the stated assumptions, n(θ̂_OLS − θ) ⇒ N(0, σ_ε^2 Q_s^{-1}). `C-EST-OLS_ASYMPTOTIC`
- **PROVEN** The moment‑matching estimator θ̂MM is asymptotically normal: √n(θ̂MM−θ)→N(0,ΣMM). `C-EST-MM_ASYMPTOTIC`
- **PROVEN** The asymptotic mean‑squared error of β̂MM equals ε·tr(Qs|k⁻¹ΩQs|k⁻¹)+o(n⁻¹). `C-EST-MM_MSE`
- **PROVEN** The MM loss LMM(θ) attains its minimum value zero if and only if the quadratic qn(β)=0 has a real solution. `C-EST-MM_ZERO_LOSS`
- **PROVEN** If ∆n>0, there exists a unique λ̂≥ρn such that (λ̂An−Σk,x)β̂MM=λ̂m̂xy and qn(β̂MM)=0; moreover, if λ̂>ρn then β̂MM=λ̂(λ̂An−Σk,x)−1m̂xy. `C-EST-MM_KKT`
- **PROVEN** When ∆n>0 and d>1, the quadratic qn(β)=0 has infinitely many solutions forming an ellipsoid, and the MM estimator selects the one that maximizes β⊤Σk,xβ subject to qn(β)=0. `C-EST-MM_INFINITE_SOLUTIONS`
- **PROVEN** If ∆n<0, the quadratic qn(β)=0 has no real solution, so min LMM>0. `C-EST-MM_NO_REAL_SOLUTION`
- **PROVEN** Every element of \hat{Θ}_{MM} has the form (β₀(t), β(t)) for some real t satisfying (2t+u'_n(t)) u_n(t) - σ_{k,y} (u'_n(t))^2 = 0 (Equation S.5). `C-LEMMA-S2-THETA_FORM`
- **PROVEN** VH(ω) = tr P_β Q^{-1}^T s P_β + (A₁ ω + A₂ ω² + A₃ ω³ + A₄ ω⁴) / ΔH(ω)², where A₁…A₄ are defined in the proposition. `C-PROP-S2-VH_RATIONAL`
- **PROVEN** The hybrid estimator θ̂_H(ω) is asymptotically normal: √n(θ̂_H(ω)−θ) → N(0, σ_ε² Q(ω)^{-1} Ω(ω) Q(ω)^{-1}) `C-THM-3_1-HYBRID_ASYMPTOTIC`
- **PROVEN** The MM estimator β̂_MM is asymptotically normal: √n(β̂_MM−β) → N(0, σ_ε² D^{-1} Σ D^{-T}) where D is defined in the proof `C-THM-3_2-MM_ASYMPTOTIC`
- **PROVEN** The two-stage estimator is flat in ρ at every noise level because its MSE depends on Σs,x but not on µs,x. `C-CLAIM-TWOSTAGE_FLAT_RHO`
- **SHOWN** Theoretical scaled MSEs for OLS, MM, two-stage, and hybrid match the Monte Carlo averages across noise levels. `C-EST-NOISE_LEVEL_THEORY`
- **SHOWN** When βᵀΣs,xβ > σε/2, moment-matching and two-stage estimators improve over OLS, with moment-matching improving faster due to full geometry exploitation. `C-EST-COV_GEOMETRY_IMPROVEMENT`
- **SHOWN** With Σs,x = I3, the two-stage MSE is flat in ρ, while the moment-matching MSE varies with the direction of the mean shift through Qs|k. `C-EST-MEAN_MISMATCH_EFFECT`
- …and 29 more in the ledger.

## 5. Treat with care

Stated without support, contested, or weakened by a challenge.

- **ASSERTED** The hybrid-loss estimator, which jointly incorporates both target marginals, is a benchmark target-aware estimator. `C-EST-HYBRID_BENCHMARK`
- **ASSERTED** The hybrid-loss estimator uniformly dominates the tractable alternatives in terms of accuracy. *(claim downgraded: No proof or empirical support is provided; the claim remains asserted but unsupported.)* `C-EST-HYBRID_DOMINATES`
- **PROVEN** The mean‑squared error of the OLS estimator satisfies E‖β̂_OLS − β‖^2 = (σ_ε^2 / n) tr(Σ_{s,x}^{-1}) + o(n^{-1}). *(open: The theorem is asymptotic; the empirical mismatch is due to finite‑sample effects and does not invalidate the asymptotic claim.)* `C-EST-OLS_MSE`
- **ASSERTED** The two‑stage calibrated estimator β̂cali has asymptotic bias E[β̂cali−β] = tr(Σs,x)−∥β∥²/(2∥β∥²)+o(n⁻¹). *(claim downgraded: Only a sketch is available; the claim is not fully proven.)* `C-EST-CALI_BIAS`
- **ASSERTED** The prediction error of calibrated predictions satisfies E[(Ỹj−Yj)²] = σ_ε² + ε·tr(Σs,x)−∥β∥²/(2∥β∥²)+o(n⁻¹). *(claim downgraded: Lacks full derivation and empirical confirmation; downgrade to asserted.)* `C-EST-CALI_PRED_MSE`
- **ASSERTED** The moment‑matching estimator improves over OLS when σ_e^2 < 2 β^⊤ Q_{s|k}^{-1} s|k β. *(claim downgraded: No proof, figure, table or code evidence is provided; the claim remains only asserted.)* `C-IMP-MOMENT_MATCHING_CONDITION`
- **ASSERTED** The calibrated hybrid estimator satisfies n(β̂_cali – β) ⇒ Z – 2β r^{-2} W, where Z∼N(0,σ_ε^2 Σ^{-1}_{s,x}) and W∼N(0,2σ_ε) are independent. *(claim downgraded: Missing definition of r makes the theorem unsupported; downgrade to ASSERTED status.)* `C-THM-3_3-HYBRID_CALIB_ASYM`
- **SHOWN** The hybrid estimator remains best across the noise levels and geometry configurations evaluated in Figure S2. *(claim narrowed: Restrict claim to the configurations evaluated in Figure S2.)* `C-EST-HYBRID_UNIFORM_BEST`
- **CODE_FACT** The helper `_candidate_omegas_from_quartic` returns a list of omega values that are roots of the quartic equation derived from the hybrid loss gradient condition, but the implementation is incomplete and currently returns an empty list. *(open: The claim already acknowledges the incomplete implementation; no contradiction exists.)* `C-EST-CANDIDATE_OMEGAS_CODE`
- **ASSERTED** The implementation does not guarantee that the MM loss attains zero; it raises an error when a positive root cannot be bracketed and otherwise returns the solution from Brent's method or a Powell fallback, contrary to the paper claim that the loss is zero iff the quadratic qn(β)=0. *(claim downgraded: The design claim is too strong; the implementation does not guarantee zero loss, so the claim is downgraded to ASSERTED.)* `C-EST-MM_ZERO_LOSS-CODE`
- **ASSERTED** If the user-specified omega is numerically zero (≤1e-14), the hybrid estimator bypasses optimization and returns the OLS solution directly, marking the optimizer as a trivial shortcut. *(claim downgraded: The design claim overstates the behavior; it is downgraded to ASSERTED.)* `C-EST-HYBRID_OMEGA_THRESHOLD`
- **ASSERTED** The function `problem_configs` generates a list of `ProblemConfig` objects for each requested regime, using the default parameters `DEFAULT_N`, `DEFAULT_M`, `DEFAULT_REPETITIONS`, `DEFAULT_BETA0`, and `DEFAULT_BETA` unless overridden. *(claim downgraded: The claim is unsupported by the code; it is downgraded to ASSERTED.)* `C-EST-PROBLEMCONFIG_DEFAULTS`
- **CODE_FACT** The function hybrid_theory computes the optimal omega by calling hybrid_optimal_omega_star with mu_zero_tol=0.0 and returns this omega in the TheoryValues object. *(claim narrowed: The function hybrid_theory calls hybrid_optimal_omega_star with the arguments it supplies; the claim is narrowed to reflect that the call su)* `C-EST-HYBRID_OPTIMAL_OMEGA_CODE`
- **CODE_FACT** The function all_theory_values returns a dictionary with keys "OLS", "MM", "Hybrid", and "Calibration" mapping to their respective TheoryValues. *(claim narrowed: The claim is narrowed to state that all_theory_values returns a dictionary with keys "OLS" and "MM" only; the other keys are not produced by)* `C-EST-ALL_THEORY_VALUES_KEYS_CODE`
- **CODE_FACT** When plotting the Pareto frontier, the code creates four derived columns: `log_fit_time_mean` = log of `fit_time_mean`; `neg_log_scaled_beta_error` = -log of `scaled_beta_error_mean`; `neg_log_normalized_excess_mse` = -log of `normalized_excess_mse_mean`; and `test_r_square_mean` = 1 - `mse_mean` / (`sigma_ky`²). These are used as the x‑axis and y‑axes for the two panels and for coloring points. *(claim narrowed: The claim is narrowed to note that `test_r_square_mean` is an approximate R^2 metric that assumes zero‑mean, homoscedastic target variance.)* `C-DES-PARETO_METRICS`
- **CODE_FACT** The Pareto plot uses a viridis colormap normalized to the min/max of `test_r_square_mean`; the figure size is fixed at (9.2, 3.5) inches with two sub‑axes; markers are assigned from the global `MARKERS` list in order of the method ordering; the colorbar label is "$R_{\mathrm{test}}^2$" and the axes labels are "$-\log(n\|\hat{\beta}-\beta\|_2^2/\sigma_\varepsilon^2)$" and "$-\log(n(\mathrm{MSE}-\sigma_\varepsilon^2)/\sigma_\varepsilon^2)$". *(to author: The authors need to clarify the marker‑assignment rule in the design description.)* `C-DES-PARETO_DEFAULTS`
- **ASSERTED** Hybrid estimators dominate OLS and MM in the Pareto sense under the stated conditions. `C-EST-HYBRID_DOMINATES_PARETO`

## 6. Where the code differs from the paper

- The function `hybrid_optimal_omega_star` returns 0.0 if the beta vector is near‑zero, returns 2·σ_ky²/σ_ε² when the mu‑zero score ≤ mu_zero_tol (default 0.1) and σ_ε>0, otherwise computes candidate ω values from a quartic and selects the one minimizing the hybrid V/H objective. `C-EST-HYBRID_OMEGA_STAR-CODE`
- `_candidate_omegas_from_quartic` builds a quartic polynomial from moments m₁,m₂,m₃ and n₁,n₂,n₃ derived from β, σ_ε, μ_sx, Σ_sx, σ_ky, solves for its real non‑negative roots, filters near‑duplicates, and returns the unique candidate ω values (including 0). `C-EST-CANDIDATE_OMEGAS-CODE`
- The implementation does not guarantee that the MM loss attains zero; it raises an error when a positive root cannot be bracketed and otherwise returns the solution from Brent's method or a Powell fallback, contrary to the paper claim that the loss is zero iff the quadratic qn(β)=0. `C-EST-MM_ZERO_LOSS-CODE`
- When the flag --paper-repetitions is supplied, the script overrides the repetitions argument with the constant PAPER_REPETITIONS defined in the simulation module, matching the paper’s reported setting of 1 000 000 repetitions. `C-CODE-PAPER_REPETITIONS-CODE`
- The function sample_training_data draws n training covariates from a multivariate normal with mean mu_sx and covariance sigma_sx, adds independent Gaussian noise with std sigma_eps, and returns (x, y) where y = beta0 + x·beta + eps. `C-DES-SAMPLE_TRAINING_DATA-CODE`
- The function covariance_geometry_grid returns a list of (x_value, Σ) pairs where Σ is a 3×3 symmetric matrix constructed from predefined upper‑triangle values via upper_triangle_to_symmetric. `C-DES-COVARIANCE_GEOMETRY_GRID-CODE`
- When the standard hybrid estimator is included, the code sets its optimization defaults to maxiter=1000, ftol=1e-12, and gtol=1e-8. `C-DES-HYBRID_DEFAULTS-CODE`
- The function hybrid_optimal_omega_star is called with mu_zero_tol computed as the 95% quantile of the zero‑mean tolerance, i.e., mu_zero_tol = mu_zero_tol_95_quantile(config.n, dim). `C-COMP-HYBRID_OMEGA_STAR-CODE`

## 8. After you run it

- [ ] Run `hybrid_v_h` and compare V_H(ω) across ω to ensure a clear minimum (CODE_FACT in C-EST-HYBRID_VH_CODE)
- [ ] Check that the final MSE matches the theoretical asymptotic value from C-THM-3_1-HYBRID_ASYMPTOTIC
- [ ] Validate that the optimizer reports convergence flag; otherwise inspect fallback logs (CODE_FACT in C-EST-HYBRID_FALLBACK_BEHAVIOR)
- [ ] Plot the Pareto curve of MSE vs. runtime to confirm expected trade‑off (SHOWN in C-EST-PARETO_FRONTIER)
