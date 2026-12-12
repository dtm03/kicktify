from __future__ import annotations

import math

import numpy as np

MAX_GOALS = 6


def _poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * (lam**k) / math.factorial(k)


def _tau(i: int, j: int, lam_h: float, lam_a: float, rho: float) -> float:
    if i == 0 and j == 0:
        return 1.0 - lam_h * lam_a * rho
    if i == 0 and j == 1:
        return 1.0 + lam_h * rho
    if i == 1 and j == 0:
        return 1.0 + lam_a * rho
    if i == 1 and j == 1:
        return 1.0 - rho
    return 1.0


def fit_rho(
    lam_home: np.ndarray,
    lam_away: np.ndarray,
    goals_home: np.ndarray,
    goals_away: np.ndarray,
) -> float:
    best_rho, best_ll = 0.0, -np.inf
    for rho in np.linspace(-0.25, 0.08, 21):
        ll = 0.0
        for lh, la, gh, ga in zip(lam_home, lam_away, goals_home, goals_away):
            gh_i, ga_i = min(int(gh), MAX_GOALS), min(int(ga), MAX_GOALS)
            p = _poisson_pmf(gh_i, lh) * _poisson_pmf(ga_i, la) * _tau(gh_i, ga_i, lh, la, float(rho))
            ll += math.log(max(p, 1e-12))
        if ll > best_ll:
            best_ll, best_rho = ll, float(rho)
    return best_rho
