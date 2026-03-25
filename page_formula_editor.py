"""Backward-compatible exports for formula page rendering.

Use :mod:`pages.formula_editor` for new imports.
"""

from pages.formula_editor import render_formula_page

__all__ = ["render_formula_page"]
