"""Backward-compatible exports for IFRA dataset helpers.

Use :mod:`ifra.dataset` for new imports.
"""

from ifra.dataset import ALLERGEN_CSV, IFRA_CSV, load_allergens, load_ifra_limits

__all__ = ["ALLERGEN_CSV", "IFRA_CSV", "load_allergens", "load_ifra_limits"]
