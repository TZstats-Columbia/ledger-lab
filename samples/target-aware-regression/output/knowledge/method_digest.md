# Method digest: Target-Aware Linear Regression

*https://arxiv.org/abs/2606.22775 · code source/code/ @ `ab25485`*

Generated from the claim ledger. Every line ends with the ledger id it comes from and that item's status. Nothing here goes beyond the ledger.

## In brief

The hybrid estimator θ̂_H(ω) blends moment‑matching and OLS by optimizing a variance‑inflation factor V_H(ω) to balance bias and variance, yielding asymptotic normality and improved MSE across noise levels [C-THM-3_1-HYBRID_ASYMPTOTIC, C-EST-HYBRID_UNIFORM_BEST]. It exploits full geometry of the source covariance while keeping computational cost low [C-EST-ACC_RUNTIME, C-EST-PARETO_FRONTIER].

## How the method works

In the order the method runs.

- The function `hybrid_v_h` computes the variance‐inflation factor V_H(ω) for a given ω, beta, sigma_eps, mu_sx, sigma_sx, and sigma_ky according to the formula V_H(ω)=tr(P_β (q_s+ω(tilde_mu_k tilde_mu_k^T+v_sigma_theta v_sigma_theta^T/σ_ky^2))^{-1} (q_s+ω^2 σ_eps^2/(2σ_ky^4) v_sigma_theta v_sigma_theta^T) (q_s+ω(…))^{-1} P_β^T). [C-EST-HYBRID_VH_CODE, CODE_FACT]
- The helper `_candidate_omegas_from_quartic` returns a list of omega values that are roots of the quartic equation derived from the hybrid loss gradient condition, but the implementation is incomplete and currently returns an empty list. [C-EST-CANDIDATE_OMEGAS_CODE, CODE_FACT]
- The function `hybrid_optimal_omega_star` returns 0.0 if the beta vector is near‑zero, returns 2·σ_ky²/σ_ε² when the mu‑zero score ≤ mu_zero_tol (default 0.1) and σ_ε>0, otherwise computes candidate ω values from a quartic and selects the one minimizing the hybrid V/H objective. [C-EST-HYBRID_OMEGA_STAR-CODE, CODE_FACT]
- `_candidate_omegas_from_quartic` builds a quartic polynomial from moments m₁,m₂,m₃ and n₁,n₂,n₃ derived from β, σ_ε, μ_sx, Σ_sx, σ_ky, solves for its real non‑negative roots, filters near‑duplicates, and returns the unique candidate ω values (including 0). [C-EST-CANDIDATE_OMEGAS-CODE, CODE_FACT]
- The function `finalize` is defined with parameters beta0, beta, case_name, and extra arguments, returning an EstimatorResult. [C-EST-MOMENT_MATCHING_EXTRA, CODE_FACT]
- The function returns the result of `_omega_star_fallback` with the given parameters. [C-EST-OMEGA_STAR_FALLBACK, CODE_FACT]
- The moment‑matching estimator finds a positive root of the quadratic q(λ) using Brent's method with xtol=1e-12, rtol=1e-10, maxiter=500; if bracketing fails it falls back to a Powell‑based optimization of the normalized loss. [C-EST-MM_ROOT_SOLVER, CODE_FACT]
- When the primary L-BFGS-B optimizer fails to converge and the fallback flag is true, the hybrid estimator invokes a Powell optimizer starting from the best L-BFGS-B iterate; if the Powell run yields a lower objective, the returned parameters are those from Powell, otherwise the L-BFGS-B solution is retained. [C-EST-HYBRID_FALLBACK_BEHAVIOR, CODE_FACT]
- The experiment script defaults to training sample size n=DEFAULT_N, test sample size m=DEFAULT_M, and Monte‑Carlo repetitions=DEFAULT_REPETITIONS unless overridden by command‑line arguments. [C-CODE-DEFAULTS, CODE_FACT]
- When the flag --paper-repetitions is supplied, the script overrides the repetitions argument with the constant PAPER_REPETITIONS defined in the simulation module, matching the paper’s reported setting of 1 000 000 repetitions. [C-CODE-PAPER_REPETITIONS-CODE, CODE_FACT]
- The function beta_orthogonal_basis(beta) returns an orthogonal basis for the subspace orthogonal to the vector beta, computed via SVD. [C-EST-BETA_ORTHOGONAL_BASIS_CODE, CODE_FACT]
- The function exact_normalized_test_design(rng, m, dimension) generates an m×dimension matrix of centered Gaussian rows and raises a ValueError if m <= dimension. [C-EST-EXACT_NORMALIZED_TEST_DESIGN_CODE, CODE_FACT]
- The function sample_training_data draws n training covariates from a multivariate normal with mean mu_sx and covariance sigma_sx, adds independent Gaussian noise with std sigma_eps, and returns (x, y) where y = beta0 + x·beta + eps. [C-DES-SAMPLE_TRAINING_DATA-CODE, CODE_FACT]
- The function covariance_geometry_grid returns a list of (x_value, Σ) pairs where Σ is a 3×3 symmetric matrix constructed from predefined upper‑triangle values via upper_triangle_to_symmetric. [C-DES-COVARIANCE_GEOMETRY_GRID-CODE, CODE_FACT]
- The function `default_pareto_hybrid_configs` returns a list of four `HybridConfig` objects with preset optimization tolerances and a maximum iteration count of 1000, corresponding to the methods "Hybrid_full", "Hybrid_tol_5e-04_5e-01", "Hybrid_tol_5e-05_5e-02", and "Hybrid_tol_5e-06_5e-03". [C-EST-HYBRIDCONFIG_DEFAULTS, CODE_FACT]
- When the standard hybrid estimator is included, the code sets its optimization defaults to maxiter=1000, ftol=1e-12, and gtol=1e-8. [C-DES-HYBRID_DEFAULTS-CODE, CODE_FACT]
- The function hybrid_optimal_omega_star is called with mu_zero_tol computed as the 95% quantile of the zero‑mean tolerance, i.e., mu_zero_tol = mu_zero_tol_95_quantile(config.n, dim). [C-COMP-HYBRID_OMEGA_STAR-CODE, CODE_FACT]
- The function run_problem_config returns a list of dictionaries, each containing simulation metadata and performance metrics for every estimator method, including fields such as regime, x_name, n, m, beta, sigma_eps_sq, method, fit_time_mean, mse_mean, theory_scaled_beta_error, optimizer_success_rate, etc. [C-EST-RUN_PROBLEM_CONFIG_OUTPUT, CODE_FACT]
- run_pareto_experiments calls run_problem_config with hybrid_configs=default_pareto_hybrid_configs(), include_standard_hybrid=False and hybrid_fallback=False. [C-CODE-DEFAULT_PARETO_HYBRID_CONFIGS, CODE_FACT]
- write_result_csv writes a CSV file whose header is the constant RESULT_COLUMNS and writes each row, inserting empty strings for missing columns. [C-CODE-WRITE_RESULT_COLUMNS, CODE_FACT]
- run_pareto_experiments creates a NumPy random Generator with the given seed (or nondeterministic if None) and passes it to each run_problem_config for reproducible randomness. [C-CODE-PARETO_EXPERIMENTS_RNG, CODE_FACT]
- The function hybrid_theory computes the optimal omega by calling hybrid_optimal_omega_star with mu_zero_tol=0.0 and returns this omega in the TheoryValues object. (the call succeeds only when hybrid_optimal_omega_star's signature matches the supplied arguments; otherwise a TypeError occurs) [C-EST-HYBRID_OPTIMAL_OMEGA_CODE, CODE_FACT]
- The function all_theory_values returns a dictionary with keys "OLS", "MM", "Hybrid", and "Calibration" mapping to their respective TheoryValues. (currently only the "OLS" and "MM" entries are produced; "Hybrid" and "Calibration" are not added by the code) [C-EST-ALL_THEORY_VALUES_KEYS_CODE, CODE_FACT]
- The CLI defaults are: --figure all, --input results/experiment_results.csv, --pareto-input results/pareto_results.csv, --output-dir figures, and --show false. [C-DES-PARSE_ARGS_DEFAULTS, CODE_FACT]
- method_label returns "Hybrid full" for method "Hybrid_full" and "Hybrid <tol>/<tol2>" for methods starting with "Hybrid_tol_" followed by two underscore‑separated parts; otherwise it returns the method name unchanged. [C-DES-METHOD_LABEL_BEHAVIOR, CODE_FACT]
- draw_metric_series plots, for each method in METHOD_ORDER, a dashed line of the column given by theory_col (theoretical values) and scatter points of the column y_col (empirical values) against x_col. [C-DES-DRAW_METRIC_SERIES_PLOTS_THEORY_LINE, CODE_FACT]
- The function `plot_shift_grid` returns a list of `Path` objects pointing to the saved figure files. [C-plot_shift_grid-returns, CODE_FACT]
- If the input DataFrame contains no rows matching the specified `regime` and `sigma_levels`, `plot_shift_grid` raises a `ValueError` with a message indicating the missing rows. [C-plot_shift_grid-raises, CODE_FACT]
- The function `pareto_method_order` returns methods in the fixed order: OLS, Calibration, MM, Hybrid_full (if present), then any methods whose name starts with "Hybrid_tol_" sorted alphabetically, followed by all remaining methods sorted alphabetically. [C-DES-ORDERED_METHODS, CODE_FACT]
- When plotting the Pareto frontier, the code creates four derived columns: `log_fit_time_mean` = log of `fit_time_mean`; `neg_log_scaled_beta_error` = -log of `scaled_beta_error_mean`; `neg_log_normalized_excess_mse` = -log of `normalized_excess_mse_mean`; and `test_r_square_mean` = 1 - `mse_mean` / (`sigma_ky`²). These are used as the x‑axis and y‑axes for the two panels and for coloring points. (`test_r_square_mean` should be interpreted as an approximate R² metric that assumes a zero‑mean, homoscedastic target distribution) [C-DES-PARETO_METRICS, CODE_FACT]
- The Pareto plot uses a viridis colormap normalized to the min/max of `test_r_square_mean`; the figure size is fixed at (9.2, 3.5) inches with two sub‑axes; markers are assigned from the global `MARKERS` list in order of the method ordering; the colorbar label is "$R_{\mathrm{test}}^2$" and the axes labels are "$-\log(n\|\hat{\beta}-\beta\|_2^2/\sigma_\varepsilon^2)$" and "$-\log(n(\mathrm{MSE}-\sigma_\varepsilon^2)/\sigma_\varepsilon^2)$". [C-DES-PARETO_DEFAULTS, CODE_FACT]

## Theory

- Under the stated assumptions, n(θ̂_OLS − θ) ⇒ N(0, σ_ε^2 Q_s^{-1}). [C-EST-OLS_ASYMPTOTIC, PROVEN]
- The mean‑squared error of the OLS estimator satisfies E‖β̂_OLS − β‖^2 = (σ_ε^2 / n) tr(Σ_{s,x}^{-1}) + o(n^{-1}). [C-EST-OLS_MSE, PROVEN]
- The moment‑matching estimator θ̂MM is asymptotically normal: √n(θ̂MM−θ)→N(0,ΣMM). [C-EST-MM_ASYMPTOTIC, PROVEN]
- The asymptotic mean‑squared error of β̂MM equals ε·tr(Qs|k⁻¹ΩQs|k⁻¹)+o(n⁻¹). [C-EST-MM_MSE, PROVEN]
- The MM loss LMM(θ) attains its minimum value zero if and only if the quadratic qn(β)=0 has a real solution. [C-EST-MM_ZERO_LOSS, PROVEN]
- If ∆n>0, there exists a unique λ̂≥ρn such that (λ̂An−Σk,x)β̂MM=λ̂m̂xy and qn(β̂MM)=0; moreover, if λ̂>ρn then β̂MM=λ̂(λ̂An−Σk,x)−1m̂xy. [C-EST-MM_KKT, PROVEN]
- When ∆n>0 and d>1, the quadratic qn(β)=0 has infinitely many solutions forming an ellipsoid, and the MM estimator selects the one that maximizes β⊤Σk,xβ subject to qn(β)=0. [C-EST-MM_INFINITE_SOLUTIONS, PROVEN]
- If ∆n<0, the quadratic qn(β)=0 has no real solution, so min LMM>0. [C-EST-MM_NO_REAL_SOLUTION, PROVEN]
- Every element of \hat{Θ}_{MM} has the form (β₀(t), β(t)) for some real t satisfying (2t+u'_n(t)) u_n(t) - σ_{k,y} (u'_n(t))^2 = 0 (Equation S.5). [C-LEMMA-S2-THETA_FORM, PROVEN]
- VH(ω) = tr P_β Q^{-1}^T s P_β + (A₁ ω + A₂ ω² + A₃ ω³ + A₄ ω⁴) / ΔH(ω)², where A₁…A₄ are defined in the proposition. [C-PROP-S2-VH_RATIONAL, PROVEN]
- The hybrid estimator θ̂_H(ω) is asymptotically normal: √n(θ̂_H(ω)−θ) → N(0, σ_ε² Q(ω)^{-1} Ω(ω) Q(ω)^{-1}) [C-THM-3_1-HYBRID_ASYMPTOTIC, PROVEN]
- The MM estimator β̂_MM is asymptotically normal: √n(β̂_MM−β) → N(0, σ_ε² D^{-1} Σ D^{-T}) where D is defined in the proof [C-THM-3_2-MM_ASYMPTOTIC, PROVEN]
- The two-stage estimator is flat in ρ at every noise level because its MSE depends on Σs,x but not on µs,x. [C-CLAIM-TWOSTAGE_FLAT_RHO, PROVEN]

## Results the method should reproduce

- Theoretical scaled MSEs for OLS, MM, two-stage, and hybrid match the Monte Carlo averages across noise levels. [C-EST-NOISE_LEVEL_THEORY, SHOWN]
- When βᵀΣs,xβ > σε/2, moment-matching and two-stage estimators improve over OLS, with moment-matching improving faster due to full geometry exploitation. [C-EST-COV_GEOMETRY_IMPROVEMENT, SHOWN]
- With Σs,x = I3, the two-stage MSE is flat in ρ, while the moment-matching MSE varies with the direction of the mean shift through Qs|k. [C-EST-MEAN_MISMATCH_EFFECT, SHOWN]
- Two‑stage and moment‑matching achieve nearly the same accuracy as the hybrid at a fraction of the computational cost [C-EST-ACC_RUNTIME, SHOWN]
- The hybrid estimator traces a Pareto frontier across tolerance levels, capturing most attainable gains with looser settings [C-EST-PARETO_FRONTIER, SHOWN]
- The two‑stage estimator delivers striking accuracy per unit of computation at high signal‑to‑noise ratios [C-EST-ACC_PER_COMPUTE, SHOWN]
- The hybrid estimator remains best across the noise levels and geometry configurations evaluated in Figure S2. [C-EST-HYBRID_UNIFORM_BEST, SHOWN]

## Requirements: assumptions you must respect

Explicit ones are stated by the paper; implicit ones are what the code or experiments rely on without saying so.

- The conditional mean E[Y|X] is stable across source and target distributions. [A-SETUP-STABLEMEAN, explicit]
- Target marginals of covariates and response are known or specified. [A-SETUP-TARGETMARGINALS, explicit]
- Target marginal distributions are Gaussian. [A-SETUP-GAUSSIAN, explicit]
- The regression relationship follows a multivariate linear model. [A-SETUP-LINEAR, explicit]
- The response variable satisfies Y = β0 + X^T β + ε with ε ~ N(0, σ_ε^2) and X is independent of ε. Without it: Non‑Gaussian or dependent noise invalidates the derived variance formulas. [A-SETUP-NOISE, explicit]
- The observed pairs {(X_i, Y_i)}_{i=1}^n are i.i.d. draws from the source distribution. Without it: Violation breaks standard asymptotic normality results. [A-SETUP-IID, explicit]
- The training covariate satisfies E_{P_s,x}[‖X‖^4] < ∞. Without it: Infinite fourth moment can invalidate variance approximations. [A-SETUP-FOURTHMOMENT, explicit]
- The training covariate X is sub‑Gaussian under the source distribution. Without it: Heavy‑tailed covariates break concentration‑based proofs. [A-SETUP-SUBGAUSSIAN, explicit]
- Wall‑clock time per fit is a valid proxy for computational cost of an estimator [A-SETUP-COMPUTATION_COST, explicit]
- The setting is isotropic with zero mean shift. [A-ISOTROPIC-ZERO_SHIFT, explicit]
- A strong base predictor is available (high signal‑to‑noise ratio). [A-HIGH_SNR_BASE_MODEL, implicit]
- Δn < 0 [A-LEMMA-S2-DELTA_NEG, explicit]
- The data are normalized so that the covariate mean µ_{k,x}=0 and covariance Σ_{k,x}=I. [A-SETUP-NORMALIZATION, explicit]
- Conditional on the design, the OLS coefficients and the residual variance estimator are independent. [A-SETUP-OLS_INDEP, explicit]

## Not established: do not rely on these

The paper says these, but a check failed, a challenge stands, or there is no support.

- The hybrid-loss estimator, which jointly incorporates both target marginals, is a benchmark target-aware estimator. [C-EST-HYBRID_BENCHMARK, ASSERTED]
- The hybrid-loss estimator uniformly dominates the tractable alternatives in terms of accuracy. [C-EST-HYBRID_DOMINATES, ASSERTED]
- The two‑stage calibrated estimator β̂cali has asymptotic bias E[β̂cali−β] = tr(Σs,x)−∥β∥²/(2∥β∥²)+o(n⁻¹). [C-EST-CALI_BIAS, ASSERTED]
- The prediction error of calibrated predictions satisfies E[(Ỹj−Yj)²] = σ_ε² + ε·tr(Σs,x)−∥β∥²/(2∥β∥²)+o(n⁻¹). [C-EST-CALI_PRED_MSE, ASSERTED]
- The moment‑matching estimator improves over OLS when σ_e^2 < 2 β^⊤ Q_{s|k}^{-1} s|k β. [C-IMP-MOMENT_MATCHING_CONDITION, ASSERTED]
- The calibrated hybrid estimator satisfies n(β̂_cali – β) ⇒ Z – 2β r^{-2} W, where Z∼N(0,σ_ε^2 Σ^{-1}_{s,x}) and W∼N(0,2σ_ε) are independent. [C-THM-3_3-HYBRID_CALIB_ASYM, ASSERTED]
- The implementation does not guarantee that the MM loss attains zero; it raises an error when a positive root cannot be bracketed and otherwise returns the solution from Brent's method or a Powell fallback, contrary to the paper claim that the loss is zero iff the quadratic qn(β)=0. [C-EST-MM_ZERO_LOSS-CODE, ASSERTED]
- If the user-specified omega is numerically zero (≤1e-14), the hybrid estimator bypasses optimization and returns the OLS solution directly, marking the optimizer as a trivial shortcut. [C-EST-HYBRID_OMEGA_THRESHOLD, ASSERTED]
- The function `problem_configs` generates a list of `ProblemConfig` objects for each requested regime, using the default parameters `DEFAULT_N`, `DEFAULT_M`, `DEFAULT_REPETITIONS`, `DEFAULT_BETA0`, and `DEFAULT_BETA` unless overridden. [C-EST-PROBLEMCONFIG_DEFAULTS, ASSERTED]
- Hybrid estimators dominate OLS and MM in the Pareto sense under the stated conditions. [C-EST-HYBRID_DOMINATES_PARETO, ASSERTED]
