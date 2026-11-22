from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

# ----------------------------------------------------------------------
# repository layout (adjust if needed)
ROOT = Path(__file__).resolve().parents[3]          # repository root
CODE = ROOT / "source" / "code"
sys.path.insert(0, str(CODE))
# ----------------------------------------------------------------------

# import the authors' functions (do NOT copy their code)
from estimators import (
    hybrid_estimator,
    calibration_estimator,
    moment_matching_estimator,
    ols_estimator,
)
from simulation import (
    ProblemConfig,
    sample_training_data,
    sample_test_data,
    predict,
)

def emit(check: str, claims: list[str], result: object, passed: bool) -> None:
    print(
        json.dumps(
            {"check": check, "claims": claims, "pass": bool(passed), "result": result},
            default=float,
        ),
        flush=True,
    )

# ----------------------------------------------------------------------
# Helper: compute mean‑squared prediction error on a fresh test set
def mse_on_test(beta0: float, beta: np.ndarray, sigma_eps: float,
                mu_sx: np.ndarray, sigma_sx: np.ndarray,
                estimator_func, *args, **kwargs) -> float:
    rng = np.random.default_rng(0)
    n, m = 200, 200
    x_train, y_train = sample_training_data(
        rng, n, beta0, beta, sigma_eps, mu_sx, sigma_sx
    )
    est = estimator_func(x_train, y_train, *args, **kwargs)
    x_test, y_test = sample_test_data(rng, m, beta0, beta, sigma_eps)
    y_pred = predict(est.beta0, est.beta, x_test)
    return float(np.mean((y_test - y_pred) ** 2))


# ----------------------------------------------------------------------
def check_two_stage_near_hybrid() -> None:
    """C-REG-two-stage-nearly-matches-hybrid:
    In high‑SNR regime the two‑stage (calibration) estimator should have MSE
    within 5 % of the hybrid benchmark."""
    # problem set‑up (high signal‑to‑noise)
    beta0 = 0.0
    beta = np.array([2.0, -1.5])
    d = beta.shape[0]
    sigma_eps = 0.1                     # low noise → high SNR
    mu_sx = np.zeros(d)
    sigma_sx = np.eye(d)

    # hybrid uses a fixed omega (the optimal one is 0.0 in the stub code)
    hybrid_mse = mse_on_test(
        beta0, beta, sigma_eps, mu_sx, sigma_sx,
        hybrid_estimator, mu_ky=0.0, sigma_ky=1.0, omega=0.0,
    )
    # two‑stage = calibration estimator (uses hybrid internally)
    two_stage_mse = mse_on_test(
        beta0, beta, sigma_eps, mu_sx, sigma_sx,
        calibration_estimator, mu_ky=0.0, sigma_ky=1.0,
    )
    rel_diff = abs(two_stage_mse - hybrid_mse) / hybrid_mse
    emit(
        "S1_two_stage_near_hybrid",
        ["C-REG-two-stage-nearly-matches-hybrid"],
        {"hybrid_mse": hybrid_mse, "two_stage_mse": two_stage_mse, "rel_diff": rel_diff},
        rel_diff < 0.05,
    )


def check_mm_beats_ols() -> None:
    """C-REG-MM-improves-OLS:
    When σ_ε² ≤ 2 βᵀ Q⁻¹ β the moment‑matching estimator should have lower MSE
    than OLS."""
    beta0 = 0.0
    beta = np.array([1.0, 1.0])
    d = beta.shape[0]
    sigma_eps = 0.5
    mu_sx = np.zeros(d)
    sigma_sx = np.eye(d)

    # compute the condition left‑hand side
    Q_inv = np.linalg.inv(sigma_sx)          # here Q = Σ_sx = I
    lhs = sigma_eps ** 2
    rhs = 2 * beta @ (Q_inv @ beta)

    # run both estimators
    ols_mse = mse_on_test(
        beta0, beta, sigma_eps, mu_sx, sigma_sx, ols_estimator
    )
    mm_mse = mse_on_test(
        beta0, beta, sigma_eps, mu_sx, sigma_sx,
        moment_matching_estimator, mu_ky=0.0, sigma_ky=1.0,
    )
    emit(
        "S2_mm_beats_ols",
        ["C-REG-MM-improves-OLS"],
        {
            "sigma_eps_sq": sigma_eps ** 2,
            "2betaTQinvbeta": rhs,
            "condition_holds": lhs <= rhs,
            "ols_mse": ols_mse,
            "mm_mse": mm_mse,
            "mm_better": mm_mse < ols_mse,
        },
        lhs <= rhs and mm_mse < ols_mse,
    )


def check_theorem_3_3_normality() -> None:
    """C-REG-theorem-3-3:
    Under µ_k,x=0, Σ_k,x=I the OLS estimator satisfies
    √n(β̂−β) ⇒ N(0, σ² (I+ββᵀ)^{-1}).  We approximate the covariance
    by the empirical sample covariance of many repetitions."""
    rng = np.random.default_rng(1)
    beta0 = 0.0
    beta = np.array([0.8, -0.3])
    d = beta.shape[0]
    sigma_eps = 0.2
    mu_sx = np.zeros(d)
    sigma_sx = np.eye(d)

    reps = 200
    n = 500
    thetas = np.empty((reps, d))
    for i in range(reps):
        x, y = sample_training_data(rng, n, beta0, beta, sigma_eps, mu_sx, sigma_sx)
        est = ols_estimator(x, y)
        thetas[i] = np.sqrt(n) * (est.beta - beta)

    emp_cov = np.cov(thetas, rowvar=False)
    sigma2 = sigma_eps ** 2
    theo_cov = sigma2 * np.linalg.inv(np.eye(d) + np.outer(beta, beta))

    diff_norm = np.linalg.norm(emp_cov - theo_cov, ord="fro")
    emit(
        "S3_theorem_3_3_normality",
        ["C-REG-theorem-3-3"],
        {
            "emp_cov": emp_cov.tolist(),
            "theo_cov": theo_cov.tolist(),
            "fro_diff": diff_norm,
        },
        diff_norm < 0.1,
    )


if __name__ == "__main__":
    for fn in [check_two_stage_near_hybrid, check_mm_beats_ols, check_theorem_3_3_normality]:
        try:
            fn()
        except Exception as e:
            emit(fn.__name__, [], {"error": f"{type(e).__name__}: {e}"}, False)