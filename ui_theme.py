"""Backward-compatible exports for global theme helpers.

Use :mod:`ui.theme` for new imports.
"""

from ui.theme import inject_global_theme

__all__ = ["inject_global_theme"]
