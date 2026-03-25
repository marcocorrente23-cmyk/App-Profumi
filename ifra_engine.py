"""Backward-compatible exports for IFRA engine helpers.

Use :mod:`ifra.engine` for new imports.
"""

from ifra.engine import (
    check_allergens,
    check_ifra_limits,
    compute_formula_percentages,
    summarize_compliance,
)

__all__ = [
    "check_allergens",
    "check_ifra_limits",
    "compute_formula_percentages",
    "summarize_compliance",
]
