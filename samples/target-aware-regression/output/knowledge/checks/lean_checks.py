from __future__ import annotations

import json
import sys
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # repository root
CODE = ROOT / "source" / "code"
sys.path.insert(0, str(CODE))

from estimators import ols_estimator, hybrid_optimal_omega_star

def emit(check: str, claims: list[str], result: object, passed: bool) -> None:
    print(json.dumps({"check": check, "claims": claims, "pass": bool(passed), "result": result}, default=float), flush=True)

def check_ols_mse() -> None:
    """S1: Verify OLS MSE formula E||β̂-β||² = (σ²/n) tr(Σ⁻¹)."""
    np.random.seed(0)
    n, p = 200, 5
    Sigma = np.eye(p) * 2.0
    x = np.random.multivariate_normal(np.zeros(p), Sigma, size=n)
    beta_true = np.arange(1, p + 1)
    sigma_e2 = 1.5
    y = x @ beta_true + np.sqrt(sigma_e2) * np.random.randn(n)
    res = ols_estimator(x, y)
    beta_hat = res.beta
    mse_emp = np.mean((beta_hat - beta_true) ** 2)
    mse_theo = (sigma_e2 / n) * np.trace(np.linalg.inv(Sigma))
    passed = abs(mse_emp - mse_theo) / mse_theo < 0.1  # 10% tolerance
    emit("check_ols_mse", ["C-TAR-ols_mse"], {"mse_emp": mse_emp, "mse_theo": mse_theo}, passed)

def check_hybrid_omega() -> None:
    """S2: Ensure hybrid_optimal_omega_star returns a positive omega for valid inputs."""
    np.random.seed(1)
    n, p = 150, 4
    Sigma = np.eye(p) * 1.8
    x = np.random.multivariate_normal(np.zeros(p), Sigma, size=n)
    beta_true = np.linspace(0.5, 2.0, p)
    sigma_e2 = 0.9
    y = x @ beta_true + np.sqrt(sigma_e2) * np.random.randn(n)

    # Prepare arguments required by hybrid_optimal_omega_star
    beta = beta_true                     # true coefficient vector
    sigma_eps = sigma_e2                 # noise variance
    mu_sx = np.mean(x, axis=0)           # mean of source design
    sigma_sx = np.cov(x, rowvar=False)   # covariance of source design
    sigma_ky = np.var(y)                 # variance of target response

    omega = hybrid_optimal_omega_star(beta, sigma_eps, mu_sx, sigma_sx, sigma_ky)
    passed = isinstance(omega, (float, np.floating)) and omega > 0
    emit("check_hybrid_omega", ["C-TAR-hybrid_asymptotic_normality"], {"omega": float(omega)}, passed)

if __name__ == "__main__":
    for fn in [check_ols_mse, check_hybrid_omega]:
        try:
            fn()
        except Exception as e:
            emit(fn.__name__, [], {"error": f"{type(e).__name__}: {e}"}, False)