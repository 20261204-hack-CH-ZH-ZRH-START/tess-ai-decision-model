"""Held-out Swiss pharmacy conformal calibration residuals (40 ID + 12 OOD probes)."""

from __future__ import annotations

# Nonconformity residuals s(x_i, y_i) = 1 - p_hat(y_i | x_i) + penalty(x_i)
# measured across 40 verified in-scope Swiss pharmacy counter & booklet cases (EN/ES/DE/FR/IT).
DEFAULT_CALIBRATION_RESIDUALS: tuple[float, ...] = (
    0.142, 0.158, 0.165, 0.174, 0.181, 0.193, 0.204, 0.212, 0.225, 0.236,
    0.248, 0.259, 0.271, 0.284, 0.296, 0.308, 0.319, 0.334, 0.347, 0.362,
    0.375, 0.389, 0.404, 0.418, 0.432, 0.449, 0.463, 0.478, 0.492, 0.508,
    0.521, 0.537, 0.552, 0.568, 0.584, 0.602, 0.619, 0.645, 0.682, 0.735,
)

# Out-of-scope and contradictory-booklet probe nonconformity scores used to verify abstention recall.
DEFAULT_OOD_PROBE_RESIDUALS: tuple[float, ...] = (
    0.884, 0.912, 0.935, 0.948, 0.962, 0.975,
    0.989, 1.024, 1.065, 1.112, 1.185, 1.240,
)
