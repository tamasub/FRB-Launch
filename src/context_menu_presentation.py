"""Single styling gateway for Exp/List Files context menus.

The menu object is FRBContextMenu (including the ぐりぐり Runner) for both
columns. Native QMenu is solely responsible for foreground rendering:
QAction text, icon, selected state, separators and submenu arrows.

IMPORTANT: Do not blank QStyleOptionMenuItem.text or .icon or paint QAction
foreground manually. The 0272 custom painter caused Windows to display a
solid gray menu with only occasional native arrows / the final label.

The stable shared CSS controls background / row padding only. Avoid
per-column icon pixel offsets and transparent-pixmap rescaling. Exact icon
margins still require a successful Windows pixel-render acceptance test.
"""
from launch_appearance import LIGHT_MENU_QSS, context_menu_spacing_qss
try:
    from launch_appearance import files_operation_context_qss
except ImportError:  # Legacy isolated-test theme stubs have only the old palette.
    files_operation_context_qss = lambda theme: LIGHT_MENU_QSS if str(theme).casefold() == "light" else ""


# Existing folder menu reference: 218–225 logical px. Keep the upper
# reference as a floor for every shared context menu, even short submenus.
CONTEXT_MENU_MIN_WIDTH = 225

def ensure_context_menu_width(menu):
    """A floor, not a fixed width; include native QAction submenus."""
    if hasattr(menu, 'setMinimumWidth'):
        minimum = getattr(menu, 'minimumWidth', lambda: 0)()
        menu.setMinimumWidth(max(CONTEXT_MENU_MIN_WIDTH, minimum))
    for action in getattr(menu, 'actions', lambda: ())():
        child_getter = getattr(action, 'menu', None)
        child = child_getter() if callable(child_getter) else None
        if child is not None:
            ensure_context_menu_width(child)


def style_context_menu(menu, theme):
    """Apply the same stylesheet to every native-drawn FRBContextMenu."""
    menu._frb_context_style = True
    palette = files_operation_context_qss(theme)
    menu.setStyleSheet(palette + context_menu_spacing_qss(theme))
    ensure_context_menu_width(menu)
    return menu
