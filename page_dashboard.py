"""Backward-compatible exports for dashboard page rendering.

Use :mod:`pages.dashboard` for new imports.
"""

from pages.dashboard import render_dashboard_page

__all__ = ["render_dashboard_page"]
