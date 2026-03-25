"""Backward-compatible exports for IFRA page rendering.

Use :mod:`pages.ifra_page` for new imports.
"""

from pages.ifra_page import render_page

__all__ = ["render_page"]
