# Questions for the authors: Target-Aware Linear Regression

*https://arxiv.org/abs/2606.22775, code commit `ab25485`*

We extracted 60 claims and 12 assumptions from the paper and code, then had an adversarial reviewer challenge them (15 challenges). 14 challenges were settled from the paper, the code, or our own re-runs. The 1 questions below are what remains: things only you can settle. Each has a default we will apply if it goes unanswered, so short answers are fine.

## 1. [HIGH] Q-OLS-MSE-1

What accounts for the discrepancy between the theoretical MSE formula in Theorem C‑TAR‑ols_mse and the empirical MSE observed in check_ols_mse (0.00356 vs 0.01875)?

- **Why we can't settle it ourselves:** The paper does not specify the exact experimental parameters (noise level, sample size) used in the check, nor does it discuss potential finite‑sample effects.
- **Answer format:** Provide the parameter values used in the check and explain any approximations or assumptions that cause the difference.
- **If unanswered we will:** The claim remains PROVEN but with a note that empirical verification may differ under finite‑sample conditions.
- **Affects:** `C-TAR-ols_mse`
