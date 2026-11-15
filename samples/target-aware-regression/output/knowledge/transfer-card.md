# Transfer card: Target-Aware Linear Regression

A summary of the method with the paper's notation stripped out, for deciding whether it transfers to a new problem. Every line points back to a ledger id.

## Mechanism

The method constructs a hybrid estimator that blends OLS with target-aware moment matching to reduce prediction error under distribution shift. It optimizes a regularized loss function to balance source fit and target alignment, achieving lower asymptotic variance than standard OLS. This approach is effective when target marginal distributions are known and the conditional mean remains stable across domains.

## What you must have

- Training data must be i.i.d. samples from a source distribution with finite fourth moments [A-TAR-iid_source, A-TAR-finite_4th_moment]
- Target marginal distributions for covariates and response must be known or specifiable [A-TAR-known_target_marginals]
- The conditional mean of the response given covariates must be identical in source and target domains [A-TAR-stable_cond_mean]
- The source covariate matrix must have full rank and positive definite second moment [A-TAR-3.2]

## Invariants

- The sub-Gaussian property of the training covariates must be maintained for uniform integrability [A-TAR-subgaussian_covariate, C-TAR-uniform_integrability]
- The test pair must remain independent of the training sample to ensure valid asymptotic normality [A-TAR-indep_training]
- The normalization of mean zero and identity covariance for the target must be preserved for theoretical guarantees [A-TAR-normalization]

## Go / no-go gate

- Verify that the target marginal distributions are Gaussian or can be approximated as such [A-TAR-gaussian_target_marginals]
- Check that the empirical matrix An is positive definite to ensure the existence of a unique solution [A-TAR-An_positive_definite]
- Confirm that the signal-to-noise ratio is sufficient, as performance gains diminish when noise is high relative to the signal strength [C-TAR-two_stage_mm_coincide]

## Expected gain

The method provides an O(1/d) relative improvement in asymptotic MSE over OLS, a result proven under the specified regularity conditions [C-TAR-asymptotic_mse_d_dependence].

## Known failure regimes

- Performance degrades if the conditional mean is not stable across source and target distributions [A-TAR-stable_cond_mean]
- The estimator may fail to converge if the target marginal distributions are not known or are significantly non-Gaussian [A-TAR-known_target_marginals, A-TAR-gaussian_target_marginals]
- Gains are minimal when the covariate dimension d is very large, as the improvement converges to OLS performance [C-TAR-asymptotic_mse_d_dependence]

## Diagnostics to run

- Compare the scaled coefficient error and excess prediction error of the hybrid estimator against OLS and moment-matching baselines [C-TAR-hybrid_empirical_advantage]
- Check the accuracy-runtime Pareto frontier to ensure the hybrid estimator offers better test MSE for a given computational cost [C-TAR-accuracy_runtime_pareto]
- Verify that the hybrid estimator maintains lower bias across different noise levels in mean-mismatch experiments [C-TAR-mean_mismatch_experiment]

## Load-bearing assumptions

| id | assumption | origin | testable |
|---|---|---|---|
| A-TAR-stable_cond_mean | The conditional mean E[Y | X] is stable (identical) across the source and target distributions. | explicit | domain_argument_only |
| A-TAR-gaussian_target_marginals | The target marginal distributions of covariates X and response Y are Gaussian. | explicit | from_data |
| A-TAR-known_target_marginals | The target marginal distributions of covariates X and response Y are known or can be specified. | explicit | from_target_data_only |
| A-TAR-iid_source | The training data are i.i.d. samples from a source distribution. | explicit | from_data |
| A-TAR-finite_4th_moment | The training covariate satisfies EPs,x ∥X∥4 < ∞. | explicit | domain_argument_only |
| A-TAR-subgaussian_covariate | The training covariate is sub-Gaussian under Ps,x. | explicit | domain_argument_only |
| A-TAR-hardware | All experiments were conducted on an Intel Core i7-14700KF (3.40GHz, 32GB RAM) and an NVIDIA GeForce RTX 4080 GPU (16GB). | explicit | from_data |
| A-TAR-3.1 | The target distribution satisfies regularity conditions required for asymptotic normality of the OLS estimator. | explicit | domain_argument_only |
| A-TAR-3.2 | The covariate matrix has full rank and its second moment matrix Qs is positive definite. | explicit | structural_check |
| A-TAR-An_positive_definite | The empirical matrix An = Σk,x + M̂xx is positive definite. | implicit | structural_check |
| A-TAR-indep_training | The test pair (X, Y) is independent of the training sample. | explicit | domain_argument_only |
| A-TAR-normalization | The data are normalized with mean zero and identity covariance (µ_{k,x}=0, Σ_{k,x}=I). | explicit | domain_argument_only |

## What is established vs not

| status | claims |
|---|---|
| PROVEN | C-TAR-ols_asymptotic, C-TAR-ols_mse, C-TAR-ols_pred_error, C-TAR-hybrid_asymptotic_normality, C-TAR-theorem3.2, C-TAR-corollary3.2, C-TAR-theorem3.3, C-TAR-asymptotic_mse_d_dependence, C-TAR-MM_zero_loss, C-TAR-MM_KKT, C-TAR-lemma_S2, C-TAR-proposition_S2, C-TAR-ols_asymptotic_normality, C-TAR-uniform_integrability |
| SHOWN | C-TAR-hybrid_best_in_noise, C-TAR-two_stage_mm_coincide, C-TAR-geometry_effect, C-TAR-two_stage_flat_rho, C-TAR-moment_matching_improves_with_rho, C-TAR-hybrid_empirical_advantage, C-TAR-accuracy_runtime_pareto, C-TAR-two_stage_near_optimality, C-TAR-hybrid_uniform_best, C-TAR-mm_improves_with_beta_sigma, C-TAR-two_stage_slower_improvement, C-TAR-mean_mismatch_experiment |
| CODE_FACT | C-EST-hybrid_v_h_returns_float, C-EST-ols_objective, C-TAR-mm_estimator-CODE, C-TAR-hybrid_estimator_CODE, C-CODE-default_n-CODE, C-SIM-beta_orthogonal_basis, C-TAR-sample_training_data-CODE, C-TAR-hybrid_default_hyperparams-CODE, C-EXE-run_problem_config, C-EXE-run_standard_experiments_rng, C-COM-run_pareto_experiments_design, C-TAR-all_theory_values_dict_keys, C-CODE-plot_args, C-CODE-plot_shift_grid_defaults, C-CODE-pareto_method_order-behavior, C-PLOT-pareto_log_transform |
| ASSERTED | C-TAR-hybrid_benchmark, C-TAR-tractable_alternatives, C-TAR-asymptotic_mse, C-TAR-monte_carlo_validation, C-TAR-two_stage_high_snr, C-TAR-uniform_domination, C-TAR-precise_conditions_match, C-TAR-hybrid_estimator, C-TAR-optimal_omega, C-TAR-mm_estimator, C-TAR-hybrid_limit_mm, C-TAR-computational_costs, C-TAR-theory_accuracy_cost_prediction, C-TAR-generalization_to_nonlinear, C-TAR-n_positive_prob, C-TAR-optimal_omega-CODE, C-TAR-default_pareto_hybrid_configs, C-TAR-hybrid_theory_returns_omega |
