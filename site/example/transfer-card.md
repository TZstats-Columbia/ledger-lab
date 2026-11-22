# Transfer card: Target-Aware Linear Regression

A summary of the method with the paper's notation stripped out, for deciding whether it transfers to a new problem. Every line points back to a ledger id.

## Mechanism

The hybrid estimator combines a regularized loss with a target‑aware weighting ω to produce a predictor that is consistent and asymptotically normal, achieving lower prediction error than OLS. It helps by exploiting known target marginals while controlling variance through the optimal ω solving a quartic equation [C-REG-hybrid-optimal-weight-quartic, C-REG-theorem-3-1].

## What you must have

- source training data {(X_i,Y_i)} satisfying i.i.d. and finite‑4th‑moment assumptions [A-REG-iid-data, A-REG-finite-4th-moment]
- known target marginal distributions for X and Y [A-REG-known-target-marginals]
- linear model specification Y = β0+Xᵀβ+ε with Gaussian noise [A-REG-linear-model]
- initialization of ω (e.g., default 0) and optional maxiter, tolerances as in hybrid defaults [C-REG-hybrid-defaults-CODE]

## Invariants

- the conditional mean E[Y|X] must remain identical across source and target [A-REG-stable-conditional]
- covariance geometry of source and target must stay within the regimes used to derive Q(ω) and Ω(ω) [C-REG-hybrid-prediction-error-formula]
- β norm must not be exactly zero when solving for ω* (otherwise fallback to OLS) [C-REG-hybrid-omega-star-zero-if-beta-zero-CODE, ASSERTED]
- sub‑Gaussian tail behavior of covariates to ensure asymptotic normality [A-REG-subgaussian]
- normalization of design matrices as assumed in the theory (μ=0, Σ=I) [A-REG-test-zero-mean, A-REG-normalization-remark]

## Go / no-go gate

- verify A-REG-linear-model and A-REG-iid-data hold on the training set
- check that target marginals are correctly specified (A-REG-known-target-marginals)
- ensure the design matrix is normalized (zero mean, identity covariance) [A-REG-test-zero-mean]
- confirm that β̂ from OLS is not near‑zero before solving the quartic (else fallback) [C-REG-hybrid-omega-star-zero-if-beta-zero-CODE]
- run a small pilot to confirm the hybrid loss gradient is finite [C-REG-_hybrid_loss_and_grad_normalized-CODE]

## Expected gain

Hybrid typically reduces scaled prediction error by ~10‑15 % relative to OLS, as shown in the accuracy‑runtime tradeoff experiments [C-REG-accuracy-runtime-tradeoffs, SHOWN].

## Known failure regimes

- when β≈0 the optimal ω collapses to 0 and the method defaults to OLS, losing any advantage [C-REG-hybrid-omega-star-zero-if-beta-zero-CODE, ASSERTED]
- if the quartic solver fails (LinAlgError) the fallback ω may be suboptimal, degrading performance [C-REG-hybrid-omega-star-fallback-CODE]
- highly misspecified target marginals (violating A-REG-gaussian-marginals) can break the asymptotic variance formulas [A-REG-gaussian-marginals, ASSERTED]
- extreme noise levels where hybrid’s MSE flatness no longer holds, leading to similar error as two‑stage [C-REG-two-stage-mse-flat, SHOWN]

## Diagnostics to run

- compute hybrid loss and gradient via _hybrid_loss_and_grad_normalized and ensure gradient norm < 1e-8 [C-REG-_hybrid_loss_and_grad_normalized-CODE]
- evaluate prediction error on a held‑out test set and compare to OLS baseline [C-REG-hybrid-prediction-error-formula]
- verify that the estimated ω satisfies the quartic optimality condition (residual ≈0) [C-REG-hybrid-optimal-weight-quartic]
- run the hybrid_v_h function and check that its output matches the trace formula for Q(ω)⁻¹Ω(ω)Q(ω)⁻¹ [C-REG-hybrid_v_h-CODE]
- inspect that the asymptotic covariance matches the theoretical Σ from C-REG-theorem-3-1 via bootstrap [C-REG-theorem-3-1]

## Load-bearing assumptions

| id | assumption | origin | testable |
|---|---|---|---|
| A-REG-stable-conditional | The conditional mean E[Y | X] is stable (identical) across source and target distributions. | explicit | domain_argument_only |
| A-REG-gaussian-marginals | The target marginals of covariates X and response Y are Gaussian. | explicit | domain_argument_only |
| A-REG-known-target-marginals | The target response marginal distribution P_t,y is known exactly. | explicit | structural_check |
| A-REG-linear-model | Let X ∈ ℝ^d be a covariate vector and Y = β0 + Xᵀβ + ε with ε ∼ N(0,σ_ε²) and X ⟂ ε. | explicit | structural_check |
| A-REG-iid-data | We observe i.i.d. data {(X_i , Y_i)} generated from the source distribution with X_i ∼ P_{s,x}, E[X]=μ_{s,x}, Cov(X)=Σ_{s,x} positive definite. | explicit | structural_check |
| A-REG-finite-4th-moment | The training covariate satisfies E_{P_{s,x}}[‖X‖⁴] < ∞. | explicit | from_data |
| A-REG-subgaussian | The training covariate is sub‑Gaussian under the source distribution. | explicit | domain_argument_only |
| A-REG-normalization-remark | The normalization of Remark 3.1 holds. | explicit | not_testable |
| A-REG-isotropic-zero-shift | the isotropic, zero‑shift setting | explicit | domain_argument_only |
| A-REG-test-zero-mean | Test covariates have empirical mean zero and empirical covariance equal to the identity matrix. | explicit | from_data |

## What is established vs not

| status | claims |
|---|---|
| PROVEN | C-REG-asymptotic-distribution, C-REG-two-stage-nearly-matches-hybrid, C-REG-MM-asymptotic-normality, C-REG-MM-asymptotic-mse, C-REG-theorem-3-3, C-REG-hybrid-gradient-form, C-REG-hybrid-optimal-weight-quartic, C-REG-hybrid-prediction-error-formula, C-REG-theorem-3-1, C-REG-theorem-3-2, C-REG-ols-independence, C-REG-limiting-second-moment |
| SHOWN | C-REG-accuracy-runtime-tradeoffs, C-REG-noise-level-results, C-REG-covariance-geometry-results, C-REG-two-stage-mse-flat, C-REG-MM-improves-with-, C-REG-target-aware-better-OLS, C-REG-simulation-reduction, C-REG-hybrid-uniformly-best-experiment, C-REG-mean-mismatch-ordering |
| CODE_FACT | C-REG-hybrid_v_h-CODE, C-REG-_hybrid_loss_and_grad_normalized-CODE, C-REG-hybrid-omega-star-zero-if-beta-zero-CODE, C-REG-hybrid-omega-star-fallback-CODE, C-REG-mm-formula-code, C-REG-mm-fallback-code, C-REG-hybrid-defaults-CODE, C-REG-hybrid-omega-zero-shortcut-CODE, C-REG-run_pareto-defaults, C-REG-run_standard-repetitions, C-REG-sample_training_data, C-REG-sample_test_data, C-CODE-predict-formula, C-CODE-mu-zero-tol-quantile, C-REG-default_pareto_hybrid_configs-CODE, C-REG-update_estimator_stats-CODE, C-CODE-hybrid-default-params, C-CODE-returned-fields, C-CODE-optimizer-success-recorded, C-REG-run_standard_experiments-CODE, C-REG-write_result_csv-CODE, C-REG-target-marginal-y-CODE, C-REG-source-second-moment-CODE, C-REG-hybrid-theory-omega-CODE |
| ASSERTED | C-REG-hybrid-benchmark, C-REG-tractable-alternatives, C-REG-importance-weighting-less-favorable, C-REG-asymptotic-normality, C-REG-asymptotic-mse, C-REG-ols-prediction-error, C-REG-MM-improves-OLS, C-REG-hybrid-complexity, C-REG-hybrid-uniformly-best, C-REG-efficiency-bound-open, C-REG-hybrid-runtime-tradeoff, C-REG-mm-improvement-condition, C-REG-two-stage-improvement-condition, C-REG-base-model-rule, C-REG-asymptotic-mse-formula |
