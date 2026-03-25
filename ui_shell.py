"""Backward-compatible exports for shell helpers.

Use :mod:`ui.shell` for new imports.
"""

from ui.shell import NAV_ITEMS, render_context_panel, render_shell_header, render_shell_layout

__all__ = ["NAV_ITEMS", "render_context_panel", "render_shell_header", "render_shell_layout"]
