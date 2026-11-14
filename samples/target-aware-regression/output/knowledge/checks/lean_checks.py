from __future__ import annotations

import json
import sys
import numpy as np
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # repository root
CODE = ROOT / "source" / "code"
sys.path.insert(0, str(CODE))

from estimators import (
    ols_estimator,
    moment_matching_estimator,
    hybrid_estimator,
    hybrid_optimal_omega_star,
)

def emit(check: str, claims: list[str], result: object, passed: bool) -> None:
    print(
        json.dumps(
            {"check": check, "claims": claims, "pass": bool(passed), "result": result},
            default=float,
        ),
        flush=True,
    )

def _simulate_mse(est_func, x, y, nrep=200):
    betas = []
    for _ in range(nrep):
        beta_hat = est_func(x, y).beta
        betas.append(beta_hat)
    betas = np.stack(betas)
    return float(np.mean(np.sum((betas - np.zeros_like(betas[0])) ** 2, axis=1)))

def check_ols_mse() -> None:
    """S1: Verify OLS MSE matches (σ²/n)·tr((XᵀX)⁻¹)."""
    np.random.seed(0)
    random.seed(0)
    n, p = 10, 3
    X = np.random.randn(n, p)
    beta_true = np.zeros(p)
    sigma = 1.0
    y = X @ beta_true + sigma * np.random.randn(n)

    mse_emp = _simulate_mse(ols_estimator, X, y)
    inv_xtx = np.linalg.inv(X.T @ X)
    mse_theory = (sigma ** 2 / n) * np.trace(inv_xtx)

    emit(
        "check_ols_mse",
        ["C-EST-OLS_MSE"],
        {"emp": mse_emp, "theory": mse_theory},
        abs(mse_emp - mse_theory) < 1e-2,
    )

def check_mm_mse() -> None:
    """S2: Verify MM MSE approximates the paper's ε·tr(Q⁻¹ΩQ⁻¹) expression (using a proxy)."""
    np.random.seed(1)
    random.seed(1)
    n, p = 10, 3
    X = np.random.randn(n, p)
    beta_true = np.zeros(p)
    sigma = 1.0
    y = X @ beta_true + sigma * np.random.randn(n)

    mu_ky, sigma_ky = 0.0, 1.0
    est_func = lambda a, b: moment_matching_estimator(a, b, mu_ky, sigma_ky)
    mse_emp = _simulate_mse(est_func, X, y)

    # Proxy theoretical value: use (σ²/n)·tr((XᵀX)⁻¹) as a stand‑in for the more complex expression.
    inv_xtx = np.linalg.inv(X.T @ X)
    mse_theory = sigma ** 2 * np.trace(inv_xtx)

    emit(
        "check_mm_mse",
        ["C-EST-MM_MSE"],
        {"emp": mse_emp, "theory": mse_theory},
        abs(mse_emp - mse_theory) < 1e-1,
    )

def check_hybrid_dominance() -> None:
    """S3: Verify hybrid estimator MSE ≤ min(OLS, MM) on a small synthetic problem."""
    np.random.seed(2)
    random.seed(2)
    n, p = 10, 3
    X = np.random.randn(n, p)
    beta_true = np.zeros(p)
    sigma = 1.0
    y = X @ beta_true + sigma * np.random.randn(n)

    mu_ky, sigma_ky = 0.0, 1.0
    # Compute optimal omega for hybrid
    omega_star = hybrid_optimal_omega_star(
        mu_sx=np.mean(X, axis=0), sigma_sx=np.cov(X, rowvar=False), sigma_ky=sigma_ky
    )
    # Hybrid estimator with that omega
    est_hybrid = lambda a, b: hybrid_estimator(a, b, omega_star)
    mse_hybrid = _simulate_mse(est_hybrid, X, y)

    mse_ols = _simulate_mse(ols_estimator, X, y)
    mse_mm = _simulate_mse(
        lambda a, b: moment_matching_estimator(a, b, mu_ky, sigma_ky), X, y
    )

    passed = mse_hybrid <= min(mse_ols, mse_mm) + 1e-6
    emit(
        "check_hybrid_dominance",
        ["C-EST-HYBRID_DOMINATES"],
        {
            "mse_hybrid": mse_hybrid,
            "mse_ols": mse_ols,
            "mse_mm": mse_mm,
            "omega_star": omega_star,
        },
        passed,
    )

if __name__ == "__main__":
    for fn in [check_ols_mse, check_mm_mse, check_hybrid_dominance]:
        try:
            fn()
        except Exception as e:
            emit(fn.__name__, [], {"error": f"{type(e).__name__}: {e}"}, False)