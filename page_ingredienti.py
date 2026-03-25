"""Backward-compatible exports for ingredients page rendering.

Use :mod:`pages.ingredienti` for new imports.
"""

from pages.ingredienti import render_ingredienti_page

__all__ = ["render_ingredienti_page"]
