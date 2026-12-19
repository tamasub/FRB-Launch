import sys
import os
import json
from html import escape as html_escape
import sqlite3
import logging
import time
import threading
from contextlib import contextmanager
from processing_display import processing_display, CURSOR, MESSAGE, PROGRESS
from processing_dialog import FilesOperationProgress
from menu_lifecycle import close_menu_tree, finish_selection, install_terminal_menu, selection_root
import subprocess
from pathlib import Path
from ctypes import wintypes
import ctypes
import math
from PySide6.QtCore import Qt, QTimer, QThread, QSettings, QEvent, QEventLoop, QLockFile, QDir, QRectF, QRect, QPoint, QPointF, QSize, QObject, Signal, QMimeData, QUrl, QItemSelectionModel
from PySide6.QtGui import QActionGroup, QIcon, QPixmap, QPainter, QColor, QBrush, QKeyEvent, QShortcut, QKeySequence, QCursor, QAction, QPainterPath, QRegion, QPen, QFont, QLinearGradient
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLineEdit, QTabBar, QTreeWidget, QTreeWidgetItem, QMenu, QSystemTrayIcon, QFileIconProvider, QMessageBox, QFileDialog, QDialog, QLabel, QHBoxLayout, QDialogButtonBox, QComboBox, QPlainTextEdit, QCheckBox, QPushButton, QWidgetAction, QAbstractItemView, QHeaderView, QFrame, QStyle, QStyleOption, QSizePolicy, QToolButton, QProgressBar, QGraphicsDropShadowEffect)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from shiboken6 import isValid as qt_object_is_valid
from PySide6.QtCore import QFileInfo
from remote_confirmation import RemoteConfirmation
from app_version import APP_VERSION, APP_ABOUT_TEXT
from update_information_dialog import UpdateInformationDialog
from frb_update.contracts import read_sources, version_tuple
from frb_update.bootstrap import check_feeds
from remote_text_dialog import RemoteTextDialog
from remote_context_wheel import RemoteContextWheel
from slash_exp_navigation import (popup_exp_navigator, slash_source_from_breadcrumb,
                                  slash_source_from_search_result,
                                  slash_source_with_filled_list_folder,
                                  slash_popup_row_anchor, _row_text_anchor_local_x)
from rod_foreground import foreground_owned_by_process
from shuriken_model import configured_entries
from launch_action_menu_model import LAUNCH_ACTIONS, action_is_available
from launch_action_menu_window import LaunchActionMenu
from shuriken_scroll_handoff import handoff_current_at_scroll_stop
from shuriken_trace import trace as shuriken_trace, bar_state as shuriken_bar_state
from guriguri_shuriken_auto import WheelShurikenGate, AUTO_SHURIKEN_ENABLED
from keyboard_shuriken_gate import PageKeyShurikenGate
from file_drag import ExternalFileDragTree, begin_file_copy_drag
from file_drag_paths import file_path_for_drag
from file_icon_policy import icon_lookup
from launch_icon_palette import studio_icon_emoji, folder_icon_color, STUDIO_EMOJI_ICONS, FOLDER_ICON_COLORS
from core import load, Expander, searchable_rows, column_filter_match, join_selection_values
from search_matching import matches_search_text, matches_choice_search
from ime_input import initialize_halfwidth_english
from search_result_order import display_columns, sort_search_pairs
from list_sort_header import ExplorerSortHeader, set_list_sort
from selection_scope import (update_visible_checks, leave_global_choice_selection,
                             global_choice_ids_in_results, filtered_selection_choices)
from navigation_wrap import next_wrapped, move_tree_selection, next_page_ring_target
from menu_wheel import wheel_motion, wheel_neighbor
from wheel_adaptive import can_follow_at_edge
from bookmark_cursor_follow import cursor_target
from view_navigation_history import ViewNavigationHistory
from browser_nav_icons import browser_navigation_icon
from webview_routes import bookmark_web_url
from registered_url_route import registered_embedded_url
from launch_url_dialog import LaunchURLRegistrationDialog
from webview_settings import read_webview_settings
from launch_option_runtime import effective_options_path
from launch_user_settings import ensure_user_settings
from launch_state_defaults import ensure_initial_state_ini
from remote_display_policy import normalize_remote_display_mode, mode_is_remote_window
from search_history import SearchHistory, normalize_keyword
from session_search_history import SessionSearchHistory, SESSION_HISTORY
from search_history_categories import SearchHistoryCategories, UNCATEGORIZED
from popup_sizing import popup_available_height, popup_tree_height
from history_category_tree import HistoryCategoryTree, ROLE_KIND, ROLE_ID
from history_popup_filter import matches_history_filter
from history_wheel_navigation import history_target_index, warp_to_history_row
from wheel_adaptive import wheel_steps
from reorderable_tree import ReorderablePopupTree
from menu_hotkeys import (menu_shortcuts, MENU_HOTKEY_ID_START,
                          effective_launch_hotkey, DEFAULT_LAUNCH_HOTKEY)
import jump_list
import windows
import installed_apps
import browser_bookmarks
import file_index
from frame_geometry import resize_frame
from page_tab_theme import PAGE_TABS_QSS
from launch_appearance import (normalize_theme, theme_palette, theme_family, available_themes,
    context_menu_spacing_qss, history_popup_qss,
    LIGHT_MAIN_QSS, LIGHT_TABS_QSS, LIGHT_HISTORY_QSS, LIGHT_MENU_QSS,
    LIGHT_CASCADE_TREE_QSS, LIGHT_COLUMN_FILTER_QSS, FRAME_COLORS,
    light_scrollbar_qss, CONTEXT_MENU_SPACING_QSS, SIMPLE_EDIT_FIELD_QSS)
from page_tab_focus import FocusPageTabBar
from page_presentation import page_display_title
from combo_chevron_icon import combo_chevron_icon
from hybrid_combo_box import FRBHybridComboBox
from menu_display import cascade_label
from cascade_properties import authored_cascade_row
from clipboard_paste import clipboard_sources, is_cut_clipboard, make_paste_plan, paste_items, paste_conflicts
from virtual_clipboard_paste import is_virtual_file_clipboard, virtual_clipboard_names, preflight_virtual_destination, paste_virtual_shell_items
from launch_virtual_tree import virtual_execution_row, virtual_bookmark_execution_row, virtual_lookup_node, virtual_studio_target
from registered_folder_route import embedded_folder_target
from launch_page_registration import (commit_page_operation, page_operation_plan,
                                      commit_page_reorder)
from launch_shell_tracking import tracking_target_update, update_record_changes, matches_original_tracking
from shell_link_stream import ShellLinkError
from launch_menu_registration import (RegistrationError, category_record, commit_add,
    prepare_delete, prepare_delete_many, commit_delete, read_item_for_edit, prepare_update, commit_update,
    prepare_move, commit_move,
    eligible_parent, files_exp_root_target, mime_sources, normalize_sources, records_for_sources,
    studio_core_root)
from launch_virtual_tree import virtual_item_identity
from launch_menu_copy import COPY_MIME, read_copy_many, commit_copy, snapshot_roots, common_parent
from launch_item_sort import SortSession, MODES as LAUNCH_SORT_MODES, scope as launch_sort_scope, commit_sorted_order
from launch_json_move import (MOVE_MIME, decode_source,
                              PAGE_MOVE_MIME, decode_page_source)
from context_menu_icons import context_action_icon
from context_menu_presentation import style_context_menu
from files_column_context import install_column_navigation
from zip_extract_action import (is_extractable_zip, default_extract_destination,
                                invoke_windows_extract_all, safe_extract_zip)
from cloud_link_shell import request_native_copy_link, select_in_explorer
from windows_open_with import discover_open_with_apps, open_file_with_app
from file_transfer_visual import transfer_state, pasted_paths_for, path_key, moved_source_parent_directories
from context_menu_resolver import resolve_context_target
from context_menu_config import load_context_menus, visible_context_entries
from script_execution import run_in_powershell
from context_menu_actions import (show_windows_properties, open_file_explorer, open_parent_folder,
                                  open_with_windows_dialog, open_folder_terminal, open_parent_powershell,
                                  rename_file_or_folder, move_to_recycle_bin, sort_browser_entries,
                                  is_downloads_zip, read_git_commit_options, selected_git_commit_options, git_commit_preview,
                                  commit_tracked_changes)
from menu_viewport import place_popup, main_cascade_anchor_x, MENU_SCREEN_MARGIN
from bookmark_menu import visible_bookmark_children
from apps_scan_support import append_apps_log, scan_shortcuts, merge_catalog
from ordering import save_order
from reorder_widgets import OrderDragMixin, ReorderTree
from process_runner import start_process, should_start_before_dismiss, batch_script_working_directory
from studio_theme_launch import studio_launch_arguments
from launch_diagnostics import make_logger, wifi_transcript_arguments
from log_retention import cleanup as cleanup_diagnostics
from log_manager import rotating_handler
from runtime_paths import launch_home, bundled_studio_root
from source_studio_path import editor_studio_root
from launch_config_path import ensure_launch_config
from launch_data_reset import reset_launch_data
from interaction_modes import read_dismiss_on_outside, read_folder_open_mode, is_double_click_folder
from pointer_warp_policy import (read_pointer_warp_enabled, should_show_pointer_warp_notice,
                                 NOTICE_DISMISSED_KEY)
from pointer_warp_notice import PointerWarpNotice
from desktop_double_click import DesktopDoubleClick
from launch_remote import LaunchRemote
from remote_kana_integration import RemoteKanaIntegration
from passive_header_drag import PassiveHeaderDrag
from remote_navigation import next_area, previous_area, starting_area
from remote_page_items import visible_remote_page_roots
from files_selection_status import files_selected_summary

# Limit cascade-column width; never let a long description/URL stretch across the screen.
CASCADE_MAX_WIDTH = 560
CASCADE_TEXT_RESERVE = 92  # icon, margins, menu indicator and style-dependent padding (px)

# Match the slender, dark scrollbar used by the installed-app cascade menu.
# The search results need both axes because their two columns are resizable.
MAIN_LIST_SCROLLBAR_QSS = """
    QScrollBar:vertical { background:#202b29; width:8px; margin:0; border:0; }
    QScrollBar:horizontal { background:#202b29; height:8px; margin:0; border:0; }
    QScrollBar::handle:vertical { background:#929894; min-height:28px; border-radius:2px; margin:0 2px; }
    QScrollBar::handle:horizontal { background:#929894; min-width:28px; border-radius:2px; margin:2px 0; }
    QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background:#c9d0cc; }
    QScrollBar::handle:vertical:pressed, QScrollBar::handle:horizontal:pressed { background:#eef2ef; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; border:0; background:transparent; }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; border:0; background:transparent; }
    QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical,
    QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal { width:0; height:0; background:transparent; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
"""

def scrollbar_qss(background='#202b29'):
    """One scrollbar appearance for every Launcher list/popup, both axes."""
    return MAIN_LIST_SCROLLBAR_QSS.replace('#202b29', background)


def apply_scrollbar_theme(view, background='#202b29'):
    """Style real scrollbar widgets; styling the tree alone can miss child bars.

    QTreeWidget / QAbstractScrollArea may construct their native-looking child
    QScrollBars separately. Give BOTH bars the same explicit theme, including
    the initially hidden horizontal scrollbar.
    """
    style = scrollbar_qss(background)
    view.verticalScrollBar().setStyleSheet(style)
    view.horizontalScrollBar().setStyleSheet(style)


ROOT = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]
LAUNCH_HOME = launch_home(ROOT)
STATE = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'FRBLaunch'
# Data JSON is user-owned; the ViewDef stays Launch-owned.
os.environ['FRB_LAUNCH_HOME'] = str(LAUNCH_HOME)
CONFIG = ensure_launch_config(LAUNCH_HOME, user_root=STATE / 'UserData')
STATE.mkdir(parents=True, exist_ok=True)
logging.basicConfig(handlers=[rotating_handler(STATE / 'error.log', maxBytes=1024*1024,
                                                  backupCount=2, encoding='utf-8')],
                    level=logging.WARNING,
                    format='%(asctime)s [%(levelname)s] %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S')
DIAG = make_logger(STATE)
LOG_RETENTION_OPTIONS = LAUNCH_HOME / 'config' / 'log_retention_options.json'
CONTEXT_MENU_OPTIONS = LAUNCH_HOME / 'config' / 'context_menu_options.json'
GIT_COMMIT_OPTIONS = ensure_user_settings(
    LAUNCH_HOME / 'config' / 'git_commit_options.json',
    STATE / 'UserConfig' / 'git_commit_options.json')


def prune_diagnostics():
    try:
        deleted = cleanup_diagnostics(STATE, LOG_RETENTION_OPTIONS)
        if any(deleted.values()):
            DIAG.info('LOG_RETENTION removed wifi_process=%s audio_process=%s audio_config_backups=%s',
                      deleted['wifi_process'], deleted['audio_process'], deleted['audio_config'])
    except Exception:
        DIAG.exception('LOG_RETENTION cleanup failed')


prune_diagnostics()
DIAG.info('START root=%s config=%s', ROOT, CONFIG)


def icon(kind):
    """Match the icon shown in Studio's ``launch.icon_key`` dropdown.

    The older icon renderer abbreviated calendar/mail/wifi/archive to
    D/@/W/Z inside green tiles.  That contradicted the Studio preview and
    was especially confusing for configured Files Exp directory shortcuts.
    """
    emoji = studio_icon_emoji(kind)
    if emoji:
        # Match Studio's visible emoji (including variation selectors) rather
        # than sketching a different letter/icon.  Keep a HiDPI source so the
        # same QIcon stays sharp in Exp, the list and cascade views.
        pix = QPixmap(48, 48)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(QFont('Segoe UI Emoji', 15))
        painter.drawText(QRect(0, 0, 24, 24), Qt.AlignmentFlag.AlignCenter, emoji)
        painter.end()
        return QIcon(pix)

    pix = QPixmap(24, 24)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = folder_icon_color(kind)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color or '#72d7c0'))
    if color:
        painter.drawRoundedRect(2, 7, 20, 14, 3, 3)
        painter.drawRoundedRect(3, 4, 9, 7, 2, 2)
    else:
        # Keep the old fallback for unknown/private icon keys.  All values
        # offered by the Studio vocabulary now have a matching visual mark.
        painter.drawRoundedRect(3, 3, 18, 18, 5, 5)
        painter.setPen(QColor('#17212b'))
        painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, '›')
    painter.end()
    return QIcon(pix)


def history_clock_icon():
    """Color-emoji history marker without altering the saved keyword text."""
    pix = QPixmap(48, 48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setFont(QFont('Segoe UI Emoji', 15))
    painter.drawText(QRect(0, 0, 24, 24), Qt.AlignmentFlag.AlignCenter, '🕔')
    painter.end()
    return QIcon(pix)


def application_icon():
    # PyInstaller bundles assets below _MEIPASS; source runs use the project root.
    resources = Path(getattr(sys, '_MEIPASS', ROOT))
    path = resources / 'assets' / 'frb_launch.ico'
    result = QIcon(str(path))
    return result if not result.isNull() else icon('command')


def tray_icon():
    resources = Path(getattr(sys, '_MEIPASS', ROOT))
    result = QIcon(str(resources / 'assets' / 'frb_launch_tray.svg'))
    return result if not result.isNull() else application_icon()


def toolbar_outline_icon(name, theme='light'):
    """Crisp HiDPI glyphs: true short-handled magnifier and a closed gear outline.

    Search/settings use a larger 28dp drawing area; all other titlebar glyphs
    retain the original 24dp geometry.  Do not use QLineEdit.addAction for
    search: Qt reduces those icons to the native 16dp action size on Windows.
    """
    side = 28 if name in ('search', 'settings') else 24
    scale = 3
    pix = QPixmap(side * scale, side * scale)
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    color = '#647c70' if theme == 'light' else '#e3eee7'
    pen = QPen(QColor(color))
    pen.setWidthF(1.9 if name == 'search' else 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if name == 'search':
        # Reference sample: 14dp bowl, short 4dp handle, not a tiny 16dp action.
        painter.drawEllipse(QRectF(4.5, 4.4, 13.8, 13.8))
        painter.drawLine(QPointF(16.4, 16.2), QPointF(20.2, 20.0))
    elif name == 'settings':
        # An 8-tooth continuous gear silhouette (not a circle with loose rays).
        cx, cy, pitch = 14.0, 14.0, math.pi / 4.0
        outline = QPainterPath()
        first = True
        for tooth in range(8):
            angle = -math.pi / 2 + tooth * pitch
            for fraction, radius in ((-.49, 7.3), (-.31, 7.3),
                                     (-.20, 10.0), (.20, 10.0),
                                     (.31, 7.3), (.49, 7.3)):
                theta = angle + fraction * pitch
                x = cx + radius * math.cos(theta)
                y = cy + radius * math.sin(theta)
                if first:
                    outline.moveTo(x, y)
                    first = False
                else:
                    outline.lineTo(x, y)
        outline.closeSubpath()
        painter.drawPath(outline)
        painter.drawEllipse(QRectF(cx-3.1, cy-3.1, 6.2, 6.2))
    elif name == 'info':
        # Deliberately quiet: a small neutral information mark, not a badge.
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawPoint(QPointF(12, 8.5))
        painter.drawLine(QPointF(12, 11.3), QPointF(12, 16.6))
    elif name == 'minimize':
        painter.drawLine(5.9, 17.3, 18.1, 17.3)
    elif name == 'maximize':
        painter.drawRoundedRect(5.8, 5.8, 12.4, 12.4, 1.9, 1.9)
    elif name == 'restore':
        painter.drawRoundedRect(8.2, 5.9, 9.0, 9.0, 1.5, 1.5)
        painter.drawLine(8.2, 8.8, 6.2, 8.8)
        painter.drawLine(6.2, 8.8, 6.2, 16.8)
        painter.drawLine(6.2, 16.8, 14.2, 16.8)
    elif name == 'close':
        painter.drawLine(6.4, 6.4, 17.6, 17.6)
        painter.drawLine(17.6, 6.4, 6.4, 17.6)
    else:
        painter.end()
        raise ValueError(f'Unknown toolbar icon: {name}')
    painter.end()
    return QIcon(pix)


def view_mode_icon(mode, theme='light'):
    """Compact/Three-layer: same 16px stroke footprint as Files density glyph.

    Drawing in the SAME 28dp coordinate system as density_lines_icon() prevents
    Windows button styles from inflating these icons to oversized artwork.
    Four compact lines have identical lengths and regular vertical spacing.
    """
    side, scale = 28, 2
    pix = QPixmap(side * scale, side * scale)
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor('#557eaa' if theme == 'light' else '#cfe0ff'), 2.0)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    if mode == 'classic':
        # Compact: four equal-length, evenly spaced strokes (16dp across).
        for y in (6.5, 11.5, 16.5, 21.5):
            painter.drawLine(QPointF(7, y), QPointF(23, y))
    elif mode == 'expanded':
        # Three-layer: three paired strokes, same 16dp outer width.
        for y in (9, 14, 19):
            painter.drawLine(QPointF(7, y), QPointF(13, y))
            painter.drawLine(QPointF(17, y), QPointF(23, y))
    else:
        painter.end()
        raise ValueError(f'Unknown view mode icon: {mode}')
    painter.end()
    return QIcon(pix)


def brand_pixmap(size=28):
    resources = Path(getattr(sys, '_MEIPASS', ROOT))
    path = resources / 'assets' / 'frb_launch.png'
    if path.is_file():
        pix = QPixmap(str(path))
        if not pix.isNull():
            return pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    return application_icon().pixmap(size, size)


class CascadeMenu(OrderDragMixin,QMenu):
    """Explicit child popups: selecting a folder never opens it automatically."""
    def __init__(self, title='', parent=None, launcher=None):
        super().__init__(title, parent)
        self.launcher = launcher or parent
        # Qt.Popup grabs mouse input: a right-click on the launcher while a
        # cascade is open merely dismisses the popup and never reaches the
        # launcher.  These are launcher-owned *tool* columns, not modal menus.
        # Keep QMenu's actions/keyboard semantics without its popup mouse grab.
        # Consequently, the launcher can close the cascade first on the same
        # right-button press and handle the context menu on button release.
        self.setWindowFlags(Qt.WindowType.Tool |
                            Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.child = None
        self.open_mode = "keyboard"; self.owner_item = None; self.owner_action = None; self.outside_since = None
        self.setup_order_drag();self.order_press=None
        self.openers = {}
        # A search belongs to one open column, including installed-app lists.
        self.filter_action = None
        self.filter_edit = None
        self.filter_count = None
        self.paste_button = None
        self._order_enabled_before_filter = False
        # Preserve the popup's original frame while local filtering hides rows.
        # Otherwise QMenu shrinks to the remaining matches on every keystroke.
        self._filter_original_minimum = None
        self.scroll_tree = None
        self._scroll_actions = []
        self._scroll_action = None
        self._scroll_original_tree_height = None
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        # QAction tooltips are disabled by default on some Qt styles.
        self.setToolTipsVisible(True)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry().width() if screen else CASCADE_MAX_WIDTH + 80
        self.setMaximumWidth(min(CASCADE_MAX_WIDTH, max(280, available - 80)))
        self.setStyleSheet('QMenu { menu-scrollable: 1; }')
        self.hover_timer = QTimer(self); self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(lambda:self.open_current("hover"))
        # A folder's first click must not let QMenu dismiss itself. Delay
        # expansion until the double-click window has passed, so double-click
        # can instead open the actual folder in Explorer.
        self.folder_click_timer = QTimer(self)
        self.folder_click_timer.setSingleShot(True)
        self.folder_click_timer.timeout.connect(self._finish_folder_single_click)
        self._folder_click_action = None
        self._folder_double_click_row = None
        self._folder_double_click_action = None
        self._bookmark_ignore_double_release = False
        self._right_context_row = None
        # A separate context QMenu must not erase the selected row in the
        # launcher-owned tool column while the popup temporarily owns focus.
        self._context_highlight_action = None
        self._transfer_data_changed_connected = False
        # Per-column wheel navigation. The cursor follows only when the user's
        # "マウスポインター自動" setting is ON; the OFF mode keeps Qt's native wheel.
        self._column_wheel_remainder = 0
        self._column_wheel_follow_pending = None
        self._column_wheel_follow_scheduled = False

    def _wheel_column_viewport(self):
        """Return the row surface of *this* column, not its parent/child."""
        if self.scroll_tree is not None:
            return self.scroll_tree.viewport()
        tree = getattr(self, 'tree', None)  # Installed-app compact column.
        return tree.viewport() if tree is not None else self

    def _wheel_column_browse(self, event):
        """Browse the column physically under the wheel; never run an item.

        The remote's own wheel pad is separate and retains its Page-root-only
        one-level preview rule. Here the user has moved the mouse *into* a
        popup column, so that specific column is the navigation target.
        """
        if (not self.isVisible()
                or not getattr(self.launcher, 'pointer_warp_enabled', True)
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return False
        surface = self._wheel_column_viewport()
        pointer = QCursor.pos()
        local = surface.mapFromGlobal(pointer)
        if not surface.rect().contains(local):
            return False
        if surface is self:
            # The per-column search editor and blank margins remain native.
            hovered = self.actionAt(local)
            if hovered is None or hovered is self.filter_action:
                return False

        angle = event.angleDelta().y()
        pixel = event.pixelDelta().y()
        if not angle and not pixel:
            return False
        # Every cascade column uses the same hybrid rule as Files:
        # native scrollbar movement first; only at the actual edge does the
        # current row move and the pointer follow. Never execute a row.
        scroll_tree = self.scroll_tree or getattr(self, 'tree', None)
        if scroll_tree is not None:
            bar = scroll_tree.verticalScrollBar()
            if (isinstance(bar.maximum(), (int, float)) and
                    isinstance(bar.minimum(), (int, float)) and
                    bar.maximum() > bar.minimum()):
                before = bar.value()
                distance = int(round(pixel if pixel else angle / 120 * 105))
                if distance:
                    bar.setValue(before - distance)
                if bar.value() != before:
                    self._column_wheel_remainder = 0
                    self._column_wheel_follow_pending = None
                    event.accept()
                    return True
                # A precise-wheel partial step away from the edge must not
                # change row selection or pointer position.
                row_direction = 1 if (angle or pixel) < 0 else -1
                if not can_follow_at_edge(before, bar.value(),
                                          bar.minimum(), bar.maximum(), row_direction):
                    event.accept()
                    return True
        self._column_wheel_remainder, steps = wheel_steps(
            self._column_wheel_remainder, angle, pixel)
        if steps:
            self.hover_timer.stop()
            self.folder_click_timer.stop()
            self._folder_click_action = None
            for _ in range(min(abs(steps), 5)):
                direction = 1 if steps > 0 else -1
                tree = getattr(self, 'tree', None)
                if tree is not None:
                    move_tree_selection(tree, direction)
                else:
                    self._move_filtered_selection(direction)
            remote_root = getattr(self.launcher, '_remote_page_menu', None)
            if self is remote_root:
                self.launcher._remote_page_wheel_expand(self)
            selected_action = (self._scroll_item_action(self.scroll_tree.currentItem())
                               if self.scroll_tree is not None else self.activeAction())
            self._schedule_column_wheel_follow(pointer, selected_action)
        event.accept()
        return True

    def _schedule_column_wheel_follow(self, original_pos, action):
        """Coalesce bursts and follow after Qt lays out/scrolls the new row."""
        self._column_wheel_follow_pending = (original_pos, action)
        if not self._column_wheel_follow_scheduled:
            self._column_wheel_follow_scheduled = True
            QTimer.singleShot(0, self._follow_column_wheel_pointer)

    def _follow_column_wheel_pointer(self):
        """Warp vertically inside the selected row, never across columns."""
        self._column_wheel_follow_scheduled = False
        pending = self._column_wheel_follow_pending
        self._column_wheel_follow_pending = None
        if (pending is None or not self.isVisible()
                or not getattr(self.launcher, 'pointer_warp_enabled', True)
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        original_pos, action = pending
        if (action is None or QCursor.pos() != original_pos):
            return
        if self.scroll_tree is not None:
            current_item = self.scroll_tree.currentItem()
            if current_item is None or self._scroll_item_action(current_item) is not action:
                return
        elif action is not self.activeAction():
            return  # The user moved the mouse, or the selection changed.
        surface = self._wheel_column_viewport()
        local = surface.mapFromGlobal(original_pos)
        if not surface.rect().contains(local):
            return  # Pointer moved to a different column / surface.
        if self.scroll_tree is not None:
            item = self.scroll_tree.currentItem()
            if item is None or self._scroll_item_action(item) is not action:
                return
            bounds = self.scroll_tree.visualItemRect(item)
        elif getattr(self, 'tree', None) is not None:
            item = self.tree.currentItem()
            if item is None:
                return
            bounds = self.tree.visualItemRect(item)
        else:
            bounds = self.actionGeometry(action)
        target = cursor_target((surface.width(), surface.height()),
                               (bounds.left(), bounds.top(), bounds.width(), bounds.height()),
                               local.x())
        if target is None:
            return
        destination = surface.mapToGlobal(QPoint(*target))
        if destination != original_pos:
            QCursor.setPos(destination)

    def wheelEvent(self, event):
        if not self._wheel_column_browse(event):
            super().wheelEvent(event)

    @staticmethod
    def _filesystem_row_path(row):
        if not isinstance(row, dict) or not row.get('_file'):
            return None
        return row['_file']

    def _transfer_state(self, row):
        path = self._filesystem_row_path(row)
        if path is None or self.launcher is None:
            return ''
        mime = QApplication.clipboard().mimeData()
        cut_paths = clipboard_sources(mime) if is_cut_clipboard(mime) else []
        # Paste feedback belongs only to this open folder column. A fresh
        # column never inherits the former column's teal highlight.
        pasted = getattr(self, '_pasted_feedback_paths', ())
        return transfer_state(path, cut_paths=cut_paths, pasted_paths=pasted)

    @staticmethod
    def _subdued_icon(source):
        image = source.pixmap(22, 22)
        if image.isNull():
            return source
        pix = QPixmap(image.size())
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setOpacity(0.38)
        painter.drawPixmap(0, 0, image)
        painter.end()
        return QIcon(pix)

    def _refresh_transfer_visuals(self):
        """Update cut/copy feedback without closing the folder menu."""
        actions = self._scroll_actions if self.scroll_tree is not None else self.actions()
        for action in actions:
            row = action.data()
            if not isinstance(row, dict):
                continue
            state = self._transfer_state(row)
            old = action.property('launch_transfer_state') or ''
            if old != state:
                if old == 'cut' and action.property('launch_original_icon') is not None:
                    action.setIcon(action.property('launch_original_icon'))
                if state == 'cut':
                    action.setProperty('launch_original_icon', action.icon())
                    action.setIcon(self._subdued_icon(action.icon()))
                action.setProperty('launch_transfer_state', state)
        if self.scroll_tree is not None:
            for index in range(self.scroll_tree.topLevelItemCount()):
                item = self.scroll_tree.topLevelItem(index)
                action = self._scroll_item_action(item)
                if action is None:
                    continue
                state = action.property('launch_transfer_state') or ''
                item.setIcon(0, action.icon())
                item.setBackground(0, QBrush(QColor('#d6f1e8') if state == 'pasted'
                                              else QColor(Qt.GlobalColor.transparent)))
                item.setForeground(0, QBrush(QColor('#9ca8af') if state == 'cut'
                                              else QColor('#173c38') if state == 'pasted'
                                              else QColor('#e5ebf3') if getattr(self.launcher, 'color_theme', 'dark') != 'light'
                                              else QColor('#26384a')))
            self.scroll_tree.viewport().update()
        self.update()

    def _on_clipboard_change(self):
        # A new copy/cut (including one in Explorer) supersedes the previous
        # paste result. The clipboard itself is left untouched.
        self._pasted_feedback_paths = ()
        self._update_paste_button()
        self._refresh_transfer_visuals()

    def handle_file_shortcut(self, key, modifiers):
        """File copy/cut/paste while a folder column, not its editor, owns focus."""
        if isinstance(self, AppCascadeMenu) or not (modifiers & Qt.KeyboardModifier.ControlModifier):
            return False
        if self.filter_edit is not None and self.filter_edit.hasFocus():
            # Native QLineEdit Ctrl+C/V/X must never be stolen.
            return False
        if key in (Qt.Key.Key_C, Qt.Key.Key_V):
            action = self.activeAction()
            row = action.data() if action is not None else None
            origin, _ = resolve_context_target(row, getattr(self.launcher, 'authored_items', ()))
            if origin == 'studio' and (key == Qt.Key.Key_C or self.launcher._launch_copy_snapshot()):
                canonical = authored_cascade_row(row, self.launcher.authored_items)
                finish_selection(selection_root(self), lambda: self.launcher.launch_json_clipboard_shortcut(
                    key, canonical['page_id'], canonical['item_id']))
                return True
        if key == Qt.Key.Key_V:
            if self._folder_container_row() is None:
                return False
            mime = QApplication.clipboard().mimeData()
            if clipboard_sources(mime) or is_virtual_file_clipboard(mime):
                finish_selection(selection_root(self),
                    lambda: self.launcher.paste_into_directory(self))
            return True
        if key not in (Qt.Key.Key_C, Qt.Key.Key_X):
            return False
        action = self.activeAction()
        row = action.data() if action is not None else None
        path = self._filesystem_row_path(row)
        if not path:
            return False
        kind = 'folder' if Path(path).is_dir() else 'file'
        finish_selection(selection_root(self), lambda: self.launcher.perform_filesystem_context_action(
            'cut' if key == Qt.Key.Key_X else 'copy', path, kind))
        return True

    def _authored_context_row(self, row):
        # One menu can contain Studio-authored rows, physical files, and
        # virtual application/bookmark rows. Return only actionable targets.
        authored = getattr(self.launcher, 'authored_items', [])
        kind, _ = resolve_context_target(row, authored)
        if kind == 'studio':
            return authored_cascade_row(row, authored)
        if kind in ('file', 'folder'):
            return row
        return None

    def _right_click_row(self, event, source=None):
        """Resolve the item from the receiving menu/widget, never from the cursor."""
        if source is None or source is self:
            action = self.actionAt(event.position().toPoint())
            row = action.data() if action is not None else None
            if row is not None:
                # Right-clicking a previously unselected row must visibly
                # select *that* row, not leave the old keyboard row highlighted.
                setter = getattr(self, 'setActiveAction', None)
                if callable(setter):
                    setter(action)
        elif self.scroll_tree is not None and source is self.scroll_tree.viewport():
            item = self.scroll_tree.itemAt(event.position().toPoint())
            action = self._scroll_item_action(item)
            row = action.data() if action is not None else None
            if row is not None and hasattr(self.scroll_tree, 'setCurrentItem'):
                self.scroll_tree.setCurrentItem(item)
        elif (getattr(self, 'tree', None) is not None
              and source is self.tree.viewport()):
            item = self.tree.itemAt(event.position().toPoint())
            row = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
            if row is not None and hasattr(self.tree, 'setCurrentItem'):
                self.tree.setCurrentItem(item)
        else:
            return None
        return self._authored_context_row(row)

    def _handle_right_click_properties(self, event, source=None):
        """Right mouse up on a contextual row opens its origin-specific menu.

        Defer popup creation until Qt has dispatched mouse release. Preserve
        the cascade tool column while the context menu is visible.
        """
        kind = event.type()
        if kind not in (QEvent.Type.MouseButtonPress,
                        QEvent.Type.MouseButtonRelease,
                        QEvent.Type.MouseButtonDblClick):
            return False
        if event.button() != Qt.MouseButton.RightButton:
            return False
        if kind == QEvent.Type.MouseButtonPress:
            self.hover_timer.stop()
            self._right_context_row = self._right_click_row(event, source)
            if self._right_context_row is not None:
                # A QMenu QAction does not retain ::item:selected when a
                # second popup takes focus; pin the hit during that popup.
                if source is None or source is self:
                    hit_test = getattr(self, 'actionAt', None)
                    if callable(hit_test) and hasattr(event, 'position'):
                        self._context_highlight_action = hit_test(event.position().toPoint())
                refresh = getattr(self, 'update', None)
                if callable(refresh):
                    refresh()
        elif kind == QEvent.Type.MouseButtonRelease:
            row = self._right_click_row(event, source)
            pressed = self._right_context_row
            self._right_context_row = None
            if (row is not None and pressed is not None
                    and row.get('item_id') == pressed.get('item_id')):
                pos = event.globalPosition().toPoint()
                QTimer.singleShot(0, lambda r=row, p=pos: self._open_context_properties(r, p))
        else:
            self._right_context_row = None
        event.accept()
        return True

    def _open_context_properties(self, row, pos):
        if self.launcher is None or not self.launcher.isVisible():
            return
        # Unlike a right-click on the main launcher, a right-click *inside*
        # the cascade must preserve its column and highlighted row.  Closing
        # the cascade here made only a detached Properties popup visible.
        # Parent the context menu to the source tool-window so it stacks above
        # the column; the origin resolver selects Studio or the OS actions.
        shown = self.launcher.show_launch_context_menu(pos, row, context_parent=self)
        context = getattr(self.launcher, '_launch_context_menu', None)
        clear = getattr(self, '_clear_context_highlight', None)
        if shown and context is not None and callable(clear):
            context.aboutToHide.connect(clear)
        elif callable(clear):
            clear()

    def _clear_context_highlight(self):
        action = self._context_highlight_action
        self._context_highlight_action = None
        if self.isVisible() and action is not None and action in self.actions():
            self.setActiveAction(action)
        self.update()

    @staticmethod
    def _consume_unused_right_click(event):
        """Keep right-clicks on generated/utility rows from dismissing menus.

        Editable authored rows are handled by _handle_right_click_properties
        first. This fallback swallows Qt native menu events and clicks on
        runtime-only items without affecting left-button actions.
        """
        if event.type() == QEvent.Type.ContextMenu:
            event.accept()
            return True
        if event.type() in (QEvent.Type.MouseButtonPress,
                            QEvent.Type.MouseButtonRelease,
                            QEvent.Type.MouseButtonDblClick):
            if event.button() == Qt.MouseButton.RightButton:
                event.accept()
                return True
        return False

    def event(self, event):
        # QMenu may close on a right-button press *or* release, even when no
        # context menu is configured.  Filter before QMenu.event dispatches it.
        if self._handle_right_click_properties(event, self):
            return True
        if self._consume_unused_right_click(event):
            return True
        return super().event(event)

    def select_first(self):
        if self.scroll_tree is not None:
            if self.scroll_tree.topLevelItemCount():
                item = next((self.scroll_tree.topLevelItem(i) for i in range(self.scroll_tree.topLevelItemCount())
                             if not self.scroll_tree.topLevelItem(i).isHidden()), None)
                self.scroll_tree.setCurrentItem(item)
            return
        first = next((a for a in self.actions()
                      if a.isVisible() and a.isEnabled() and isinstance(a.data(), dict)), None)
        self.setActiveAction(first)

    def _scroll_item_action(self, item):
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None

    def activeAction(self):
        if self.scroll_tree is not None:
            return self._scroll_item_action(self.scroll_tree.currentItem())
        return super().activeAction()

    def setActiveAction(self, action):
        if self.scroll_tree is not None:
            for index in range(self.scroll_tree.topLevelItemCount()):
                item = self.scroll_tree.topLevelItem(index)
                if self._scroll_item_action(item) is action:
                    self.scroll_tree.setCurrentItem(item)
                    return
            return
        super().setActiveAction(action)

    def actionAt(self, point):
        if self.scroll_tree is not None:
            viewport = self.scroll_tree.viewport()
            item = self.scroll_tree.itemAt(viewport.mapFrom(self, point))
            return self._scroll_item_action(item)
        return super().actionAt(point)

    def actionGeometry(self, action):
        if self.scroll_tree is not None:
            for index in range(self.scroll_tree.topLevelItemCount()):
                item = self.scroll_tree.topLevelItem(index)
                if self._scroll_item_action(item) is action:
                    rect = self.scroll_tree.visualItemRect(item)
                    return QRect(self.scroll_tree.viewport().mapTo(self, rect.topLeft()), rect.size())
        return super().actionGeometry(action)

    @staticmethod
    def _folder_row(action):
        row = action.data() if action is not None else None
        return row if isinstance(row, dict) and row.get('item_kind') == 'directory' else None

    def _double_folder_mode(self):
        # Remote Page cascades are navigation menus, not a file-manager view.
        # Even when the user chose double-click for Files, a Remote category
        # must expand on hover or one click (also in every nested column).
        return (not getattr(self, 'remote_page_navigation', False)
                and not getattr(self, 'compact_files_cascade', False)
                and not getattr(self, 'remote_folder_navigation', False)
                and not getattr(self, 'remote_context_root', False)
                and getattr(self.launcher, 'folder_open_mode', 'single') == 'double'
                and not getattr(self, 'bookmark_navigation', False))

    def _manual_bookmark_mode(self):
        return (not getattr(self, 'remote_page_navigation', False)
                and getattr(self, 'bookmark_navigation', False)
                and getattr(self.launcher, 'folder_open_mode', 'single') == 'double')

    def _navigable_folder_action(self, action):
        row = action.data() if action is not None else None
        return (action in self.openers and isinstance(row, dict)
                and row.get('item_kind') in ('directory', 'category'))

    def _folder_container_row(self):
        row = getattr(self, 'order_context', None)
        return row if isinstance(row, dict) and row.get('item_kind') == 'directory' else None

    def _queue_folder_single_click(self, action):
        self.hover_timer.stop()
        self._folder_click_action = action
        self.setActiveAction(action)
        # QMenu closes on a normal QAction mouse release; bypassing that
        # release and waiting for the double-click interval keeps the popup
        # alive for the second click.
        interval = QApplication.instance().doubleClickInterval()
        self.folder_click_timer.start(max(1, interval + 15))

    def _finish_folder_single_click(self):
        action = self._folder_click_action
        self._folder_click_action = None
        if action is None or not self.isVisible() or action not in self.openers:
            return
        if self.child and self.child.isVisible() and self.child.owner_action is action:
            # A hover expansion already opened this folder.
            self.child.open_mode = 'keyboard'
            self.child.outside_since = None
            return
        self.openers[action]('keyboard')

    def _open_folder_after_release(self):
        row = self._folder_double_click_row
        self._folder_double_click_row = None
        if row is not None:
            # The second mouse-up must reach Windows before a new Explorer
            # window is created (same foreground handoff rule as the launcher).
            QTimer.singleShot(0, lambda r=row: self.launcher.run_menu_item(r))

    def _scroll_activate(self, item):
        action = self._scroll_item_action(item)
        if action is None or not action.isEnabled():
            return
        if self._double_folder_mode() and self._navigable_folder_action(action):
            self.setActiveAction(action)  # Single click only selects.
        elif self._manual_bookmark_mode() and action in self.openers:
            self.openers[action]('keyboard')  # Bookmark: first click, no hover.
        elif self._folder_row(action) is not None:
            self._queue_folder_single_click(action)
        elif action in self.openers:
            self.openers[action]('keyboard')
        else:
            action.trigger()

    def _scroll_double_clicked(self, item, column):
        if self._manual_bookmark_mode():
            return  # A second click must not run a bookmark folder as a file.
        action = self._scroll_item_action(item)
        if self._double_folder_mode() and self._navigable_folder_action(action):
            self.folder_click_timer.stop()
            self._folder_click_action = None
            self.openers[action]('keyboard')
            return
        row = self._folder_row(action)
        if row is None:
            return
        self.folder_click_timer.stop()
        self._folder_click_action = None
        self._folder_double_click_row = row

    def _scroll_hover(self, item):
        if getattr(self, '_inline_rename_editor', None) is not None:
            # Moving over the input must not select a different row/open a child.
            self.hover_timer.stop()
            return
        if item is None:
            self.hover_timer.stop()
            return
        action = self._scroll_item_action(item)
        if action is self.activeAction():
            # The first row is selected when a popup appears, before the
            # pointer arrives.  Remote Page must still open it on hover.
            if (not (getattr(self, 'remote_page_navigation', False)
                      or getattr(self, 'remote_folder_navigation', False)
                      or getattr(self, 'remote_context_root', False)
                      or getattr(self, 'compact_files_cascade', False))
                    or action not in self.openers
                    or (self.child is not None and self.child.isVisible()
                        and self.child.owner_action is action)
                    or self.hover_timer.isActive()):
                return
        else:
            self.scroll_tree.setCurrentItem(item)
        # Do not immediately close a hover child when the pointer crosses a
        # neighbouring row on its way to the child column.  If the pointer
        # *settles* on another row, open_current replaces the child after the
        # ordinary hover delay; otherwise the existing child stays reachable.
        self.hover_timer.stop()
        if (action in self.openers and not self._manual_bookmark_mode()
                and not (self._double_folder_mode() and self._navigable_folder_action(action))):
            self.hover_timer.start(int(self.launcher.data.get('launch_hover_delay_ms', 250)))

    def _enable_scroll_tree(self, height):
        """Use a genuine Qt item-view scrollbar for oversized popup columns.

        QMenu's native scroll arrows are platform/style-dependent and can leave
        bottom actions below the Windows taskbar.  Only oversized columns use
        this alternative; compact menus remain the original QMenu entirely.
        """
        if self.scroll_tree is not None:
            return
        # The always-visible search bar is a separate QWidgetAction, not a
        # selectable row.  Keep it above the scrolling result list.
        original = [action for action in self.actions()
                    if action is not self.filter_action]
        if len(original) < 2:
            return
        original_width = max(self.sizeHint().width(), self.minimumWidth())
        self._scroll_actions = original
        for action in original:
            self.removeAction(action)  # Keep QAction objects and callbacks alive.
        tree = ExternalFileDragTree(
            self, row_resolver=lambda item: (
                self._scroll_item_action(item).data()
                if self._scroll_item_action(item) is not None else None))
        tree.setObjectName('cascadeScrollView')
        tree.setColumnCount(1)
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(False)
        tree.setMouseTracking(True)
        tree.setUniformRowHeights(True)
        tree.setIndentation(0)
        tree.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        tree.verticalScrollBar().setSingleStep(34)
        tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tree.setStyleSheet("""
            QTreeWidget#cascadeScrollView { background:#202b39; color:#e5ebf3;
                border:0; outline:0; padding:0; font-family:'Yu Gothic UI'; font-size:13px; }
            QTreeWidget#cascadeScrollView::item { height:32px; padding:0 6px; }
            QTreeWidget#cascadeScrollView::item:selected { background:#304d70; color:white; }
            QTreeWidget#cascadeScrollView::item:selected:!active { background:#304d70; color:white; }
            QTreeWidget#cascadeScrollView::item:hover { background:#34475d; }
        """)
        apply_scrollbar_theme(tree, '#202b39')
        for action in original:
            if action.isSeparator():
                continue
            item = QTreeWidgetItem([action.text()])
            item.setData(0, Qt.ItemDataRole.UserRole, action)
            item.setIcon(0, action.icon())
            item.setToolTip(0, action.toolTip() or action.text())
            if not action.isEnabled():
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            tree.addTopLevelItem(item)
        filter_height = (self.filter_action.defaultWidget().sizeHint().height()
                         if self.filter_action is not None else 0)
        tree.setFixedSize(max(200, min(self.maximumWidth() - 12, original_width)),
                          max(90, height - 22 - filter_height))
        tree.installEventFilter(self)
        tree.viewport().installEventFilter(self)
        tree.itemClicked.connect(self._scroll_activate)
        # itemActivated also fires on a mouse double-click, prematurely
        # expanding the submenu instead of launching the directory.
        tree.itemDoubleClicked.connect(self._scroll_double_clicked)
        tree.itemEntered.connect(self._scroll_hover)
        widget_action = QWidgetAction(self)
        widget_action.setDefaultWidget(tree)
        self.addAction(widget_action)
        self.scroll_tree = tree
        self._refresh_transfer_visuals()
        if self.launcher is not None and hasattr(self.launcher, 'style_cascade_menu'):
            self.launcher.style_cascade_menu(self)
        self._scroll_action = widget_action
        # Scrolling is a display adaptation, not a reordering operation.
        self.order_enabled = False

    def popup(self, pos, at=None):
        if not isinstance(self, AppCascadeMenu) and not self._transfer_data_changed_connected:
            QApplication.clipboard().dataChanged.connect(self._on_clipboard_change)
            self._transfer_data_changed_connected = True
        # All popup columns, including the installed-app catalog, share the
        # same full-height local search bar before their first paint/focus.
        if not getattr(self, 'remote_context_root', False):
            self._ensure_local_filter()
        if self.launcher is not None and hasattr(self.launcher, 'style_cascade_menu'):
            self.launcher.style_cascade_menu(self)
        screen = QApplication.screenAt(pos) or self.screen() or QApplication.primaryScreen()
        if screen is None:
            return super().popup(pos, at)
        rect = screen.availableGeometry()  # Excludes the Windows taskbar.
        popup_bounds = getattr(self, 'remote_popup_bounds', None)
        # Remote requests may extend below the monitor; always keep the real
        # usable screen (including taskbar exclusion) as the hard boundary.
        bound_top = popup_bounds[0] if popup_bounds is not None else rect.top()
        bound_bottom = popup_bounds[1] if popup_bounds is not None else (rect.bottom() + 1)
        bound_top = max(rect.top(), bound_top)
        bound_bottom = max(bound_top + 1, min(rect.bottom() + 1, bound_bottom))
        raw_height = self.sizeHint().height()
        # Some Qt styles pre-clamp QMenu.sizeHint() to a screen height even
        # though actions beyond that height cannot be reached reliably.
        # Count rows as well as checking Qt's own reported size.
        row_count = sum(1 for action in self.actions() if not action.isSeparator())
        estimated_height = row_count * max(32, self.fontMetrics().height() + 18) + 12
        requested_height = max(raw_height, estimated_height) if not isinstance(self, AppCascadeMenu) else raw_height
        placement = place_popup(pos.x(), pos.y(), max(self.sizeHint().width(), self.minimumWidth()), requested_height,
                                rect.left(), bound_top, rect.right()+1, bound_bottom)
        if placement.scroll and self.scroll_tree is None and not isinstance(self, AppCascadeMenu):
            self._enable_scroll_tree(placement.height)
            placement = place_popup(pos.x(), pos.y(), max(self.sizeHint().width(), self.minimumWidth()),
                                    self.sizeHint().height(), rect.left(), bound_top,
                                    rect.right()+1, bound_bottom)
        target = QPoint(placement.x, placement.y)
        self._refresh_transfer_visuals()
        return super().popup(target, at)

    def setFocus(self, reason=Qt.FocusReason.OtherFocusReason):
        if getattr(self, 'scroll_tree', None) is not None:
            self.scroll_tree.setFocus(reason)
        else:
            super().setFocus(reason)

    def _ensure_local_filter(self):
        """Install a permanently visible search bar for a folder/menu column."""
        if self.filter_action is not None:
            return
        # Lock the *minimum* frame size before QWidgetAction is inserted and
        # rows are hidden. Keep the result area visually stable (including 0
        # matches), without interfering with Qt's screen-height/scroll handling.
        self._filter_original_minimum = (self.minimumWidth(), self.minimumHeight())
        if self.isVisible():
            self.setMinimumSize(max(self.minimumWidth(), self.width()),
                                max(self.minimumHeight(), self.height()))
        container = QWidget(self)
        container.setObjectName('columnFilterBar')
        container.setStyleSheet("""
            QWidget#columnFilterBar { background: #26384a; border-radius: 5px; }
            QLineEdit { background: #111e2b; color: #e8f1fc; border: 1px solid #6995cb;
                        border-radius: 5px; padding: 5px 7px; font-size: 13px; }
            QLineEdit:focus { border-color: #85bbff; }
            QLabel { background: transparent; color: #9fb9d5; font-size: 11px; }
        """)
        # The Remote Browser bookmark root has one extra control directly
        # below search.  It is INSIDE the filter QWidgetAction, so long menus
        # keep both controls above their scrollable result tree.
        bookmark_root = getattr(self, 'remote_browser_bookmark_roots', False)
        layout = QVBoxLayout(container) if bookmark_root else QHBoxLayout(container)
        layout.setContentsMargins(7, 5, 7, 5)
        layout.setSpacing(5)
        search_row = QHBoxLayout() if bookmark_root else layout
        if bookmark_root:
            # The empty match counter still occupies two layout gaps before
            # the editor. Tighten only this row: move the editor's left edge
            # ~8px left while retaining the right-edge alignment with the
            # New tab / Current tab buttons and the centered 22px icon.
            search_row.setSpacing(1)
        if bookmark_root:
            # A proper magnifier rather than the tiny platform-font '⌕'.
            # Draw at 3x for crisp Windows / high-DPI rendering, then center
            # its 20px canvas in the 22px-wide whitespace left of the editor.
            icon_canvas = QPixmap(60, 60)
            icon_canvas.setDevicePixelRatio(3)
            icon_canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(icon_canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            color = '#648071' if theme_family(getattr(self.launcher, 'color_theme', 'light')) == 'light' else '#9fb9d5'
            outline = QPen(QColor(color), 1.6)
            outline.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(outline)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(2.8, 2.8, 10.5, 10.5))
            painter.drawLine(QPointF(12.2, 12.2), QPointF(17.3, 17.3))
            painter.end()
            glyph = QLabel(container)
            glyph.setPixmap(icon_canvas)
            glyph.setFixedSize(22, 30)
            glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        else:
            glyph = QLabel('⌕', container)
        search_row.addWidget(glyph)
        self.filter_edit = QLineEdit(container)
        self.filter_edit.setPlaceholderText('この列から探す…')
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setMinimumWidth(180)
        self.filter_edit.installEventFilter(self)
        # Opt-in trace: this working IME field is the control sample.
        if os.environ.get("FRB_SLASH_IME_TRACE") == "1":
            from slash_ime_trace import watch_ime_menu
            watch_ime_menu(self, self.filter_edit, "cascade")
        self._filter_ime_composing = False
        search_row.addWidget(self.filter_edit, 1)
        # This button belongs ONLY to actual filesystem directories, never
        # Studio categories, bookmarks, apps or global search columns.
        if (self._folder_container_row() is not None
                and not getattr(self, 'remote_folder_navigation', False)):
            self.paste_button = QPushButton('貼り付け', container)
            self.paste_button.setObjectName('directoryPasteButton')
            self.paste_button.setToolTip('コピー／切り取りした項目を選択したフォルダーへ貼り付け')
            self.paste_button.setIcon(self._clipboard_paste_icon())
            self.paste_button.setIconSize(QSize(17, 17))
            self.paste_button.setFixedHeight(29)
            # Click must not strand keyboard focus on a tiny toolbar button:
            # Esc and clipboard keys should continue to reach the folder menu.
            self.paste_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.paste_button.setStyleSheet('''
                QPushButton#directoryPasteButton { background:#eaf5ff; color:#244964;
                    border:1px solid #89afcf; border-radius:5px; padding:2px 5px; font-size:11px; }
                QPushButton#directoryPasteButton:hover { background:#cee8ff; }
                QPushButton#directoryPasteButton:disabled { color:#879cab;
                    background:#eaf5ff; border-color:#89afcf; }
            ''')
            self.paste_button.clicked.connect(lambda checked=False: finish_selection(
                selection_root(self), lambda: self.launcher.paste_into_directory(self)))
            self._update_paste_button()
            search_row.addWidget(self.paste_button)
        self.filter_count = QLabel('', container)
        if bookmark_root:
            # The match counter used to sit AFTER the search edit. Even when
            # empty, Qt reserves two layout spacings on that side, leaving the
            # edit's right edge ~10px short of the tab-choice buttons below.
            # Place it before the edit instead: both right edges now share
            # the container's exact same right margin, with counts retained.
            search_row.insertWidget(1, self.filter_count)
        else:
            search_row.addWidget(self.filter_count)
        if bookmark_root:
            layout.addLayout(search_row)
        # External browsers own their tab selection; keep the bookmark search
        # and do not offer controls that cannot affect the external browser.
        if bookmark_root and getattr(self.launcher, 'webview_settings', {}).get('mode', 'embedded') == 'embedded':
            # Use full-width segmented choices instead of native radio dots.
            # On Windows the radio indicator was clipped/indistinct in this
            # ~230px popup, making the selected destination impossible to see.
            target_row = QHBoxLayout()
            target_row.setContentsMargins(0, 0, 0, 0)
            target_row.setSpacing(4)
            self.remote_bookmark_new_tab_button = QPushButton('新規タブ', container)
            self.remote_bookmark_current_tab_button = QPushButton('カレントタブ', container)
            for button in (self.remote_bookmark_new_tab_button,
                           self.remote_bookmark_current_tab_button):
                button.setObjectName('remoteBookmarkTabChoice')
                button.setCheckable(True)
                button.setFixedHeight(28)
                button.setMinimumWidth(0)
                button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                # Mouse selection must not steal the cascade's keyboard focus.
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.remote_bookmark_new_tab_button.clicked.connect(
                lambda _checked=False: self._select_remote_bookmark_tab(True))
            self.remote_bookmark_current_tab_button.clicked.connect(
                lambda _checked=False: self._select_remote_bookmark_tab(False))
            target_row.addWidget(self.remote_bookmark_new_tab_button, 1)
            target_row.addWidget(self.remote_bookmark_current_tab_button, 1)
            layout.addLayout(target_row)
            self._select_remote_bookmark_tab(True)  # Each opening defaults to new tab.
        action = QWidgetAction(self)
        action.setDefaultWidget(container)
        self.filter_action = action
        if self.launcher is not None and hasattr(self.launcher, 'style_cascade_menu'):
            self.launcher.style_cascade_menu(self)
        before = self.actions()[0] if self.actions() else None
        if before is not None:
            self.insertAction(before, action)
        else:
            self.addAction(action)
        if self.scroll_tree is not None:
            self._scroll_original_tree_height = self.scroll_tree.height()
            self.scroll_tree.setFixedHeight(max(120, self.scroll_tree.height() - 48))
        self._order_enabled_before_filter = self.order_enabled
        # An empty, visible search field must not disable normal row dragging.
        self.filter_edit.textChanged.connect(self._apply_local_filter)
        # popup/showEvent transfers the actual keyboard focus after display.

    def _select_remote_bookmark_tab(self, new_tab):
        """Make the chosen URL destination unmistakable in the compact menu."""
        self.remote_bookmark_new_tab = bool(new_tab)
        light = theme_family(getattr(self.launcher, 'color_theme', 'light')) == 'light'
        selected_bg = '#d6e7f8' if light else '#345d7a'
        selected_border = '#548fc8' if light else '#83bce4'
        selected_fg = '#173e60' if light else '#f1f8ff'
        idle_bg = '#f8fcfa' if light else '#263a35'
        idle_border = '#b6cfc1' if light else '#537468'
        idle_fg = '#3d6253' if light else '#b7cec3'
        for button, label, chosen in (
                (self.remote_bookmark_new_tab_button, '新規タブ', bool(new_tab)),
                (self.remote_bookmark_current_tab_button, 'カレントタブ', not new_tab)):
            button.setChecked(chosen)
            button.setText(('✓ ' if chosen else '') + label)
            button.setToolTip(('選択中：' if chosen else '切り替える：') + label)
            button.setStyleSheet(
                'QPushButton#remoteBookmarkTabChoice {'
                f'background:{selected_bg if chosen else idle_bg};'
                f'border:1px solid {selected_border if chosen else idle_border};'
                f'color:{selected_fg if chosen else idle_fg};'
                f'font-weight:{"bold" if chosen else "normal"};'
                'border-radius:6px;padding:1px 2px;font-size:12px;}'
                'QPushButton#remoteBookmarkTabChoice:hover {'
                f'border-color:{selected_border};}}')

    @staticmethod
    def _clipboard_paste_icon():
        # Tiny Explorer-like outlined clipboard; drawn locally, no font/icon
        # theme or Windows resource dependency (works in PyInstaller too).
        pix = QPixmap(24, 24)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#427ab1'), 1.5))
        painter.setBrush(QColor('#ffffff'))
        painter.drawRoundedRect(5, 5, 15, 17, 2, 2)
        painter.setBrush(QColor('#d4e7fb'))
        painter.drawRoundedRect(9, 2, 7, 5, 1, 1)
        painter.drawLine(8, 11, 17, 11)
        painter.drawLine(8, 15, 17, 15)
        painter.end()
        return QIcon(pix)

    def _update_paste_button(self):
        """An empty clipboard must not reserve space or advertise Paste."""
        button = self.paste_button
        if button is not None:
            mime = QApplication.clipboard().mimeData()
            available = bool(clipboard_sources(mime)) or is_virtual_file_clipboard(mime)
            button.setVisible(available)
            button.setEnabled(available)

    def _focus_initial_filter(self):
        """Start in the same keyboard mode that Tab selects from the search bar.

        The search bar stays visible, but the menu (or its scrollable item tree)
        owns initial keyboard focus.  Thus Right expands the highlighted row,
        while ordinary text and Japanese IME events still reach the column's
        search bar through keyPressEvent/inputMethodEvent.  Clicking the bar
        explicitly returns focus to QLineEdit for normal caret navigation.
        """
        editor = self.filter_edit
        if editor is None or not self.isVisible():
            return
        self.activateWindow()
        # Reproduce the already-working Tab-from-search focus destination.
        # CascadeMenu.setFocus() targets scroll_tree for oversized columns.
        self.setFocus(Qt.FocusReason.TabFocusReason)
        focus_target = (self.scroll_tree if self.scroll_tree is not None
                        else getattr(self, 'tree', None) or self)

        def initialize_once():
            if (self.filter_edit is not editor or not self.isVisible()
                    or not focus_target.hasFocus() or editor.text()
                    or getattr(self, '_filter_ime_composing', False)):
                return
            # Initialize the *actual* focused input window, not the unfocused
            # QLineEdit. Users remain free to switch to Japanese afterwards.
            initialize_halfwidth_english(int(focus_target.winId()))

        # Run once after native focus settles; never reset the IME per keystroke.
        QTimer.singleShot(0, initialize_once)

    def _restore_local_rows(self):
        """An empty query restores rows, but never removes the search bar."""
        if self.scroll_tree is not None:
            for index in range(self.scroll_tree.topLevelItemCount()):
                self.scroll_tree.topLevelItem(index).setHidden(False)
        else:
            for action in self.actions():
                if action is not self.filter_action:
                    action.setVisible(True)
        if self.filter_count is not None:
            self.filter_count.setText('')
        self.order_enabled = self._order_enabled_before_filter
        self.select_first()

    def _apply_local_filter(self, query):
        if not query:
            self._restore_local_rows()
            return
        # Only real search input promotes hover mode to keyboard mode and
        # disables drag-to-reorder for a filtered (possibly incomplete) list.
        ancestor = self
        while isinstance(ancestor, CascadeMenu):
            ancestor.open_mode = 'keyboard'
            ancestor.outside_since = None
            ancestor = ancestor.parentWidget()
        self.order_enabled = False
        shown = 0
        total = 0
        self.hover_timer.stop()
        if self.child:
            self.child.close()
        if self.scroll_tree is not None:
            total = self.scroll_tree.topLevelItemCount()
            for index in range(total):
                item = self.scroll_tree.topLevelItem(index)
                action = self._scroll_item_action(item)
                matches = isinstance(action.data(), dict) and column_filter_match(action.data(), query)
                item.setHidden(not matches)
                shown += bool(matches)
            if self.filter_count is not None:
                self.filter_count.setText(f'{shown}/{total}')
            self.select_first()
            return
        for action in self.actions():
            if action is self.filter_action:
                continue
            row = action.data()
            if isinstance(row, dict):
                total += 1
                visible = column_filter_match(row, query)
                shown += visible
                action.setVisible(visible)
            else:
                # Separators and utilities (e.g. 'open this folder') are not results.
                action.setVisible(False)
        if self.filter_count is not None:
            self.filter_count.setText(f'{shown}/{total}')
        self.select_first()

    def clear_local_filter(self):
        """Fully restore the original menu, including ordering and keyboard focus."""
        action = self.filter_action
        if action is None:
            return
        self.hover_timer.stop()
        # Release the temporary frame lock before returning the full list.
        # Never leave a fixed minimum on a reusable menu after Escape.
        if self._filter_original_minimum is not None:
            self.setMinimumSize(*self._filter_original_minimum)
            self._filter_original_minimum = None
        if self.scroll_tree is not None:
            for index in range(self.scroll_tree.topLevelItemCount()):
                self.scroll_tree.topLevelItem(index).setHidden(False)
            if self._scroll_original_tree_height is not None:
                self.scroll_tree.setFixedHeight(self._scroll_original_tree_height)
                self._scroll_original_tree_height = None
        for candidate in self.actions():
            if candidate is not action:
                candidate.setVisible(True)
        self.removeAction(action)
        action.deleteLater()
        self.filter_action = None
        self.filter_edit = None
        self.filter_count = None
        self.paste_button = None
        self._filter_ime_composing = False
        self.order_enabled = self._order_enabled_before_filter
        self.select_first()
        if self.isVisible():
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def _move_filtered_selection(self, increment):
        if self.scroll_tree is not None:
            move_tree_selection(self.scroll_tree, increment,
                                usable=lambda item: not item.isHidden()
                                and not item.isDisabled()
                                and self._scroll_item_action(item) is not None
                                and self._scroll_item_action(item).isEnabled())
            return
        matches = [a for a in self.actions()
                   if a is not self.filter_action and a.isVisible()
                   and a.isEnabled() and isinstance(a.data(), dict)]
        if not matches:
            self.setActiveAction(None)
            return
        current = self.activeAction()
        self.setActiveAction(next_wrapped(matches, current, increment))

    def eventFilter(self, obj, event):
        # A long folder/app list is a child widget of this QMenu.  Events
        # targeting its viewport bypass CascadeMenu.event(), so stop them
        # here too.  The small inline filter receives the same protection.
        right_click_child = (obj is getattr(self, 'filter_edit', None)
                             or (self.scroll_tree is not None and obj in (
                                 self.scroll_tree, self.scroll_tree.viewport()))
                             or (getattr(self, 'tree', None) is not None and obj in (
                                 self.tree, self.tree.viewport())))
        # Oversized cascade columns use a child QTreeWidget; its viewport
        # receives wheel events directly instead of CascadeMenu.wheelEvent.
        if (self.scroll_tree is not None
                and obj in (self.scroll_tree, self.scroll_tree.viewport())
                and event.type() == QEvent.Type.Wheel
                and self._wheel_column_browse(event)):
            return True
        if right_click_child and self._handle_right_click_properties(event, obj):
            return True
        if right_click_child and self._consume_unused_right_click(event):
            return True
        # Inline menu filters live inside a Qt popup and may bypass the main
        # window's QShortcut. F3 must still jump to the global search field.
        if (obj is getattr(self, 'filter_edit', None)
                and event.type() == QEvent.Type.KeyPress
                and event.key() == getattr(Qt.Key, 'Key_F3', None)
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            self.launcher.focus_search()
            event.accept()
            return True
        if self.scroll_tree is not None and obj is self.scroll_tree:
            if event.type() == QEvent.Type.KeyPress:
                if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                    self._move_filtered_selection(1 if event.key() == Qt.Key.Key_Down else -1)
                    event.accept()
                    return True
                if event.key() in (Qt.Key.Key_Home, Qt.Key.Key_End,
                                   Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                    return False  # Native page/home/end behavior is unchanged.
                self.keyPressEvent(event)
                return True
        if self.scroll_tree is not None and obj is self.scroll_tree.viewport():
            if (event.type() == QEvent.Type.MouseButtonDblClick
                    and event.button() == Qt.MouseButton.LeftButton
                    and self.scroll_tree.itemAt(event.position().toPoint()) is None
                    and self._folder_container_row() is not None):
                self.folder_click_timer.stop()
                self._folder_click_action = None
                self._folder_double_click_row = self._folder_container_row()
                event.accept()
                return True
            if (event.type() == QEvent.Type.MouseButtonRelease
                    and event.button() == Qt.MouseButton.LeftButton
                    and self._folder_double_click_row is not None):
                self._open_folder_after_release()
                event.accept()
                return True
            if (event.type() == QEvent.Type.MouseMove
                    and not event.buttons() & Qt.MouseButton.LeftButton):
                self._scroll_hover(self.scroll_tree.itemAt(event.position().toPoint()))
            return False
        if obj is self.filter_edit and event.type() == QEvent.Type.KeyPress:
            # A real QLineEdit must own its editing keys.  In particular,
            # Left/Right belong to caret movement and IME candidate selection,
            # not to cascade close/open.  Do not steal keys during pre-edit.
            key = event.key()
            if getattr(self, '_filter_ime_composing', False):
                return False
            if key == Qt.Key.Key_Escape:
                # First Esc clears the query; second Esc closes the column.
                self.keyPressEvent(event)
                event.accept()
                return True
            if key == Qt.Key.Key_Tab and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                # The menu still supports arrow-based folder navigation after
                # moving focus off the search editor with Tab.
                if self.scroll_tree is not None:
                    self.scroll_tree.setFocus(Qt.FocusReason.TabFocusReason)
                else:
                    super().setFocus(Qt.FocusReason.TabFocusReason)
                event.accept()
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                self._move_filtered_selection(1 if key == Qt.Key.Key_Down else -1)
                event.accept()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.keyPressEvent(event)
                event.accept()
                return True
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier and key == Qt.Key.Key_F:
                self.keyPressEvent(event)
                event.accept()
                return True
        if obj is self.filter_edit and event.type() == QEvent.Type.InputMethod:
            # Leave the actual composition to Qt's QLineEdit, including
            # Japanese pre-edit text and candidate selection.
            self._filter_ime_composing = bool(event.preeditString())
            return False
        return super().eventFilter(obj, event)

    def _visible_route_action(self):
        """The folder row that leads into the currently visible right column.

        QMenu may clear its activeAction when the mouse/focus enters a child
        Tool window. The open-child relationship, not focus, defines the route.
        """
        if not (getattr(self, 'remote_folder_navigation', False)
                or getattr(self, 'remote_context_root', False)):
            return None
        child = getattr(self, 'child', None)
        return (getattr(child, 'owner_action', None)
                if child is not None and child.isVisible() else None)

    def _refresh_route_highlight(self):
        """Pin the route in both ordinary menus and tall scrolling columns."""
        route = self._visible_route_action()
        if self.scroll_tree is not None:
            light = theme_family(getattr(self.launcher, 'color_theme', 'light')) == 'light'
            shade = QBrush(QColor('#d6e7f8' if light else '#304d70'))
            for index in range(self.scroll_tree.topLevelItemCount()):
                item = self.scroll_tree.topLevelItem(index)
                should_pin = self._scroll_item_action(item) is route
                # Preserve unrelated item styling; clear only our own marker.
                was_pinned = bool(item.data(0, Qt.ItemDataRole.UserRole + 2))
                if should_pin != was_pinned:
                    item.setBackground(0, shade if should_pin else QBrush())
                    item.setData(0, Qt.ItemDataRole.UserRole + 2, should_pin)
            self.scroll_tree.viewport().update()
        self.update()

    def _refresh_parent_route_highlight(self):
        parent = self.parentWidget()
        if isinstance(parent, CascadeMenu):
            parent._refresh_route_highlight()

    def showEvent(self, event):
        super().showEvent(event)
        self._frb_terminal_dispatched = False
        self._refresh_parent_route_highlight()
        self.select_first()
        if self.filter_edit is not None:
            # Keep the popup's frame stable as filtered QAction rows disappear.
            # The size is taken AFTER Qt's screen-placement/scroll adaptation.
            self.setMinimumSize(max(self.minimumWidth(), self.width()),
                                max(self.minimumHeight(), self.height()))
            QTimer.singleShot(0, self._focus_initial_filter)

    def hideEvent(self, event):
        self._column_wheel_follow_pending = None
        self._column_wheel_remainder = 0
        self.hover_timer.stop()
        self.folder_click_timer.stop()
        self._folder_click_action = None
        self._folder_double_click_row = None
        self._folder_double_click_action = None
        self._bookmark_ignore_double_release = False
        self._right_context_row = None
        self._context_highlight_action = None
        if self.child:self.child.close()
        super().hideEvent(event)
        self._refresh_parent_route_highlight()

    def order_surface(self):return self
    def order_rects(self):return [self.actionGeometry(a) for a in self.actions() if a.data()]
    def paintEvent(self,event):
        super().paintEvent(event)
        # Result markers deliberately differ from the currently selected row.
        # A pending cut uses Explorer-style subdued icon/text; confirmed paste
        # uses teal and a narrow left rail. Neither modifies file contents.
        if self.scroll_tree is None:
            painter = QPainter(self)
            for action in self.actions():
                state = action.property('launch_transfer_state')
                if state not in ('cut', 'pasted') or not action.isVisible():
                    continue
                rect = self.actionGeometry(action)
                if not rect.isValid():
                    continue
                if state == 'cut':
                    base = '#ffffff' if getattr(self.launcher, 'color_theme', 'dark') == 'light' else '#202b39'
                    shade = QColor(base); shade.setAlpha(156)
                    painter.fillRect(rect.adjusted(1, 1, -1, -1), shade)
                else:
                    painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(36, 177, 141, 55))
                    painter.fillRect(rect.adjusted(2, 2, -rect.width() + 6, -2), QColor('#16a57d'))
            painter.end()
        # Preserve the entire navigation route while its right-hand child is
        # visible. An ordinary QMenu drops :selected on focus transfer, even
        # though the previous column is deliberately kept on screen.
        route = self._visible_route_action()
        if route is not None and self.scroll_tree is None:
            rect = self.actionGeometry(route)
            if rect.isValid():
                light = theme_family(getattr(self.launcher, 'color_theme', 'light')) == 'light'
                painter = QPainter(self)
                # Translucent blue keeps Qt's existing icon/text/chevron legible.
                painter.fillRect(rect.adjusted(1, 1, -1, -1),
                                 QColor(76, 147, 224, 78 if light else 108))
                painter.end()
        # QAction selection in a QMenu can go inactive as soon as a second
        # context QMenu is shown.  Draw a light, non-opaque pinned highlight
        # so the user can always tell which row was right-clicked.
        action = self._context_highlight_action
        popup = getattr(self.launcher, '_launch_context_menu', None)
        if action is not None and (self._right_context_row is not None or
                                   (popup is not None and popup.isVisible())):
            rect = self.actionGeometry(action)
            if rect.isValid():
                painter = QPainter(self)
                painter.fillRect(rect.adjusted(2, 1, -2, -1), QColor(48, 77, 112, 90))
                painter.setPen(QPen(QColor('#779bc5'), 1))
                painter.drawRect(rect.adjusted(2, 1, -3, -2))
                painter.end()
        self.paint_order_line()
    def mousePressEvent(self,event):
        self.order_press=(event.position().toPoint(),self.actionAt(event.position().toPoint())) if event.button()==Qt.MouseButton.LeftButton else None
        # Clicking a result row transfers clipboard-key ownership away from
        # the inline search QLineEdit, even for short QAction-only columns.
        if (event.button() == Qt.MouseButton.LeftButton
                and self.order_press is not None
                and self.order_press[1] is not None
                and self.order_press[1] is not self.filter_action):
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            action = self.actionAt(event.position().toPoint())
            if (getattr(self, 'remote_page_navigation', False)
                    or getattr(self, 'remote_context_root', False)
                    or getattr(self, 'remote_files_roots', False)) and action in self.openers:
                # Remote Page is a one-click navigation menu. A second click
                # must not launch a directory in Explorer or dismiss the menu.
                self._bookmark_ignore_double_release = True
                event.accept()
                return
            if self._manual_bookmark_mode() and action in self.openers:
                # Bookmark folders opened on the FIRST click in double mode.
                # The second click/release must not execute in Explorer or
                # close the parent QMenu before its submenu is shown.
                self._bookmark_ignore_double_release = True
                event.accept()
                return
            if self._double_folder_mode() and self._navigable_folder_action(action):
                self.folder_click_timer.stop()
                self._folder_click_action = None
                self._folder_double_click_action = action
                event.accept()
                return
            row = self._folder_row(action)
            if action is None:
                # Double-clicking unused space within a real folder popup
                # opens the currently displayed folder itself.
                row = self._folder_container_row()
            if row is not None:
                self.folder_click_timer.stop()
                self._folder_click_action = None
                self._folder_double_click_row = row
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self,event):
        action = self.actionAt(event.position().toPoint()) if event.button()==Qt.MouseButton.LeftButton else None
        press_action = self.order_press[1] if self.order_press is not None else None
        self.order_press = None
        if (event.button() == Qt.MouseButton.LeftButton
                and getattr(self, '_bookmark_ignore_double_release', False)):
            self._bookmark_ignore_double_release = False
            event.accept()
            return
        if (event.button() == Qt.MouseButton.LeftButton
                and self._folder_double_click_action is not None):
            chosen = self._folder_double_click_action
            self._folder_double_click_action = None
            if chosen in self.openers:
                self.openers[chosen]('keyboard')
            event.accept()
            return
        if event.button()==Qt.MouseButton.LeftButton and self._folder_double_click_row is not None:
            self._open_folder_after_release()
            event.accept()
            return
        if (action is press_action
                and (getattr(self, 'remote_page_navigation', False)
                     or getattr(self, 'remote_context_root', False)
                     or getattr(self, 'remote_files_roots', False))
                and action in self.openers):
            # A QAction release can cause QMenu to dismiss itself before the
            # child popup is shown. Open Remote Page folders explicitly and
            # consume that release; leave file execution / other modes alone.
            self.hover_timer.stop()
            self.setActiveAction(action)
            if getattr(self, 'remote_context_root', False):
                # The Remote's folder-list row is also an explicit Refresh.
                # Even if its child column is still on screen, a new click
                # must rebuild that column from the CURRENT Files breadcrumb.
                self.openers[action]('refresh')
            elif not (self.child is not None and self.child.isVisible()
                      and self.child.owner_action is action):
                self.openers[action]('keyboard')
            event.accept()
            return
        if (action is press_action and self._double_folder_mode()
                and self._navigable_folder_action(action)):
            self.setActiveAction(action)
            event.accept()  # Wait for second click; do not open a child.
            return
        if (action is press_action and action in self.openers
                and self._manual_bookmark_mode()):
            # Bookmark in double-click mode: first click opens immediately.
            # Do NOT let QMenu's QAction mouse release close the parent.
            self.hover_timer.stop()
            self.setActiveAction(action)
            self.openers[action]('keyboard')
            event.accept()
            return
        if (action is press_action and action in self.openers
                and self._folder_row(action) is not None):
            self._queue_folder_single_click(action)
            event.accept()
            return
        if action is None and press_action is None and self._folder_container_row() is not None:
            # A click on unused popup space is not an instruction to close.
            event.accept()
            return
        super().mouseReleaseEvent(event)
    def mouseMoveEvent(self, event):
        if getattr(self, '_inline_rename_editor', None) is not None:
            self.hover_timer.stop()
            event.accept()
            return
        if self.order_press and event.buttons() & Qt.MouseButton.LeftButton:
            pos, action = self.order_press
            if (event.position().toPoint() - pos).manhattanLength() >= QApplication.startDragDistance():
                row = action.data() if action else None
                if file_path_for_drag(row):
                    self.order_press = None
                    self.folder_click_timer.stop()
                    self.hover_timer.stop()
                    self.launcher.hover_timer.stop()
                    self.launcher.pending_menu_item = None
                    begin_file_copy_drag(self, row)
                    return
                if self.order_enabled:
                    self.order_press = None
                    self.begin_order_drag(row)
                    return
        before = self.activeAction()
        super().mouseMoveEvent(event)
        action = self.activeAction()
        remote_first_hover = ((getattr(self, 'remote_page_navigation', False)
                               or getattr(self, 'remote_folder_navigation', False)
                               or getattr(self, 'remote_context_root', False)
                               or getattr(self, 'compact_files_cascade', False))
                              and action in self.openers
                              and self.actionAt(event.position().toPoint()) is action
                              and not (self.child is not None and self.child.isVisible()
                                       and self.child.owner_action is action)
                              and not self.hover_timer.isActive())
        if action != before or remote_first_hover:
            if self.folder_click_timer.isActive():
                self.folder_click_timer.stop()
                self._folder_click_action = None
            # Switching rows is delayed; otherwise a diagonal move into an
            # already-open child closes that child before the pointer arrives.
            self.hover_timer.stop()
            action = self.activeAction()
            if (action in self.openers and not self._manual_bookmark_mode()
                    and not (self._double_folder_mode() and self._navigable_folder_action(action))):
                self.hover_timer.start(int(self.launcher.data.get('launch_hover_delay_ms',250)))

    def open_current(self, mode="keyboard"):
        if getattr(self, '_inline_rename_editor', None) is not None:
            return  # A pending hover timer can fire after the editor appears.
        action = self.activeAction()
        if mode=="hover" and self.actionAt(self.mapFromGlobal(QCursor.pos()))!=action:return
        if (mode == 'hover' and (self._manual_bookmark_mode() or
                (self._double_folder_mode() and self._navigable_folder_action(action)))):
            return  # In double mode, bookmark folders use click, not hover.
        if mode=="keyboard":
            m=self
            while isinstance(m,CascadeMenu):
                m.open_mode="keyboard";m.outside_since=None;m=m.parentWidget()
        if action in self.openers:self.openers[action](mode)

    def close_one_level(self):
        """Left/Esc: close only this column, then focus the precise opener.

        A nested cascade returns to the selected parent QAction.  A cascade
        opened from an expanded root button or panel row returns to that very
        widget, not to an unrelated bookmark panel.  Never collapse ancestors.
        """
        parent = self.parentWidget()
        source_widget = getattr(self, 'return_focus_widget', None)
        source_item = getattr(self, 'return_focus_item', None)
        owner_action = self.owner_action
        self.close()  # Closing a child must not close its parent column.
        if isinstance(parent, CascadeMenu):
            if parent.isVisible():
                if owner_action is not None:
                    parent.setActiveAction(owner_action)
                parent.setFocus(Qt.FocusReason.TabFocusReason)
        elif source_widget is not None and source_widget.isVisible():
            if source_item is not None and isinstance(source_widget, QTreeWidget):
                source_widget.setCurrentItem(source_item)
                source_widget.scrollToItem(source_item)
            source_widget.setFocus(Qt.FocusReason.TabFocusReason)
        elif (getattr(self.launcher, 'expanded_view', None) is not None
              and self.launcher.expanded_view.isVisible()):
            self.launcher.expanded_view.focus_root()
        elif self.launcher is not None:
            self.launcher.list.setFocus()

    def keyPressEvent(self, event):
        # A rename editor owns Enter (and every other key) until its edit is
        # fully finished. Never let the QAction behind it open a folder.
        if (getattr(self, '_inline_rename_editor', None) is not None or
                getattr(self, '_remote_rename_activation_guard', False)):
            event.accept()
            return
        if self.scroll_tree is not None and event.key() in (
                Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End,
                Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            QApplication.sendEvent(self.scroll_tree, event)
            return
        self.hover_timer.stop()
        key = event.key(); mods = event.modifiers()
        if key == getattr(Qt.Key, 'Key_F3', None) and mods == Qt.KeyboardModifier.NoModifier:
            self.launcher.focus_search()
            event.accept()
            return
        if getattr(self, 'handle_file_shortcut', lambda *args: False)(key, mods):
            event.accept()
            return
        if (key == getattr(Qt.Key, 'Key_Delete', None) and mods == Qt.KeyboardModifier.NoModifier
                and (self.filter_edit is None or not self.filter_edit.hasFocus())):
            action = self.activeAction()
            row = action.data() if action is not None else None
            path = self._filesystem_row_path(row)
            if path and Path(path).exists():
                kind = 'folder' if Path(path).is_dir() else 'file'
                finish_selection(selection_root(self), lambda: self.launcher.perform_filesystem_context_action('delete', path, kind))
                event.accept()
                return
        # The editor is always present. Space is ordinary input, not a
        # special Japanese-IME trigger, and never switches the IME mode.
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            # QMenu normally stops at its edges.  Use the shared wrap rule
            # for folder/bookmark cascades, including the "open folder" action.
            direction = 1 if key == Qt.Key.Key_Down else -1
            if self.filter_action is not None:
                self._move_filtered_selection(direction)
            else:
                actions = [a for a in self.actions()
                           if a.isVisible() and a.isEnabled() and not a.isSeparator()
                           and (isinstance(a.data(), dict)
                                or bool(a.property('launch_right_arrow_executes')))]
                self.setActiveAction(next_wrapped(actions, self.activeAction(), direction))
            event.accept()
            return
        if self.launcher.page_key(event):event.accept();return
        if (key == Qt.Key.Key_Escape and self.filter_edit is not None
                and self.filter_edit.text()):
            self.filter_edit.clear();event.accept();return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Escape):
            if key == Qt.Key.Key_Escape and self.launcher is not None:
                self.launcher._cascade_dismiss_generation = (getattr(self.launcher, '_cascade_dismiss_generation', 0) + 1)
            self.close_one_level()
            event.accept();return
        action=self.activeAction()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and action is not None and action.isEnabled():
            # QMenu's native Return handling works for real QAction rows, but
            # scrollable columns replace them with a QWidgetAction/QTreeWidget.
            # Trigger the actual selected row explicitly in *both* modes.
            row = action.data()
            if isinstance(row, dict) and row.get('item_kind') == 'directory':
                self.launcher.run_menu_item(row)
            elif action in self.openers:
                self.open_current()
            elif isinstance(row, dict):
                self.launcher.run_menu_item(row)
            elif action.property('launch_right_arrow_executes'):
                action.trigger()
            else:
                super().keyPressEvent(event)
            event.accept()
            return
        if key == Qt.Key.Key_Right:
            if action in self.openers:
                self.open_current();event.accept();return
            # Command-only actions (e.g. "このフォルダーを開く") have no row data.
            # They must be explicitly marked; never trigger arbitrary QWidgetActions.
            if (action is not None and action.isEnabled() and not action.isSeparator()
                    and action.property('launch_right_arrow_executes')):
                action.trigger();event.accept();return
            row = action.data() if action else None
            if isinstance(row, dict):
                self.launcher.run_menu_item(row);event.accept();return
        if (mods & Qt.KeyboardModifier.ControlModifier and key==Qt.Key.Key_F):
            self.launcher.focus_search();event.accept();return
        if key == Qt.Key.Key_Backspace and self.filter_edit is not None:
            self.filter_edit.backspace();event.accept();return
        # Typing while navigating an installed-app row searches ONLY this
        # column. Ctrl+F/F3 retain their explicit global-search shortcuts.
        # The real QLineEdit also retains native paste/caret/IME handling.
        if (event.text() and (event.text().isprintable() or event.text() == '\u3000')
                and not mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
            self._ensure_local_filter()
            QApplication.sendEvent(self.filter_edit, QKeyEvent(event.type(),key,mods,event.text()))
            event.accept();return
        super().keyPressEvent(event)

    def inputMethodQuery(self, query):
        # A QMenu is not normally an IME text editor.  Advertise pre-edit
        # support while the inline QLineEdit is being created lazily so that
        # the very first Japanese conversion needn't start with an ASCII key.
        if query == Qt.InputMethodQuery.ImEnabled:
            return True
        if self.filter_edit is not None:
            return self.filter_edit.inputMethodQuery(query)
        return super().inputMethodQuery(query)

    def inputMethodEvent(self, event):
        # The same visible QLineEdit owns IME composition for both folder and
        # installed-app columns; never hand it to global search implicitly.
        self._ensure_local_filter()
        QApplication.sendEvent(self.filter_edit, event)
        event.accept()



class FilesPasteWorker(QThread):
    """Run filesystem copy/move off the GUI thread; never touch Qt widgets."""
    step = Signal(int, int, str)
    succeeded = Signal(int)
    failed = Signal(object)

    def __init__(self, plan, move, overwrite, parent=None):
        super().__init__(parent)
        self.plan = plan
        self.move = bool(move)
        self.overwrite = bool(overwrite)

    def run(self):
        try:
            count = paste_items(self.plan, move=self.move,
                                overwrite=self.overwrite,
                                progress=lambda *args: self.step.emit(*args))
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.succeeded.emit(count)


class TimedStatusFooter(QLabel):
    """Transient Launch footer messages expire; navigation hints stay visible.

    All existing footer.setText call sites share this one policy. A newer
    message resets the timer, so an older expiration cannot erase it.
    """
    def __init__(self, text='', parent=None):
        super().__init__(text, parent)
        self._expiry = QTimer(self)
        self._expiry.setSingleShot(True)
        self._expiry.setInterval(10000)
        self._expiry.timeout.connect(self.clear)

    def setText(self, text):
        self._expiry.stop()
        super().setText(text)
        # The shortcut/help banner is a standing instruction, not a status.
        # Error markup, progress and success notices all time out equally.
        if text and not str(text).startswith(('↑↓', 'Launch外をクリックすると',
                                              '通常ウィンドウとして')):
            self._expiry.start()


def remote_new_arrow_qss(theme):
    """Draw native New submenu chevrons at the same 4x8 size as Files list.

    Qt's Windows QStyle draws the submenu primitive at its own size even if
    QMenu::right-arrow only sets width/height. Give it a real 4x8 bitmap.
    """
    resources = Path(getattr(sys, '_MEIPASS', ROOT)) / 'assets'
    name = ('remote_menu_chevron_light.png' if theme_family(theme) == 'light'
            else 'remote_menu_chevron_dark.png')
    path = (resources / name).as_posix()
    return (f'QMenu::right-arrow {{ image: url("{path}"); '
            'width: 4px; height: 8px; }}')


class RemoteFolderActionsMenu(CascadeMenu):
    """Use one compact arrow painter for both Remote folder submenus.

    On Windows QMenu's native ``新規作成`` submenu triangle ignores the CSS
    right-arrow size, while the virtual Files list uses a custom 4x8 marker.
    Cover ONLY the native indicator lane and paint both arrows with the same
    geometry. Keep the real QMenu submenu to retain its hover behavior.
    """

    def _close_files_preview_on_stable_other_action(self):
        """Close a Files preview only after hovering a *real* other command.

        The pointer may cross blank pixels or briefly pass over other rows
        while travelling diagonally from Filesリスト into its right-hand
        Tool columns. Neither may destroy the already-open preview.
        """
        if not self.isVisible() or getattr(self, 'child', None) is None:
            return
        local = self.mapFromGlobal(QCursor.pos())
        if not self.rect().contains(local):
            return  # Pointer already entered the child popup or passed the gap.
        action = self.actionAt(local)
        if (action is None or action is getattr(self, 'folder_list_action', None)
                or action is not getattr(self, '_non_files_hover_pending_action', None)
                or not action.isEnabled() or action.isSeparator()):
            return
        child = self.child
        self.child = None
        if getattr(self.launcher, '_remote_folder_root_menu', None) is child:
            self.launcher._remote_folder_root_menu = None
        child.close()
        child.deleteLater()

    def mouseMoveEvent(self, event):
        # The Files list is a hover preview. Dismiss it when the pointer
        # *settles* on a different executable action, not while travelling
        # across blank padding or other rows toward a right-hand column.
        action = self.actionAt(event.position().toPoint())
        timer = getattr(self, '_non_files_hover_timer', None)
        if (getattr(self, 'child', None) is not None
                and action is not None
                and action is not getattr(self, 'folder_list_action', None)
                and action.isEnabled() and not action.isSeparator()):
            if timer is None:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(self._close_files_preview_on_stable_other_action)
                self._non_files_hover_timer = timer
            if (not timer.isActive() or
                    action is not getattr(self, '_non_files_hover_pending_action', None)):
                self._non_files_hover_pending_action = action
                timer.start(350)
        else:
            if timer is not None:
                timer.stop()
            self._non_files_hover_pending_action = None
        super().mouseMoveEvent(event)

    def hideEvent(self, event):
        timer = getattr(self, '_non_files_hover_timer', None)
        if timer is not None:
            timer.stop()
        self._non_files_hover_pending_action = None
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        self._paint_action_chevrons(painter)
        painter.end()

    def _paint_action_chevrons(self, painter):
        actions = (getattr(self, 'folder_list_action', None),
                   getattr(self, 'new_submenu_action', None),
                   getattr(self, 'launch_submenu_action', None))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for action in actions:
            if action is None or action not in self.actions():
                continue
            rect = self.actionGeometry(action)
            if not rect.isValid():
                continue
            cx, cy = self.contentsRect().right() - 13, rect.center().y()
            selected = self.activeAction() is action
            if action in (getattr(self, 'new_submenu_action', None),
                          getattr(self, 'launch_submenu_action', None)):
                # Hide Qt's larger *native* submenu arrow. The whole patch is
                # inside the submenu indicator lane (not the text/icon area).
                # Match the row's selection/background theme before painting
                # this patch, without modifying QMenu's real submenu behavior.
                from PySide6.QtGui import QPalette
                if getattr(self, '_frb_context_style', False):
                    # The chevron lane is a background patch over Qt's native
                    # arrow. Use the SAME blue-white as the Files operation
                    # menu, never the old pure-white patch on a blue surface.
                    from launch_appearance import files_operation_menu_colors
                    surface = files_operation_menu_colors(self.launcher.color_theme)
                    background = QColor(surface['selection'] if selected else surface['bg'])
                else:
                    background = (QColor('#d6e7f8') if selected and
                                  theme_family(self.launcher.color_theme) == 'light'
                                  else QColor('#ffffff') if
                                  theme_family(self.launcher.color_theme) == 'light'
                                  else self.palette().color(
                                      QPalette.ColorRole.Highlight if selected
                                      else QPalette.ColorRole.Window))
                painter.fillRect(QRect(cx - 9, rect.top() + 2,
                                       max(0, self.contentsRect().right() - cx + 9),
                                       max(0, rect.height() - 4)), background)
            arrow = QPainterPath()
            arrow.moveTo(cx - 2, cy - 4)
            arrow.lineTo(cx + 2, cy)
            arrow.lineTo(cx - 2, cy + 4)
            arrow.closeSubpath()
            color = (self.palette().highlightedText().color()
                     if selected else self.palette().text().color())
            painter.fillPath(arrow, color)


class FRBContextMenu(RemoteFolderActionsMenu):
    """One Exp/List context-menu object with a built-in ぐりぐり Runner.

    Callers only populate QAction items and call popup().  The menu owns the
    Runner's entire visible lifetime; no caller or Remote-window visibility
    test may decide whether wheel selection is available.  A launcher-level
    pointer is kept ONLY for existing Remote command routing compatibility.
    """

    def __init__(self, parent=None, launcher=None):
        super().__init__(parent=parent, launcher=launcher)
        self.remote_context_root = True
        self._frb_grigri_runner = None
        # Exp/List right-click leaves real keyboard focus on the underlying
        # tree because these menus are non-grabbing Qt.Tool windows. Route
        # arrows/Enter/Escape through the same application-wide runner used
        # for keyboard-opened List and Settings menus. Without this flag,
        # Up/Down (and Enter) continue operating the Exp tree behind the menu.
        self._frb_keyboard_opened = True
        # This is an ACTION menu, not a folder-exploration / column.
        # Give the existing Exp/List context menu the same blue-white family
        # and a genuinely rounded outer window in addition to stylesheet QSS.
        if hasattr(self, 'setObjectName'):
            self.setObjectName('frbFilesContextMenu')
        if hasattr(self, 'setAttribute'):
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # Native shadow must not masquerade as the frame; draw all four edges
        # explicitly after native QAction text/icons have been painted.
        if hasattr(self, 'setWindowFlag'):
            no_shadow = getattr(Qt.WindowType, 'NoDropShadowWindowHint', None)
            if no_shadow is not None:
                self.setWindowFlag(no_shadow, True)
        style_context_menu(self, self.launcher.color_theme)
        self.aboutToShow.connect(self._schedule_grigri_runner)
        self.aboutToHide.connect(self._stop_grigri_runner)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Qt stylesheet radius alone does not clip the native Windows window.
        # The mask affects just the outside silhouette, never QAction icons.
        if self.width() >= 20 and self.height() >= 20:
            from PySide6.QtCore import QRectF
            from PySide6.QtGui import QRegion
            outline = QPainterPath()
            outline.addRoundedRect(QRectF(self.rect().adjusted(0, 0, -1, -1)),
                                   10.0, 10.0)
            self.setMask(QRegion(outline.toFillPolygon().toPolygon()))

    def paintEvent(self, event):
        # Native Qt renders ALL foreground (action text, icons, selection and
        # chevrons). Add *only* the rounded outer outline afterwards. This
        # cannot reintroduce the old 0272 grey/blank-action regression.
        super().paintEvent(event)
        if self.width() < 20 or self.height() < 20:
            return
        from launch_appearance import files_operation_menu_colors
        border = files_operation_menu_colors(self.launcher.color_theme)['border']
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(border), 1.3))
        # Inset past the integer-rounded native mask: right/bottom must show.
        inset = 2.5
        painter.drawRoundedRect(QRectF(inset, inset, self.width() - 2 * inset,
                                       self.height() - 2 * inset), 8.0, 8.0)
        painter.end()

    def keyPressEvent(self, event):
        # Context column attached to a / hierarchy: '/' closes ALL columns.
        if getattr(self, '_slash_root_menu', None) is not None:
            from slash_exp_navigation import is_slash_shortcut
            if is_slash_shortcut(event.key(), event.text(), event.modifiers()):
                self._slash_root_menu.close()
                event.accept()
                return
        super().keyPressEvent(event)

    def eventFilter(self, obj, event):
        if (getattr(self, '_slash_root_menu', None) is not None
                and obj is getattr(self, 'filter_edit', None)
                and event.type() == QEvent.Type.KeyPress):
            from slash_exp_navigation import is_slash_shortcut
            if is_slash_shortcut(event.key(), event.text(), event.modifiers()):
                self._slash_root_menu.close()
                event.accept()
                return True
        return super().eventFilter(obj, event)

    def _schedule_grigri_runner(self):
        if getattr(self, '_frb_disable_runner', False):
            return  # Native / submenu has its own keyboard owner.
        # aboutToShow happens before Qt marks QMenu visible. Install on the
        # next event-loop turn; a popup dismissed immediately stays inactive.
        QTimer.singleShot(0, self._activate_grigri_runner)

    def _activate_grigri_runner(self):
        if not self.isVisible():
            return False
        runner = self._frb_grigri_runner
        if runner is not None and runner.active and runner.root is self:
            return True  # Idempotent for overlapping menu-show/Remote events.
        previous = getattr(self.launcher, '_remote_context_wheel', None)
        if previous is not None:
            previous.stop()
        runner = RemoteContextWheel(self.launcher, self)
        self._frb_grigri_runner = runner
        # Compatibility route, NOT a second owner or a separate install step.
        self.launcher._remote_context_wheel = runner
        return True

    def _stop_grigri_runner(self):
        runner = self._frb_grigri_runner
        self._frb_grigri_runner = None
        if runner is not None:
            runner.stop()


class RemoteFolderCascade(CascadeMenu):
    """Remote filesystem columns reuse Compact's proven non-grabbing Tool menus.

    The only difference from an ordinary CascadeMenu is the *commit policy*:
    hover previews a folder, click commits its path to the Files breadcrumb,
    while a file needs a double-click to execute. Right-click delegates to
    the same safe context menu used by search results.
    """
    def __init__(self, parent=None, launcher=None):
        super().__init__(parent=parent, launcher=launcher)
        self.remote_folder_navigation = True
        self.compact_files_cascade = True  # Never apply Files-pane double-click mode.
        self.remote_folder_root = None
        self._remote_pressed_action = None
        self._remote_dbl_file = None

    def begin_inline_rename(self, target, kind):
        """Show a single-line editor ON the existing cascade item itself.

        Both normal QMenu rows and oversized scroll_tree rows use the same
        editor and commit policy. The surrounding cascade stays visible.
        """
        path = Path(target)
        if kind == 'folder' and not self.launcher.can_rename_remote_folder(path):
            return False
        if not (path.is_dir() if kind == 'folder' else path.is_file()):
            return False
        candidates = self._scroll_actions if self.scroll_tree is not None else self.actions()
        action = next((entry for entry in candidates
                       if ((row := self._remote_entry(entry)) is not None and
                           os.path.normcase(str(row.get('launch_browse_target')
                                               if kind == 'folder' else row.get('_browse_file') or
                                               row.get('_file', ''))) == os.path.normcase(str(path)))), None)
        if action is None:
            return False
        # Renaming owns this menu until Enter/Escape/focus loss. Freeze any
        # pending hover / folder-activation callbacks before showing QLineEdit.
        self.hover_timer.stop()
        self.folder_click_timer.stop()
        self._folder_click_action = None
        self._remote_pressed_action = None
        if self.child is not None:
            self.child.close()
            self.child.deleteLater()
            self.child = None
        previous = getattr(self, '_inline_rename_editor', None)
        if previous is not None:
            previous.deleteLater()
        tree_item = None
        if self.scroll_tree is not None:
            tree_item = next((self.scroll_tree.topLevelItem(i)
                              for i in range(self.scroll_tree.topLevelItemCount())
                              if self._scroll_item_action(self.scroll_tree.topLevelItem(i)) is action), None)
            if tree_item is None:
                return False
            self.scroll_tree.scrollToItem(tree_item)
            owner = self.scroll_tree.viewport()
            bounds = self.scroll_tree.visualItemRect(tree_item)
        else:
            owner = self
            bounds = self.actionGeometry(action)
        editor = QLineEdit(owner)
        editor.setObjectName('remoteCascadeRenameEditor')
        # This menu (including the scroll-tree adaptation) renders rows in
        # Yu Gothic UI 13px.  The app-wide QLineEdit rule is 15px, which was
        # the cause of the previous oversized rename-field regression.  Set
        # BOTH QFont and an ID-specific QSS rule to match the displayed row.
        row_font = QFont(self.font() if tree_item is None else self.scroll_tree.font())
        row_font.setFamily('Yu Gothic UI')
        row_font.setPixelSize(13)
        editor.setFont(row_font)
        editor.setStyleSheet('QLineEdit#remoteCascadeRenameEditor {'
                             "font-family:'Yu Gothic UI'; font-size:13px; "
                             'padding:0px 2px;}')
        # Keep the input inside the original row, after its folder/file icon.
        editor.setGeometry(bounds.adjusted(23, 2, -5, -2))
        editor.setText(path.name)
        editor.selectAll()
        editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._inline_rename_editor = editor
        self._inline_rename_cancelled = False
        self._inline_rename_committing = False
        editor.installEventFilter(self)
        editor.editingFinished.connect(
            lambda e=editor, a=action, t=tree_item, p=str(path), k=kind:
            self._finish_inline_rename(e, a, t, p, k))
        editor._launch_finish_rename = lambda e=editor, a=action, t=tree_item, p=str(path), k=kind: (
            self._finish_inline_rename(e, a, t, p, k))
        editor.show()
        editor.raise_()
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    def _finish_inline_rename(self, editor, action, item, old_path, kind):
        if (getattr(self, '_inline_rename_editor', None) is not editor
                or getattr(self, '_inline_rename_committing', False)):
            return
        self._inline_rename_committing = True
        try:
            new_name = editor.text()
            cancelled = getattr(self, '_inline_rename_cancelled', False)
            if not cancelled and new_name != Path(old_path).name:
                try:
                    new_path = self.launcher.commit_remote_inline_rename(
                        old_path, new_name, kind)
                except (OSError, ValueError) as exc:
                    self.launcher.error('名前を変更できませんでした: ' + str(exc))
                else:
                    if new_path:
                        # fill_cascade() captures this dict in its folder opener.
                        # Mutate it IN PLACE: replacing QAction.data alone leaves
                        # the hover/open callbacks pointing at the deleted path.
                        row = action.data()
                        row['title'] = Path(new_path).name
                        row['description'] = new_path
                        row['item_id'] = str(new_path)
                        if kind == 'folder':
                            row['launch_browse_target'] = new_path
                        else:
                            row['_browse_file'] = new_path
                        if row.get('_file'):
                            row['_file'] = new_path
                        for entry in row.get('launch_actions', []):
                            if isinstance(entry, dict) and entry.get('launch_target') == old_path:
                                entry['launch_target'] = new_path
                        action.setData(row)
                        action.setText(Path(new_path).name)
                        action.setToolTip(new_path)
                        if item is not None:
                            item.setText(0, Path(new_path).name)
                            item.setToolTip(0, new_path)
                        if self.child is not None:
                            self.child.close()
                            self.child.deleteLater()
                            self.child = None
        finally:
            self._inline_rename_editor = None
            editor.deleteLater()
            self._inline_rename_committing = False
            close_menu_tree(selection_root(self))

    def eventFilter(self, obj, event):
        if obj is getattr(self, '_inline_rename_editor', None):
            if (event.type() == QEvent.Type.KeyPress and
                    event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
                # Consume Enter here: otherwise the parent QMenu activates its
                # selected folder and opens Explorer after editingFinished.
                # A 0-ms guard also blocks already-queued folder activation.
                self._remote_rename_activation_guard = True
                editor = obj
                editor._launch_finish_rename()  # handled once; no Qt Enter propagation
                event.accept()
                QTimer.singleShot(0, lambda: setattr(
                    self, '_remote_rename_activation_guard', False))
                return True
            if (event.type() == QEvent.Type.KeyPress
                    and event.key() == Qt.Key.Key_Escape):
                self._inline_rename_cancelled = True
                self._finish_inline_rename(obj, None, None, '', 'file')
                event.accept()
                return True
            # QLineEdit handles Enter, IME, selection and clipboard natively.
        return super().eventFilter(obj, event)

    def _remote_entry(self, action):
        row = action.data() if action is not None else None
        if not isinstance(row, dict):
            return None
        if row.get('item_kind') not in ('directory', 'command'):
            return None
        # The user-authored Files first-column shortcuts are directory rows
        # but do not have _file. Keep native browser file rows unchanged.
        if row.get('_file') or (row.get('item_kind') == 'directory'
                                 and row.get('launch_browse_target')):
            return row
        return None

    def _remote_activate_file(self, row):
        """Open a Filesリスト leaf and dismiss the whole context cascade.

        Both QMenu rows and scroll-tree rows execute files through here.
        Callers defer until the double-click release; folder browsing stays open.
        """
        filename = row.get('_browse_file')
        if not filename:
            return
        def launch():
            if not Path(filename).is_file():
                self.launcher.error("対象ファイルが見つかりません: " + str(filename))
                return
            self.launcher.activate(row)
        finish_selection(selection_root(self), launch)

    def _remote_commit_folder(self, row, action=None):
        if (getattr(self, '_remote_rename_activation_guard', False) or
                getattr(self, '_inline_rename_editor', None) is not None):
            return
        path = row.get('launch_browse_target')
        # Root shortcuts may contain %USERPROFILE%, unlike filesystem rows.
        if path and not Path(path).is_dir():
            path = self.launcher.expander().expand(path)
        view = self.launcher.expanded_view
        if not path or not Path(path).is_dir() or not view.isVisible() or view._workspace_mode != 'files':
            return
        root = self.remote_folder_root or self
        if getattr(self.launcher, '_remote_folder_root_menu', None) is not root:
            return
        self.launcher._remote_folder_navigation = True
        self.launcher._remote_folder_commit_pending = True
        try:
            if not view.go_to_directory(path, preserve_remote_popup=True):
                return
            # The clicked row MUST stay visible in its original column.
            # Previously the context-menu branch rebased/cleared that column,
            # destroying its child and causing the next list to disappear.
            # Instead open (or preserve) the clicked folder's RIGHT column,
            # exactly as the Files-button root already does.
            selected = action if action is not None else (
                self.activeAction() if hasattr(self, 'activeAction') else None)
            opener = getattr(self, 'openers', {}).get(selected)
            if opener is not None and not (self.child is not None
                    and self.child.owner_action is selected
                    and self.child.isVisible()):
                opener('keyboard')
            # Keep the parent context menu's explicit folder target fresh.
            # Otherwise clicking Filesリスト again would silently
            # reopen the originally right-clicked ancestor, not the breadcrumb.
            context = getattr(self.launcher, '_remote_folder_opener', None)
            if context is not None and getattr(context, 'remote_context_root', False):
                context.remote_target_directory = str(view.current_directory())
            self.launcher._remote_folder_source_path = os.path.normcase(
                os.path.normpath(str(view.current_directory())))
        finally:
            self.launcher._remote_folder_navigation = False
            self.launcher._remote_folder_commit_pending = False

    def _remote_rebase(self, directory):
        """Keep parent + first column on screen; rebuild only the contents."""
        self.hover_timer.stop()
        self.folder_click_timer.stop()
        if self.child is not None:
            self.child.close()
            self.child.deleteLater()
            self.child = None
        self.clear_local_filter()
        self.clear()
        self.openers.clear()
        row = self.launcher._remote_folder_context(directory)
        self.launcher.fill_cascade(self, row)
        self._ensure_local_filter()
        self.launcher._remote_folder_source_path = os.path.normcase(os.path.normpath(directory))
        self.select_first()
        self.adjustSize()
        self.update()

    def mousePressEvent(self, event):
        if (getattr(self, '_inline_rename_editor', None) is not None
                or getattr(self, '_remote_rename_activation_guard', False)):
            event.accept()  # The embedded QLineEdit owns clicks during edit.
            return
        if event.button() == Qt.MouseButton.LeftButton:
            action = self.actionAt(event.position().toPoint())
            if self._remote_entry(action) is not None:
                self.hover_timer.stop()
                self._remote_pressed_action = action
                self.setActiveAction(action)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if (getattr(self, '_inline_rename_editor', None) is not None
                or getattr(self, '_remote_rename_activation_guard', False)):
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            action = self.actionAt(event.position().toPoint())
            dbl = self._remote_dbl_file
            if dbl is not None:
                self._remote_dbl_file = None
                self._remote_pressed_action = None
                QTimer.singleShot(0, lambda r=dbl: self._remote_activate_file(r))
                event.accept()
                return
            if self._remote_pressed_action is not None:
                pressed = self._remote_pressed_action
                self._remote_pressed_action = None
                row = self._remote_entry(pressed)
                if pressed is action and row is not None and row['item_kind'] == 'directory':
                    QTimer.singleShot(0, lambda r=row, a=pressed: self._remote_commit_folder(r, a))
                # File single-click is selection only; do not dismiss menu.
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            row = self._remote_entry(self.actionAt(event.position().toPoint()))
            if row is not None:
                self._remote_dbl_file = row if row['item_kind'] != 'directory' else None
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _scroll_activate(self, item):
        # Oversized menus route clicks to their QTreeWidget instead of QMenu.
        if (getattr(self, '_remote_rename_activation_guard', False) or
                getattr(self, '_inline_rename_editor', None) is not None):
            return
        action = self._scroll_item_action(item)
        row = self._remote_entry(action)
        if row is None:
            return super()._scroll_activate(item)
        self.setActiveAction(action)
        if row['item_kind'] == 'directory':
            QTimer.singleShot(0, lambda r=row, a=action: self._remote_commit_folder(r, a))

    def _scroll_double_clicked(self, item, column):
        row = self._remote_entry(self._scroll_item_action(item))
        if row is not None:
            if row['item_kind'] != 'directory':
                QTimer.singleShot(0, lambda r=row: self._remote_activate_file(r))
            return
        super()._scroll_double_clicked(item, column)

    def _open_context_properties(self, row, pos):
        # The safe global-search menu is the authoritative allowlist for both
        # files and folders. Unlike the old nested Qt.Popup, this Tool column
        # survives the second popup being shown and closed.
        if self.launcher is None or not self.launcher.isVisible():
            return
        shown = self.launcher.show_launch_context_menu(
            pos, row, context_parent=self, force_search_context=False)
        context = getattr(self.launcher, '_launch_context_menu', None)
        if shown and context is not None:
            context.aboutToHide.connect(self._clear_context_highlight)
        else:
            self._clear_context_highlight()


class AppCascadeMenu(CascadeMenu):
    """Large app catalogs use a real scrollable view instead of QMenu arrows."""
    def __init__(self, parent=None, launcher=None):
        super().__init__(parent=parent,launcher=launcher)
        self.order_enabled=False
        self.tree=QTreeWidget(self);self.tree.setColumnCount(2);self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False);self.tree.setColumnWidth(0,220)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.verticalScrollBar().setSingleStep(35)
        apply_scrollbar_theme(self.tree)
        self.tree.setMinimumSize(440,280)
        height=min(490,max(280,QApplication.primaryScreen().availableGeometry().height()-120))
        self.tree.setFixedSize(440,height)
        self.tree.installEventFilter(self);self.tree.viewport().installEventFilter(self)
        self.widget_action=QWidgetAction(self);self.widget_action.setDefaultWidget(self.tree)
        self.addAction(self.widget_action)
        self.tree.itemActivated.connect(lambda item,col:self.launcher.run_menu_item(item.data(0,Qt.ItemDataRole.UserRole)))
        if self.launcher is not None and hasattr(self.launcher, 'style_cascade_menu'):
            self.launcher.style_cascade_menu(self)

    def setFocus(self, reason=Qt.FocusReason.OtherFocusReason):
        # The catalog is a QWidgetAction, so QMenu's own focus does not move
        # its QTreeWidget selection. The editor still owns focus when clicked.
        self.tree.setFocus(reason)

    def _apply_local_filter(self, query):
        # Filter the actual app tree, not QMenu actions (which only contain
        # the tree's QWidgetAction and the search bar).
        self.hover_timer.stop()
        if self.child:
            self.child.close()
        total = self.tree.topLevelItemCount()
        shown = 0
        for index in range(total):
            item = self.tree.topLevelItem(index)
            row = item.data(0, Qt.ItemDataRole.UserRole)
            matches = not query or (isinstance(row, dict)
                                    and column_filter_match(row, query))
            item.setHidden(not matches)
            shown += bool(matches)
        if self.filter_count is not None:
            self.filter_count.setText(f'{shown}/{total}' if query else '')
        self.select_first()

    def _restore_local_rows(self):
        self._apply_local_filter('')

    def _move_filtered_selection(self, increment):
        return move_tree_selection(self.tree, increment)

    def populate(self, rows):
        for row in rows:
            item=QTreeWidgetItem([row['title'],row.get('description','')])
            item.setData(0,Qt.ItemDataRole.UserRole,row)
            item.setIcon(0,self.launcher.row_icon(row));item.setToolTip(0,row['title'])
            item.setToolTip(1,str(row.get('description','')))
            action=QAction(self);action.setData(row);item.setData(0,Qt.ItemDataRole.UserRole+1,action)
            self.tree.addTopLevelItem(item)
        self.select_first()

    def select_first(self):
        # A no-results query must never leave a hidden, executable selection.
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if not item.isHidden() and not item.isDisabled():
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return
        self.tree.setCurrentItem(None)

    def activeAction(self):
        item=self.tree.currentItem() if hasattr(self,'tree') else None
        return item.data(0,Qt.ItemDataRole.UserRole+1) if item else None

    def eventFilter(self, obj, event):
        if obj==self.tree and event.type()==QEvent.Type.KeyPress:
            key=event.key()
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                move_tree_selection(self.tree, 1 if key == Qt.Key.Key_Down else -1)
                event.accept()
                return True
            if key in (Qt.Key.Key_PageUp,Qt.Key.Key_PageDown,Qt.Key.Key_Home,Qt.Key.Key_End):return False
            self.keyPressEvent(event);return True
        if obj==self.tree and event.type()==QEvent.Type.InputMethod:
            self.inputMethodEvent(event);return True
        if obj==self.tree.viewport() and event.type()==QEvent.Type.Wheel:
            # Follow the currently selected app row only in pointer-auto mode.
            # With pointer-auto OFF, retain the existing native scrolling.
            if self._wheel_column_browse(event):
                return True
            # Three rows per wheel notch; touchpads keep their pixel delta.
            pixels=event.pixelDelta().y()
            delta=pixels if pixels else event.angleDelta().y()/120*105
            bar=self.tree.verticalScrollBar();bar.setValue(bar.value()-round(delta))
            event.accept();return True
        return super().eventFilter(obj,event)

    def keyPressEvent(self, event):
        key=event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            move_tree_selection(self.tree, 1 if key == Qt.Key.Key_Down else -1)
            event.accept()
            return
        if key in (Qt.Key.Key_PageUp,Qt.Key.Key_PageDown,Qt.Key.Key_Home,Qt.Key.Key_End):
            QApplication.sendEvent(self.tree,event);return
        if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Right):
            item=self.tree.currentItem()
            if item:self.launcher.run_menu_item(item.data(0,Qt.ItemDataRole.UserRole))
            event.accept();return
        super().keyPressEvent(event)


class FileIndexSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class FrameEdgeCursorResetFilter(QObject):
    """Release a resize cursor when entering a child widget or leaving frame.

    Qt mouseMoveEvent on the top-level widget does not run while moving over
    embedded controls, so a parent-size cursor otherwise leaks to children.
    """
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher

    def eventFilter(self, obj, event):
        if event.type() not in (QEvent.Type.MouseMove, QEvent.Type.Leave,
                                QEvent.Type.Enter, QEvent.Type.HoverMove,
                                QEvent.Type.HoverEnter):
            return False
        launcher = self.launcher
        # QApplication filters can be called during Qt's final teardown,
        # after the C++ Launcher has already gone away.
        if (not qt_object_is_valid(launcher)
                or getattr(launcher, '_application_filters_removed', False)):
            return False
        if not launcher.isVisible() or getattr(launcher, '_size_drag', None):
            return False
        if launcher.cursor().shape() == Qt.CursorShape.ArrowCursor:
            return False
        # A true edge hover remains the resize zone. Child widget movement
        # must drop the sticky cursor inherited from the main frame.
        pos = launcher.mapFromGlobal(QCursor.pos())
        if not launcher.resize_edge(QPointF(pos)):
            launcher.unsetCursor()
        return False


class HistoryOutsideClickFilter(QObject):
    """Dismiss main search history when clicking anywhere else in the application.

    The history is a child QFrame (not a Qt.Popup), so Qt does not close it
    automatically. A launcher-local filter missed clicks in sibling widgets
    such as Files, bookmarks, the title bar and other toolbar buttons.
    Keep clicks *inside* the history or its search input, including native
    QLineEdit clear/chevron actions, untouched.
    """
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.MouseButtonPress or not isinstance(obj, QWidget):
            return False
        launcher = self.launcher
        if (not qt_object_is_valid(launcher)
                or getattr(launcher, '_application_filters_removed', False)):
            return False
        if (not getattr(launcher, 'history_popup', None)
                or not launcher.history_popup.isVisible()):
            return False
        # The remote is a separate Qt.Tool child window. Its mouse press
        # precedes WheelPad's release/ENTER command; closing the history here
        # would discard the selected row before the command can use it.
        # Treat the visible remote and its buttons/pad as part of the history
        # interaction, without disabling outside-click dismissal elsewhere.
        remote = getattr(launcher, 'remote_window', None)
        if (remote is not None and remote.isVisible()
                and (obj is remote or remote.isAncestorOf(obj))):
            return False
        # The Files-header magnifier follows Remote's two-click history
        # contract. Do not dismiss its history on the second mouse press.
        files_button = getattr(getattr(launcher, 'expanded_view', None),
                               'files_history_button', None)
        if files_button is not None and (obj is files_button or
                                         files_button.isAncestorOf(obj)):
            return False
        current = obj
        while isinstance(current, QObject):
            if current is launcher.history_popup or current is launcher.search:
                return False
            current = current.parent()
        launcher.hide_history_popup()
        # Preserve the click: page switching, folder navigation and all
        # command buttons must still work on their very first click.
        return False


class CascadeOutsideClickFilter(QObject):
    """Dismiss a visible tool-column when unrelated Launcher UI is clicked.

    The columns deliberately use Qt.Tool instead of Qt.Popup. Qt.Tool does
    not auto-dismiss on every outside click; application-wide mouse presses
    on unrelated *in-process* widgets need a separate, narrow event filter.
    Clicks in other applications are handled by the existing Windows mouse
    hook / application-deactivation path.
    """
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher

    def eventFilter(self, obj, event):
        if event.type() not in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
            return False
        launcher = self.launcher
        if (not qt_object_is_valid(launcher)
                or getattr(launcher, '_application_filters_removed', False)):
            return False
        # Ordinary Qt mouse presses (e.g. Files pane) also dismiss the Remote
        # filesystem preview.  A click inside the opener, nested Tool column,
        # or a file's own context menu must continue to work normally.
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            opener = getattr(launcher, '_remote_folder_opener', None)
            root = getattr(launcher, '_remote_folder_root_menu', None)
            if opener is not None or root is not None:
                inside = False
                current = obj
                while isinstance(current, QObject):
                    if (current is opener or current is root
                            or (isinstance(current, CascadeMenu)
                                and getattr(current, 'remote_folder_navigation', False))):
                        inside = True
                        break
                    current = current.parent()
                context = getattr(launcher, '_launch_context_menu', None)
                if context is not None and context is not opener and context.isVisible():
                    inside = True  # File's secondary context menu.
                remote = getattr(launcher, 'remote_window', None)
                if (remote is not None and remote.isVisible()
                        and (obj is remote or remote.isAncestorOf(obj))):
                    # The Remote remains usable, but a press on ANY of its
                    # surfaces dismisses the old folder preview first.
                    # Never swallow the click: Page/Files/History must run.
                    launcher.close_remote_folder_menu()
                    inside = True
                if not inside:
                    launcher.close_remote_folder_menu()
        menu = getattr(launcher, 'menu', None)
        if menu is None or not menu.isVisible():
            return False
        context = getattr(launcher, '_launch_context_menu', None)
        if (getattr(launcher, '_filesystem_dialog_depth', 0)
                or QApplication.activeModalWidget() is not None
                or (context is not None and context.isVisible())):
            return False
        # After Delete, a modal dialog has stolen focus from the Qt.Tool
        # column. Make the very next Esc close that review, even if focus
        # remains on a main-window widget or the column search editor.
        if (event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape):
            column = menu
            while column is not None and column.child is not None and column.child.isVisible():
                column = column.child
            if getattr(column, '_delete_review_visible', False):
                current = obj
                while isinstance(current, QObject):
                    if current is launcher or isinstance(current, CascadeMenu):
                        launcher.close_cascade_for_main_interaction()
                        event.accept()
                        return True
                    current = current.parent()
            return False
        if event.type() != QEvent.Type.MouseButtonPress:
            return False
        # Clicking ANY Remote surface dismisses an already open Page column
        # (the Remote itself stays visible).  Do this on press so the native
        # button click on release can immediately open a replacement Page.
        remote = getattr(launcher, 'remote_window', None)
        if (remote is not None and remote.isVisible()
                and isinstance(obj, QWidget)
                and (obj is remote or remote.isAncestorOf(obj))):
            if getattr(launcher, '_remote_page_menu', None) is not None:
                launcher.close_remote_page_menu()
            return False
        current = obj
        while isinstance(current, QObject):
            if isinstance(current, CascadeMenu):
                return False  # The pointer is still inside a popup column.
            if current is launcher:
                launcher.close_cascade_for_main_interaction()
                break
            current = current.parent()
        return False  # Always deliver the user's original click.


from expanded_view_model import normalize_options, expanded_targets, should_expand
from expanded_view import ExpandedLauncherView
from focus_session import (normalize_focus_state, focus_area_for_reopen,
                           resolve_path_ids)
from expanded_keyboard_model import (tab_target, FOCUS_ORDER, WEB_FOCUS_ORDER, root_step, middle_back_target,
                                     row_right_action)
from remote_navigation import navigation_order, normalize_area


class NormalWindowClickActivationFilter(QObject):
    """An explicit click on a visible normal Launcher may regain foreground.

    The frameless window is sometimes exposed behind Chrome but stays
    keyboard-inactive. Do not swallow its click or touch the legacy Tool mode.
    Recheck foreground on the next event-loop turn so native Qt activation
    can win first; Win32 attachment is only a guarded fallback.
    """
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.MouseButtonPress or not isinstance(obj, QWidget):
            return False
        launcher = self.launcher
        if (not qt_object_is_valid(launcher)
                or getattr(launcher, '_application_filters_removed', False)):
            return False
        # Real Launch mouse press is the key reproduction checkpoint, even
        # when the existing normal-window activation guard would skip repair.
        if getattr(obj, 'window', lambda: None)() is launcher:
            from obsidian_popout_activation_trace import active, record as trace_obsidian_popout
            if active():
                trace_obsidian_popout('launch_mouse_press_delivered')
                for delay in (0, 150, 500):
                    QTimer.singleShot(delay, lambda ms=delay:
                                      trace_obsidian_popout('launch_click_delayed', delay_ms=ms))
        if (launcher.dismiss_on_outside_click
                or not launcher.isVisible() or launcher.isMinimized()
                or obj.window() is not launcher):
            return False
        hwnd = int(launcher.winId())
        before = windows.foreground()
        from obsidian_popout_activation_trace import launch_click_needs_zorder_repair
        stale_obsidian = launch_click_needs_zorder_repair(hwnd)
        if before:
            def on_explicit_click(fg=before, stale=stale_obsidian):
                if (not qt_object_is_valid(launcher)
                        or not launcher.isVisible() or launcher.isMinimized()
                        or launcher.dismiss_on_outside_click):
                    return
                # The actual click may already have activated Launch without
                # moving it above Chrome. Do not require foreground mismatch.
                if windows.foreground() not in (fg, hwnd):
                    return  # A different window has since received focus.
                if windows.foreground() != hwnd:
                    launcher.restore_keyboard_focus(fg, reason='normal_window_click',
                                                    restore_current=False)
                if windows.foreground() not in (fg, hwnd):
                    return
                raised = windows.raise_normal_window(hwnd)
                DIAG.info('NORMAL_CLICK_ZORDER raised=%s foreground=%s obsidian_stale=%s',
                          raised, windows.foreground(), stale)
                from obsidian_popout_activation_trace import record as trace_obsidian_popout
                trace_obsidian_popout('launch_activation_repair_result',
                                     raised=bool(raised), obsidian_stale=bool(stale))
            QTimer.singleShot(0, on_explicit_click)
        return False


class Launcher(QWidget):
    CORNER_RADIUS = 10  # Main window corner radius in logical pixels.
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle('FRB Launch'); self.resize(390,440)
        self.setWindowIcon(application_icon())
        self.setMouseTracking(True)
        self.setMinimumHeight(240)
        self.setMinimumWidth(300)
        self.frame_title = QLabel('', self)
        self.frame_title.hide()
        self.app_records=installed_apps.read_cache(STATE/'apps_cache.json');self.apps_proc=None;self.apps_log=STATE/'apps.log'
        # A broken User setting must NEVER be silently ignored. Show an explicit
        # warning, keep the original User JSON untouched, and allow recovery.
        option_errors = []
        try:
            self.file_index_options_path = effective_options_path(LAUNCH_HOME, STATE, 'file_index')
        except Exception as option_error:
            self.file_index_options_path = LAUNCH_HOME / 'config' / 'file_index_options.json'
            option_errors.append('ファイル検索: ' + str(option_error))
        try:
            self.webview_settings = read_webview_settings(effective_options_path(LAUNCH_HOME, STATE, 'webview'))
        except Exception as option_error:
            self.webview_settings = read_webview_settings(LAUNCH_HOME / 'config' / 'webview_settings.json')
            option_errors.append('ブラウザー: ' + str(option_error))
        if option_errors:
            QTimer.singleShot(0, lambda reason='\n'.join(option_errors): self.show_launch_notice(
                QMessageBox.Icon.Warning, 'FRB Launch - User設定エラー',
                '保存済みUser設定を適用できませんでした。既存のUser JSONは保持しています。\n'
                'エラーのあったカテゴリのみSystem標準値で起動します。設定を確認してください。\n\n' + reason))
        self.file_index_db = STATE / 'file_index.db'
        self.file_index_busy = False
        self._file_index_manual = False
        self._file_index_cancel = threading.Event()
        self.file_index_signals = FileIndexSignals(self)
        self.file_index_signals.finished.connect(self.file_index_finished)
        self.file_index_signals.failed.connect(self.file_index_failed)
        self.file_index_settings = file_index.load_options(self.file_index_options_path)
        self.apps_timer=QTimer(self);self.apps_timer.setInterval(150);self.apps_timer.timeout.connect(self.poll_apps)
        self.launch_sort = SortSession()
        self.data = None; self.authored_items = []; self.mtime = None; self.config_size = None; self.target = 0; self.busy = False
        # A Qt item activation on double-click happens on the second DOWN.
        # Defer launching until its matching UP, otherwise Windows can revoke
        # the new GUI child's foreground permission on that last mouse input.
        self._pending_mouse_activation = None
        self._pending_mouse_foreground = None
        self._cloud_link_handoff = False
        self.stack = []; self.selection = None; self.checked = set(); self.return_page = None
        # None: deliberate picker from a Page. Query: a global-search hit
        # entered recipient selection and can return to global search.
        self._global_selection_query = None
        self._global_selection_choice_ids = None
        self.view_history = ViewNavigationHistory()
        self._nav_restoring = False
        self._nav_transition = False
        self._nav_search_timer = QTimer(self)
        self._nav_search_timer.setSingleShot(True)
        self._nav_search_timer.setInterval(600)
        self._nav_search_timer.timeout.connect(self._nav_flush_search)
        self.menu = None; self.pending_menu_item = None; self.file_icons = QFileIconProvider();self.icon_cache={}
        self.settings = QSettings(str(STATE / 'state.ini'), QSettings.Format.IniFormat)
        # The keyboard's last meaningful current is persisted when hidden.
        # Do not use QApplication.focusWidget() after losing foreground: Qt
        # may already have cleared it by the time app_state() calls dismiss().
        try:
            self._saved_focus_state = normalize_focus_state(
                json.loads(str(self.settings.value('last_current', '{}'))))
        except (ValueError, TypeError):
            self._saved_focus_state = {'area': 'search'}
        self._last_focus_area = None
        self._last_root_id = self._saved_focus_state.get('item_id') if self._saved_focus_state.get('area') == 'roots' else None
        self._restoring_last_focus = False
        self.color_theme = normalize_theme(self.settings.value('appearance_theme', 'dark'))
        # Preserve established behavior for existing installations.
        self.dismiss_on_outside_click = read_dismiss_on_outside(
            self.settings.value('dismiss_on_outside_click', 'true'))
        self.folder_open_mode = read_folder_open_mode(
            self.settings.value('folder_open_mode', 'single'))
        # Existing AppData states lacking this new key use the new standard.
        # defaults/state.ini controls the seed for fresh installations.
        self.exp_auto_expand = str(self.settings.value(
            'exp_auto_expand', 'false')).strip().lower() in (
                'true', '1', 'yes', 'on')
        # 3択リモコン表示。廃止済みの1.5列は復元しない。
        self.remote_display_mode = normalize_remote_display_mode(
            self.settings.value('remote_display_mode', None),
            legacy_enabled=self.settings.value('desktop_remote_enabled', 'false'),
            legacy_column15=self.settings.value('experiment_remote_15_column', 'false'))
        self.remote_on_desktop_double_click = mode_is_remote_window(self.remote_display_mode)
        # Public operating contract: Files column 1 always embeds Files Exp.
        # Retire both legacy experiment switches, including persisted overrides.
        self.files_root_hidden_mode = True
        self.files_exp_embedded_mode = True
        for retired_key in ('experiment_files_root_hidden',
                            'experiment_files_exp_embedded'):
            if self.settings.contains(retired_key):
                self.settings.remove(retired_key)
        self.remote_15_mode = False  # Retired: never enabled by saved settings.
        # Opt-in aim-only prototype: never move or click the OS cursor.
        self.mouse_pointer_rod_mode = str(self.settings.value(
            'experiment_mouse_pointer_rod', 'false')).strip().lower() in (
                'true', '1', 'yes', 'on')
        # Independent opt-in click adapter. Default is the original direct-Qt
        # List/Exp mode; this setting never enables Windows injection by itself.
        self.mouse_pointer_rod_windows_mode = str(self.settings.value(
            'experiment_mouse_pointer_rod_windows', 'false')).strip().lower() in (
                'true', '1', 'yes', 'on')
        # Legacy setting preserved internally. The public UI only exposes
        # Warp Rod, so an enabled legacy plain rod is upgraded to Y-follow.
        self.mouse_pointer_rod_smart_mode = str(self.settings.value(
            'experiment_mouse_pointer_rod_smart', 'false')).strip().lower() in (
                'true', '1', 'yes', 'on')
        if self.mouse_pointer_rod_mode and not self.mouse_pointer_rod_smart_mode:
            self.mouse_pointer_rod_smart_mode = True
            self.settings.setValue('experiment_mouse_pointer_rod_smart', True)
            self.settings.sync()
        self._remote_15_alignment_pending = False
        self.remote_window = None
        self._shuriken_wheel_gate = WheelShurikenGate()
        self._shuriken_keyboard_gate = PageKeyShurikenGate()
        self._remote_area = None
        # Sole operating target for the two Files columns. Search popups and
        # filesystem refreshes must NOT silently change this value.
        self._files_operating_target = 'directory'
        self._remote_popup_area = None
        # A retained launcher is a normal taskbar window, NOT an always-on-top Tool.
        # During construction nothing is visible, so changing flags is safe.
        self._apply_window_mode(initial=True)
        # Bookmarks now follows Launch's sole standard wheel behavior:
        # native Target Flow, then cursor-follow at a real scroll edge.
        # Obsolete bookmark-only A/B settings must not override that rule.
        self.bookmark_pointer_follow = True
        self.bookmark_wan_enabled = True
        for obsolete_key in ('bookmark_pointer_follow', 'bookmark_wan_enabled'):
            if self.settings.contains(obsolete_key):
                self.settings.remove(obsolete_key)
        self.settings.sync()
        # Release policy: system-pointer movement must be enabled explicitly.
        # Respect previously saved on/off choices, but default NEW installs OFF.
        self.pointer_warp_enabled = read_pointer_warp_enabled(self.settings)
        self.vdi_no_cursor_warp = not self.pointer_warp_enabled  # legacy QSettings key
        self._pointer_warp_notice = None
        # Search-only sort state; non-search lists keep their configured order
        # and drag-to-reorder behavior.  A value of -1 means unsorted.
        sort_col = str(self.settings.value('result_sort_column', -1))
        self.result_sort_column = int(sort_col) if sort_col in ('0', '1') else -1
        self.result_sort_desc = str(self.settings.value('result_sort_desc', 'false')).lower() in ('true', '1')
        self.page_id = self.settings.value('page', 'work')
        # New public installs start with the permanent Files Exp/List.
        # A prior explicit Compact choice in state.ini is still honored.
        self.view_mode = str(self.settings.value('view_mode', 'expanded')).lower()
        if self.view_mode not in ('classic', 'expanded'):
            self.view_mode = 'classic'
        self.expanded_options = self._read_expanded_options()
        if self.view_mode == 'expanded':
            # The Files workspace is the public default regardless of which
            # Compact Page was selected in a previous session.
            self.page_id = self.expanded_options['page_id']
        self.bookmark_browser = str(self.settings.value('bookmark_browser', 'chrome')).lower()
        if self.bookmark_browser not in browser_bookmarks.BROWSERS:self.bookmark_browser = 'chrome'
        self.bookmark_signature = None
        self.bookmark_profiles = []
        self.bookmark_errors = []

        self.search_history = SearchHistory(STATE / 'search_history.json')
        self.session_history = SessionSearchHistory()  # RAM only, never persisted
        self.session_history_expanded = True
        self._session_edit_draft = None
        self._last_search_value = ''
        self._search_user_edit_pending = False
        self._live_search_timer = QTimer(self)
        self._live_search_timer.setSingleShot(True)
        self._live_search_timer.timeout.connect(self.render_settled_search)
        self._session_history_timer = QTimer(self)
        self._session_history_timer.setSingleShot(True)
        self._session_history_timer.setInterval(1650)
        self._session_history_timer.timeout.connect(self.record_session_search)
        self.search_categories = SearchHistoryCategories(
            STATE / 'search_history_categories.json', self.search_history.keywords)
        self.search = QLineEdit()
        self.search.setObjectName('mainSearchField')
        self.search.setPlaceholderText('アプリ・ファイル・ブックマークを検索…')
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(36)
        self.search.setMaximumHeight(36)
        # Give narrow windows some flexibility. The Page strip has its own
        # bounded width and scroll buttons; do not force a 240px search field.
        self.search.setMinimumWidth(100)
        self.search.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        # A child QToolButton retains an actual 28dp icon.  A leading
        # QLineEdit action gets silently reduced to 16dp by Windows/Qt.
        self.search_glyph = QToolButton(self.search)
        self.search_glyph.setObjectName('searchGlyph')
        self.search_glyph.setFixedSize(32, 32)
        self.search_glyph.setIconSize(QSize(28, 28))
        self.search_glyph.setIcon(toolbar_outline_icon('search', theme_family(self.color_theme)))
        self.search_glyph.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.search_glyph.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.search_glyph.setToolTip('全Pageから検索')
        # A small trailing chevron makes the '/' history shortcut discoverable.
        chevron = QPixmap(14, 14); chevron.fill(Qt.GlobalColor.transparent)
        painter = QPainter(chevron); painter.setPen(QPen(QColor('#7a9488' if self.color_theme == 'light' else '#a9bed2'), 1.7))
        painter.drawLine(3, 5, 7, 9); painter.drawLine(7, 9, 11, 5); painter.end()
        self.history_action = self.search.addAction(QIcon(chevron), QLineEdit.ActionPosition.TrailingPosition)
        self.history_action.setToolTip('検索履歴を表示 (/)')
        self.history_action.triggered.connect(self.toggle_history_popup)
        # Put category creation next to the magnifier, not at the far-right
        # edge of a wide search field. Keep the QAction for Remote/context
        # menus, which call its trigger() and read its icon().
        plus_icon = QPixmap(16, 16); plus_icon.fill(Qt.GlobalColor.transparent)
        plus_painter = QPainter(plus_icon)
        plus_painter.setPen(QPen(QColor('#608a76'), 2))
        plus_painter.drawLine(8, 3, 8, 13)
        plus_painter.drawLine(3, 8, 13, 8)
        plus_painter.end()
        self.history_category_action = QAction(
            QIcon(plus_icon), '検索履歴カテゴリーを追加', self.search)
        self.history_category_action.setToolTip('検索履歴カテゴリーを追加')
        self.history_category_action.triggered.connect(self.add_history_category)
        self.history_category_button = QToolButton(self.search)
        self.history_category_button.setObjectName('searchHistoryCategoryButton')
        self.history_category_button.setDefaultAction(self.history_category_action)
        self.history_category_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.history_category_button.setFixedSize(24, 28)
        self.history_category_button.setIconSize(QSize(16, 16))
        self.history_category_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.history_category_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Unified, one-row header: brand / navigation / search / Page tabs /
        # settings / window controls. The old second toolbar row is removed.
        self.search_bar = QWidget(self)
        self.search_bar.setObjectName('searchBar')
        self.search_bar.setMinimumHeight(50)
        search_row = QHBoxLayout(self.search_bar)
        search_row.setContentsMargins(8, 3, 6, 3)
        search_row.setSpacing(6)

        self.brand_widget = QWidget(self.search_bar)
        self.brand_widget.setObjectName('brandWidget')
        brand_row = QHBoxLayout(self.brand_widget)
        brand_row.setContentsMargins(2, 0, 8, 0)
        brand_row.setSpacing(10)
        self.brand_icon_label = QLabel(self.brand_widget)
        self.brand_icon_label.setObjectName('brandIconLabel')
        self.brand_icon_label.setPixmap(brand_pixmap(30))
        self.brand_icon_label.setFixedSize(32, 32)
        self.brand_title_label = QLabel('FRB Launch', self.brand_widget)
        self.brand_title_label.setObjectName('brandTitleLabel')
        brand_row.addWidget(self.brand_icon_label)
        brand_row.addWidget(self.brand_title_label)
        search_row.addWidget(self.brand_widget, 0)
        search_row.addSpacing(4)
        search_row.addWidget(self.search, 1)

        self.theme_button = QPushButton('', self.search_bar)
        self.theme_button.setObjectName('headerSettingsButton')
        self.theme_button.setFixedSize(36, 36)
        self.theme_button.setIconSize(QSize(22, 22))
        self.theme_button.setToolTip('表示テーマを切り替え／Studioくんで設定')
        self.theme_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self.open_theme_menu)
        search_row.addWidget(self.theme_button)

        self.header_divider = QFrame(self.search_bar)
        self.header_divider.setObjectName('headerDivider')
        self.header_divider.setFrameShape(QFrame.Shape.VLine)
        self.header_divider.setFixedHeight(28)
        search_row.addWidget(self.header_divider)

        # The minimize control only belongs to the normal-window (keep-visible) mode.
        self.minimize_button = QPushButton('', self.search_bar)
        self.maximize_button = QPushButton('', self.search_bar)
        self.close_button = QPushButton('', self.search_bar)
        for button, object_name, tip in (
            (self.minimize_button, 'windowFrameButton', '最小化'),
            (self.maximize_button, 'windowFrameButton', '最大化 / 元に戻す'),
            (self.close_button, 'windowCloseButton', '閉じる')):
            button.setObjectName(object_name)
            button.setFixedSize(32, 32)
            button.setIconSize(QSize(18, 18))
            button.setToolTip(tip)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            search_row.addWidget(button)
        self.minimize_button.clicked.connect(self.minimize_launcher)
        self.minimize_button.setVisible(not self.dismiss_on_outside_click)
        self.maximize_button.clicked.connect(self.toggle_maximize_restore)
        # The title-bar × is an explicit close request, not an outside click.
        # Route it through closeEvent() so a docked Sakura guest does not make
        # this button inert. closeEvent() calls dismiss(force=True) while
        # preserving the editor HWND and all unsaved work.
        self.close_button.clicked.connect(self.close)

        # Reuse the EXISTING header surface as a move handle; do not enlarge
        # the window or intercept the search edit, settings, or frame buttons.
        # The search_bar itself receives presses on its top/bottom whitespace,
        # and the decorative brand widgets receive presses on the title.
        self._passive_header_drag = PassiveHeaderDrag(self)
        # The app logo AND 'FRB Launch' caption double-click like a real
        # Windows titlebar; searching and frame buttons are never intercepted.
        for surface in (self.search_bar, self.brand_widget,
                        self.brand_icon_label, self.brand_title_label,
                        self.header_divider):
            surface.setProperty('frbHeaderDoubleClick', 'window')
            surface.installEventFilter(self._passive_header_drag)

        # Browser-style view navigation is separate from ←/→ keyboard
        # shortcuts used by Page tabs, cascades and recipient selection.
        self.nav_toolbar = QWidget(self)
        self.nav_toolbar.setObjectName('navigationToolbar')
        nav_layout = QHBoxLayout(self.nav_toolbar)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(6)
        # Use real vector icons, never tiny platform-dependent Unicode glyphs.
        self.nav_back_button = QPushButton(self.nav_toolbar)
        self.nav_forward_button = QPushButton(self.nav_toolbar)
        self.nav_home_button = QPushButton(self.nav_toolbar)
        for button, name, tip in (
            (self.nav_back_button, 'navBackButton', '前の画面に戻る'),
            (self.nav_forward_button, 'navForwardButton', 'Filesのフォルダー履歴を進む'),
            (self.nav_home_button, 'navHomeButton', 'HOME：Files Expの先頭行を選択→Files Listへ表示（全枝折りたたみ）')):
            button.setObjectName(name)
            button.setToolTip(tip)
            button.setFixedSize(40, 40)
            button.setIconSize(QSize(22, 22))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            nav_layout.addWidget(button)
        self.nav_back_button.clicked.connect(self.navigate_back)
        self.nav_forward_button.clicked.connect(self.navigate_forward)
        self.nav_forward_button.hide()  # Visible only while Files Explorer is active.
        self.nav_home_button.clicked.connect(self.navigate_home)
        # Reuse the original navigation widget directly in the header.
        # Moving a widget between layouts preserves its signals and behavior.
        search_row.insertWidget(search_row.indexOf(self.search), self.nav_toolbar, 0)
        # Move settings next to HOME (left-side operation cluster).
        search_row.removeWidget(self.theme_button)
        nav_layout.addWidget(self.theme_button)
        self.update_notice_button = QPushButton('', self.nav_toolbar)
        self.update_notice_button.setObjectName('headerUpdateNotice')
        self.update_notice_button.setFixedSize(27, 32)
        self.update_notice_button.setIconSize(QSize(22, 22))
        self.update_notice_button.setToolTip('新しいバージョンがあります（確認だけ・更新は任意）')
        self.update_notice_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_notice_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.update_notice_button.clicked.connect(self.show_update_information)
        nav_layout.addWidget(self.update_notice_button)
        self.update_notice_button.hide()
        self._quiet_update_checked = False
        self.version_notice_found.connect(self._set_update_notice)
        # Inline overlay: left of QLineEdit's native clear (x) and history
        # chevron actions.  Never add it to search_row, which puts it OUTSIDE.
        self.save_history_button = QPushButton('履歴登録', self.search)
        self.save_history_button.setObjectName('saveHistoryButton')
        self.save_history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_history_button.setToolTip('現在の検索文字列を履歴へ登録')
        self.save_history_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.save_history_button.setFixedSize(82, 26)
        self.save_history_button.hide()
        self.save_history_button.clicked.connect(lambda checked=False: self.remember_search())
        self.layout_search_inner_controls()
        self.theme_menu = QMenu(self)
        # Settings is a non-grabbing Qt.Tool QMenu. Route real keyboard arrows
        # through the SAME RemoteContextWheel runner used by ぐりぐり; Qt's
        # native keyboard QMenu focus cannot be assumed for a Tool window.
        self.theme_menu._frb_keyboard_opened = True
        self._wire_hybrid_context_menu(self.theme_menu, context=False)
        heading = self.theme_menu.addAction('外観テーマ')
        heading.setEnabled(False)
        self.theme_action_group = QActionGroup(self)
        self.theme_action_group.setExclusive(True)
        self.theme_actions = {}
        # Adding a new registered theme also creates its menu entry.
        for theme_id in available_themes():
            action = self.theme_menu.addAction(theme_palette(theme_id)['label'])
            action.setCheckable(True)
            self.theme_action_group.addAction(action)
            action.triggered.connect(lambda checked=False, key=theme_id: self.set_color_theme(key))
            self.theme_actions[theme_id] = action
        self.light_theme_action = self.theme_actions['light']
        self.dark_theme_action = self.theme_actions['dark']
        # The legacy Bookmarks-only follow/WAN toggles are retired.
        # A future all-area interaction mode selector can live here, but
        # Bookmarks is not treated as a special case anymore.
        self.theme_menu.addSeparator()
        self.pointer_warp_menu = self.theme_menu.addMenu('マウスポインター自動移動')
        self.pointer_warp_menu.setToolTipsVisible(True)
        self.pointer_warp_mode_group = QActionGroup(self)
        self.pointer_warp_mode_group.setExclusive(True)
        self.pointer_warp_mode_actions = {}
        for enabled, title, tip in (
                (True, 'ON', 'マウスカーソルを選択位置へ自動移動させます。明示的に選んだ場合のみ有効。'),
                (False, 'OFF（仮想環境等の非対応環境用）',
                 '自動移動なし。Citrix / VDI等でもホイール選択を使えます。')):
            action = self.pointer_warp_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(self.pointer_warp_enabled == enabled)
            action.setToolTip(tip)
            self.pointer_warp_mode_group.addAction(action)
            action.triggered.connect(
                lambda checked=False, value=enabled: self.set_pointer_warp_enabled(value))
            self.pointer_warp_mode_actions[enabled] = action
        self.theme_menu.addSeparator()
        outside_menu = self.theme_menu.addMenu('Launch外をクリックしたとき')
        self.outside_mode_group = QActionGroup(self)
        self.outside_mode_group.setExclusive(True)
        self.outside_mode_actions = {}
        for value, title in ((True, 'Launchを隠す'),
                             (False, 'Launchを表示したまま')):
            action = outside_menu.addAction(title)
            action.setCheckable(True)
            self.outside_mode_group.addAction(action)
            action.setChecked(self.dismiss_on_outside_click == value)
            action.triggered.connect(
                lambda checked=False, enabled=value: self.set_dismiss_on_outside_click(enabled))
            self.outside_mode_actions[value] = action
        folder_menu = self.theme_menu.addMenu('Files Listでフォルダーを開く操作')
        self.folder_mode_group = QActionGroup(self)
        self.folder_mode_group.setExclusive(True)
        self.folder_mode_actions = {}
        for value, title in (('single', 'シングルクリック'),
                             ('double', 'ダブルクリック')):
            action = folder_menu.addAction(title)
            action.setCheckable(True)
            action.setToolTip('Files List（第2列）のフォルダーを開くクリック方法です。'
                              'Files Exp（第1列）とブックマークには影響しません。')
            self.folder_mode_group.addAction(action)
            action.setChecked(self.folder_open_mode == value)
            action.triggered.connect(
                lambda checked=False, mode=value: self.set_folder_open_mode(mode))
            self.folder_mode_actions[value] = action
        self.theme_menu.addSeparator()
        remote_menu = self.theme_menu.addMenu('リモコン表示')
        self.remote_display_group = QActionGroup(self)
        self.remote_display_group.setExclusive(True)
        self.remote_display_actions = {}
        for value, caption in (
                ('off', '使用しない'),
                ('window', 'リモコンウィンドウ 別Window'),
                ('wheel', 'ぐりぐりボタンのみ')):
            action = remote_menu.addAction(caption)
            action.setCheckable(True)
            action.setChecked(self.remote_display_mode == value)
            self.remote_display_group.addAction(action)
            action.triggered.connect(
                lambda checked=False, selected=value: self.set_remote_display_mode(selected))
            self.remote_display_actions[value] = action
        # Warp Rod is the ONLY public rod family. The old plain-rod engine
        # remains internally for compatibility, but is not a menu option.
        # Preserve existing QSettings keys across upgrades.
        self.mouse_pointer_rod_menu = self.theme_menu.addMenu(
            'ワープ差し棒 ～ぐりぐりスピナー～（上下追従）')
        self.mouse_pointer_rod_menu.setToolTipsVisible(True)
        self.mouse_pointer_rod_choice_group = QActionGroup(self)
        self.mouse_pointer_rod_choice_group.setExclusive(True)
        self.mouse_pointer_rod_choice_actions = {}
        for choice, label, tip in (
                ('off', '使用しない',
                 '差し棒を表示せず、通常のぐりぐり操作を使います。'),
                ('direct', 'Files List / Exp を直接選択',
                 '差し棒の青い操作エリアから、Files List / Expの行を直接選びます。'
                 'Windowsへのクリック送信は行いません。'),
                ('windows', 'Windowsマウス方式',
                 'クリック時だけOSのマウスポインターを差し棒の先端へ移動し、'
                 'Windowsクリックを送って元の位置へ戻します。')):
            action = self.mouse_pointer_rod_menu.addAction(label)
            action.setCheckable(True)
            action.setToolTip(tip)
            self.mouse_pointer_rod_choice_group.addAction(action)
            action.triggered.connect(
                lambda checked=False, key=choice: self.select_mouse_pointer_rod_choice(key))
            self.mouse_pointer_rod_choice_actions[choice] = action
        # Preserve attribute names used by related logic but not their old
        # two-toggle meaning: these are now mutually exclusive choices.
        self.mouse_pointer_rod_action = self.mouse_pointer_rod_choice_actions['direct']
        self.mouse_pointer_rod_windows_action = self.mouse_pointer_rod_choice_actions['windows']
        # No separate checkbox for Y-follow: selecting either rod click mode
        # enables the Warp Rod automatically. This internal reference is kept
        # for legacy setters; there is deliberately no visible QAction.
        self.mouse_pointer_rod_smart_action = None
        self._sync_mouse_pointer_rod_menu()
        self.theme_menu.addSeparator()
        # Keep Compact switching available from the existing header button,
        # but HIDE its duplicated context-menu item for the public release.
        self.compact_mode_action = QAction('Compact表示へ切り替え', self)
        self.compact_mode_action.setToolTip('Compact表示とFiles／Browser表示を切り替え')
        self.compact_mode_action.triggered.connect(self.toggle_expanded_view)
        self.theme_studio_action = self.theme_menu.addAction('メニュー設定 (FRB Studio)')
        self.theme_studio_action.triggered.connect(
            lambda checked=False: self.launch_configuration_studio(page_properties=True))
        self.theme_option_settings_action = self.theme_menu.addAction('オプション設定...')
        self.theme_option_settings_action.triggered.connect(self.open_option_settings)
        self.theme_menu.addSeparator()
        self.theme_update_action = self.theme_menu.addAction('バージョン情報...')
        self.theme_update_action.triggered.connect(self.show_update_information)
        # The separate About popup duplicated the unified version dialog.
        self.tabs = FocusPageTabBar(); self.tabs.setExpanding(False); self.tabs.setDrawBase(False)
        # Non-grabbing folder columns sometimes leave native keyboard focus on
        # the Page tabs; it must still be possible to start an IME composition.
        self.tabs.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        # Apply full tab styles (including *unselected* tabs) so Windows does
        # not fall back to the legacy beveled/3D native QTabBar appearance.
        self.tabs.setStyleSheet(PAGE_TABS_QSS)
        self.tabs.setUsesScrollButtons(True)
        # To the RIGHT of search, BEFORE settings. Tabs remain the same
        # FocusPageTabBar (keyboard, wheel, and Page events are preserved).
        search_row.insertWidget(search_row.indexOf(self.header_divider), self.tabs, 0)
        # A narrow Compact window cannot physically contain three Page tabs,
        # the search field and all controls on ONE row. Show a small Page menu
        # in that situation, retaining the three real tabs when space permits.
        self.page_overflow_button = QPushButton('Page ▾', self.search_bar)
        self.page_overflow_button.setObjectName('headerPageOverflow')
        self.page_overflow_button.setFixedHeight(34)
        self.page_overflow_button.setFixedWidth(72)
        self.page_overflow_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.page_overflow_button.clicked.connect(self.open_header_page_menu)
        self.page_overflow_button.hide()
        search_row.insertWidget(search_row.indexOf(self.header_divider), self.page_overflow_button, 0)
        self.list = ReorderTree(self); self.list.setObjectName('mainLaunchList'); self.list.setColumnCount(2); self.list.setHeaderHidden(True); self.list.setRootIsDecorated(False)
        self.list.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.list.setHeaderLabels(['タイトル', '説明・場所'])
        self.list.setHeader(ExplorerSortHeader(Qt.Orientation.Horizontal, self.list))
        self.list.setHeaderHidden(True)
        header = self.list.header()
        header.setSectionsMovable(False)
        header.setStretchLastSection(False)  # both columns must be user-resizable
        header.setMinimumSectionSize(70)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setToolTip('境界をドラッグ：列幅変更 / 見出しクリック：昇順・降順')
        # QTreeView.setSortingEnabled(False) ALSO disables header clicks.
        # Enable clickable sections AFTER it, then sort our search pairs only.
        # Native Qt sorting must stay disabled to preserve manual menu order.
        self.list.setSortingEnabled(False)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel);self.list.verticalScrollBar().setSingleStep(35)
        # The same QTreeWidget serves two modes, but widths are independent.
        # No visible header is needed to resize the main menu's first column.
        self._column_mode = None
        self._applying_column_layout = False
        self._main_width_drag = None
        self._main_column_hover = False
        header.sectionClicked.connect(self.sort_search_column)
        header.sectionResized.connect(self.save_result_column_width)
        self.list.setMouseTracking(True); self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.footer = TimedStatusFooter('↑↓ 選択   → 展開   ← 戻る   Enter 実行   Esc 閉じる')
        self.files_item_count = QLabel('')
        self.files_item_count.setObjectName('filesItemCount')
        self.files_item_count.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.files_item_count.setToolTip('表示中の項目数と選択項目のサイズ合計。フォルダー内のサイズは含みません')
        self.files_item_count.hide()
        self.footer_row = QWidget(self)
        self.footer_row.setObjectName('launchFooterRow')
        footer_layout = QHBoxLayout(self.footer_row)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(8)
        footer_layout.addWidget(self.files_item_count, 0)
        footer_layout.addWidget(self.footer, 1)
        # The title header must reach the frame's inner edges.  Keep the
        # original 12px inset for all content below it, but not the header.
        layout = QVBoxLayout(self); layout.setContentsMargins(6,8,6,12); layout.setSpacing(0)
        self.main_body = QWidget(self)
        self.main_body.setObjectName('mainBody')
        body_layout = QVBoxLayout(self.main_body)
        body_layout.setContentsMargins(6, 0, 6, 0)
        body_layout.setSpacing(8)
        self.selection_tools = QWidget()
        buttons = QHBoxLayout(self.selection_tools); buttons.setContentsMargins(0,0,0,0)
        for title, callback in [('全選択 (Ctrl+A)', lambda:self.select_all(True)), ('全解除 (Ctrl+Shift+A)', lambda:self.select_all(False)), ('戻る (←)', self.go_back)]:
            button = QPushButton(title); button.clicked.connect(callback); buttons.addWidget(button)
        # Keep Send directly next to Back: the right edge of a wide Files
        # window is too far away from the other recipient controls.
        # The existing F12 command is also a visible affordance for people
        # who don't know Launch's keyboard shortcuts (e.g. email recipients).
        self.selection_send_button = QPushButton('送信 (F12)', self.selection_tools)
        self.selection_send_button.setToolTip('選択した宛先を送信します（F12と同じ操作）')
        self.selection_send_button.clicked.connect(self.confirm_selection)
        self.selection_send_button.setEnabled(False)
        buttons.addWidget(self.selection_send_button)
        buttons.addStretch()
        self.selection_tools.hide()
        # Retain the old mode action widget internally for compatibility with
        # established callers; the user-facing control is now in settings.
        # Neither the old Page bar nor the mode button occupies screen height.
        self.mode_bar = QWidget(self)
        self.mode_bar.setObjectName('pageBar')
        self.mode_button = QPushButton('Three-layer', self.mode_bar)
        self.mode_button.setObjectName('expandedModeButton')
        self.mode_button.setIconSize(QSize(22, 22))
        self.mode_button.setToolTip('CompactとFiles／Browserを切り替え')
        self.mode_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mode_button.clicked.connect(self.toggle_expanded_view)
        self.mode_bar.hide()
        self.expanded_view = ExpandedLauncherView(self)
        # The view is now fully attached; apply the restored experiment state.
        self.expanded_view.apply_files_root_hidden_mode()
        # A single clipboard drives cut visuals in the main Files columns,
        # the Remote cascade, and the companion Files Exp tree.
        QApplication.clipboard().dataChanged.connect(self.refresh_main_files_cut_visuals)
        # Allow dragging from the workspace-strip whitespace as well.
        # Only background surfaces receive the filter; the actual Files /
        # Browser buttons and authored root buttons keep their clicks.
        for surface in (self.expanded_view.root_widget,
                        self.expanded_view.toolbar_scroller,
                        self.expanded_view.toolbar_scroller.viewport()):
            surface.installEventFilter(self._passive_header_drag)
        # Wheel Tab: share one cooldown across Page, toolbar and Files panels.
        self.tabs._zone_navigation = self.expanded_view.wheel_zone_navigation
        self.tabs._zone_enabled = lambda: self.view_mode == 'expanded'
        self.tabs._pointer_warp_enabled = lambda: self.pointer_warp_enabled
        self.expanded_view.hide()
        layout.addWidget(self.search_bar)
        for w in (self.selection_tools, self.list,
                  self.expanded_view, self.footer_row):
            body_layout.addWidget(w)
        layout.addWidget(self.main_body, 1)
        self._dark_main_qss = '''QWidget{background:#202b29;color:#e5ebf3;font-family:"Yu Gothic UI";font-size:13px;} QLineEdit{background:#101720;border:1px solid #40536d;border-radius:7px;padding:5px 10px;font-size:15px;} QTreeWidget{border:0;outline:0;background:#202b29;} QTreeWidget::item{height:35px;padding:0 6px;} QTreeWidget::item:selected{background:#304d70;color:white;} QTreeWidget::item:selected:!active{background:#304d70;color:white;} QTreeWidget#mainLaunchList::item:selected{background:transparent;color:#e5ebf3;} QTreeWidget#mainLaunchList::item:hover{background:transparent;} QHeaderView::section{background:#2c3d49;color:#e5ebf3;border:0;border-right:1px solid #526377;border-bottom:1px solid #526377;padding:3px 8px;} QHeaderView::section:hover{background:#385268;} QLabel{color:#8d9caf;font-size:11px;} QMenu{background:#202b39;border:1px solid #435369;padding:5px;} QMenu::item{padding:8px 20px;} QMenu::item:selected{background:#304d70;} QAbstractScrollArea::corner{background:#202b29;border:0;}'''
        # Search mode may show both scroll axes.  Keep their look consistent
        # with the slim cascade scrollbar; do not change their policies or sorting.
        self.list.verticalScrollBar().setStyleSheet(MAIN_LIST_SCROLLBAR_QSS)
        self.list.horizontalScrollBar().setStyleSheet(MAIN_LIST_SCROLLBAR_QSS)
        # Native *owned* tool window: it can appear above an independent
        # Obsidian overlay. Unlike Qt.Popup it does not grab the keyboard, so
        # typing in the main search/Remote remains unchanged.
        self.history_popup = QFrame(
            self, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.history_popup.setAttribute(
            Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.history_popup.setObjectName('historyPopup')
        self._dark_history_qss = history_popup_qss('dark')
        history_layout = QVBoxLayout(self.history_popup)
        history_layout.setContentsMargins(5, 5, 5, 5); history_layout.setSpacing(0)
        self._search_history_wheel_delta = 0
        self._search_history_warp_generation = 0
        # Local in-memory filter: never edits global search or persists keywords.
        self.history_filter = QLineEdit(self.history_popup)
        self.history_filter.setObjectName('historyFilter')
        self.history_filter.setPlaceholderText('履歴内を検索...')
        self.history_filter.setToolTip('検索履歴の中だけを絞り込みます（メイン検索には影響しません）')
        self.history_filter.setClearButtonEnabled(True)
        self.history_filter.setFixedHeight(30)
        history_layout.addWidget(self.history_filter)
        history_layout.addSpacing(3)
        history_toolbar = QHBoxLayout()
        history_toolbar.setContentsMargins(5, 2, 5, 5)
        history_toolbar.setSpacing(4)
        history_title = QLabel('検索履歴', self.history_popup)
        history_toolbar.addWidget(history_title)
        history_toolbar.addStretch(1)
        self.history_expand_button = QPushButton('全展開', self.history_popup)
        self.history_collapse_button = QPushButton('全折畳', self.history_popup)
        self.history_add_button = QPushButton('＋', self.history_popup)
        for button in (self.history_expand_button, self.history_collapse_button,
                       self.history_add_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setFixedHeight(24)
            history_toolbar.addWidget(button)
        self.history_add_button.setFixedWidth(28)
        self.history_expand_button.clicked.connect(lambda: self.set_all_history_categories(True))
        self.history_collapse_button.clicked.connect(lambda: self.set_all_history_categories(False))
        self.history_add_button.clicked.connect(self.add_history_category)
        history_layout.addLayout(history_toolbar)
        self.history_choices = HistoryCategoryTree(self.history_popup)
        # IME preedit belongs to the search box, not the history list. Qt
        # must deliver InputMethod events here so they can be redirected.
        self.history_choices.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.history_choices.setObjectName('historyChoices')
        self.history_choices.setColumnCount(2)
        self.history_choices.setHeaderHidden(True)
        self.history_choices.setRootIsDecorated(False)
        self.history_choices.setIndentation(18)
        self.history_choices.setSortingEnabled(False)
        self.history_choices.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.history_choices.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.history_choices.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # History overlay has its own parent stylesheet: style the scrollbar
        # widgets explicitly so Windows does not draw the legacy arrows/track.
        apply_scrollbar_theme(self.history_choices, '#223043')
        self.history_choices.header().setStretchLastSection(False)
        self.history_choices.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.history_choices.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.history_choices.setColumnWidth(1, 34)
        self.history_choices.setIconSize(QSize(19, 19))
        self.history_clock_icon = history_clock_icon()
        self.history_choices.itemClicked.connect(self.history_row_clicked)
        self.history_choices.orderChanged.connect(self.history_reordered)
        self.history_choices.structureChanged.connect(self.history_structure_changed)
        self.history_choices.itemExpanded.connect(self.history_category_expanded)
        self.history_choices.itemCollapsed.connect(self.history_category_collapsed)
        self.history_choices.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_choices.customContextMenuRequested.connect(self.history_category_context_menu)
        self.history_filter.textChanged.connect(self.filter_history_popup)
        self.history_filter.returnPressed.connect(self.select_history_keyword)
        self.history_filter.installEventFilter(self)
        history_layout.addWidget(self.history_choices)
        self.history_popup.hide()
        QApplication.instance().applicationStateChanged.connect(
            self._dismiss_histories_when_inactive)
        self.history_choices.installEventFilter(self)
        self.history_choices.viewport().installEventFilter(self)
        self.tray = QSystemTrayIcon(tray_icon(), self); self.tray.setToolTip('FRB Launch — ' + DEFAULT_LAUNCH_HOTKEY)
        traymenu = QMenu(self)
        traymenu.addAction('開く', self.summon)
        logos_menu = traymenu.addMenu('FRB Logos Console')
        logos_menu.addAction('業務Console', lambda: self.open_logos_console(work=True))
        logos_menu.addAction('サンプルデータ', lambda: self.open_logos_console(False))
        logos_menu.addAction('Qiita実データ（読み取り専用）', lambda: self.open_logos_console(True))
        traymenu.addAction('設定フォルダーを開く', lambda:self.open_target(str(CONFIG.parent)))
        traymenu.addAction('設定ファイルの初期化...', self.reset_launch_settings)
        traymenu.addAction('アプリ一覧を更新', self.refresh_apps)
        traymenu.addAction('アプリ一覧JSONを開く', lambda:self.open_target(str(STATE/'apps_cache.json')))
        traymenu.addSeparator()
        self.file_index_refresh_action = traymenu.addAction('ファイル索引を今すぐ更新', lambda: self.refresh_file_index(manual=True))
        traymenu.addAction('ファイル索引の状態を表示', self.show_file_index_status)
        self.file_index_clear_action = traymenu.addAction('ファイル索引SQLite DBをクリア', self.clear_file_index)
        traymenu.addAction('ファイル索引の設定JSONを開く',
                           lambda: self.open_target(str(self.file_index_options_path)))
        traymenu.addSeparator()
        browser_menu = traymenu.addMenu('ブックマークのブラウザ')
        self.bookmark_browser_actions = {}
        for key, title in (('chrome', 'Chrome'), ('edge', 'Edge')):
            action = browser_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(self.bookmark_browser == key)
            action.triggered.connect(lambda checked=False, name=key:self.select_bookmark_browser(name))
            self.bookmark_browser_actions[key] = action
        traymenu.addAction('ブックマークを更新', lambda:self.refresh_bookmarks(force=True))
        traymenu.addAction('ブックマーク取得診断', self.show_bookmark_diagnostics)
        traymenu.addAction('ブックマークファイルを指定（手動）', self.pick_bookmark_file)
        self.bookmark_auto_action = traymenu.addAction(
            '手動指定を解除（自動取得へ）', self.use_auto_bookmarks)
        self.update_bookmark_source_action()
        traymenu.addAction('ログフォルダーを開く', lambda:self.open_target(str(STATE)))
        traymenu.addSeparator(); traymenu.addAction('終了', self.quit)
        install_terminal_menu(traymenu)
        self.tray_menu = traymenu
        self.apply_color_theme()
        self.tray.setContextMenu(traymenu); self.tray.activated.connect(lambda r:self.summon() if r==QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self.search.textEdited.connect(self.search_user_edited)
        self.search.textChanged.connect(self.search_text_changed)
        self.tabs.currentChanged.connect(self.page_changed)
        self.tabs.currentChanged.connect(lambda *_: self.update_header_tab_width())
        self.list.itemActivated.connect(lambda item,col:self.activate(item.data(0,Qt.ItemDataRole.UserRole)))
        self.list.itemChanged.connect(self.check_changed)
        self.list.itemEntered.connect(self.hover)
        self.hover_timer = QTimer(self); self.hover_timer.setSingleShot(True); self.hover_timer.timeout.connect(self.open_hover)
        self.search.installEventFilter(self); self.list.installEventFilter(self); self.tabs.installEventFilter(self)
        self.expanded_view.address_bar.editor.installEventFilter(self)
        # The thin margins around the Page QTabBar belong to its containing
        # header, not the tab widget; make those blank clicks focus Page 1 too.
        self.mode_bar.installEventFilter(self)
        for panel in (self.expanded_view.left, self.expanded_view.middle, self.expanded_view.right):
            panel.tree.installEventFilter(self)
            panel.tree.viewport().installEventFilter(self)
        # Root toolbar buttons are recreated when Data/Page definitions reload.
        # Install filters in ExpandedLauncherView.refresh() for each new button.
        # QTreeWidget sends mouse events from its viewport, not from the tree.
        # An empty-area double-click navigates back only while inside a submenu.
        self.list.viewport().installEventFilter(self)
        QApplication.instance().focusChanged.connect(self.capture_last_focus_change)
        self._application_filters_removed = False
        self._cascade_outside_click_filter = CascadeOutsideClickFilter(self)
        QApplication.instance().installEventFilter(self._cascade_outside_click_filter)
        self._history_outside_click_filter = HistoryOutsideClickFilter(self)
        QApplication.instance().installEventFilter(self._history_outside_click_filter)
        self._frame_cursor_reset_filter = FrameEdgeCursorResetFilter(self)
        QApplication.instance().installEventFilter(self._frame_cursor_reset_filter)
        self._normal_click_activation_filter = NormalWindowClickActivationFilter(self)
        QApplication.instance().installEventFilter(self._normal_click_activation_filter)
        # Also cover exits not initiated through the tray menu (e.g. system
        # shutdown). Detach application-level filters before Qt destroys us.
        QApplication.instance().aboutToQuit.connect(self._remove_application_event_filters)
        QApplication.instance().applicationStateChanged.connect(self.app_state)
        # Page: Ctrl+F1..F12. Second layer (visible roots): Ctrl+Shift+F1..F12.
        # Free unmodified F2 for Explorer-style inline rename, and F5 for
        # refreshing the displayed folder. Selection's F12 confirm is retained.
        self.root_action_shortcuts = []
        for index in range(12):
            shortcut = QShortcut(QKeySequence(f'Ctrl+Shift+F{index+1}'), self)
            shortcut.activated.connect(lambda i=index: self.execute_expanded_root_shortcut(i))
            self.root_action_shortcuts.append(shortcut)
        self.page_shortcuts = []
        for index in range(12):
            shortcut = QShortcut(QKeySequence(f'Ctrl+F{index+1}'), self)
            shortcut.activated.connect(lambda i=index:self.switch_page(i))
            self.page_shortcuts.append(shortcut)
        self.file_rename_shortcut = QShortcut(QKeySequence('F2'), self)
        self.file_rename_shortcut.activated.connect(self.rename_current_middle_item)
        # F3 is the keyboard-first entrance to global search in any main view.
        # Window scope avoids installing a system-wide shortcut or changing Ctrl+F3 Page navigation.
        self.search_focus_shortcut = QShortcut(QKeySequence('F3'), self)
        self.search_focus_shortcut.activated.connect(self.focus_search)
        # Exp/List may have no focused tree after a desktop double-click.
        # The application-local shortcut reaches Launch's actual window even
        # then; inline editors and ordinary search must keep their slash.
        self.slash_exp_shortcut = QShortcut(QKeySequence('/'), self)
        self.slash_exp_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.slash_exp_shortcut.setAutoRepeat(False)
        self.slash_exp_shortcut.activated.connect(self.toggle_slash_exp_shortcut)
        # QShortcut resolves before KeyPress. Disable it while an ordinary
        # text editor is focused so '/' remains a printable search character.
        QApplication.instance().focusChanged.connect(self._sync_slash_shortcut_focus)
        self._sync_slash_shortcut_focus(None, QApplication.focusWidget())
        self.folder_refresh_shortcut = QShortcut(QKeySequence('F5'), self)
        self.folder_refresh_shortcut.activated.connect(self.refresh_current_middle_folder)
        self.hover_watch = QTimer(self);self.hover_watch.setInterval(60)
        self.hover_watch.timeout.connect(self.check_hover_menus);self.hover_watch.start()
        # Refresh the taskbar Jump List at every Launch process start even if
        # the prior version left an unchanged fingerprint on disk.
        self._jump_list_startup_synced = False
        self.reload(True)
        self.file_index_check_timer = QTimer(self)
        self.file_index_check_timer.timeout.connect(self.auto_refresh_file_index)
        delay = self.file_index_settings['auto_update']['startup_delay_seconds']
        self._file_index_startup_pending = (file_index.index_mode(self.file_index_settings) != 'off'
                                            and self.file_index_settings['update_mode'] == 'auto')
        if self._file_index_startup_pending:
            QTimer.singleShot(delay * 1000, self.startup_refresh_file_index)
        QTimer.singleShot(0,self.refresh_apps)
        self.registered_key = ''
        self._registered_hotkey_hwnd = 0
        self.registered_menu_hotkeys = {}
        self.register_key()
        # Studio may save new shortcuts while Launch is hidden. A new key
        # cannot invoke reload until it is registered; poll the small JSON
        # file while hidden, without disturbing an active editing session.
        self.shortcut_reload_timer = QTimer(self)
        self.shortcut_reload_timer.setInterval(2000)
        self.shortcut_reload_timer.timeout.connect(self.reload_shortcuts_if_hidden)
        self.shortcut_reload_timer.start()
        self.restore_window_size()
        position = self.settings.value('position')
        if position: self.move(position)
        else:
            screen=QApplication.primaryScreen().availableGeometry();self.move(screen.center()-self.rect().center())

    def restore_normal_window_geometry(self):
        """Restore real dimensions after Qt.Tool hide/maximize/restore.

        Clearing WindowMaximized is insufficient for frameless Qt.Tool windows:
        the underlying HWND can retain its full-screen rectangle. Apply the
        last *normal* width, height, and position after showNormal() as well.
        """
        self._maximizing_window = True  # Do not persist intermediary Qt resizes.
        try:
            self.showNormal()
            self.restore_window_size()
            saved_pos = self.settings.value('position')
            if saved_pos is not None:
                self.move(saved_pos)
            self._restore_normal_on_show = False
        finally:
            self._maximizing_window = False
        self.update_header_icons()

    def show_launcher_normal_or_saved(self):
        """Always re-open maximized/hidden launcher using normal dimensions."""
        if self.isMinimized():
            if getattr(self, '_minimize_restore_maximized', False):
                self.showMaximized()
            else:
                self.showNormal()
        elif (getattr(self, '_restore_normal_on_show', False)
                or self.isMaximized()
                or bool(self.windowState() & Qt.WindowState.WindowMaximized)):
            self.restore_normal_window_geometry()
        else:
            self.show()

    def toggle_maximize_restore(self):
        if self.isMaximized() or bool(self.windowState() & Qt.WindowState.WindowMaximized):
            # showNormal() alone may leave an all-screen rectangle behind.
            self.restore_normal_window_geometry()
        else:
            self.save_window_size()
            self.settings.setValue('position', self.pos())
            self.settings.sync()
            self._maximizing_window = True
            try:
                self.showMaximized()
            finally:
                self._maximizing_window = False
        self.update_header_icons()

    def maximize_launch_then_third(self):
        """Third-column caption double-click: window first, pane second.

        First double click maximizes the outer Launch; subsequent double
        clicks toggle only the third-column layout. Window button and main
        FRB Launch caption remain the independent outer restore controls.
        """
        if not (self.isMaximized() or bool(
                self.windowState() & Qt.WindowState.WindowMaximized)):
            self.toggle_maximize_restore()
            return
        view = getattr(self, 'expanded_view', None)
        if (view is not None and view.isVisible() and
                callable(getattr(view, 'toggle_third_column_maximize', None))):
            view.toggle_third_column_maximize()

    def layout_search_inner_controls(self):
        """Keep icon/button inside the pill across DPI, resize and query state.

        The category button sits beside the magnifier; native QLineEdit
        history/clear actions remain on the far right. Reserve text margins
        so even a long query cannot be drawn underneath either control.
        """
        if not hasattr(self, 'search_glyph') or not hasattr(self, 'save_history_button'):
            return
        height, width = self.search.height(), self.search.width()
        self.search_glyph.move(11, max(0, (height - self.search_glyph.height()) // 2 + 2))
        # The plus is always adjacent to the magnifier, independent of width.
        self.history_category_button.move(
            44, max(0, (height - self.history_category_button.height()) // 2))
        is_visible = bool(self.search.text().strip())
        right_space = 75  # native ×, history ▼, breathing room (plus moved left)
        self.save_history_button.move(
            max(48, width - right_space - self.save_history_button.width()),
            max(0, (height - self.save_history_button.height()) // 2))
        # Reserve a clear text start beyond the magnifier AND the plus.
        # QLineEdit's 14px style padding is additional to this margin.
        self.search.setTextMargins(60, 0, 145 if is_visible else 0, 0)
        if is_visible:
            self.save_history_button.raise_()
        self.search_glyph.raise_()
        self.history_category_button.raise_()

    def update_header_icons(self):
        self.search_glyph.setIcon(toolbar_outline_icon('search', theme_family(self.color_theme)))
        self.theme_button.setText('')
        self.theme_button.setIcon(toolbar_outline_icon('settings', theme_family(self.color_theme)))
        self.update_notice_button.setIcon(toolbar_outline_icon('info', theme_family(self.color_theme)))
        icon_name = 'restore' if self.windowState() & Qt.WindowState.WindowMaximized else 'maximize'
        self.minimize_button.setIcon(toolbar_outline_icon('minimize', theme_family(self.color_theme)))
        self.maximize_button.setIcon(toolbar_outline_icon(icon_name, theme_family(self.color_theme)))
        self.close_button.setIcon(toolbar_outline_icon('close', theme_family(self.color_theme)))

    def _launch_action_menu_point(self, source=None):
        """Return a stable popup corner, preferring Files List's upper-left lane.

        Right-hand operation works best when Ctrl+Menu always opens in the
        same place. In Files mode, pin the popup near the upper-left corner
        of the Files List area (the red-circle location in the design note),
        independent of the current row/focus. Other modes keep the former
        source-relative fallback.
        """
        view = getattr(self, 'expanded_view', None)
        if (view is not None and view.isVisible() and
                getattr(view, '_workspace_mode', None) == 'files'):
            middle = getattr(view, 'middle', None)
            tree = getattr(middle, 'tree', None)
            if tree is not None and tree.isVisible():
                header = tree.header()
                header_h = header.height() if header is not None and header.isVisible() else 0
                return tree.mapToGlobal(QPoint(8, max(6, header_h + 6)))
        anchor = source if isinstance(source, QWidget) and source.isVisible() else self.theme_button
        tree = anchor if isinstance(anchor, QAbstractItemView) else anchor.parentWidget()
        if isinstance(tree, QAbstractItemView) and tree.currentIndex().isValid():
            rect = tree.visualRect(tree.currentIndex())
            return tree.viewport().mapToGlobal(QPoint(max(0, rect.left() + 18),
                                                      max(0, rect.bottom() + 4)))
        return anchor.mapToGlobal(QPoint(min(25, max(0, anchor.width() - 1)),
                                         min(30, max(0, anchor.height() - 1))))

    def open_launch_action_menu(self, *, source=None):
        """Ctrl+Menu: v0.1 keyboard-first, fixed Launch action menu.

        A single action ID is the common dispatch point. Never synthesize
        Ctrl+F/G/H/I keystrokes; their existing owning methods are reused.
        JSON customization is deliberately out of scope for this first trial.
        """
        if not self.isVisible() or QApplication.activeModalWidget() is not None:
            return False
        menu = getattr(self, '_launch_action_menu', None)
        if menu is not None and menu.isVisible():
            menu.close()  # Pressing the shortcut again toggles it off.
            return True
        if menu is None:
            menu = LaunchActionMenu(self)
            menu.launcher = self  # Owned by the same event-filter policy.
            self._launch_action_menu = menu
            install_terminal_menu(menu)
        menu.clear()
        menu.set_launch_theme(self.color_theme)
        files = bool(getattr(self, 'expanded_view', None) is not None
                     and self.expanded_view.isVisible()
                     and self.expanded_view._workspace_mode == 'files')
        first_enabled = None
        for action_id, title, shortcut, _files_only in LAUNCH_ACTIONS:
            action = menu.addAction(title)
            action.setShortcutVisibleInContextMenu(False)
            action.setToolTip(shortcut)
            action.setEnabled(action_is_available(action_id, files))
            action.triggered.connect(
                lambda checked=False, identifier=action_id:
                QTimer.singleShot(0, lambda: processing_display().run(
                    lambda: self.execute_launch_action(identifier))))
            if first_enabled is None and action.isEnabled():
                first_enabled = action
        point = self._launch_action_menu_point(source)
        self.close_cascade_for_main_interaction()
        if self.theme_menu.isVisible():
            self.theme_menu.close()
        # Close old popup windows before the new Qt.Popup acquires keyboard.
        if self.history_popup.isVisible():
            self.hide_history_popup()
        if getattr(self.expanded_view, 'favorite_popup', None) is not None:
            if self.expanded_view.favorite_popup.isVisible():
                self.expanded_view.hide_favorite_popup()
        if getattr(self.expanded_view, 'middle_search_history_menu', None) is not None:
            self.expanded_view.middle_search_history_menu.hide()
        size = menu.sizeHint()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            point.setX(max(area.left(), min(point.x(), area.right() - size.width() + 1)))
            point.setY(max(area.top(), min(point.y(), area.bottom() - size.height() + 1)))
        menu.popup(point, first_enabled)
        # Let the first command run with Enter/ten-key Zero immediately,
        # without making the right hand travel to the mouse or press Down.
        if first_enabled is not None:
            menu.setActiveAction(first_enabled)
        return True

    def execute_launch_action(self, action_id):
        """Use existing operation owners, not emulated keyboard shortcuts."""
        view = getattr(self, 'expanded_view', None)
        files = bool(view is not None and view.isVisible()
                     and view._workspace_mode == 'files')
        if not action_is_available(action_id, files):
            return False
        if action_id == 'launch_search_history':
            # Ctrl+F itself focuses main search; the menu item additionally
            # opens the *history* named by the user. Ctrl+F is unchanged.
            self.show_history_popup()
        elif action_id == 'breadcrumb_history':
            return bool(view.show_directory_favorites())
        elif action_id == 'folder_search_history':
            return bool(view.show_middle_search_history())
        elif action_id == 'launch_settings':
            self.open_theme_menu()
        elif action_id == 'treasure_explore':
            self.open_treasure_explorer()
        else:
            return False
        return True

    def open_theme_menu(self):
        """Launch's original settings button uses its existing anchor."""
        self.open_theme_menu_at(self.theme_button)

    def open_theme_menu_at(self, anchor):
        """Reuse the settings menu with a different display anchor for Remote."""
        if getattr(self, '_option_settings_pending', False):
            return  # Remote may have a queued open when Options was clicked.
        self.close_cascade_for_main_interaction()
        self.hide_history_popup()
        for theme_id, action in self.theme_actions.items():
            action.setChecked(self.color_theme == theme_id)
        width = self.theme_menu.sizeHint().width()
        height = self.theme_menu.sizeHint().height()
        position = anchor.mapToGlobal(
            QPoint(anchor.width() - width, anchor.height() + 3))
        screen = QApplication.screenAt(anchor.mapToGlobal(QPoint(0, 0))) or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            position.setX(max(area.left(), min(position.x(), area.right() - width + 1)))
            if position.y() + height > area.bottom() + 1:
                position.setY(anchor.mapToGlobal(QPoint(0, -height - 3)).y())
            position.setY(max(area.top(), min(position.y(), area.bottom() - height + 1)))
        self.theme_menu.popup(position)

    # No toast, no flash, no update start: only a small passive header mark.
    version_notice_found = Signal(bool)

    def _set_update_notice(self, available):
        self.update_notice_button.setVisible(bool(available))

    def check_updates_quietly(self):
        if self._quiet_update_checked:
            return
        self._quiet_update_checked = True
        install_root = (Path(sys.executable).resolve().parent
                        if getattr(sys, 'frozen', False) else LAUNCH_HOME)
        state_path = install_root / 'installed_release.json'
        if not state_path.is_file():
            return  # Author/developer builds are not an installed release.
        try:
            current = json.loads(state_path.read_text('utf-8-sig'))
            current_version = current['version']
            version_tuple(current_version)
            sources = read_sources(LAUNCH_HOME / 'defs/update/update_sources.json',
                                   user_path=install_root / 'UserConfig/update_sources.json')
            if not sources.get('updater_feed_url') or not sources.get('product_feed_url'):
                return
            allow_local = bool(sources.get('allow_local_for_test', False))
        except Exception:
            # Invalid or missing feed configuration never blocks Launch startup.
            return

        def examine():
            try:
                _updater, product = check_feeds(sources['updater_feed_url'],
                                                sources['product_feed_url'],
                                                allow_local=allow_local)
                newer = version_tuple(product['version']) > version_tuple(current_version)
                self.version_notice_found.emit(newer)
            except Exception:
                # Network failure is silent; a manual refresh remains available.
                pass

        threading.Thread(target=examine, name='FRB-update-check', daemon=True).start()

    def show_update_information(self, checked=False):
        """Open a separate, compact version/update dialog after hiding Settings."""
        if getattr(self, '_update_information_pending', False):
            return
        self._update_information_pending = True
        try:
            close_menu_tree(self.theme_menu)
            QTimer.singleShot(0, self._show_update_information_after_menu_close)
        except Exception:
            self._update_information_pending = False
            raise

    def _show_update_information_after_menu_close(self):
        try:
            existing = getattr(self, '_update_information_dialog', None)
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
            install_root = (Path(sys.executable).resolve().parent
                            if getattr(sys, 'frozen', False) else LAUNCH_HOME)
            dialog = UpdateInformationDialog(
                LAUNCH_HOME, install_root, APP_VERSION, self.color_theme, self,
                studio_root=self.expander().values.get('studio_root', ''))
            self._update_information_dialog = dialog
            dialog.checked_newer.connect(self._set_update_notice)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        finally:
            self._update_information_pending = False

    def show_version_information(self, checked=False):
        """Open About after the shared selection boundary."""
        if getattr(self, '_version_information_pending', False):
            return
        self._version_information_pending = True
        try:
            close_menu_tree(self.theme_menu)
            QTimer.singleShot(0, self._show_version_information_after_menu_close)
        except Exception:
            self._version_information_pending = False
            raise

    def _show_version_information_after_menu_close(self):
        """Show About with the existing Remote ぐりぐり button selector."""
        try:
            result = self.ask_remote_confirmation(
                'バージョン情報', APP_ABOUT_TEXT,
                yes_text='バージョンをコピー', no_text='閉じる', information=True)
            if result == QMessageBox.StandardButton.Yes:
                QApplication.clipboard().setText(APP_VERSION)
        finally:
            self._version_information_pending = False

    def _apply_window_mode(self, initial=False):
        """Normal window for keep-visible; legacy Tool for auto-dismiss.

        Switching Qt window *types* while shown requires re-showing the widget.
        Preserve the actual screen position, size and maximized state without
        touching the saved normal geometry or the current Launch navigation.
        """
        flags = (Qt.WindowType.FramelessWindowHint |
                 (Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                  if self.dismiss_on_outside_click else Qt.WindowType.Window))
        if initial:
            self.setWindowFlags(flags)
            return
        was_visible = self.isVisible()
        was_maximized = self.isMaximized()
        old_position = self.pos()
        old_size = self.size()
        self._maximizing_window = True
        try:
            self.setWindowFlags(flags)
            if was_visible:
                if was_maximized:
                    self.showMaximized()
                else:
                    self.resize(old_size)
                    self.move(old_position)
                    self.showNormal()
        finally:
            self._maximizing_window = False
        if getattr(self, '_cloud_link_handoff', False):
            # An outstanding native dialog must not restore topmost later.
            self._cloud_link_handoff = False
        if hasattr(self, 'minimize_button'):
            self.minimize_button.setVisible(not self.dismiss_on_outside_click)
        if hasattr(self, 'maximize_button'):
            self.update_header_icons()

    def set_dismiss_on_outside_click(self, enabled):
        previous = self.dismiss_on_outside_click
        self.dismiss_on_outside_click = bool(enabled)
        if previous != self.dismiss_on_outside_click:
            self._apply_window_mode()
            remote = getattr(self, 'remote_window', None)
            if remote is not None:
                remote.sync_window_mode()
        self.settings.setValue('dismiss_on_outside_click', self.dismiss_on_outside_click)
        self.settings.sync()
        self.footer.setText(
            'Launch外をクリックすると隠します。' if enabled
            else '通常ウィンドウとして表示します。他のアプリの背面へ移動でき、最小化も使えます。')

    def set_desktop_remote_enabled(self, checked):
        """Compatibility for independent-window callers only."""
        self.set_remote_display_mode('window' if checked else 'off')

    def set_files_root_hidden_mode(self, checked):
        """Deprecated caller compatibility: Exp is permanently column 1."""
        self._apply_files_first_column_mode()

    def set_files_exp_embedded_mode(self, checked):
        """Deprecated caller compatibility: Exp is permanently column 1."""
        self._apply_files_first_column_mode()

    def _apply_files_first_column_mode(self):
        self.files_root_hidden_mode = True
        self.files_exp_embedded_mode = True
        view = getattr(self, 'expanded_view', None)
        if view is not None:
            view.apply_files_root_hidden_mode()
            if self.files_root_hidden_mode and view.isVisible():
                if view._workspace_mode == 'files':
                    self.remote_focus_area('directory')
                elif getattr(self, '_remote_area', None) == 'bookmarks':
                    self.remote_focus_area(self._current_web_body_area())
        remote = getattr(self, 'remote_window', None)
        if remote is not None:
            remote.set_files_root_hidden_mode(self.files_root_hidden_mode)
            if self.files_exp_embedded_mode:
                # One Exp tree is enough: the standalone companion stays
                # available for instant rollback, but not visible in this mode.
                if remote.files_exp_panel is not None:
                    remote.files_exp_panel.hide()
                remote.leave_files_grid_alignment()
            else:
                # Position always belongs to the Remote user preference,
                # not the grid alignment experiment, in either legacy mode.
                remote.leave_files_grid_alignment()
        self.footer.setText(
            'Files Expを第1列に表示します（Remoteは第2列を操作）。'
            if self.files_exp_embedded_mode else
            'Filesルート非表示：第2列のみを操作します。'
            if self.files_root_hidden_mode else '従来のFiles第1列を復元しました。')

    def close_remote_folder_menu(self):
        """Close Remote filesystem preview and its right-click opener."""
        menu = getattr(self, '_remote_folder_root_menu', None)
        self._remote_folder_root_menu = None
        opener = getattr(self, '_remote_folder_opener', None)
        self._remote_folder_opener = None
        self._remote_folder_commit_pending = False
        self._remote_folder_popup_pos = None
        self._remote_folder_source_path = None
        if menu is not None:
            menu.close()
        if opener is not None:
            opener.close()
            opener.deleteLater()

    def show_remote_current_folder_menu(self):
        """Show the EXISTING Files background menu plus Remote's file list.

        The add-on must not replace Paste/New/Explorer/Properties: they are
        still the normal right-click operations on this Remote blank strip.
        """
        remote = getattr(self, 'remote_window', None)
        view = self.expanded_view
        if (remote is None or not remote.isVisible() or not view.isVisible()
                or view._workspace_mode != 'files'):
            return
        directory = view.current_directory()
        if not directory or not Path(directory).is_dir():
            return
        self.close_remote_folder_menu()
        self.show_expanded_background_paste_menu(
            QCursor.pos(), remote_folder_list=True)

    def _leave_search_before_exp_navigation(self):
        """Exit Search Location before committing an EX/Exp folder target.

        The popup's selected DATA remains authoritative. Merely calling
        go_to_directory() with the global search still active would redraw
        search results instead of showing the requested folder. Do not lose
        the search visit (or its cursor) in navigation history.
        """
        view = getattr(self, 'expanded_view', None)
        if view is None or not getattr(view, '_main_search_active', False):
            return False
        view._remember_main_search_cursor()
        timer = getattr(self, '_live_search_timer', None)
        if timer is not None:
            timer.stop()
        previous = getattr(view, '_suspend_folder_location_record', False)
        view._suspend_folder_location_record = True
        try:
            self.search.clear()
        finally:
            view._suspend_folder_location_record = previous
        return True

    def navigate_files_exp_pc(self):
        """Select the virtual PC ROOT in Launch when Files Exp clicks PC.

        A virtual shell root has no filesystem path, so the normal folder
        callback cannot resolve it. Use the authored first-column row and
        the existing browser_rows(PC) drive resolver; never fake C:\\.
        """
        view = self.expanded_view
        if not view.isVisible():
            return False
        if view._workspace_mode != 'files':
            view.show_files_view()
        tree = view.left.tree
        pc_item = next((tree.topLevelItem(i)
                        for i in range(tree.topLevelItemCount())
                        if (view.row_data(tree.topLevelItem(i)) or {}).get(
                            '_system_drives_root')), None)
        if pc_item is None:
            return False
        prepare_search = getattr(self, '_leave_search_before_exp_navigation', None)
        if callable(prepare_search):
            prepare_search()
        tree.setCurrentItem(pc_item)
        view.choose_files(pc_item, 0)  # PC breadcrumb + real drive rows.
        # Files Exp owns focus: only change the *logical* active column,
        # without stealing keyboard focus back from the tool window.
        self.set_files_operating_target(
            getattr(self, '_files_operating_target', 'directory'))
        return True

    def navigate_files_exp_folder(self, directory, *, origin_panel=None,
                                  origin_item=None):
        """Commit a Files Exp selection through the existing breadcrumb flow.

        A folder-tree selection never executes/open-files or writes to disk.
        The / navigator supplies its terminal model item to preserve the
        selected registered-root identity even when Exp current differs.
        """
        view = self.expanded_view
        if not view.isVisible() or not Path(directory).is_dir():
            return False
        if view._workspace_mode != 'files':
            view.show_files_view()
        panel = origin_panel if origin_panel is not None else self._current_remote_files_exp()
        # A breadcrumb-started / menu uses temporary, read-only items.
        # They are NOT authored registered roots; preserve the breadcrumb's
        # existing logical origin through go_to_directory instead.
        transient = bool(origin_item is not None and
                         (origin_item.data(Qt.ItemDataRole.UserRole + 1) or {}).get(
                             'slash_transient'))
        info = (origin_item.data(Qt.ItemDataRole.UserRole + 1) or {}) if transient else {}
        mounted_from_menu = info.get('slash_mount_origin')
        registered_root = (panel.current_registered_root(
            directory, source_item=origin_item)
            if panel is not None and not transient else None)
        options = {'preserve_remote_popup': True,
                   'registered_root': registered_root}
        if mounted_from_menu is not None:
            options['mount_origin'] = mounted_from_menu
        elif info.get('slash_search_result'):
            # The detached EX item carries an immutable snapshot of the
            # EXISTING Exp/JSON ancestry from the moment / was pressed.
            # Opening the menu did not move Exp or rewrite the breadcrumb;
            # only the committed folder navigation may now apply it.
            origin = info.get('slash_search_origin') or {'absolute_location': True}
            options.update(origin)
        prepare_search = getattr(self, '_leave_search_before_exp_navigation', None)
        if callable(prepare_search):
            prepare_search()
        return bool(view.go_to_directory(directory, **options))

    def show_files_exp_folder_menu(self, directory, position):
        """The existing Remote blank-strip menu, bound to the chosen folder.

        Includes the full 'Filesリスト ▶' cascade and all
        shared Paste/New/Explorer/Properties actions; do not duplicate them.
        """
        if not self.navigate_files_exp_folder(directory):
            return False
        self.close_remote_folder_menu()
        return self.show_expanded_background_paste_menu(
            position, remote_folder_list=True,
            files_exp_rename_target=str(directory))

    def show_files_exp_authored_root_menu(self, directory, identity, position):
        """Same filesystem context menu, with Properties routed to Studio.

        The target must still be an authored, enabled directory and its
        configured physical path must match the actual clicked root. This
        prevents a generated child or stale projected row from editing JSON.
        """
        from registered_root_studio import verified_registered_root
        if not isinstance(identity, dict) or identity.get('source') != 'launch_json':
            return self.show_files_exp_folder_menu(directory, position)
        row = verified_registered_root({
            'page_id': identity.get('page_id'), 'item_id': identity.get('item_id'),
            'path': directory}, self.pages, self.authored_items,
            self.expander().expand)
        if row is None or identity.get('node_id') != (
                f"item:{row['page_id']}:{row['item_id']}"):
            return self.show_files_exp_folder_menu(directory, position)
        if not self.navigate_files_exp_folder(directory):
            return False
        self.close_remote_folder_menu()
        return self.show_expanded_background_paste_menu(
            position, remote_folder_list=True,
            files_exp_rename_target=str(directory),
            studio_properties_item_id=str(row['item_id']))

    def on_files_exp_folder_renamed(self, old_path, new_path):
        """An inline Files Exp rename commits before breadcrumb navigation."""
        if not Path(new_path).is_dir():
            return False
        # A renamed directory keeps its own customized sort preference.
        from folder_sort_preferences import transfer_directory_sort
        from middle_folder_filter import SORT_LABELS
        transfer_directory_sort(self.settings, old_path, new_path, SORT_LABELS)
        notify = getattr(self, 'notify_folder_mutation', None)
        if callable(notify):
            notify(Path(old_path).parent)
        changed = self.navigate_files_exp_folder(new_path)
        if changed:
            self.footer.setText(
                f'名前を変更しました: {Path(old_path).name} → {Path(new_path).name}')
            if self.file_index_settings.get('enabled', True) and not self.file_index_busy:
                QTimer.singleShot(0, lambda: self.refresh_file_index_after_mutation())
        return changed

    def _remote_popup_vertical_bounds(self):
        """Remote popup band begins at Files and extends 3x downward."""
        remote = getattr(self, 'remote_window', None)
        if remote is None or not remote.isVisible():
            return None
        # The retired Files Exp/List buttons no longer provide a popup
        # anchor.  Use the ぐりぐり pad; legacy light-weight stubs may still
        # expose files_button instead.
        anchor_widget = (getattr(remote, 'pad', None)
                         or getattr(remote, 'files_button', None))
        if anchor_widget is None:
            return None
        top = anchor_widget.mapToGlobal(QPoint(0, 0)).y() - 1
        former_bottom = remote.mapToGlobal(QPoint(0, remote.height() - 6)).y()
        if former_bottom <= top:
            return None
        # Previously this band ended at Remote's footer (~200px after Files).
        # User now wants three times that *vertical reach*, for every column.
        # CascadeMenu.popup() independently clips to the available monitor.
        return (top, top + 3 * (former_bottom - top))

    def _apply_remote_popup_bounds(self, menu):
        bounds = self._remote_popup_vertical_bounds()
        if bounds is not None:
            menu.remote_popup_bounds = bounds
        return menu

    def _remote_folder_root_hidden(self, menu):
        if (getattr(self, '_remote_folder_root_menu', None) is menu
                and not getattr(self, '_remote_folder_commit_pending', False)):
            self._remote_folder_root_menu = None
            self._remote_folder_source_path = None
            self._remote_folder_popup_pos = None

    def _remote_browser_bookmark_rows(self):
        """Use Browser's displayed Bookmarks rows, skipping section headings.

        The right panel keeps its rows even when temporarily hidden in Files
        mode.  Never create a parallel bookmark store or mutate the source.
        """
        view = self.expanded_view
        tree = view.right.tree
        return [row for row in (
            view.row_data(tree.topLevelItem(i))
            for i in range(tree.topLevelItemCount()))
            if isinstance(row, dict) and row.get('item_kind') in
            ('category', 'directory', 'command')]

    def show_remote_browser_bookmark_menu(self):
        """Right-click Browser: open its displayed bookmark first column.

        This is a navigation preview, not a workspace switch. A URL uses the
        normal bookmark activation route (embedded WebView / external mode).
        """
        remote = getattr(self, 'remote_window', None)
        view = self.expanded_view
        if (remote is None or not remote.isVisible() or not view.isVisible()
                or view.bookmarks_root is None):
            return
        self.close_remote_folder_menu()
        self.close_remote_page_menu()  # Page and Browser share one menu slot.
        if self.menu is not None:
            self.menu.close()
        menu = self._apply_remote_popup_bounds(CascadeMenu(parent=self, launcher=self))
        menu.remote_page_navigation = True  # First-click/hover opens folders.
        menu.bookmark_navigation = True
        menu.bookmark_compact_width = True
        menu.remote_browser_bookmark_roots = True  # Add target radio buttons below search.
        menu.remote_bookmark_new_tab = True        # Default on EACH opening: new tab.
        menu.setMaximumWidth(min(menu.maximumWidth(), round(CASCADE_MAX_WIDTH * 0.7)))
        menu.open_mode = 'mouse'
        self._remote_page_menu = menu
        self.menu = menu
        # Qt can destroy the C++ object before Python releases these refs.
        if hasattr(menu, 'destroyed'):
            menu.destroyed.connect(
                lambda _object=None, token=id(menu):
                self._on_remote_page_menu_destroyed(token))
        root = {'item_kind': 'category', 'item_id': 'remote-browser-bookmarks',
                'title': 'ブックマーク', 'launch_source': 'remote_browser_bookmark_roots'}
        self.fill_cascade(menu, root)
        button = remote.browser_button
        anchor = button.mapToGlobal(QPoint(button.width() - 1, 0))
        menu.popup(anchor)

    def _remote_files_first_column_rows(self):
        """Read the rendered Files column 1, not the breadcrumb/current dir."""
        view = self.expanded_view
        tree = view.left.tree
        return [row for row in (
            view.row_data(tree.topLevelItem(i))
            for i in range(tree.topLevelItemCount()))
            if isinstance(row, dict)]

    def show_slash_exp_file_context(self, filename, position, *, return_menu=False):
        """Right on / file leaf: use the ordinary Files List context actions."""
        filename = str(filename)
        if not Path(filename).is_file():
            return False
        row = {'title': Path(filename).name, 'item_kind': 'command',
               '_browse_file': filename}
        return self.show_launch_context_menu(
            position, row, list_context=True, return_menu=return_menu)

    def show_slash_exp_terminal_context(self, directory, position, *, identity=None,
                                        return_menu=False):
        """Right on a terminal / row: context only, no breadcrumb commit.

        Reuse the single existing Files Exp context builder. Unlike ordinary
        Exp right-click this does not call navigate_files_exp_folder(), so
        arrow navigation is strictly non-executing until a menu command runs.
        """
        directory = str(directory)
        if not Path(directory).is_dir():
            return False
        studio_item_id = None
        if isinstance(identity, dict) and identity.get('source') == 'launch_json':
            from registered_root_studio import verified_registered_root
            row = verified_registered_root({
                'page_id': identity.get('page_id'),
                'item_id': identity.get('item_id'),
                'path': directory}, self.pages, self.authored_items,
                self.expander().expand)
            if (row is not None and identity.get('node_id') ==
                    f"item:{row['page_id']}:{row['item_id']}"):
                studio_item_id = str(row['item_id'])
        return self.show_expanded_background_paste_menu(
            position, remote_folder_list=True,
            files_exp_rename_target=directory,
            studio_properties_item_id=studio_item_id,
            return_menu=return_menu)

    def _sync_slash_shortcut_focus(self, old, focused):
        shortcut = getattr(self, 'slash_exp_shortcut', None)
        if shortcut is None:
            return
        menu = getattr(self, '_slash_exp_navigation_menu', None)
        try:
            navigable = menu is not None and menu.isVisible()
        except RuntimeError:
            navigable = False
        is_editor = isinstance(focused, (QLineEdit, QPlainTextEdit, QComboBox))
        shortcut.setEnabled(navigable or not is_editor)

    def toggle_slash_exp_shortcut(self):
        """Desktop-start-safe / without hijacking text editing widgets."""
        menu = getattr(self, '_slash_exp_navigation_menu', None)
        if menu is not None:
            try:
                if menu.isVisible():
                    menu.close()
                    return True
            except RuntimeError:
                pass
        focused = QApplication.focusWidget()
        if isinstance(focused, (QLineEdit, QPlainTextEdit, QComboBox)):
            return False
        # Global-search rows now use exactly the same Keyboard EX as Files.
        # The source is resolved from the selected DATA (folder/file parent),
        # never from an unrelated remembered breadcrumb or context popup.
        return self.show_slash_exp_navigation_menu()

    def show_slash_exp_navigation_menu(self):
        """/ from Files: toggle the compact arrow-only Exp navigator.

        A second / is exactly Esc. Do this BEFORE looking for a focused
        Exp/List widget; Qt popup may own focus at that moment.
        """
        previous = getattr(self, '_slash_exp_navigation_menu', None)
        if previous is not None:
            try:
                if previous.isVisible():
                    previous.close()
                    return True
            except RuntimeError:
                pass
        view = getattr(self, 'expanded_view', None)
        if (view is None or not view.isVisible()
                or getattr(view, '_workspace_mode', None) != 'files'):
            return False
        panel = self._current_remote_files_exp()
        if panel is None or panel.model.rowCount() == 0:
            panel = getattr(view, 'embedded_files_exp', None)
        if panel is None or panel.model.rowCount() == 0:
            return False
        # Normal Files uses the logical breadcrumb (optionally extended by a
        # filled child folder). Search results have no common breadcrumb: EX
        # starts at the selected result folder or its real/JSON parent.
        breadcrumb_source = None  # Search Locations have no folder breadcrumb.
        if getattr(view, '_main_search_active', False):
            source_item = slash_source_from_search_result(self, view, panel)
        else:
            breadcrumb_source = slash_source_from_breadcrumb(self, view, panel)
            source_item = slash_source_with_filled_list_folder(
                self, view, breadcrumb_source)
        if source_item is None:
            self.footer.setText('Exp Keyboard Ex: パンくずの現在地を解決できません')
            return False
        # Do not leave overlapping non-grabbing Tool/QMenu chains behind.
        self.close_remote_folder_menu()
        self.close_remote_page_menu()
        previous_context = getattr(self, '_launch_context_menu', None)
        if previous_context is not None:
            try:
                previous_context.close()
            except RuntimeError:
                pass
        existing_cascade = getattr(self, 'menu', None)
        if existing_cascade is not None and existing_cascade.isVisible():
            existing_cascade.close()
        # Overlay the Files List's *visible Name header*, not Files Exp.
        # Read logical section 0's viewport position and live width: users
        # may resize or reorder columns, and the List may scroll sideways.
        # Only the first / column follows that width; cascade children keep
        # their existing auto-sized layout.
        list_tree = getattr(getattr(view, 'middle', None), 'tree', None)
        header = list_tree.header() if list_tree is not None else None
        if (header is None or not header.isVisible()
                or header.isSectionHidden(0)):
            return False
        name_x = header.sectionViewportPosition(0)
        name_width = header.sectionSize(0)
        if name_x < 0 or name_width <= 0:
            return False
        anchor = header.mapToGlobal(QPoint(name_x, 0))
        # The actual parent folder row is the *visual* anchor when it is
        # visible.  It never decides which folder / explores: breadcrumb and
        # green-filled List folder already resolved that independently.
        parent_left = None
        row_anchor = slash_popup_row_anchor(view, panel, source_item,
                                            breadcrumb_source)
        if row_anchor is not None:
            anchor, parent_left = row_anchor
        # Float beyond Launch if useful, but cap height at Files List and
        # clamp to the screen's work area so the taskbar is never covered.
        # Keyboard Ex needs a separate icon/chevron/scrollbar gutter.  The
        # List Name text lane itself retains the user's saved section width.
        opened = popup_exp_navigator(self, panel, anchor,
                                     first_column_width=name_width,
                                     extra_name_gutter=44,
                                     list_height=list_tree.viewport().height(),
                                     parent_left=parent_left,
                                     source_item=source_item)
        if not opened:
            self.footer.setText('Exp Keyboard Ex: この先に表示できる項目がありません')
        return opened

    def show_remote_files_first_column_menu(self):
        """Right-click Files: switch to Files and open its first-column roots.

        Unlike HOME/left-click, keep the last Files breadcrumb and selection.
        The remote Browser bookmark popup must close before switching modes.
        """
        remote = getattr(self, 'remote_window', None)
        view = self.expanded_view
        if remote is None or not remote.isVisible() or not view.isVisible():
            return
        self.close_remote_page_menu()
        if self.menu is not None:
            self.menu.close()
        if view._workspace_mode != 'files':
            view.show_files_view()  # Switch only; do NOT call navigate_home().
        if view.files_root is None or view.left.tree.topLevelItemCount() == 0:
            return
        self.close_remote_folder_menu()
        menu = self._apply_remote_popup_bounds(RemoteFolderCascade(parent=self, launcher=self))
        menu.remote_files_roots = True   # Keep the root list through breadcrumb commits.
        menu.remote_folder_navigation = True
        menu.remote_folder_root = menu
        self._remote_folder_root_menu = menu
        self._remote_folder_opener = None
        directory = view.current_directory()
        self._remote_folder_source_path = (os.path.normcase(os.path.normpath(str(directory)))
                                           if directory else None)
        anchor_widget = (getattr(remote, 'pad', None)
                         or getattr(remote, 'files_button', None))
        if anchor_widget is None:
            return
        anchor = anchor_widget.mapToGlobal(QPoint(anchor_widget.width() - 1, 0))
        self._remote_folder_popup_pos = anchor
        self.fill_cascade(menu, {'item_kind': 'category', 'item_id': 'remote-files-first-column',
                                 'title': 'Files', 'launch_source': 'remote_files_roots'})
        menu.aboutToHide.connect(lambda m=menu: self._remote_folder_root_hidden(m))
        menu.popup(anchor)
        menu.setFocus()

    def _remote_folder_context(self, directory):
        return {'item_kind': 'directory', 'item_id': f'remote-fs:{directory}',
                'title': Path(directory).name or directory,
                'launch_browse_target': str(directory), 'launch_source': 'remote_filesystem'}

    def _open_remote_folder_cascade(self, opener, action, directory, mode='hover'):
        """Open or refresh the Remote list using the *current* Files breadcrumb.

        ``directory`` is only the path from when the context menu was first
        constructed.  A folder click can update the breadcrumb while this
        parent menu remains open, so never use that captured value as truth.
        """
        current = (getattr(opener, 'remote_target_directory', None)
                   or self.expanded_view.current_directory())
        if not current or not Path(current).is_dir():
            self.error('操作対象のフォルダーが見つかりません: ' + str(current))
            return
        directory = str(current)
        if opener.child is not None:
            if (opener.child.isVisible() and opener.child.owner_action is action
                    and mode != 'refresh'):
                return
            # On an explicit click replace the entire child Tool column,
            # including its optional scroll-tree and search QWidgetAction.
            # Rebasing an already rendered column could leave a stale view
            # showing no rows after the Files breadcrumb has changed.
            opener.child.close()
            opener.child.deleteLater()
            opener.child = None
        child = RemoteFolderCascade(parent=opener, launcher=self)
        if hasattr(opener, 'remote_popup_bounds'):
            child.remote_popup_bounds = opener.remote_popup_bounds
        child.remote_folder_root = child
        child.owner_action = action
        child.open_mode = 'keyboard'
        opener.child = child
        self._remote_folder_root_menu = child
        self._remote_folder_source_path = os.path.normcase(os.path.normpath(directory))
        self.fill_cascade(child, self._remote_folder_context(directory))
        rect = opener.actionGeometry(action)
        child.popup(opener.mapToGlobal(QPoint(opener.width() - 1, rect.top())))
        child.setFocus()

    def _remote_folder_opener_hidden(self, opener):
        """Forget only the Remote menu that actually closed."""
        if (getattr(self, '_remote_folder_opener', None) is opener
                and not getattr(self, '_remote_folder_commit_pending', False)):
            self._remote_folder_opener = None
            self._remote_folder_root_menu = None
            self._remote_folder_source_path = None

    def expand_exp_to_breadcrumb(self):
        """Explicit List action: expand Exp along the breadcrumb, then focus it.

        No filesystem navigation is emitted. Even with exp_auto_expand=false,
        this user request may expand ancestors and scroll to the final node.
        """
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return False
        panel = self._current_remote_files_exp()
        if panel is None:
            return False
        # New standard: previously opened branches are not part of a fresh
        # breadcrumb expansion. Fold them before revealing the current path.
        if not getattr(self, 'exp_auto_expand', True):
            panel.prepare_breadcrumb_expansion()
        if not view.align_files_exp_with_location(panel, expand=True):
            return False
        self.remote_focus_area('files_exp')
        panel.tree.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    def on_files_directory_changed(self, directory):
        """Track the Files breadcrumb without forcing Exp navigation.

        With exp_auto_expand=false, List moves never open, close, select or
        scroll Exp branches. The legacy synchronization is opt-in.
        """
        # In legacy mode only, an upward List move collapses the departed
        # child. New mode preserves all hand-operated Exp branch states.
        import ntpath
        previous = getattr(self, '_last_files_breadcrumb_directory', None)
        current = str(directory) if directory else None
        self._last_files_breadcrumb_directory = current
        ascending_one_level = bool(
            previous and current
            and ntpath.normcase(ntpath.normpath(ntpath.dirname(previous)))
            == ntpath.normcase(ntpath.normpath(current))
            and ntpath.normcase(ntpath.normpath(previous))
            != ntpath.normcase(ntpath.normpath(current)))
        panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
        view = getattr(self, 'expanded_view', None)
        origin = getattr(view, '_filesystem_entry_origin', None)
        direct_root = getattr(view, '_direct_entry_root', None)
        registered_root = getattr(view, '_registered_root_origin', None)
        def align(exp_panel):
            if exp_panel is None or not exp_panel.isVisible():
                return
            # Navigating to a folder (address, favorite or third-column 📂)
            # must not keep/create a session-only root in Files Exp.
            if direct_root is None:
                exp_panel.clear_direct_roots()
            if origin and directory:
                exp_panel.remote_select_mounted_directory(
                    origin['node'], origin['entry_path'], directory)
            elif direct_root and directory:
                exp_panel.ensure_direct_root(direct_root)
                exp_panel.sync_current_directory(directory, prefer_direct=True)
            elif registered_root and directory:
                exp_panel.sync_current_directory(
                    directory, preferred_root_id=registered_root['root_id'])
            else:
                exp_panel.sync_current_directory(directory)
        embedded = getattr(getattr(self, 'expanded_view', None),
                           'embedded_files_exp', None)
        if getattr(self, 'exp_auto_expand', True):
            align(panel)
            align(embedded)
        if ascending_one_level and getattr(self, 'exp_auto_expand', True):
            for exp_panel in (panel, embedded):
                if exp_panel is not None and exp_panel.isVisible():
                    exp_panel.collapse_departed_child(previous, current)
        self.refresh_main_files_cut_visuals()
        # Exp's current directory also identifies the first-column registered
        # ROOT. Keep that row as an outline (not a second active green row).
        if panel is not None and panel.isVisible():
            self.sync_files_first_column_root(directory)
        if (getattr(self, '_remote_folder_opener', None) is None
                and getattr(self, '_remote_folder_root_menu', None) is None):
            return
        path = (os.path.normcase(os.path.normpath(str(directory)))
                if directory else None)
        if path == getattr(self, '_remote_folder_source_path', None):
            return
        self._remote_folder_source_path = path
        if not getattr(self, '_remote_folder_navigation', False):
            self.close_remote_folder_menu()

    def sync_files_first_column_root(self, directory):
        """Remember the deepest registered root containing the breadcrumb.

        Neither select a filesystem operation target nor change Qt focus.
        The actual active row stays in Files column 2 / Files Exp.
        """
        view = getattr(self, 'expanded_view', None)
        if (view is None or not directory or
                getattr(view, '_workspace_mode', None) != 'files'):
            return False
        from directory_address import row_directory
        import ntpath
        target = ntpath.normcase(ntpath.normpath(str(directory).replace('/', '\\')))
        best = None
        tree = view.left.tree
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            row = view.row_data(item)
            candidate = row_directory(row, self.expander().expand)
            if not candidate:
                continue
            key = ntpath.normcase(ntpath.normpath(candidate))
            if target == key or target.startswith(key.rstrip('\\') + '\\'):
                if best is None or len(key) > best[0]:
                    best = (len(key), item)
        if best is None:
            return False
        if tree.currentItem() is not best[1]:
            tree.setCurrentItem(best[1])
        # The first-column marker is contextual memory, never another active
        # selection after an Exp / second-column navigation.
        if tree.property('remoteInactive') is not True:
            tree.setProperty('remoteInactive', True)
            tree.style().unpolish(tree)
            tree.style().polish(tree)
        tree.viewport().update()
        return True

    def _on_remote_page_menu_destroyed(self, menu_token):
        """Qt may delete a Page QMenu while Python still holds its wrapper."""
        for attribute in ('_remote_page_menu', 'menu'):
            candidate = getattr(self, attribute, None)
            if candidate is not None and id(candidate) == menu_token:
                setattr(self, attribute, None)

    def close_remote_page_menu(self):
        """Dismiss the Remote Page cascade, even after native Qt deletion."""
        page_menu = getattr(self, '_remote_page_menu', None)
        self._remote_page_menu = None
        # Drop both references BEFORE closing; close/hide may trigger signals.
        if getattr(self, 'menu', None) is page_menu and page_menu is not None:
            self.menu = None
        if page_menu is not None:
            try:
                page_menu.close()  # Also closes the nested popup columns.
            except RuntimeError:
                pass  # C++ QMenu already deleted; Python wrapper was stale.

    def first_hand_confirmation_pending(self):
        # Compatibility name for the interaction lock. The first-hand lock
        # begins at Press, not only after the confirmation is painted.
        hand = getattr(getattr(self, 'remote_window', None), 'shuriken_button', None)
        return (getattr(hand, '_pending_confirmation', None) is not None
                or getattr(hand, '_drag_start', None) is not None)

    def hide_remote(self, *, force=False):
        # The OK/Cancel gate is a true interaction lock. Native tool-window
        # deactivation, outside clicks and transient relayout must not close it.
        if not force and self.first_hand_confirmation_pending():
            return
        companion = getattr(self, '_remote_kana_companion', None)
        if companion is not None:
            companion.hide()
        self.close_remote_folder_menu()
        self.close_remote_page_menu()
        popup = getattr(self, '_remote_popup_area', None)
        self._remote_popup_area = None
        if popup == 'search_history':
            self.hide_history_popup()
        elif popup == 'folder_history':
            self.expanded_view.hide_favorite_popup()
        elif popup == 'browser_history':
            web = getattr(self.expanded_view, 'web_view', None)
            if web is not None:
                web.hide_url_favorites()
        if self.remote_window is not None and self.remote_window.isVisible():
            self.remote_window.hide()
        if getattr(self.expanded_view, 'web_view', None) is not None:
            self.expanded_view.web_view.set_remote_area(None)
        # Closing Remote must NOT turn both Files columns green. Preserve the
        # single logical active column even while its companion UI is hidden.
        active_files_area = (self._remote_area if self._remote_area in ('files', 'directory')
                             else self._last_focus_area if self._last_focus_area in ('files', 'directory')
                             else 'files')
        for area_name, pane in (('files', self.expanded_view.left),
                                ('directory', self.expanded_view.middle),
                                ('bookmarks', self.expanded_view.right)):
            pane.tree.remote_logical_active = False
            pane.tree.remote_highlight_mode = False
            if area_name == 'bookmarks':
                pane.tree.setProperty('remoteInactive', False)
            else:
                pane.tree.setProperty('remoteInactive', area_name != active_files_area)
            pane.tree.style().unpolish(pane.tree)
            pane.tree.style().polish(pane.tree)
            pane.tree.viewport().update()

    def bring_launcher_forward_from_remote_header(self):
        """Explicit Remote title click: reveal Launcher without changing its current item.

        Keep this strictly on the title surface, not the wheel or command buttons.
        The remote remains non-activating so a click does not steal keyboard focus.
        """
        if not self.isVisible() or self.isMinimized():
            return
        # Do not invoke restore_keyboard_focus(): that would change the logical
        # current selection and could steal input from the user unexpectedly.
        hwnd = int(self.winId())
        current = windows.foreground()
        if current and current != hwnd:
            windows.activate_keyboard_window(hwnd, expected_foreground=current)
        self.raise_()
        # A non-activating Tool may receive clicks while Chrome keeps native
        # foreground. Temporarily lift the normal Launcher into topmost Z-order,
        # then immediately restore its normal window classification.
        windows.set_window_topmost(hwnd, True)
        windows.set_window_topmost(hwnd, False)
        windows.raise_normal_window(hwnd)
        remote = getattr(self, 'remote_window', None)
        if remote is not None and remote.isVisible():
            remote.raise_()

    def open_remote_page(self, page_id, anchor=None):
        """Open the shared Page cascade beside its Launch/Remote button.

        Page selection is isolated from the main window's selected Page and
        workspace; nested columns and their hover logic are shared unchanged.
        """
        remote = getattr(self, 'remote_window', None)
        if not self.data:
            return
        page = next((p for p in self.pages if str(p.get('page_id')) == str(page_id)), None)
        button = (anchor if anchor is not None else next((b for b in
                       (remote.page_buttons if remote is not None else ())
                       if b.property('remote_page_id') == str(page_id)), None))
        if page is None or button is None:
            return
        existing = getattr(self, '_remote_page_menu', None)
        if existing is not None:
            self.close_remote_page_menu()
            try:
                existing.deleteLater()
            except RuntimeError:
                pass  # Previous native popup was already destroyed.
        if self.menu is not None:
            try:
                self.menu.close()
            except RuntimeError:
                self.menu = None
        # A virtual category with the page's root item ID ('') is sufficient
        # for fill_cascade() to use the same filters, icons and hover expansion.
        root = {'item_id': '', 'page_id': page_id,
                'item_kind': 'category', 'launch_source': 'remote_page'}
        menu = CascadeMenu(parent=self, launcher=self)
        menu.open_mode = 'mouse'
        menu.remote_page_navigation = True
        self._remote_page_menu = menu
        self.menu = menu
        # Qt can destroy the C++ object before Python releases these refs.
        if hasattr(menu, 'destroyed'):
            menu.destroyed.connect(
                lambda _object=None, token=id(menu):
                self._on_remote_page_menu_destroyed(token))
        self.fill_cascade(menu, root)
        # Position the LEFT EDGE beside the actual click, not at the far
        # right of the entire Remote. Both mouse buttons share this path.
        # The real screen boundary is handled by CascadeMenu.popup().
        pointer = QCursor.pos()
        button_rect = button.rect()
        local_pointer = button.mapFromGlobal(pointer)
        if not button_rect.contains(local_pointer):
            # Programmatic Page activation uses the button center instead.
            pointer = button.mapToGlobal(button_rect.center())
        menu.popup(QPoint(pointer.x() + 8, pointer.y() + 4))

    def _remote_kana(self):
        companion = getattr(self, '_remote_kana_companion', None)
        if companion is None:
            companion = RemoteKanaIntegration(self)
            self._remote_kana_companion = companion
        return companion

    def toggle_remote_kana(self):
        try:
            self._remote_kana().toggle()
        except Exception as exc:
            # Surface errors in the existing remote rather than silently
            # breaking normal navigation when the optional experiment fails.
            remote = getattr(self, 'remote_window', None)
            if remote is not None:
                remote.set_area('FRB かなフリック起動失敗')
            from PySide6.QtWidgets import QMessageBox
            self.show_launch_notice(QMessageBox.Icon.Warning, 'FRB かなフリック', str(exc))

    def ensure_remote_window(self):
        """The sole Remote instance serves desktop, overlay and history modes."""
        if self.remote_window is None:
            self.remote_window = LaunchRemote(self)
            self.remote_window.command.connect(self.remote_command)
            self.remote_window.geometry_changed.connect(
                lambda: getattr(self, '_remote_kana_companion', None) and
                self._remote_kana_companion.reposition())
            self.remote_window.remote_hidden.connect(
                lambda: getattr(self, '_remote_kana_companion', None) and
                self._remote_kana_companion.hide())
            self.remote_window.header_pressed.connect(self.bring_launcher_forward_from_remote_header)
            self.remote_window.more_menu_opening.connect(self.update_remote_more_menu)
            self.remote_window.page_clicked.connect(self.open_remote_page)
            self.remote_window.files_exp_folder_selected.connect(self.navigate_files_exp_folder)
            self.remote_window.files_exp_pc_selected.connect(self.navigate_files_exp_pc)
            self.remote_window.files_exp_folder_context.connect(self.show_files_exp_folder_menu)
            self.remote_window.files_exp_authored_root_context.connect(
                self.show_files_exp_authored_root_menu)
            self.remote_window.files_exp_folder_renamed.connect(self.on_files_exp_folder_renamed)
            self.remote_window.virtual_item_activated.connect(self.activate_virtual_launch_item)
            self.remote_window.virtual_folder_selected.connect(self.navigate_virtual_launch_folder)
            self.remote_window.virtual_context_requested.connect(self.show_virtual_launch_context)
            self.remote_window.files_exp_root_context.connect(self.show_launch_root_registration_menu)
            self.remote_window.files_exp_registration_drop.connect(self.handle_launch_drop)
        return self.remote_window

    def _sync_mouse_pointer_rod_menu(self):
        """Show only the exclusive Warp Rod click-mode choices."""
        actions = getattr(self, 'mouse_pointer_rod_choice_actions', None)
        if actions:
            selected = ('off' if not self.mouse_pointer_rod_mode else
                        'windows' if self.mouse_pointer_rod_windows_mode else 'direct')
            # Check the selected action first: exclusive QActionGroup does not
            # allow the only selected action to become temporarily unchecked.
            actions[selected].setChecked(True)
            for key, action in actions.items():
                if key != selected:
                    action.setChecked(False)
        smart = getattr(self, 'mouse_pointer_rod_smart_action', None)
        if smart is not None:
            smart.setEnabled(self.mouse_pointer_rod_mode)
            smart.setChecked(self.mouse_pointer_rod_smart_mode)

    def select_mouse_pointer_rod_choice(self, choice):
        """Select a Warp Rod mode using the three existing saved keys.

        Direct/Windows BOTH require Y-follow. OFF hides the rod without
        clearing the saved adapter preference or the internal legacy engine.
        """
        if choice not in ('off', 'direct', 'windows'):
            return
        wants_enabled = choice != 'off'
        wants_windows = choice == 'windows'
        # The public menu no longer offers the old plain-rod (non-follow)
        # behavior. A selection always opts into Warp Rod follow.
        if wants_enabled and not self.mouse_pointer_rod_smart_mode:
            self.set_mouse_pointer_rod_smart_mode(True)
        if wants_enabled and not self.mouse_pointer_rod_mode:
            self.set_mouse_pointer_rod_mode(True)
        if self.mouse_pointer_rod_windows_mode != wants_windows:
            self.set_mouse_pointer_rod_windows_mode(wants_windows)
        if not wants_enabled and self.mouse_pointer_rod_mode:
            self.set_mouse_pointer_rod_mode(False)
        self._sync_mouse_pointer_rod_menu()

    def set_mouse_pointer_rod_mode(self, checked):
        """Enable the rod surface; preserve the independent click adapter."""
        self.mouse_pointer_rod_mode = bool(checked)
        self.settings.setValue('experiment_mouse_pointer_rod',
                               self.mouse_pointer_rod_mode)
        self.settings.sync()
        sync = getattr(self, '_sync_mouse_pointer_rod_menu', None)
        if callable(sync):
            sync()
        remote = getattr(self, 'remote_window', None)
        if remote is not None:
            remote.set_mouse_pointer_rod_enabled(self.mouse_pointer_rod_mode)
        self.footer.setText(
            ('ワープ差し棒：Windowsマウス方式（先端でクリック→カーソル復帰）。'
             if getattr(self, 'mouse_pointer_rod_windows_mode', False) else
             'ワープ差し棒：Files List / Expの行を直接選択。')
            if checked else 'ワープ差し棒：使用しない（通常のぐりぐり操作）。')

    def set_mouse_pointer_rod_windows_mode(self, checked):
        """Hot-switch only the blue-pad click adapter; no change to ぐりぐり."""
        self.mouse_pointer_rod_windows_mode = bool(checked)
        self.settings.setValue('experiment_mouse_pointer_rod_windows',
                               self.mouse_pointer_rod_windows_mode)
        self.settings.sync()
        sync = getattr(self, '_sync_mouse_pointer_rod_menu', None)
        if callable(sync):
            sync()
        remote = getattr(self, 'remote_window', None)
        if remote is not None:
            remote.set_mouse_pointer_rod_windows_mode(self.mouse_pointer_rod_windows_mode)
        self.footer.setText(
            'ワープ差し棒：Windowsマウス方式（先端でクリック→カーソル復帰）。'
            if checked else 'ワープ差し棒：Files List / Exp直接操作。')

    def set_mouse_pointer_rod_smart_mode(self, checked):
        """Toggle only rod geometry / cursor-follow, not the click adapter."""
        self.mouse_pointer_rod_smart_mode = bool(checked)
        self.settings.setValue('experiment_mouse_pointer_rod_smart',
                               self.mouse_pointer_rod_smart_mode)
        self.settings.sync()
        action = getattr(self, 'mouse_pointer_rod_smart_action', None)
        if action is not None:
            action.setChecked(self.mouse_pointer_rod_smart_mode)
        remote = getattr(self, 'remote_window', None)
        if remote is not None:
            remote.set_mouse_pointer_rod_smart_mode(self.mouse_pointer_rod_smart_mode)
        self.footer.setText(
            'ワープ差し棒：先端X固定で上下追従、実カーソルも青エリア内で追従。'
            if checked else 'ワープ差し棒：OFF（棒の長さ調整に復帰）。')

    def set_remote_display_mode(self, mode):
        """リモコンの3択表示を切り替える（同時表示させない）。"""
        mode = normalize_remote_display_mode(mode)
        self.remote_display_mode = mode
        self.remote_15_mode = False
        self.remote_on_desktop_double_click = mode_is_remote_window(mode)
        self.settings.setValue('remote_display_mode', mode)
        self.settings.setValue('desktop_remote_enabled', self.remote_on_desktop_double_click)
        self.settings.sync()
        actions = getattr(self, 'remote_display_actions', None)
        if actions:
            actions[mode].setChecked(True)
        view = getattr(self, 'expanded_view', None)
        # 別Windowと丸ボタンを重ねない。丸ボタンはLaunchの子Widget。
        if mode in ('off', 'wheel'):
            self.hide_remote()
        if view is not None:
            refresh = getattr(view, 'update_rail_wheel_visibility', None)
            if callable(refresh):
                refresh()
        self.footer.setText('リモコン表示：' + {
            'off': '使用しない',
            'window': 'リモコンウィンドウ 別Window',
            'wheel': 'ぐりぐりボタンのみ',
        }[mode])

    def set_remote_15_mode(self, checked):
        """Retired compatibility entry: intentionally does nothing."""
        return None

    def queue_remote_15_alignment(self, *, show=False):
        """Schedule AFTER splitter geometry changes without focus stealing."""
        if not getattr(self, 'remote_15_mode', False):
            return
        if show:
            self._remote_15_needs_show = True
        if getattr(self, '_remote_15_alignment_pending', False):
            return
        self._remote_15_alignment_pending = True
        QTimer.singleShot(0, self._align_remote_15_now)

    def _align_remote_15_now(self):
        self._remote_15_alignment_pending = False
        view = getattr(self, 'expanded_view', None)
        if (not self.remote_15_mode or view is None or not self.isVisible()
                or self.isMinimized() or view._workspace_mode != 'files'):
            if view is not None and view._workspace_mode == 'browser':
                self._remote_15_needs_show = False
            return
        lane = getattr(view, 'remote_15_lane', None)
        if lane is None:
            return
        # During global search the Files canvas may be temporarily hidden.
        # Keep the separate Remote above the search result list, at its
        # last anchored offset from Launch, rather than disappearing.
        anchor_visible = view.isVisible() and lane.isVisible()
        if not anchor_visible and not hasattr(self, '_remote_15_offset'):
            return
        show = bool(getattr(self, '_remote_15_needs_show', False))
        self._remote_15_needs_show = False
        remote = getattr(self, 'remote_window', None)
        if not show and (remote is None or not remote.isVisible()):
            # × closes Remote until another explicit Files selection.
            return
        if remote is None:
            remote = self.ensure_remote_window()
        remote.sync_window_mode()
        if show:
            remote.set_pages(self.pages)
            remote.apply_theme(self.color_theme)
            remote.set_workspace('files')
            # Keep previous logical selection, particularly search results.
            if self._remote_area is None:
                self._remote_area = 'directory'
            # The Files target survives transient search/history areas.
            target = getattr(self, '_files_operating_target', 'directory')
            target_button = getattr(remote, 'set_operating_target', None)
            if callable(target_button):
                target_button(target)
            title_sync = getattr(view, 'set_files_operating_area', None)
            if callable(title_sync):
                title_sync(target)
            # When re-entering Files from Browser, don't leave a Web/search
            # caption on a Files controller.
            if self._remote_area not in ('files_exp', 'directory', 'list',
                                         'search_history', 'folder_history'):
                self._remote_area = target
            remote.set_area(self._remote_area)
        remote._remote_15_placement = True
        if anchor_visible:
            # Put the green rod origin as low as possible in column 1.5.
            # Both the first show and subsequent realignments use the same
            # bottom anchor; the old 4px TOP anchor left a large empty lane.
            bottom_gap = 4
            left = max(0, (lane.width() - remote.width()) // 2)
            top = max(0, lane.height() - remote.height() - bottom_gap)
            pos = lane.mapToGlobal(QPoint(left, top))
            self._remote_15_offset = pos - self.pos()
        else:
            pos = self.pos() + self._remote_15_offset
        if remote.pos() != pos:
            remote.move(pos)
        if show and not remote.isVisible():
            remote.show()
        if remote.isVisible():
            remote.raise_()  # Above main search/list overlays, without activation.

    def show_remote_at(self, pointer):
        """Open at a verified desktop mouse point; do not steal IME focus."""
        if not self.remote_on_desktop_double_click or not self.isVisible() or self.isMinimized():
            return
        if (self.remote_15_mode and self.expanded_view._workspace_mode == 'browser'):
            return  # Browser has no Remote overlay in the 1.5-column experiment.
        if (self.remote_15_mode and self.expanded_view.isVisible()
                and self.expanded_view._workspace_mode == 'files'):
            self.queue_remote_15_alignment(show=True)
            return
        self.ensure_remote_window()
        self.remote_window.sync_window_mode()
        self.remote_window.set_pages(self.pages)
        self.remote_window.apply_theme(self.color_theme)
        self.remote_window.set_workspace(self.expanded_view._workspace_mode)
        self._remote_popup_area = None
        self._remote_mouse_last_click = None
        self._remote_mouse_menu_click = None
        web = self.expanded_view._workspace_mode == 'browser'
        self._remote_area = ('bookmarks' if web else
                             getattr(self, '_files_operating_target', 'directory')) if self.expanded_view.isVisible() else 'list'
        # When the previous session deliberately left Files column 2 current,
        # keep that selection visible when the Remote is summoned again.
        # A fresh session still begins at Files column 1 as before.
        saved = normalize_focus_state(self._saved_focus_state)
        if not web and self.expanded_view.isVisible():
            middle = self.expanded_view.middle.tree
            # A still-visible Launch has LIVE focus/selection state.  The
            # persisted snapshot describes a previous dismissal, not the
            # current row: do not reset column 2 to column 1 on Remote summon.
            live_directory_current = (middle.currentItem() is not None and
                                      (self._last_focus_area == 'directory'
                                       or middle.hasFocus()
                                       or getattr(middle, 'remote_logical_active', False)))
            saved_directory_current = (
                self._last_focus_area not in ('files', 'directory')
                and saved.get('area') == 'directory'
                and saved.get('middle_path') == self.expanded_view.current_directory()
                and middle.currentItem() is not None)
            if live_directory_current or saved_directory_current:
                self._remote_area = 'directory'
        if (self.files_root_hidden_mode and not web and self.expanded_view.isVisible()
                and self._remote_area == 'files'):
            self._remote_area = 'files_exp' if self.files_exp_embedded_mode else 'directory'
        self.remote_focus_area(self._remote_area)
        self.remote_window.show_at(pointer)
        # Files Exp is a permanent companion to the Remote. Reopen it on
        # each desktop activation, but never toggle an existing panel OFF.
        panel = getattr(self.remote_window, 'files_exp_panel', None)
        if not self.files_exp_embedded_mode:
            if panel is None or not panel.isVisible():
                self.remote_window.toggle_files_exp()
        # Remote position is the saved user position in every mode. Standalone
        # Exp still follows Remote when that legacy option is selected.
        # Only verified desktop double clicks enter this path. Do not warp
        # the pointer on manual toggles, menu opens, or ordinary navigation.
        self.remote_window.focus_cursor_on_files_exp()

    def _web_tab_count(self):
        web = self.expanded_view.web_view
        return web.tabs.count() if web is not None else 0

    def _current_web_body_area(self):
        web = self.expanded_view.web_view
        return (f'web_body:{max(0, web.tabs.currentIndex())}' if web else
                ('bookmarks' if self.expanded_view.browser_bookmarks_visible
                 else 'workspace_browser'))

    def update_files_item_count(self, count=None):
        """Permanent Files item count; never overwritten by transient notices."""
        view = getattr(self, 'expanded_view', None)
        visible = (view is not None and view.isVisible()
                   and getattr(view, '_workspace_mode', '') == 'files')
        if visible:
            if count is None:
                count = view.middle.tree.topLevelItemCount()
            self.files_item_count.setText(f'{int(count):,} 個の項目')
            # Qt's selectedItems() reflects *actual* multi-selection, not a
            # remembered current-row outline. Metadata was collected while
            # building the displayed rows; never rescan files on selection.
            rows = [view.row_data(item) for item in view.middle.tree.selectedItems()]
            summary = files_selected_summary(rows)
            if summary:
                self.files_item_count.setText(self.files_item_count.text() + '  |  ' + summary)
        self.files_item_count.setVisible(bool(visible))

    def workspace_changed(self, mode):
        """Refresh Remote without resetting the retained Files/Browser state."""
        if getattr(self, 'remote_15_mode', False):
            if mode == 'browser':
                # The floating Remote belongs to Files' middle lane; Browser
                # deliberately has no overlay. It returns on Files selection.
                self._remote_15_needs_show = False
                self.hide_remote()
            elif mode == 'files':
                self.queue_remote_15_alignment(show=True)
        if getattr(self, '_remote_popup_area', None) == 'browser_history' and mode != 'browser':
            web = getattr(self.expanded_view, 'web_view', None)
            if web is not None:
                web.hide_url_favorites()
            self._remote_popup_area = None
        elif getattr(self, '_remote_popup_area', None) == 'folder_history' and mode != 'files':
            self.expanded_view.hide_favorite_popup()
            self._remote_popup_area = None
        if mode != 'files':
            self.close_remote_folder_menu()
        remote = getattr(self, 'remote_window', None)
        if remote is not None:
            remote.set_workspace(mode)
        area = getattr(self, '_remote_area', None)
        if remote is not None and remote.isVisible():
            if mode == 'browser' and area in ('files', 'directory', 'breadcrumb'):
                self.remote_focus_area(self._current_web_body_area() if self.files_root_hidden_mode
                                       else 'bookmarks')
            elif (mode == 'files' and not getattr(self, '_remote_preserve_files_selection', False)
                  and (area == 'bookmarks' or str(area).startswith('web_body:'))):
                self.remote_focus_area(getattr(self, '_files_operating_target', 'directory'))

    def _focus_bookmark_first(self):
        """Entering Bookmarks via Tab begins at the first actionable row."""
        if (self.files_root_hidden_mode or
                not self.expanded_view.browser_bookmarks_visible):
            return
        tree = self.expanded_view.right.tree
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            if (item is not None and not item.isHidden() and
                    bool(item.flags() & Qt.ItemFlag.ItemIsSelectable)):
                tree.setCurrentItem(item)
                tree.scrollToItem(item)
                break
        self.expanded_view.focus_panel(self.expanded_view.right)

    def web_view_activated(self):
        """A bookmark can change the View without changing the selected bookmark."""
        view = self.expanded_view
        if not getattr(view, 'web_view_active', lambda: False)():
            return
        remote = getattr(self, 'remote_window', None)
        if remote is not None and remote.isVisible():
            area = self._remote_area
            if area in ('files', 'directory', 'sort', 'breadcrumb'):
                self.remote_focus_area('bookmarks')
            else:
                view.web_view.set_remote_area(
                    'web_body' if str(area).startswith('web_body:') else area)

    def web_surface_selected(self, area):
        """A real click on Web tabs/body moves Remote logical current as well."""
        remote = getattr(self, 'remote_window', None)
        if (getattr(self.expanded_view, 'web_view_active', lambda: False)() and remote is not None
                and remote.isVisible() and area in ('web_tabs', 'web_body')):
            self.remote_focus_area(self._current_web_body_area())

    def web_keyboard_tab(self, backward):
        """Tab on the Web tab STRIP changes Launch areas; HTML forms stay native."""
        if not getattr(self.expanded_view, 'web_view_active', lambda: False)():
            return
        area = self._current_web_body_area()
        order = navigation_order(expanded=True, web=True,
                                 web_tab_count=self._web_tab_count(),
                                 bookmarks_visible=self.expanded_view.browser_bookmarks_visible)
        target = tab_target(area, backward=backward, order=order)
        self.remote_focus_area(target)
        if str(target).startswith('web_body:'):
            self.expanded_view.web_view.focus_page()

    def set_files_operating_target(self, target):
        """One authoritative Files target for direct mouse AND Remote gestures.

        This is intentionally *presentation only*: the breadcrumb, file-row
        selection, tree cursor and native keyboard focus must never change.
        Navigation commands remain separate (Exp ●/→, List ←, etc.).
        """
        if target not in ('files_exp', 'directory', 'files'):
            return False
        if target == 'files' and self.files_exp_embedded_mode:
            target = 'files_exp'
        # Cancel an in-flight Exp wheel preview when the human chooses List.
        # Merely updating List content while Exp is active must NOT cancel it.
        if target != 'files_exp':
            panels = getattr(self, 'files_exp_panels', None)
            if callable(panels):
                for exp_panel in panels():
                    exp_panel._selection_timer.stop()
        self._files_operating_target = target
        self._remote_area = target
        self._last_focus_area = target
        view = getattr(self, 'expanded_view', None)
        if view is not None and view._workspace_mode == 'files':
            view.set_files_operating_area(target)
            # A normal Remote may use a SEPARATE Exp tool window, rather
            # than the embedded Exp in Launch. It uses the same canonical
            # active/remembered colors, and follows the same target setter.
            remote = getattr(self, 'remote_window', None)
            standalone_exp = getattr(remote, 'files_exp_panel', None) if remote else None
            if standalone_exp is not None:
                standalone_exp.set_operating_active(target == 'files_exp')
            # Direct Exp wheel/click may leave native Qt focus in List. The
            # current row must therefore follow the logical target, not focus.
            for name, pane in (('files', view.left), ('directory', view.middle)):
                tree = pane.tree
                active = (name == target)
                tree.remote_highlight_mode = True
                tree.remote_logical_active = active
                if tree.property('remoteInactive') != (not active):
                    tree.setProperty('remoteInactive', not active)
                    tree.style().unpolish(tree)
                    tree.style().polish(tree)
                tree.viewport().update()
        remote = getattr(self, 'remote_window', None)
        if remote is not None and view is not None and view._workspace_mode == 'files':
            remote.set_operating_target(target)
            remote.set_area(target)
        return True

    def remote_focus_area(self, area):
        """Keep the highlighted current row in the main UI, not in the remote."""
        if (self.files_root_hidden_mode and self.expanded_view.isVisible()):
            if self.expanded_view._workspace_mode == 'files' and area == 'files':
                area = 'directory'
            elif self.expanded_view._workspace_mode == 'browser' and area == 'bookmarks':
                area = self._current_web_body_area()
        if not self.expanded_view.isVisible():
            if area == 'pages':
                self.tabs.setFocus(Qt.FocusReason.OtherFocusReason)
            elif area == 'search':
                self.search.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                area = 'list'
                self.list.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            view = self.expanded_view
            web_active = getattr(view, 'web_view_active', lambda: False)()
            browser_mode = view._workspace_mode == 'browser'
            order = navigation_order(expanded=True, web=browser_mode,
                                     web_tab_count=self._web_tab_count(),
                                     bookmarks_visible=view.browser_bookmarks_visible)
            area = normalize_area(area, order, current_tab=(
                view.web_view.tabs.currentIndex() if web_active else 0))
            if area == 'files_exp' and view._workspace_mode == 'files':
                # Exp is a logical controller even before a standalone Exp
                # panel has been shown; don't normalize it to legacy 'files'.
                # Retain any live tree cursor without stealing native focus.
                panel = self._current_remote_files_exp()
                if panel is not None:
                    panel._selection_timer.stop()
            elif area not in order:
                area = (('bookmarks' if view.browser_bookmarks_visible else
                         self._current_web_body_area()) if browser_mode else
                        ('directory' if self.files_root_hidden_mode else 'files'))
            if area == 'workspace_files':
                view.middle.tree.setFocus(Qt.FocusReason.OtherFocusReason)
            elif area == 'workspace_browser':
                if web_active:
                    view.web_view.tabs.setFocus(Qt.FocusReason.OtherFocusReason)
                else:
                    view.middle.tree.setFocus(Qt.FocusReason.OtherFocusReason)
            elif web_active and str(area).startswith('web_body:'):
                index = int(area.split(':', 1)[1])
                if 0 <= index < view.web_view.tabs.count():
                    view.web_view.tabs.setCurrentIndex(index)
                # A non-activating Remote must not steal focus from web forms.
            elif area == 'search':
                self.search.setFocus(Qt.FocusReason.OtherFocusReason)
            elif area == 'pages':
                view.files_mode_tab.setFocus(Qt.FocusReason.OtherFocusReason)
            elif area == 'breadcrumb':
                view.address_bar.begin_edit()
            elif area == 'roots':
                view.focus_root(item_id=self._last_root_id)
                # Remote is non-activating: don't rely on Qt.hasFocus() to
                # identify its logical selection after BackTab/reopen.
                selected = next((i for i, button in enumerate(view.root_buttons)
                                 if button.hasFocus()), None)
                if selected is None and view.root_rows:
                    selected = next((i for i, row in enumerate(view.root_rows)
                                     if row.get('item_id') == self._last_root_id), 0)
                if selected is not None:
                    self._last_root_id = view.root_rows[selected].get('item_id')
            else:
                pane = {'files': view.left, 'directory': view.middle,
                        'bookmarks': view.right}.get(area)
                if pane is not None:
                    if area == 'bookmarks' and browser_mode:
                        self._focus_bookmark_first()
                    else:
                        view.focus_panel(pane)
        if getattr(self.expanded_view, 'web_view', None) is not None:
            self.expanded_view.web_view.set_remote_area(
                ('web_body' if str(area).startswith('web_body:') else area)
                if getattr(self.expanded_view, 'web_view_active', lambda: False)() else None)
        # In Files, all three displays (Remote button/caption, column titles,
        # actual/remembered rows) read from one operating-target setter.
        # Browser/search focus labels are transient and leave that Files target
        # untouched so returning to Files restores the previous controller.
        files_target = (self.expanded_view._workspace_mode == 'files'
                        and area in ('files_exp', 'directory'))
        if files_target:
            setter = getattr(self, 'set_files_operating_target', None)
            if callable(setter):
                setter(area)
            else:  # Lightweight non-Qt test doubles.
                self._remote_area = area
        else:
            if self.expanded_view.isVisible():
                for name, pane in (('files', self.expanded_view.left),
                                   ('directory', self.expanded_view.middle),
                                   ('bookmarks', self.expanded_view.right)):
                    pane.tree.remote_highlight_mode = True
                    pane.tree.remote_logical_active = (area == name)
                    inactive = area != name
                    if pane.tree.property('remoteInactive') != inactive:
                        pane.tree.setProperty('remoteInactive', inactive)
                        pane.tree.style().unpolish(pane.tree)
                        pane.tree.style().polish(pane.tree)
                    pane.tree.viewport().update()
            self._remote_area = area
            if (self.expanded_view.isVisible() and
                    self.expanded_view._workspace_mode == 'files'):
                self.expanded_view.set_files_operating_area(area)
            if self.remote_window is not None:
                self.remote_window.set_area(area)
        if area == 'directory' and self.expanded_view.isVisible():
            self.expanded_view.ensure_middle_current_selection()

    def remote_history_command(self, command):
        """Navigate existing history trees directly; no synthetic key events.

        Never call the delete (second) column through a remote command.
        """
        area = self._remote_popup_area
        if area == 'search_history':
            if not self.history_popup.isVisible():
                self._remote_popup_area = None
                self.remote_window.set_area(self._remote_area or 'search')
                return True
            tree = self.history_choices
            visible = self.history_visible_rows()
            if command in ('UP', 'DOWN') and visible:
                row = next_wrapped(visible, tree.currentItem(), -1 if command == 'UP' else 1)
                tree.setCurrentItem(row)
                tree.scrollToItem(row, QAbstractItemView.ScrollHint.EnsureVisible)
            elif command in ('ENTER', 'RIGHT'):
                row = tree.currentItem()
                if row is not None:
                    # A keyword selection replaces the visible content with
                    # classic search results. The main list gains focus in
                    # select_history_keyword(), but the remote's independent
                    # routing area must follow it as well. Otherwise the
                    # highlighted first hit still receives Files-pane clicks.
                    self.history_row_clicked(row, 0)
                    # Category clicks leave the popup open. A closed popup
                    # means a keyword was chosen and results are now active.
                    if not self.history_popup.isVisible():
                        self._remote_area = 'list'
                        self._remote_mouse_last_click = None
            elif command == 'LEFT':
                row = tree.currentItem()
                if row is not None and row.data(0, ROLE_KIND) == 'category':
                    row.setExpanded(False)
                else:
                    self.hide_history_popup()
            if not self.history_popup.isVisible():
                self._remote_popup_area = None
                self.remote_window.set_area(self._remote_area or 'search')
            return True
        if area == 'browser_history':
            web = getattr(self.expanded_view, 'web_view', None)
            if web is None or not web.favorite_popup.isVisible():
                self._remote_popup_area = None
                if self.remote_window is not None:
                    self.remote_window.set_area(self._remote_area or 'bookmarks')
                return True
            tree = web.favorite_choices
            if command in ('UP', 'DOWN'):
                row = move_tree_selection(tree, -1 if command == 'UP' else 1)
                if row is not None:
                    tree.scrollToItem(row, QAbstractItemView.ScrollHint.EnsureVisible)
            elif command in ('RIGHT', 'ENTER'):
                row = tree.currentItem()
                if row is not None:
                    web.url_favorite_clicked(row, 0)  # Never invoke delete via Remote.
            elif command == 'LEFT':
                web.hide_url_favorites()
            if not web.favorite_popup.isVisible():
                self._remote_popup_area = None
                if self.remote_window is not None:
                    self.remote_window.set_area(self._remote_area or 'bookmarks')
            return True
        if area == 'folder_history':
            view = self.expanded_view
            if not view.favorite_popup.isVisible():
                self._remote_popup_area = None
                self.remote_window.set_area(self._remote_area or 'directory')
                return True
            tree = view.favorite_choices
            if command in ('UP', 'DOWN'):
                row = move_tree_selection(tree, -1 if command == 'UP' else 1)
                if row is not None:
                    tree.scrollToItem(row, QAbstractItemView.ScrollHint.EnsureVisible)
            elif command in ('RIGHT', 'ENTER'):
                row = tree.currentItem()
                if row is not None:
                    view.directory_favorite_clicked(row, 0)
            elif command == 'LEFT':
                view.hide_favorite_popup()
            if not view.favorite_popup.isVisible():
                self._remote_popup_area = None
                self.remote_window.set_area(self._remote_area or 'directory')
            return True
        return False

    def remote_cascade_command(self, command):
        """Drive the *visible* cascade selection, not the background list.

        The remote does not send virtual keys. It works with QAction and the
        existing scroll-tree model, matching the menu's native Return/Right
        semantics without giving the popup or IME editor keyboard focus.
        """
        menu = getattr(self, 'menu', None)
        try:
            if menu is None or not menu.isVisible():
                return False
        except RuntimeError:
            self._on_remote_page_menu_destroyed(id(menu))
            if getattr(self, 'menu', None) is menu:
                self.menu = None
            return False
        # A Remote Page's wheel always browses the FIRST column. Its selected
        # row may preview one child column, but scrolling must never jump into
        # that child (or cascade all the way to the right). Explicit click,
        # hover, LEFT/RIGHT still use the normal deepest-column behavior.
        remote_root = getattr(self, '_remote_page_menu', None)
        try:
            page_wheel = (command in ('UP', 'DOWN')
                          and remote_root is not None and remote_root.isVisible())
        except RuntimeError:
            self._on_remote_page_menu_destroyed(id(remote_root))
            page_wheel = False
        if page_wheel:
            menu = remote_root
        else:
            while (isinstance(getattr(menu, 'child', None), CascadeMenu)
                   and menu.child.isVisible()):
                menu.open_mode = 'keyboard'
                menu.outside_since = None
                menu = menu.child
        menu.open_mode = 'keyboard'
        menu.outside_since = None
        menu.hover_timer.stop()

        if command in ('CLICK', 'DOUBLE_CLICK'):
            action = menu.activeAction()
            if action is not None and action.isEnabled():
                row = action.data()
                folder = isinstance(row, dict) and row.get('item_kind') in ('category', 'directory')
                opener = action in menu.openers
                double_folder = (folder and opener and
                                 menu._double_folder_mode())
                token = (id(menu), id(action))
                if command == 'CLICK':
                    self._remote_mouse_menu_click = token
                    if double_folder:
                        menu.setActiveAction(action)  # Select; second click opens.
                    elif opener and folder and row.get('item_kind') == 'directory':
                        # Match the menu's native wait for a possible second
                        # click, which may instead launch this folder.
                        menu._queue_folder_single_click(action)
                    elif opener:
                        menu.open_current('keyboard')
                    elif isinstance(row, dict):
                        self.run_menu_item(row)
                    elif action.property('launch_right_arrow_executes'):
                        action.trigger()
                elif token == getattr(self, '_remote_mouse_menu_click', None):
                    self._remote_mouse_menu_click = None
                    if double_folder:
                        menu.open_current('keyboard')
                    elif folder and row.get('item_kind') == 'directory':
                        menu.folder_click_timer.stop()
                        menu._folder_click_action = None
                        self.run_menu_item(row)
                    # A leaf already executed on the first click. Never run twice.
            else:
                self._remote_mouse_menu_click = None
            if self.remote_window is not None:
                self.remote_window.set_area(
                    'cascade' if self.menu is not None and self.menu.isVisible()
                    else (self._remote_area or 'list'))
            return True

        if command in ('UP', 'DOWN'):
            direction = -1 if command == 'UP' else 1
            if isinstance(menu, AppCascadeMenu):
                item = move_tree_selection(menu.tree, direction)
                if item is not None:
                    menu.tree.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)
            elif menu.filter_action is not None:
                menu._move_filtered_selection(direction)
            else:
                actions = [a for a in menu.actions()
                           if a.isVisible() and a.isEnabled() and not a.isSeparator()
                           and (isinstance(a.data(), dict)
                                or bool(a.property('launch_right_arrow_executes')))]
                if actions:
                    menu.setActiveAction(next_wrapped(actions, menu.activeAction(), direction))
            # Page wheel = first-column selection plus a ONE-LEVEL preview.
            # All deeper columns remain available through mouse/explicit keys.
            if page_wheel:
                self._remote_page_wheel_expand(menu)
        elif command == 'LEFT':
            menu.close_one_level()
        elif command in ('RIGHT', 'ENTER'):
            action = menu.activeAction()
            if action is not None and action.isEnabled():
                row = action.data()
                if isinstance(menu, AppCascadeMenu):
                    if isinstance(row, dict):
                        self.run_menu_item(row)
                elif command == 'RIGHT':
                    if action in menu.openers:
                        menu.open_current('keyboard')
                    elif action.property('launch_right_arrow_executes'):
                        action.trigger()
                    elif isinstance(row, dict):
                        self.run_menu_item(row)
                elif isinstance(row, dict) and row.get('item_kind') == 'directory':
                    self.run_menu_item(row)
                elif action in menu.openers:
                    menu.open_current('keyboard')
                elif isinstance(row, dict):
                    self.run_menu_item(row)
                elif action.property('launch_right_arrow_executes'):
                    action.trigger()
        else:
            return False
        if self.remote_window is not None:
            self.remote_window.set_area(
                'cascade' if self.menu is not None and self.menu.isVisible()
                else (self._remote_area or 'list'))
        return True

    @staticmethod
    def _remote_page_wheel_expand(menu):
        """Preview only the selected Page-root item's immediate child column.

        A wheel gesture NEVER triggers leaf actions, advances into the preview,
        or leaves previously opened grandchildren floating beside a new row.
        Ordinary compact menus and mouse-hover expansion are unaffected.
        """
        if not getattr(menu, 'remote_page_navigation', False):
            return False
        action = menu.activeAction()
        child = getattr(menu, 'child', None)
        menu.hover_timer.stop()

        # Leaf/empty rows have no preview; discard an obsolete former child.
        if action is None or action not in menu.openers or not action.isEnabled():
            if child is not None:
                child.close()
                child.deleteLater()
                menu.child = None
            return False

        if child is not None and child.isVisible() and child.owner_action is action:
            # An earlier pointer hover may have opened a third/fourth column.
            # Roll back to exactly one preview column on the next wheel tick.
            grandchild = getattr(child, 'child', None)
            if grandchild is not None:
                grandchild.close()
                grandchild.deleteLater()
                child.child = None
            child.hover_timer.stop()
            return False

        # The existing opener replaces any previous preview and shares the
        # compact menu's search, icons and normal hover behavior.
        menu.openers[action]('keyboard')
        return True

    def remote_mouse_click(self, *, double=False):
        """Dispatch the wheel pad like the real mouse, not the Enter key.

        Native clicks select/preview; native double-clicks activate. Folder
        clicks respect the configured mode, except first-column folders and
        bookmark folders which always use their native single-click policy.
        """
        expanded = self.expanded_view.isVisible()
        remote_page = getattr(self, '_remote_page_menu', None)
        try:
            remote_page_visible = remote_page is not None and remote_page.isVisible()
        except RuntimeError:
            # Deleted native CascadeMenu must not block subsequent pad clicks.
            self._on_remote_page_menu_destroyed(id(remote_page))
            remote_page_visible = False
        if (expanded and not remote_page_visible
                and getattr(self.expanded_view, 'web_view_active', lambda: False)()):
            area = self._remote_area
            web = self.expanded_view.web_view
            if str(area).startswith('web_body:') or area == 'web_body':
                self._remote_mouse_last_click = None
                if not double:
                    web.focus_page()
                return
        # The Remote pad does not take keyboard focus.  While an inline
        # filename/folder rename is open, its click means COMMIT, not click
        # (or double-click) on the still-selected filesystem row.
        if expanded:
            commit_rename = getattr(self.expanded_view, 'commit_remote_inline_rename', None)
            if callable(commit_rename) and commit_rename():
                self._remote_mouse_last_click = None
                self._remote_mouse_menu_click = None
                return
        area = self._remote_area or starting_area(
            self._last_focus_area, expanded=expanded)
        if not expanded and getattr(self, 'remote_15_mode', False):
            # The Files canvas is temporarily hidden by global search.
            # Continue to operate the search results, even when the retained
            # Files target is Files Exp; do not change that saved target.
            area = 'list'
        if expanded and area == 'directory':
            repair = getattr(self.expanded_view, 'ensure_middle_current_selection', None)
            if callable(repair):
                repair()
        if double:
            # A popup may have been closed by the first click. It must never
            # reactivate the background list on the second mouse press.
            if getattr(self, '_remote_popup_area', None):
                return
            dispatch_cascade = getattr(self, 'remote_cascade_command', None)
            if dispatch_cascade is not None and dispatch_cascade('DOUBLE_CLICK'):
                return
        else:
            if getattr(self, '_remote_popup_area', None):
                self._remote_mouse_last_click = None
                if self.remote_history_command('ENTER'):
                    return
            if area == 'search':
                self._remote_mouse_last_click = None
                if not self.history_popup.isVisible():
                    self.show_history_popup()
                if self.history_popup.isVisible():
                    self._remote_popup_area = 'search_history'
                    self.remote_window.set_area('search_history')
                return
            dispatch_cascade = getattr(self, 'remote_cascade_command', None)
            if dispatch_cascade is not None and dispatch_cascade('CLICK'):
                self._remote_mouse_last_click = None
                return

        if expanded and area == 'breadcrumb':
            self._remote_mouse_last_click = None
            if not double:
                self.expanded_view.address_bar._submit()
            return
        if area in ('workspace_files', 'workspace_browser'):
            self._remote_mouse_last_click = None
            if not double:
                mode = 'files' if area == 'workspace_files' else 'browser'
                self.expanded_view.switch_workspace(mode)
            return
        if area in ('pages',):
            self._remote_mouse_last_click = None
            # The selected Page tab is already current; no Enter-style jump.
            return
        view = self.expanded_view
        expanded = view.isVisible()
        if expanded and area == 'roots':
            self._remote_mouse_last_click = None
            if double or not view.root_buttons:
                return
            current = next((i for i, button in enumerate(view.root_buttons)
                            if button.hasFocus()), None)
            if current is None:
                current = next((i for i, row in enumerate(view.root_rows)
                                if row.get('item_id') == self._last_root_id), 0)
            view.root_action(view.root_rows[current], view.root_buttons[current])
            return
        if not expanded:
            if area != 'list':
                self._remote_mouse_last_click = None
                return
            item = self.list.currentItem()
            row = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
            target = ('list', row.get('item_id') or id(row)) if isinstance(row, dict) else None
            if double:
                if (target is not None and target == getattr(self, '_remote_mouse_last_click', None)
                        and not (getattr(self, 'selection', None) or
                                 (isinstance(row, dict) and row.get('_search_selection_owner')))):
                    self.activate(row)
                self._remote_mouse_last_click = None
            else:
                self._remote_mouse_last_click = target
                # A mouse click on a recipient's checkbox toggles it. Qt's
                # itemChanged handler owns the existing selection logic.
                if (isinstance(row, dict) and row.get('choice_id') and
                        (getattr(self, 'selection', None) or row.get('_search_selection_owner'))):
                    checked = item.checkState(0) == Qt.CheckState.Checked
                    item.setCheckState(0, Qt.CheckState.Unchecked if checked
                                       else Qt.CheckState.Checked)
            return

        if (expanded and view._workspace_mode == 'files'
                and area == 'files_exp'):
            self._remote_mouse_last_click = None
            # In Files Exp, a native double-click emits CLICK first. Defer
            # the folder/virtual-item activation until Qt's double-click
            # window has passed so the first click cannot execute an item
            # before DOUBLE_CLICK hands off to Files List.
            timer = getattr(self, '_remote_exp_click_timer', None)
            if double:
                if timer is not None:
                    timer.stop()
                # Exactly the same commit/target transition as Remote →.
                self.remote_exp_right_to_list()
            else:
                if timer is None:
                    timer = QTimer(self)
                    timer.setSingleShot(True)
                    timer.timeout.connect(self._remote_exp_single_click)
                    self._remote_exp_click_timer = timer
                timer.start(QApplication.instance().doubleClickInterval())
            return
        pane = {'files': view.left, 'directory': view.middle,
                'bookmarks': view.right}.get(area)
        if pane is None:
            return
        item = pane.tree.currentItem()
        row = view.row_data(item)
        if row is None:
            self._remote_mouse_last_click = None
            return
        target = (area, row.get('item_id') or row.get('path') or id(row))
        if double:
            if target != getattr(self, '_remote_mouse_last_click', None):
                self._remote_mouse_last_click = None
                return
            self._remote_mouse_last_click = None
        else:
            self._remote_mouse_last_click = target
        folder = row.get('item_kind') in ('category', 'directory')
        if pane is view.left:
            if not double:
                view.choose_files(item, 0)
            elif not folder:
                view.activate_row(pane, item)
        elif pane is view.middle:
            if folder:
                if double:
                    if getattr(self, 'folder_open_mode', 'single') == 'double':
                        view.activate_row(pane, item)
                else:
                    view.choose_middle(item, 0)
            elif double:
                if not view.preview_bookmark_from_list(row):
                    view.activate_row(pane, item)
        elif pane is view.right:
            # Browser selection and activation are separate. A wheel turn
            # only selects; an explicit Remote click opens the chosen URL.
            if not double:
                if folder:
                    view.choose_bookmark(item, 0)
                else:
                    view.activate_row(pane, item)

    def remote_web_context_menu(self, area):
        """Remote right click is page/tab-level, never a fabricated DOM click."""
        remote = getattr(self, 'remote_window', None)
        view = self.expanded_view
        if (remote is None or not remote.isVisible() or
                not getattr(view, 'web_view_active', lambda: False)() or area not in ('web_tabs', 'web_body')):
            return
        web = view.web_view
        previous = getattr(self, '_remote_web_popup', None)
        if previous is not None and previous.isVisible():
            previous.close()
            return
        menu = web.tab_context_menu() if area == 'web_tabs' else web.page_context_menu()
        if getattr(self, '_remote_pad_context_active', False):
            self._prepend_remote_pad_navigation(menu)
        self._remote_web_popup = menu
        menu.aboutToHide.connect(lambda: setattr(self, '_remote_web_popup', None))
        menu.aboutToHide.connect(lambda m=menu: QTimer.singleShot(250, m.deleteLater))
        pad = remote.pad
        point = pad.mapToGlobal(QPoint(pad.width() + 4, 0))
        screen = QApplication.screenAt(pad.mapToGlobal(pad.rect().center())) or QApplication.primaryScreen()
        menu.ensurePolished()
        size = menu.sizeHint()
        if screen is not None:
            rect = screen.availableGeometry()
            if point.x() + size.width() > rect.right() + 1:
                point.setX(pad.mapToGlobal(QPoint(-size.width() - 4, 0)).x())
            if point.y() + size.height() > rect.bottom() + 1:
                point.setY(rect.bottom() + 1 - size.height())
            point.setX(max(rect.left(), min(point.x(), rect.right() + 1 - size.width())))
            point.setY(max(rect.top(), min(point.y(), rect.bottom() + 1 - size.height())))
        self._wire_hybrid_context_menu(menu)
        menu.popup(point)

    def _follow_files_column_context_pointer(self, target, origin):
        """メニューの列切替：丸ボタンONは丸の内部、その他は既存カレント行へ。

        操作対象の切替とは別に、カーソル位置が人間の操作で変わった場合は
        後追いワープしない。どちらのモードでも疑似クリックは行わない。
        """
        if (not getattr(self, 'pointer_warp_enabled', False)
                or target not in ('files_exp', 'directory')
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or QCursor.pos() != origin):
            return
        view = getattr(self, 'expanded_view', None)
        if (view is None or not view.isVisible()
                or getattr(view, '_workspace_mode', None) != 'files'
                or getattr(self, '_files_operating_target', None) != target):
            return
        # ぐりぐりボタンのみ表示中は、メニューから列を切り替えても
        # Exp/Listの行までカーソルを飛ばさない。丸の左右半分が操作面。
        # 非表示・別Window・1.5列モードは従来のカレント行ワープを維持。
        if getattr(self, 'remote_display_mode', 'off') == 'wheel':
            pad = getattr(view, 'rail_wheel', None)
            if pad is None or not pad.isVisible():
                return  # ボタン非表示なら別の場所へ代替ワープしない。
            destination = pad.mapToGlobal(QPoint(
                pad.width() // 4 if target == 'files_exp'
                else pad.width() * 3 // 4,
                pad.height() // 2))
            if QCursor.pos() == origin and destination != origin:
                QCursor.setPos(destination)
                # 次のホイールイベント前に論理操作対象も確定させる。
                select_side = getattr(view, 'rail_wheel_select_side', None)
                if callable(select_side):
                    select_side(target)
            return
        if target == 'files_exp':
            panel = self._current_remote_files_exp()
            tree = getattr(panel, 'tree', None)
            if tree is None or not tree.isVisible():
                return
            index = tree.currentIndex()
            if not index.isValid():
                return
            tree.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)
            row_bounds = tree.visualRect(index)
        else:
            tree = view.middle.tree
            if not tree.isVisible():
                return
            item = tree.currentItem()
            if item is None:
                return
            tree.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)
            row_bounds = tree.visualItemRect(item)
        viewport = tree.viewport()
        visible_row = row_bounds.intersected(viewport.rect())
        if not visible_row.isValid() or visible_row.isEmpty():
            return
        # Prefer text area over the expand/collapse arrow. Use a visible cell
        # even for a very narrow Exp column; never jump into the next column.
        inside_x = visible_row.left() + min(70, max(1, visible_row.width() // 2))
        destination = viewport.mapToGlobal(QPoint(inside_x, visible_row.center().y()))
        if QCursor.pos() == origin and destination != origin:
            QCursor.setPos(destination)

    def _active_remote_wheel_pad(self):
        """リモコンWindowまたはLaunch内丸ボタンの現在の操作面を返す。"""
        remote = getattr(self, 'remote_window', None)
        if remote is not None and remote.isVisible():
            return remote.pad
        view = getattr(self, 'expanded_view', None)
        pad = getattr(view, 'rail_wheel', None) if view is not None else None
        if (getattr(self, 'remote_display_mode', 'off') == 'wheel'
                and pad is not None and pad.isVisible()):
            return pad
        return None

    def remote_context_menu(self):
        """Remote-pad context: prepend navigation and existing history commands.

        Only the central pad's CONTEXT_MENU command uses this scope. Native
        pointer right-clicks retain their existing actions and order.
        """
        pad = self._active_remote_wheel_pad()
        if pad is None:
            return
        # 同じ右クリックから開くポップアップは必ず1個。Qt.Toolの古い
        # 非モーダルQMenuを閉じずに参照だけ上書きすると居残ってしまう。
        previous = getattr(self, '_launch_context_menu', None)
        if previous is not None:
            try:
                previous.close()
            except RuntimeError:
                pass
        self._remote_pad_context_active = True
        self._remote_pad_context_menu = None
        try:
            self._show_remote_target_context_menu()
        finally:
            self._remote_pad_context_active = False
        menu = self._remote_pad_context_menu
        if menu is None:
            # 選択中のExp/List項目がメニューを生成したなら、それが本体。
            # これを見落とすと空扱いのフォールバックを二重に開いてしまう。
            candidate = getattr(self, '_launch_context_menu', None)
            try:
                if candidate is not None and candidate.isVisible():
                    menu = candidate
            except RuntimeError:
                pass
        if menu is None:
            # No selected item: still use the full FRB context-menu object.
            menu = self._create_files_context_menu(self)
            self._prepend_remote_pad_navigation(menu, force=True)
            self._wire_hybrid_context_menu(menu)
            self._launch_context_menu = menu
            menu.aboutToHide.connect(
                lambda m=menu: self._forget_launch_context_menu(m))
            menu.popup(pad.mapToGlobal(QPoint(pad.width() + 4, 0)))
        if menu.isVisible():
            self._enable_remote_context_wheel_for_menu(menu)

    def _dispatch_files_column_context_navigation(self, menu, target):
        """Switch the logical Files column, then optionally follow its current row.

        This is the ONE dispatch for native Exp/List and Remote context menus.
        The action never navigates a folder; pointer follow only runs when the
        user enabled it and has not moved the mouse since choosing the action.
        """
        wheel = getattr(self, '_remote_context_wheel', None)
        if wheel is not None and wheel.root is menu:
            wheel.stop()
        origin = QCursor.pos() if getattr(self, 'pointer_warp_enabled', False) else None
        close_menu_tree(menu)
        # No LEFT/RIGHT dispatch here: those are *hierarchy* commands and can
        # traverse physical folders. Column switching owns no history entry.
        def finish():
            if target == 'directory':
                # Exp -> List via its context menu must end an earlier
                # Insert/tonton blank state just like the Right-arrow route.
                restore = getattr(getattr(self, 'expanded_view', None),
                                  'restore_middle_first_row_after_folder_operation', None)
                if callable(restore):
                    restore()
            self.remote_focus_area(target)
            if target == 'files_exp':
                # Column selection changes the *logical* operating target,
                # but Remote focus deliberately does not steal Qt focus.
                # A menu-driven return is a real keyboard navigation action:
                # move native focus from the old List tree to the Exp tree.
                panel = self._current_remote_files_exp()
                tree = getattr(panel, 'tree', None)
                if tree is not None and tree.isVisible():
                    # Standalone Files Exp is a separate Qt.Tool window;
                    # changing its child focus alone cannot receive keys
                    # while the parent Launch window remains active.
                    if panel.isWindow():
                        panel.activateWindow()
                    tree.setFocus(Qt.FocusReason.ShortcutFocusReason)
            follow = getattr(self, '_follow_files_column_context_pointer', None)
            if origin is not None and callable(follow):
                # Delay until the focus/scroll and closing popup have settled.
                QTimer.singleShot(0, lambda: follow(target, origin))
        QTimer.singleShot(0, finish)

    def _install_files_column_navigation(self, menu, column):
        """One menu presentation/dispatch path shared by all Exp/List sources."""
        return install_column_navigation(
            menu, column, QAction, context_action_icon,
            self._dispatch_files_column_context_navigation)

    def _prepend_remote_pad_navigation(self, menu, *, force=False,
                                       list_context=False, navigation_only=False):
        """Compatibility entry: Remote menus use the SAME column navigation.

        The former remote-only Back/Forward/history menu has been retired.
        Exp/List context actions are added whether Remote is visible or not.
        """
        area = getattr(self, '_remote_area', None)
        column = ('list' if list_context or area == 'directory' else
                  'exp' if area == 'files_exp' else None)
        if column is None:
            return False
        return self._install_files_column_navigation(menu, column)

    def _show_remote_target_context_menu(self):
        """Open the selected object's existing menu beside the wheel pad."""
        pad = self._active_remote_wheel_pad()
        if pad is None:
            return
        pos = pad.mapToGlobal(QPoint(pad.width() + 4, 0))
        web = self.expanded_view
        if (getattr(web, 'web_view_active', lambda: False)() and
                (self._remote_area == 'web_tabs' or
                 str(self._remote_area).startswith('web_body'))):
            self.remote_web_context_menu('web_body' if
                str(self._remote_area).startswith('web_body:') else self._remote_area)
            return
        cascade = getattr(self, 'menu', None)
        if cascade is not None and cascade.isVisible():
            while (isinstance(getattr(cascade, 'child', None), CascadeMenu)
                   and cascade.child.isVisible()):
                cascade = cascade.child
            action = cascade.activeAction()
            row = action.data() if action is not None else None
            if isinstance(row, dict):
                self.show_launch_context_menu(pos, row, context_parent=cascade)
            return
        if getattr(self, '_remote_popup_area', None):
            return
        expanded = self.expanded_view.isVisible()
        area = self._remote_area or starting_area(self._last_focus_area, expanded=expanded)
        if not expanded and getattr(self, 'remote_15_mode', False):
            area = 'list'  # Search results overlay is the live target.
        if not expanded and area == 'list':
            item = self.list.currentItem()
            row = item.data(0, Qt.ItemDataRole.UserRole) if item else None
            if isinstance(row, dict):
                self.show_launch_context_menu(pos, row)
            return
        if not expanded:
            return
        view = self.expanded_view
        if getattr(view, 'web_view_active', lambda: False)() and (
                area == 'web_tabs' or str(area).startswith('web_body')):
            self.remote_web_context_menu('web_body' if str(area).startswith('web_body:') else area)
            return
        if area == 'files_exp':
            panel = self._current_remote_files_exp()
            virtual = (panel.remote_current_virtual_node()
                       if panel is not None else None)
            if virtual is not None:
                self.show_virtual_launch_context(virtual, pos)
                return
            path = panel.remote_current_folder_path() if panel is not None else None
            if path:
                # An authored Files root is also a physical folder. The pad
                # must preserve its *root identity*, exactly as a pointer
                # right-click does. A descendant has no authored identity and
                # must keep the ordinary filesystem-only menu.
                index = panel.tree.currentIndex()
                item = (panel.model.itemFromIndex(index)
                        if index.isValid() else None)
                identity = None
                if item is not None and panel.registered_root_identity(item) is not None:
                    data = item.data(Qt.ItemDataRole.UserRole + 1) or {}
                    identity = data.get('studio_identity') if isinstance(data, dict) else None
                if identity:
                    self.show_files_exp_authored_root_menu(path, identity, pos)
                else:
                    self.show_files_exp_folder_menu(path, pos)
                self.remote_focus_area('files_exp')
            return
        if area == 'directory':
            view.ensure_middle_current_selection()
        pane = {'files': view.left, 'directory': view.middle,
                'bookmarks': view.right}.get(area)
        if pane is None:
            return
        item = pane.tree.currentItem()
        if item is None:
            if pane is view.middle and view.current_directory():
                self.show_expanded_background_paste_menu(pos)
                self._enable_remote_context_wheel()
            return
        rect = pane.tree.visualItemRect(item)
        if rect.isValid():
            view.context_menu(pane, rect.center(), global_pos=pos)
            # Remote-originated and pointer-originated menus use the same
            # wheel/click controller; opening origin does not gate it.
            if pane is view.middle:
                self._enable_remote_context_wheel()

    def _create_files_context_menu(self, parent=None):
        """ONE constructor for every Files Exp/List context menu.

        Before this factory, Exp created RemoteFolderActionsMenu(CascadeMenu)
        but List created plain QMenu. Qt then computed different icon/text
        lanes even when the stylesheets were identical. Use the very same
        Python/Qt widget class (with its own built-in Runner) for BOTH; feature differences are populated
        as actions/openers by the calling code, never by choosing a different
        menu class. All context menus suppress the cascade's local search bar.

        This factory does not attach Filesリスト: only the Exp caller requests
        that preview, preserving List's normal command set and click behavior.
        """
        menu = FRBContextMenu(parent=parent or self, launcher=self)
        menu.remote_context_root = True  # Context commands, not a search column.
        menu._frb_files_context_menu = True
        if isinstance(parent, CascadeMenu):
            menu._frb_selection_parent = selection_root(parent)
        # FRBContextMenu self-installs both its Runner and its appearance.
        return menu

    def _enable_remote_context_wheel(self):
        return self._enable_remote_context_wheel_for_menu(
            getattr(self, '_launch_context_menu', None))

    def _wire_hybrid_context_menu(self, menu, *, column=None, context=True):
        """Any pointer-opened Qt menu shares the real ぐりぐり QAction cursor.

        This does not append actions or change native mouse click behavior.
        The adapter captures wheels over the Remote pad OR opened QMenu,
        so the cursor can stay at the actual right-click location.
        A zero-tick delay lets the native popup become visible first.
        """
        if menu is None:
            return
        if column is not None:
            self._install_files_column_navigation(menu, column)
        # Single mandatory presentation boundary, independent of where the
        # menu was created or whether the Remote is visible. Settings keeps
        # its existing theme-specific presentation via context=False.
        install_terminal_menu(menu)
        if context:
            # The same exact final style for Exp and List, regardless of
            # individual actions (Filesリスト is an Exp-only action).
            style_context_menu(menu, self.color_theme)
        if getattr(menu, '_frb_hybrid_wired', False):
            return
        menu._frb_hybrid_wired = True
        # Qt.Popup grabs all mouse input, including wheel events physically
        # over the separate Remote/ぐりぐり window.  Unlike the original
        # Remote-pad menu this breaks menus opened on Files or Settings.
        # The existing Page and Files history menus use a non-grabbing Tool
        # window. Reuse that known working pattern for every hybrid menu;
        # RemoteContextWheel supplies outside-click dismissal.
        if hasattr(menu, 'setWindowFlags'):
            flags = (Qt.WindowType.Tool |
                     Qt.WindowType.FramelessWindowHint |
                     Qt.WindowType.WindowStaysOnTopHint)
            menu.setWindowFlags(flags)
            menu._frb_non_grabbing = True
            # Open With / Settings may have nested menus. Their native Popup
            # grab would otherwise recreate the same lost-wheel problem.
            # Discover the QMenu children without rewriting their QAction logic.
            for child in menu.findChildren(QMenu):
                child.setWindowFlags(flags)
        # FRBContextMenu owns the Runner as part of its own widget lifetime.
        # This compatibility bridge is only for non-Files Qt menus (Settings,
        # Browser, etc.) that have not adopted the FRBContextMenu class yet.
        if not isinstance(menu, FRBContextMenu):
            menu.aboutToShow.connect(
                lambda m=menu: QTimer.singleShot(
                    0, lambda target=m: self._enable_remote_context_wheel_for_menu(target)))

    def _enable_remote_context_wheel_for_menu(self, menu):
        if isinstance(menu, FRBContextMenu):
            return menu._activate_grigri_runner()
        if menu is None or not menu.isVisible():
            return False
        previous = getattr(self, '_remote_context_wheel', None)
        if previous is not None:
            if previous.active and previous.root is menu:
                return True
            previous.stop()
        self._remote_context_wheel = RemoteContextWheel(self, menu)
        return True

    def update_remote_more_menu(self):
        """Reflect the same enabled state as the breadcrumb heart control."""
        remote = getattr(self, 'remote_window', None)
        if remote is None:
            return
        view = self.expanded_view
        available = bool(view.isVisible() and view.favorite_save.isEnabled()
                         and view.current_directory())
        # Match the three icons on their actual Launch controls, including
        # theme changes and the heart's registered/unregistered state.
        remote.update_more_menu_icons(self.theme_button.icon(),
                                      self.history_category_action.icon(),
                                      view.favorite_save.text())
        remote.set_favorite_action_available(available)
        # Browser: mirror the active Web address-bar heart, not the Files
        # breadcrumb (whose path is retained while switching workspaces).
        mode = getattr(view, '_workspace_mode', 'files')
        url_available = False
        if mode == 'browser':
            web = getattr(view, 'web_view', None)
            url_available = bool(view.isVisible() and web is not None
                                 and view.web_view_active() and web.favorite_save.isEnabled()
                                 and web.current_url_for_favorite())
        if hasattr(remote, 'set_url_favorite_action_available'):
            remote.set_url_favorite_action_available(url_available)
        if hasattr(remote, 'set_more_menu_mode'):
            remote.set_more_menu_mode(
                view._workspace_mode,
                can_add_tab=view.web_view_active())

    def files_history_button_clicked(self):
        """Same two-click history contract as Remote, without requiring Remote.

        First click opens the *existing* main search-history popup; a second
        click confirms its current row (a category toggles rather than runs).
        File/Folder selection and the Files breadcrumb remain untouched until
        a history keyword is deliberately confirmed.
        """
        if self.history_popup.isVisible():
            row = self.history_choices.currentItem()
            if row is not None:
                self.history_row_clicked(row, 0)  # Never the delete column.
            if not self.history_popup.isVisible() and self._remote_popup_area == 'search_history':
                self._remote_popup_area = None
            return
        self.show_history_popup(anchor=self.expanded_view.files_history_button)
        if self.history_popup.isVisible() and self.remote_window is not None and self.remote_window.isVisible():
            self._remote_popup_area = 'search_history'
            self.remote_window.set_area('search_history')

    def remote_search_result_double_click(self):
        """Run the current *visible global-search hit*, never a history row.

        History single-click remains responsible for opening/confirming a
        keyword. A double-click deliberately targets the main results list;
        empty/hidden lists and non-search menus must never be activated.
        """
        results = self.list
        if (not self.search.text().strip() or not results.isVisible()
                or self.history_popup.isVisible()):
            return
        item = results.currentItem()
        row = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(row, dict) or not row.get('enabled', True):
            return
        # Use the same result activation path as Enter / native double-click.
        self.activate(row)

    def _remote_exp_single_click(self):
        """Complete an Exp-only pad click once a double-click is ruled out."""
        view = self.expanded_view
        if (not view.isVisible() or view._workspace_mode != 'files'
                or self._remote_area != 'files_exp'
                or getattr(self, '_remote_popup_area', None)):
            return
        panel = self._current_remote_files_exp()
        if panel is not None:
            toggle = getattr(panel, 'remote_toggle_current', None)
            if (getattr(self, 'remote_display_mode', 'off') == 'wheel'
                    and callable(toggle)):
                toggle()  # 丸ボタンでは開いたExpフォルダーを閉じられる。
            else:
                panel.remote_activate_current()
            self.remote_focus_area('files_exp')

    def _current_remote_files_exp(self):
        """Select the existing Exp tree independently of Remote placement.

        Embedded Exp is in Launch's first column; standard Remote can also
        own a separate Exp tool window. Never create/rebuild a tree just to
        move the operating target.
        """
        view = self.expanded_view
        # ぐりぐりボタンのみでは独立Remoteが無い。画面に表示中の
        # Files Exp自身を操作する（幅・選択・開閉状態は既存のまま）。
        if (getattr(self, 'remote_display_mode', 'off') == 'wheel'
                and getattr(view, '_workspace_mode', '') == 'files'):
            return getattr(view, 'embedded_files_exp', None)
        if getattr(self, 'files_exp_embedded_mode', False):
            return getattr(view, 'embedded_files_exp', None)
        remote = getattr(self, 'remote_window', None)
        return getattr(remote, 'files_exp_panel', None) if remote is not None else None

    def navigate_virtual_launch_folder(self, node):
        """Files Exp's virtual folder previews its immediate children in List."""
        if (not isinstance(node, dict) or node.get('source') != 'launch_json'
                or node.get('kind') == 'file'):
            return False
        view = self.expanded_view
        if not view.isVisible():
            return False
        if view._workspace_mode != 'files':
            view.show_files_view()
        prepare_search = getattr(self, '_leave_search_before_exp_navigation', None)
        if callable(prepare_search):
            prepare_search()
        return bool(view.show_virtual_launch_directory(node))

    def preview_virtual_bookmark(self, row):
        """Double-click-only Files List preview; revalidate catalog identity."""
        if (not isinstance(row, dict) or not row.get('_browser_bookmark')
                or self.webview_settings.get('mode') != 'embedded'):
            return False
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return False
        authoritative = virtual_bookmark_execution_row(
            getattr(self, 'authored_items', ()),
            (getattr(self, 'data', None) or {}).get('items', ()),
            str(row.get('page_id') or ''), str(row.get('item_id') or ''))
        url = bookmark_web_url(authoritative)
        return bool(url and view.show_browser_preview(url))

    def preview_authored_launch_url(self, row):
        """Preview a registered single-Open HTTP(S) URL, never its actions.

        Files List display data is not authoritative. Resolve the current
        enabled Studio-authored item by (page_id, item_id), then use the same
        URL validator as imported bookmarks. Enter still uses the ordinary
        executor; this method is called only for a double-click preview.
        """
        if (not isinstance(row, dict) or row.get('_browser_bookmark')
                or row.get('_installed_app')
                or self.webview_settings.get('mode') != 'embedded'):
            return False
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return False
        page_id, item_id = str(row.get('page_id') or ''), str(row.get('item_id') or '')
        authoritative = virtual_execution_row(
            getattr(self, 'authored_items', ()),
            (getattr(self, 'data', None) or {}).get('items', ()),
            page_id, item_id)
        # Exclude synthesized runtime items; a URL must be authored in Launch.
        if (not isinstance(authoritative, dict)
                or authoritative.get('_browser_bookmark')
                or authoritative.get('_installed_app')):
            return False
        url = bookmark_web_url(authoritative)  # Single Open + HTTP(S) only.
        return bool(url and view.show_browser_preview(url))

    def activate_virtual_launch_item(self, row):
        """Run an authored Launch JSON leaf via the ordinary Launch executor.

        Never convert the virtual row into a filesystem path. The canonical
        page/item identity survives tree projection and future Studio edits.
        """
        if not isinstance(row, dict):
            return False
        page_id, item_id = str(row.get('page_id') or ''), str(row.get('item_id') or '')
        authored = getattr(self, 'authored_items', ())
        runtime = (getattr(self, 'data', None) or {}).get('items', ())
        # Runtime browser bookmarks are deliberately distinct from authored
        # Launch commands. Double-click / Remote ● double-click opens a fresh
        # Browser tab, never a physical file, and never runs a stale URL.
        if row.get('_browser_bookmark'):
            authoritative = virtual_bookmark_execution_row(
                authored, runtime, page_id, item_id)
            url = bookmark_web_url(authoritative)
            if not url:
                return False
            view = self.expanded_view
            if self.webview_settings.get('mode') == 'embedded':
                return bool(view.show_web_url(url, new_tab=True))
            # External mode must retain the Files workspace and use the
            # normal opener, including any explicit browser/profile.
            self.activate(authoritative)
            return True
        authoritative = virtual_execution_row(authored, runtime, page_id, item_id)
        if authoritative is None:
            return False  # Deleted/disabled app or authored item since rendering.
        self.activate(authoritative)
        return True

    # studio_work_0269 / Launch Add-only integration.
    # Keep all UI-specific actions here; the Studio Core knows only Add ChangeSets.
    def _registration_page(self):
        available = [p for p in self.pages if p.get('enabled', True)]
        if not available:
            return None
        if len(available) == 1:
            return str(available[0]['page_id'])
        labels = [f"{p.get('title', p['page_id'])} [{p['page_id']}]" for p in available]
        default = next((i for i, p in enumerate(available)
                        if p['page_id'] == self.page_id), 0)
        title, ok = self.ask_launch_choice('Launch登録先', '登録先のPage:', labels, default)
        return str(available[labels.index(title)]['page_id']) if ok else None

    def _registration_sources(self, kind):
        if kind == 'category':
            text, ok = self.ask_launch_text('カテゴリーフォルダーを作成', 'カテゴリー名:')
            return [category_record(text)] if ok else None
        if kind == 'directory':
            selected = QFileDialog.getExistingDirectory(
                self, '既存フォルダーを登録')
            if not selected:
                return None
            entries = [{'value': selected}]
        elif kind == 'file':
            selected, _ = QFileDialog.getOpenFileName(
                self, '既存ファイルを登録')
            if not selected:
                return None
            entries = [{'value': selected}]
        else:
            raise RegistrationError('未対応の新規登録操作です。')
        sources = normalize_sources(entries)
        if len(sources) != 1 or sources[0]['kind'] != kind:
            raise RegistrationError('選択した対象の種類が一致しません。')
        return records_for_sources(sources)

    def _registration_commit(self, page_id, parent_id, records):
        # Re-resolve against the current JSON snapshot, not displayed runtime rows.
        try:
            root = studio_core_root(
                LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            result = commit_add(CONFIG, root, page_id, parent_id, records)
            self.reload(force=True)
            self.info_notice(f"Launchメニューに{result['summary']['added']}件登録しました。")
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー登録失敗: ' + str(exc))
            return False

    def launch_register_action(self, kind, page_id=None, parent_id=''):
        try:
            chosen_page = str(page_id) if page_id else self._registration_page()
            if not chosen_page:
                return False
            records = self._registration_sources(kind)
            if records is None:
                return False
            return self._registration_commit(chosen_page, str(parent_id or ''), records)
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー登録失敗: ' + str(exc))
            return False

    def launch_url_add_action(self, page_id=None, parent_id=''):
        """URL form for authored Page/category targets in either Files column."""
        chosen_page = str(page_id) if page_id else self._registration_page()
        if not chosen_page:
            return False
        try:
            eligible_parent({'pages': self.pages, 'items': self.authored_items},
                            chosen_page, str(parent_id or ''))
        except RegistrationError as exc:
            self.error('URL登録失敗: ' + str(exc))
            return False

        def current_browser_url():
            view = getattr(self, 'expanded_view', None)
            browser = getattr(view, 'web_view', None)
            if browser is None or not hasattr(browser, 'current_url_for_favorite'):
                return ''
            return browser.current_url_for_favorite()

        dialog = LaunchURLRegistrationDialog(
            self, current_browser_url=current_browser_url,
            field_qss=SIMPLE_EDIT_FIELD_QSS)
        # The common dialog runner calls deleteLater() on close. Capture the
        # validated record *before* that lifecycle boundary (same pattern as
        # ask_launch_text), not from a possibly deleted QWidget afterwards.
        state = {'record': None}
        dialog.accepted.connect(
            lambda: state.update(record=dialog.registration_record))
        if not self.run_launch_button_dialog(dialog, dialog.buttons, dialog.url_input):
            return False
        record = state['record']
        if record is None:
            return False
        return self._registration_commit(chosen_page, str(parent_id or ''),
                                         [record])

    def _add_registration_menu_actions(self, menu, page_id=None, parent_id='', *,
                                       allow_file=True, allow_category=True):
        commands = ([('category', 'カテゴリーフォルダーを作成...')]
                    if allow_category else [])
        commands.append(('directory', '既存フォルダーを登録...'))
        if allow_file:
            commands.append(('file', '既存ファイルを登録...'))
            commands.append(('url', 'URLを追加...'))
        for kind, title in commands:
            action = menu.addAction(title)
            action.setIcon(context_action_icon(
                'new_category' if kind == 'category' else
                'open_explorer' if kind == 'directory' else
                'new_file' if kind == 'file' else 'copy_cloud_link'))
            action.setIconVisibleInMenu(True)
            if kind == 'url':
                action.triggered.connect(
                    lambda checked=False, pg=page_id, par=parent_id:
                    QTimer.singleShot(0, lambda: self.launch_url_add_action(pg, par)))
            else:
                action.triggered.connect(
                    lambda checked=False, k=kind, pg=page_id, par=parent_id:
                    QTimer.singleShot(0, lambda: self.launch_register_action(k, pg, par)))

    def _files_exp_root_registration_target(self):
        """Use the actual Files Exp JSON anchor, independent of current Page."""
        return files_exp_root_target(
            {'pages': self.pages, 'items': self.authored_items},
            self.expanded_options)

    def show_files_column_navigation_menu(self, column, point):
        """Guaranteed navigation-only fallback for an empty Exp/List surface.

        The owning column, never the selected item/Remote visibility, chooses
        the navigation action. No filesystem or JSON mutation is possible.
        """
        if column not in ('exp', 'list'):
            return False
        menu = self._create_files_context_menu(self)
        self._show_launch_json_context_popup(menu, point, column=column)
        return True


    def _commit_page_action(self, action, **kwargs):
        """One approved Studio Page changeset, shared by root and Page menus."""
        try:
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            result = commit_page_operation(CONFIG, root, action, **kwargs)
            if result is None:
                return True
            self.reload(force=True)
            self.info_notice({'add': 'Pageを追加しました。',
                              'update': 'Pageを簡易編集しました。',
                              'delete': 'Pageの登録を解除しました。'}[action])
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Page操作失敗: ' + str(exc))
            return False

    def launch_page_add_action(self):
        name, ok = self.ask_launch_text('Pageを追加', 'Page名:')
        return self._commit_page_action('add', title=name) if ok else False

    def launch_page_simple_edit_action(self, page_id):
        page = next((p for p in self.pages if p.get('page_id') == page_id), None)
        if not page:
            self.error('Page簡易編集失敗: Pageが見つかりません。')
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle('Pageの簡易編集')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('Pageアイコン', dialog))
        combo = FRBHybridComboBox(dialog, launcher=self)
        from page_presentation import PAGE_ICONS
        current = str(page.get('icon_key') or 'なし')
        for key in dict.fromkeys((current, *PAGE_ICONS)):
            combo.addItem(key, key)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        layout.addWidget(combo)
        layout.addWidget(QLabel('Page名', dialog))
        title = QLineEdit(str(page.get('title') or ''), dialog)
        title.setStyleSheet(SIMPLE_EDIT_FIELD_QSS)
        layout.addWidget(title)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('保存')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('キャンセル')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.setMinimumWidth(380)
        if not self.run_launch_button_dialog(dialog, buttons, title):
            return False
        return self._commit_page_action('update', page_id=page_id,
                                        title=title.text(), icon_key=combo.currentData())

    def launch_page_unregister_action(self, page_id):
        try:
            plan = page_operation_plan(CONFIG, 'delete', page_id=page_id)
            if plan is None:
                return True
            page = next(p for p in self.pages if p.get('page_id') == page_id)
        except (RegistrationError, OSError, ValueError, StopIteration) as exc:
            self.error('Page登録解除失敗: ' + str(exc))
            return False
        from html import escape as escape_html
        answer = self.ask_remote_confirmation(
            'Pageの登録解除',
            f'<p>Page「<b>{escape_html(str(page.get("title") or page_id))}</b>」を'
            '設定JSONから登録解除しますか？</p>'
            '<p>実ファイル・実フォルダーには影響しません。</p>',
            yes_text='登録解除', no_text='キャンセル', rich_text=True)
        if answer != QMessageBox.StandardButton.Yes:
            return False
        return self._commit_page_action('delete', page_id=page_id)

    def _add_page_creation_menu_action(self, menu):
        """Page creation belongs solely to the Files Exp title header.

        Never attach this action to a Page row, category or blank root.
        """
        page_add = menu.addAction('Pageを追加...')
        page_add.setIcon(context_action_icon('new_category'))
        page_add.setIconVisibleInMenu(True)
        page_add.triggered.connect(
            lambda checked=False: QTimer.singleShot(0, self.launch_page_add_action))
        return page_add

    def show_launch_root_registration_menu(self, point):
        """Files Exp's empty ROOT is not a physical folder or a virtual leaf."""
        menu = self._create_files_context_menu(self)
        try:
            page_id, parent_id = self._files_exp_root_registration_target()
        except RegistrationError as exc:
            self.error('Launchメニュー登録失敗: ' + str(exc))
            return
        self._add_registration_menu_actions(
            menu, page_id, parent_id, allow_file=False, allow_category=False)
        self._add_launch_copy_actions(menu, page_id, parent_id, allow_source=False)
        self._show_launch_json_context_popup(menu, point, column='exp')

    def handle_launch_drop(self, identity, mime):
        """Accept external files/folders/HTTP URLs only for a known JSON folder.

        A blank Files Exp root accepts directories only, under the actual
        System/Files anchor (never the System Page itself).
        List's blank/tonton area resolves to the *current* category instead.
        """
        entries = mime_sources(mime)
        if not entries:
            return False
        try:
            sources = normalize_sources(entries)
            if identity is None:  # Exp root blank
                if any(s['kind'] != 'directory' for s in sources):
                    raise RegistrationError('ルートには既存フォルダーだけを登録できます。')
                page_id, parent_id = self._files_exp_root_registration_target()
            else:
                target = virtual_studio_target(identity, self.pages, self.authored_items)
                if not target:
                    raise RegistrationError('動的項目または登録されていない項目には追加できません。')
                page_id = target['page_id']
                parent_id = target.get('item_id', '')
                # An authored Page root is a valid JSON registration parent for
                # files and URLs as well as folders. Files Exp ROOT (identity=None)
                # remains directory-only, as enforced separately above.
                eligible_parent({'pages': self.pages, 'items': self.authored_items},
                                page_id, parent_id)
            if not page_id:
                return False
            return self._registration_commit(page_id, parent_id, records_for_sources(sources))
        except (RegistrationError, ValueError, OSError) as exc:
            self.error('ドラッグ＆ドロップ登録失敗: ' + str(exc))
            return False

    def launch_page_reorder_drop(self, mime, placement, *, sender=None):
        """Sort Files Exp Page roots using approved Studio Change Core only."""
        if (not self.launch_json_move_sender_valid(sender) or
                not mime.hasFormat(PAGE_MOVE_MIME)):
            return False
        page_id = decode_page_source(mime.data(PAGE_MOVE_MIME))
        if not page_id or not isinstance(placement, dict):
            return False
        options = self.expanded_options or {}
        try:
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            result = commit_page_reorder(
                CONFIG, root, page_id, placement,
                system_page_id=str(options.get('page_id') or 'system'),
                bookmarks_item_id=str(options.get('bookmarks_item_id') or
                                      '__browser_bookmarks_root'))
            if result is not None:
                self.reload(force=True)
                self.footer.setText('Exp Pageの表示順を保存しました')
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Exp Pageの順序変更失敗: ' + str(exc))
            return False

    def launch_sort_eligible(self, key):
        if not key or key in self._launch_copy_protected():
            return False
        try:
            owner = eligible_parent({'pages': self.pages, 'items': self.authored_items}, *key)
            return owner.get('launch_source') not in ('installed_apps', 'browser_bookmarks')
        except RegistrationError:
            return False

    def launch_sort_node(self, key):
        if not self.launch_sort_eligible(key):
            return None
        node = virtual_lookup_node(self.pages, self.authored_items, *key,
                                   (self.data or {}).get('items', ()))
        return node if launch_sort_scope(node) == key else None

    def launch_sort_mode(self, node):
        return self.launch_sort.mode(launch_sort_scope(node))

    def launch_sort_children(self, node):
        return self.launch_sort.children(node)

    def _launch_sort_filtered(self, key):
        view = getattr(self, 'expanded_view', None)
        return bool(view is not None and
                    launch_sort_scope(getattr(view, '_virtual_directory_node', None)) == key
                    and view.middle_search.text().strip())

    def _refresh_launch_sort_views(self, key):
        # Reuse each Exp's state-preserving rebuild, not a new navigation or
        # a JSON reload. Sorting alone must never write the config document.
        view = getattr(self, 'expanded_view', None)
        if view is not None and getattr(view, '_embedded_files_exp_roots_ready', False):
            view.reload_embedded_files_exp_roots(preserve_state=True, align_location=False)
            view.embedded_files_exp.finish_restoring_tree_scroll()
        panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
        if panel is not None:
            panel._save_tree_state()
            panel.set_roots(self._remote_files_first_column_rows(), self.expander().expand)
            panel.restore_previous_tree_state()
            panel.finish_restoring_tree_scroll()
        if view is not None and launch_sort_scope(getattr(view, '_virtual_directory_node', None)) == key:
            view._refresh_sorted_launch_list()

    def set_launch_sort(self, key, mode):
        if self.launch_sort_node(key) is None or not self.launch_sort.set(key, mode):
            return False
        self._refresh_launch_sort_views(key)
        return True

    def toggle_launch_sort(self, key, column):
        mode = self.launch_sort.toggle(key, column)
        return self.set_launch_sort(key, mode) if mode is not None else False

    def save_launch_sort(self, key):
        if self._launch_sort_filtered(key) or not self.launch_sort.mode(key):
            return False
        node = self.launch_sort_node(key)
        if node is None:
            return False
        try:
            ids = [child['item_id'] for child in self.launch_sort.children(node)]
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            expected_mtime = self.mtime
            protected = self._launch_copy_protected()
            result = processing_display(FilesOperationProgress).run_background(
                lambda: commit_sorted_order(CONFIG, root, key, ids,
                    expected_mtime=expected_mtime, excluded_id=protected[0][1],
                    protected=protected), MESSAGE, verb='Launchメニュー表示順保存', parent=self)
            # Only a successful commit (or verified no-op) exits Sort mode.
            self.launch_sort.set(key, None)
            if result is not None:
                self.reload(force=True)
            else:
                self._refresh_launch_sort_views(key)
            self.info_notice('Launchメニューの表示順を保存しました。')
            return True
        except (RegistrationError, OSError, ValueError, RuntimeError) as exc:
            self.error('Launchメニュー表示順保存失敗: ' + str(exc))
            return False

    def _add_launch_sort_actions(self, menu, key):
        if not self.launch_sort_eligible(key):
            return
        current = self.launch_sort.mode(key)
        menu.addSeparator()
        # Native QAction submenu: the existing terminal-menu / wheel
        # controller handles navigation and closes the whole selection on a leaf.
        # Keep save and reset directly accessible from the parent menu.
        sort_menu = menu.addMenu('ソート')
        sort_menu.setIcon(context_action_icon('sort_desc' if (current or '').endswith('desc') else 'sort_asc'))
        for column in (0, 1, 2):
            mode = self.launch_sort.toggle(key, column)
            action = sort_menu.addAction(LAUNCH_SORT_MODES[mode])
            action.setIcon(context_action_icon('sort_desc' if mode.endswith('desc') else 'sort_asc'))
            action.triggered.connect(lambda checked=False, m=mode: self.set_launch_sort(key, m))
        save = menu.addAction('現在の順序を保存')
        save.setIcon(context_action_icon('save_order'))
        save.setEnabled(bool(current) and not self._launch_sort_filtered(key))
        save.triggered.connect(lambda checked=False: self.save_launch_sort(key))
        reset = menu.addAction('ソート解除')
        reset.setIcon(context_action_icon('refresh_directory'))
        reset.setEnabled(bool(current))
        reset.triggered.connect(lambda checked=False: self.set_launch_sort(key, None))

    def show_launch_sort_context(self, key, point, *, column):
        if not self.launch_sort_eligible(key):
            return False
        menu = self._create_files_context_menu(self)
        self._add_launch_sort_actions(menu, key)
        self._show_launch_json_context_popup(menu, point, column=column)
        return True

    def launch_json_move_source(self, node):
        """Resolve drag origin by authored JSON ID; never by filesystem path."""
        if (not isinstance(node, dict) or node.get('runtime_catalog') or
                node.get('source') != 'launch_json' or
                node.get('kind') == 'page'):
            return None
        target = virtual_studio_target(node, self.pages, self.authored_items)
        if not target or target.get('kind') != 'item':
            return None
        options = self.expanded_options or {}
        guarded = (str(options.get('page_id') or 'system'),
                   str(options.get('files_item_id') or 'folders'))
        identity = (target['page_id'], target['item_id'])
        row = self._launch_copy_row(*identity)
        if row is not None and self.launch_sort.mode((identity[0], row.get('parent_item_id') or '')):
            return None
        return identity if identity != guarded else None

    def launch_json_move_sender_valid(self, widget):
        """Reject a crafted external MIME: only our List or Files Exp can move."""
        view = getattr(self, 'expanded_view', None)
        panels = (getattr(view, 'embedded_files_exp', None),
                  getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None))
        return bool(widget is not None and (
            widget is getattr(getattr(view, 'middle', None), 'tree', None)
            or any(widget is getattr(panel, 'tree', None) for panel in panels
                   if panel is not None)))

    def launch_json_move_drop(self, mime, placement, *, sender=None):
        """No confirmation, never filesystem move; Studio is the sole writer."""
        if (not self.launch_json_move_sender_valid(sender) or
                not mime.hasFormat(MOVE_MIME)):
            return False
        source = decode_source(mime.data(MOVE_MIME))
        if not source or not isinstance(placement, dict):
            return False
        if self.launch_sort.mode((placement.get('group_id'), placement.get('parent_id') or '')):
            return False
        # Dragging onto oneself is a harmless gesture, not a cycle error or
        # an unnecessary rewrite of the user's configuration.
        if ((placement.get('position') in ('before', 'after') and
             placement.get('anchor_id') == source[1]) or
            (placement.get('position') == 'end' and
             placement.get('parent_id') == source[1])):
            return True
        node = {'source': 'launch_json', 'page_id': source[0],
                'item_id': source[1],
                'node_id': f'item:{source[0]}:{source[1]}'}
        if self.launch_json_move_source(node) != source:
            return False
        options = self.expanded_options or {}
        protected = ((str(options.get('page_id') or 'system'),
                      str(options.get('files_item_id') or 'folders')),)
        try:
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            plan = prepare_move(CONFIG, root, source[0], source[1], placement,
                                protected=protected)
            if plan is None:
                return True
            commit_move(plan)
            self.reload(force=True)
            self.footer.setText('表示順・移動先を保存しました')
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー移動失敗: ' + str(exc))
            return False

    def launch_simple_edit_action(self, page_id, item_id):
        """Edit only icon/title/description; all mutation belongs to Studio Core."""
        options = self.expanded_options or {}
        protected = ((str(options.get('page_id') or 'system'),
                      str(options.get('files_item_id') or 'folders')),)
        try:
            if (page_id, item_id) in protected:
                raise RegistrationError('Files Expの内部管理ルートは簡易編集できません。')
            row, base_sha = read_item_for_edit(CONFIG, page_id, item_id)
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー簡易編集失敗: ' + str(exc))
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle('Launchメニューの簡易編集')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('アイコン・タイトル・説明だけを編集します。パスは変更しません。', dialog))
        layout.addWidget(QLabel('アイコン', dialog))
        # FRB WAN Hybrid belongs to the combo object itself; the dialog only
        # provides the data, never a per-dialog wheel adapter.
        icon_box = FRBHybridComboBox(dialog, launcher=self)
        current_icon = str(row.get('icon_key') or '')
        # Display the same vocabulary and QIcons used by the main Launch tree.
        choices = list(dict.fromkeys([current_icon, *FOLDER_ICON_COLORS, *STUDIO_EMOJI_ICONS]))
        for key in choices:
            if not key:
                icon_box.addItem('未設定（現在のまま）', '')
                continue
            icon_box.addItem(icon(key), f'{studio_icon_emoji(key) or ""} {key}'.strip(), key)
        icon_box.setCurrentIndex(max(0, icon_box.findData(current_icon)))
        layout.addWidget(icon_box)
        layout.addWidget(QLabel('タイトル', dialog))
        title_editor = QLineEdit(str(row.get('title') or ''), dialog)
        # Same QSS contract for the title (line edit) and the description
        # (plain-text scroll area), independent of global widget defaults.
        title_editor.setObjectName('launchSimpleTitle')
        title_editor.setStyleSheet(SIMPLE_EDIT_FIELD_QSS)
        layout.addWidget(title_editor)
        layout.addWidget(QLabel('説明', dialog))
        description_editor = QPlainTextEdit(dialog)
        description_editor.setObjectName('launchSimpleDescription')
        description_editor.setPlainText(str(row.get('description') or ''))
        description_editor.setStyleSheet(SIMPLE_EDIT_FIELD_QSS)
        description_editor.setFixedHeight(90)
        layout.addWidget(description_editor)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('保存')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('キャンセル')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.setMinimumWidth(410)
        accepted = self.run_launch_button_dialog(dialog, buttons, title_editor)
        if not accepted:
            return False
        new_title = title_editor.text().strip()
        if not new_title:
            self.error('タイトルを入力してください。')
            return False
        changed = {'icon_key': icon_box.currentData(), 'title': new_title,
                   'description': description_editor.toPlainText()}
        changes = [{'path': name, 'value': value} for name, value in changed.items()
                   if row.get(name, '') != value]
        if not changes:
            return True
        try:
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            plan = prepare_update(CONFIG, root, page_id, item_id, changes,
                                  base_sha256=base_sha, protected=protected)
            commit_update(plan)
            self.reload(force=True)
            self.info_notice('Launchメニューを簡易編集しました。')
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー簡易編集失敗: ' + str(exc))
            return False

    def launch_unregister_action(self, page_id, item_id):
        return self.launch_unregister_many_action([(page_id, item_id)])

    def launch_unregister_many_action(self, identities):
        """One confirmation for the selected, canonical JSON items only."""
        try:
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            options = self.expanded_options or {}
            protected = ((str(options.get('page_id') or 'system'),
                          str(options.get('files_item_id') or 'folders')),)
            plan = prepare_delete_many(CONFIG, root, identities, protected=protected)
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー登録解除失敗: ' + str(exc))
            return False
        from html import escape as escape_html
        label = escape_html(plan['title'])
        kind = ('カテゴリーフォルダー' if plan['item_kind'] == 'category'
                else '登録フォルダー' if plan['item_kind'] == 'directory'
                else 'メニューアイテム')
        if plan['selected_count'] > 1:
            shown = ''.join(f'<li>{escape_html(t)}</li>' for t in plan['titles'][:8])
            if plan['selected_count'] > 8:
                shown += f'<li>ほか{plan["selected_count"]-8}件</li>'
            intro = (f'<p>以下の{plan["selected_count"]}件のメニュー登録を'
                     'まとめて解除しますか？</p><ul>' + shown + '</ul>')
        else:
            intro = (f'<p>以下のメニューアイテムを登録解除しますか？</p>'
                     f'<p><b>{label}</b><br>'
                     f'<small>種類：{escape_html(kind)} / Page：'
                     f'{escape_html(plan["page_id"])}</small></p>')
        warning = ''
        if plan['descendants']:
            warning = (
                '<p><font color="#c62828"><b>'
                '⚠ 配下にも設定JSONの登録があります。すべてまとめて解除します。<br>'
                f'フォルダー：{plan["folders"]}件　'
                f'末端メニューアイテム：{plan["leaves"]}件'
                '</b></font></p>')
        message = (intro + warning +
                   f'<p>解除対象：合計{plan["deleted"]}件（重複なし）</p>' +
                   '<p>Windows上の実ファイル・フォルダーは削除されません。</p>')
        answer = self.ask_remote_confirmation(
            'Launchメニューの登録解除', message, yes_text='登録解除',
            no_text='キャンセル', rich_text=True, warning=bool(plan['descendants']))
        if answer != QMessageBox.StandardButton.Yes:
            return False
        try:
            result = commit_delete(plan)
            self.reload(force=True)
            self.info_notice(f"Launchメニューの登録を{result['summary']['deleted']}件解除しました。")
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニュー登録解除失敗: ' + str(exc))
            return False

    def _selected_launch_json_items(self, clicked, *, strict=False):
        """Resolve List selection to authored identities; strict copy refuses mixed rows."""
        identity = virtual_item_identity(clicked) if clicked else None
        if not identity or not identity.get('item_id'):
            return []
        view = getattr(self, 'expanded_view', None)
        if view is None or getattr(view, '_virtual_directory_node', None) is None:
            return [(identity['page_id'], identity['item_id'])]
        selected = []
        tree = view.middle.tree
        items = sorted(tree.selectedItems(), key=tree.indexOfTopLevelItem)
        current = (identity['page_id'], identity['item_id'])
        # A blank/List-background menu represents its containing category,
        # not a stale selection inside that category.
        if strict and not any(virtual_item_identity((view.row_data(item) or {}).get('_launch_virtual_node')) == identity
                              for item in items):
            return [current]
        for item in items:
            row = view.row_data(item) or {}
            node = row.get('_launch_virtual_node')
            target = virtual_studio_target(node, self.pages, self.authored_items)
            if not target or target.get('kind') != 'item':
                return [] if strict else [(identity['page_id'], identity['item_id'])]
            pair = (target['page_id'], target['item_id'])
            if pair not in selected:
                selected.append(pair)
        current = (identity['page_id'], identity['item_id'])
        return selected if current in selected and len(selected) > 1 else [current]

    def _launch_copy_protected(self):
        options = self.expanded_options or {}
        return ((str(options.get('page_id') or 'system'),
                 str(options.get('files_item_id') or 'folders')),)

    def _launch_copy_row(self, page_id, item_id):
        return next((r for r in self.authored_items
                     if r.get('page_id') == page_id and r.get('item_id') == item_id
                     and r.get('enabled', True)), None)

    def _launch_copy_snapshot(self):
        # The OS clipboard token is only valid for our own captured snapshot.
        # No untrusted external JSON is ever interpreted as an action definition.
        mime = QApplication.clipboard().mimeData()
        token = getattr(self, '_launch_copy_token', None)
        if token and mime is not None and mime.hasFormat(COPY_MIME):
            if bytes(mime.data(COPY_MIME)) == token:
                return getattr(self, '_launch_copy_rows', None)
        return None

    def launch_copy_action(self, page_id, item_id, *, identities=None):
        try:
            targets = [(page_id, item_id)] if identities is None else identities
            rows = read_copy_many(CONFIG, targets, protected=self._launch_copy_protected())
            import uuid
            token = uuid.uuid4().hex.encode('ascii')
            mime = QMimeData()
            mime.setData(COPY_MIME, token)
            self._launch_copy_token, self._launch_copy_rows = token, rows
            QApplication.clipboard().setMimeData(mime)
            self.footer.setText(f'Launch登録情報を{len(rows)}件コピーしました。')
            return True
        except (RegistrationError, OSError, ValueError) as exc:
            self.error('Launchメニューコピー失敗: ' + str(exc))
            return False

    def _launch_copy_destination(self, page_id, item_id=''):
        if not item_id:
            return page_id, ''
        row = self._launch_copy_row(page_id, item_id)
        if row is None:
            return None
        return page_id, (item_id if row.get('item_kind') == 'category'
                         else row.get('parent_item_id') or '')

    def launch_paste_action(self, page_id, parent_id, *, duplicate_id=None, duplicate_targets=None):
        try:
            protected = self._launch_copy_protected()
            duplicating = duplicate_targets is not None or duplicate_id is not None
            if duplicating:
                targets = duplicate_targets if duplicate_targets is not None else [(page_id, duplicate_id)]
                rows = read_copy_many(CONFIG, targets, protected=protected)
                destination = common_parent(rows)
                if destination is None:
                    raise RegistrationError('複製は同じ親階層の項目を選択してください。')
                page_id, parent_id = destination
            else:
                rows = self._launch_copy_snapshot()
            if not rows:
                return False
            root = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            verb = 'Launchメニュー複製' if duplicating else 'Launchメニュー貼り付け'
            result = processing_display(FilesOperationProgress).run_background(
                lambda: commit_copy(CONFIG, root, rows, page_id, parent_id, protected=protected),
                MESSAGE, verb=verb, parent=self)
            self.reload(force=True)
            self.info_notice(f"{verb}：{result['summary']['added']}件追加しました。")
            return True
        except (RegistrationError, OSError, ValueError, RuntimeError) as exc:
            self.error('Launchメニュー貼り付け・複製失敗: ' + str(exc))
            return False

    def _launch_batch_destination(self, page_id, item_id, identities):
        if identities is None or len(identities) == 1:
            return self._launch_copy_destination(page_id, item_id)
        # Multi-selection has no unique clicked category. Paste into the
        # common parent (same as blank List); never choose an arbitrary child.
        rows = [self._launch_copy_row(pg, iid) for pg, iid in identities]
        if not rows or any(r is None for r in rows):
            return None
        parents = {(r['page_id'], r.get('parent_item_id') or '') for r in rows}
        return next(iter(parents)) if len(parents) == 1 else None

    def _add_launch_copy_actions(self, menu, page_id, item_id='', *, allow_source=True,
                                 allow_paste=True, identities=None):
        targets = tuple([(page_id, item_id)] if identities is None else identities)
        rows = [self._launch_copy_row(pg, iid) for pg, iid in targets]
        protected = self._launch_copy_protected()
        can_copy = bool(allow_source and targets and all(
            r and r.get('launch_source') != 'browser_bookmarks' and pair not in protected
            for pair, r in zip(targets, rows)))
        destination = self._launch_batch_destination(page_id, item_id, identities)
        snapshot = self._launch_copy_snapshot()
        can_paste = bool(allow_paste and destination and snapshot and not any(
            (r.get('page_id'), r.get('item_id')) == destination for r in snapshot))
        if can_paste and destination in protected:
            can_paste = all(r.get('item_kind') == 'directory' for r in snapshot_roots(snapshot))
        can_duplicate = can_copy and (len(targets) == 1 or destination is not None)
        suffix = f'（{len(targets)}件）' if len(targets) > 1 else ''
        menu.addSeparator()
        for title, icon_key, enabled, callback in (
            ('コピー' + suffix, 'copy', can_copy,
             lambda: self.launch_copy_action(page_id, item_id, identities=targets)),
            ('貼り付け', 'paste', can_paste, lambda: self.launch_paste_action(*destination)),
            ('複製' + suffix, 'copy', can_duplicate,
             lambda: self.launch_paste_action(page_id, '', duplicate_targets=targets)),
        ):
            action = menu.addAction(title)
            action.setIcon(context_action_icon(icon_key))
            action.setIconVisibleInMenu(True)
            action.setEnabled(enabled)
            action.triggered.connect(lambda checked=False, fn=callback: fn())

    def launch_json_clipboard_shortcut(self, key, page_id, item_id='', *, allow_source=True,
                                       identities=None):
        if key == Qt.Key.Key_C and allow_source and item_id:
            targets = tuple([(page_id, item_id)] if identities is None else identities)
            if targets and not any(pair in self._launch_copy_protected() for pair in targets):
                processing_display().run(lambda: self.launch_copy_action(page_id, item_id, identities=targets))
            return True
        if key == Qt.Key.Key_V:
            dest = self._launch_batch_destination(page_id, item_id, identities)
            if dest and self._launch_copy_snapshot():
                self.launch_paste_action(*dest)
            return True  # Never treat an authored virtual folder as a filesystem path.
        return False

    def _add_registered_filesystem_open_action(self, menu, row):
        """Reuse the physical context-menu definition and its action dispatcher.

        The row remains Studio-owned; only this read-only OS navigation verb
        is exposed, never filesystem rename/delete/cut for a JSON registration.
        """
        from context_menu_resolver import registered_filesystem_target
        target = registered_filesystem_target(row, lambda value: self.expander().expand(value))
        if target is None:
            return
        kind, path = target
        action_id = 'open_parent_folder' if kind == 'file' else 'open_explorer'
        try:
            definitions = load_context_menus(CONTEXT_MENU_OPTIONS)[kind]
        except (OSError, ValueError, KeyError):
            return
        definition = next((d for d in definitions if d.get('action_id') == action_id), None)
        if definition is None:
            return  # Respect the same enabled/disabled menu JSON as real Files.
        menu.addSeparator()
        action = menu.addAction(definition['title'])
        action.setIcon(context_action_icon(action_id))
        action.setIconVisibleInMenu(True)
        action.triggered.connect(lambda checked=False, a=action_id, p=path, k=kind:
                                 self.perform_filesystem_context_action(a, p, k))

    def show_virtual_launch_context(self, identity, point, *, list_context=False,
                                    return_menu=False):
        """Offer Studio Properties for authored virtual Page/item identities.

        These nodes are JSON projections, NOT real filesystem folders. Only
        authoritative, currently enabled Studio-owned records may open the
        editor. Dynamic bookmark/app entries remain reference-only.
        """
        from launch_virtual_tree import virtual_item_identity
        if not isinstance(identity, dict) or identity.get('source') != 'launch_json':
            return
        item_id = str(identity.get('item_id') or '')
        target = virtual_studio_target(identity, self.pages, self.authored_items)
        menu = self._create_files_context_menu(self)
        menu.addSection('Launch JSON（Studio管理）' if target else 'Launch JSON（参照専用）')
        if list_context:
            # Virtual Launch folders have no physical path. Use the same
            # global Treasure action as Ctrl+Menu, not a fake folder target.
            treasure = menu.addAction('宝箱から探索')
            treasure.setIcon(context_action_icon('treasure_explore'))
            treasure.triggered.connect(
                lambda checked=False: QTimer.singleShot(0, lambda: self.execute_launch_action('treasure_explore')))
            menu.addSeparator()
        selected_unregister = self._selected_launch_json_items(identity) if target and target['kind'] == 'item' else []
        if target is not None:
            target_row = next((r for r in self.authored_items
                               if r.get('item_id') == target.get('item_id')
                               and r.get('page_id') == target.get('page_id')), None)
            is_category = target['kind'] == 'page' or (
                target_row is not None and target_row.get('item_kind') == 'category')
            if is_category:
                self._add_registration_menu_actions(
                    menu, target['page_id'], target.get('item_id', ''),
                    allow_file=True)  # Page root files appear in List, never Exp.
                menu.addSeparator()
            if target['kind'] == 'page':
                simple_page = menu.addAction('簡易編集...')
                simple_page.setIcon(context_action_icon('rename'))
                simple_page.triggered.connect(
                    lambda checked=False, pg=target['page_id']:
                    QTimer.singleShot(0, lambda: self.launch_page_simple_edit_action(pg)))
            if target['kind'] == 'item':
                simple = menu.addAction('簡易編集...')
                simple.setEnabled(len(selected_unregister) <= 1)
                simple.setIcon(context_action_icon('rename'))
                simple.triggered.connect(
                    lambda checked=False, pg=target['page_id'], iid=target['item_id']:
                    QTimer.singleShot(0, lambda: self.launch_simple_edit_action(pg, iid)))
            properties_action = menu.addAction('詳細編集...')
            # A single-item Studio editor cannot represent a selection.
            # Keep it visible for discoverability, but refuse batch execution.
            properties_action.setEnabled(len(selected_unregister) <= 1)
            properties_action.setIcon(context_action_icon('properties'))
            if target['kind'] == 'page':
                properties_action.triggered.connect(
                    lambda checked=False, pid=target['page_id']:
                    QTimer.singleShot(0, lambda: self.launch_configuration_studio(
                        page_properties=True, page_id=pid)))
            else:
                properties_action.triggered.connect(
                    lambda checked=False, iid=target['item_id']:
                    QTimer.singleShot(0, lambda: self.launch_configuration_studio(
                        item_id=iid)))
        if target is not None:
            identities = (self._selected_launch_json_items(identity, strict=True)
                          if list_context and target['kind'] == 'item' else None)
            self._add_launch_copy_actions(menu, target['page_id'], target.get('item_id', ''),
                                          identities=identities)
            if target_row is not None and (identities is None or len(identities) == 1):
                self._add_registered_filesystem_open_action(menu, target_row)
            view = getattr(self, 'expanded_view', None)
            if list_context:
                sort_key = (launch_sort_scope(getattr(view, '_virtual_directory_node', None))
                            if not getattr(view, '_main_search_active', False) else None)
            else:
                sort_key = (target['page_id'], target.get('item_id') or '') if is_category else None
            self._add_launch_sort_actions(menu, sort_key)
        reference = menu.addAction('JSON参照IDをコピー')
        reference.setIcon(context_action_icon('copy'))
        reference.setEnabled(bool(item_id) and len(selected_unregister) <= 1)
        def copy_identity(checked=False):
            if item_id:
                import json
                QApplication.clipboard().setText(json.dumps(
                    virtual_item_identity(identity), ensure_ascii=False))
        reference.triggered.connect(copy_identity)
        if target is not None and target['kind'] == 'page' and target['page_id'] != 'system':
            menu.addSeparator()
            page_unregister = menu.addAction('登録解除...')
            page_unregister.setIcon(context_action_icon('delete'))
            page_unregister.triggered.connect(
                lambda checked=False, pg=target['page_id']:
                QTimer.singleShot(0, lambda: self.launch_page_unregister_action(pg)))
        if target is not None and target['kind'] == 'item':
            menu.addSeparator()
            if (target['page_id'], target['item_id']) != (
                    str((self.expanded_options or {}).get('page_id') or 'system'),
                    str((self.expanded_options or {}).get('files_item_id') or 'folders')):
                unreg = menu.addAction(
                    f'登録解除（{len(selected_unregister)}件）...'
                    if len(selected_unregister) > 1 else '登録解除...')
                unreg.setIcon(context_action_icon('delete'))
                unreg.triggered.connect(
                    lambda checked=False, targets=tuple(selected_unregister):
                    QTimer.singleShot(0, lambda: self.launch_unregister_many_action(targets)))
        if return_menu:
            return menu  # Existing native actions become the / child column.
        self._show_launch_json_context_popup(
            menu, point, column='list' if list_context else 'exp')

    def _show_launch_json_context_popup(self, menu, point, *, column):
        """Display authored JSON menus with the same non-modal lifecycle as Files.

        Hybrid ぐりぐり menus are Qt.Tool windows, not Qt.Popup windows.
        With QMenu.exec() the native popup-dismiss contract is unreliable:
        a chosen action can leave an orphaned Tool menu on screen.
        Keep one tracked popup, explicitly close it after a leaf action,
        and destroy the completed menu only after it has hidden.
        """
        previous = getattr(self, '_launch_context_menu', None)
        if previous is not None and previous is not menu:
            try:
                previous.close()
            except RuntimeError:  # Qt already destroyed the older menu.
                pass
        self._wire_hybrid_context_menu(menu, column=column)
        self._launch_context_menu = menu
        menu.aboutToHide.connect(lambda m=menu: self._forget_launch_context_menu(m))
        # The wheel controller closes first and schedules QAction.trigger()
        # on the next event tick. Deleting the menu immediately on hide would
        # also destroy that pending QAction. Defer disposal beyond the tick.
        menu.aboutToHide.connect(
            lambda m=menu: QTimer.singleShot(250, m.deleteLater))
        menu.popup(point)

    def remote_exp_right_to_list(self):
        """Exp → List: explicitly commit Exp and hand off the controller.

        Works in both the floating 1.5-column experiment and the ordinary
        Remote placement (embedded or separate Files Exp). Wheel only previews
        a candidate; → commits its folder to the breadcrumb.
        """
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return False
        panel = self._current_remote_files_exp()
        if panel is None:
            return False
        virtual = getattr(panel, 'remote_current_virtual_node', lambda: None)()
        if virtual is not None:
            # → hands off from virtual Exp to virtual Files List, exactly
            # like a physical directory; no filesystem path is invented.
            if not self.navigate_virtual_launch_folder(virtual):
                return False
            restore = getattr(view, 'restore_middle_first_row_after_folder_operation', None)
            if callable(restore):
                restore()
            self.remote_focus_area('directory')
            return True
        # The explicit RIGHT command wins over a pending wheel debounce.
        timer = getattr(panel, '_selection_timer', None)
        if timer is not None:
            timer.stop()
        directory = panel.remote_current_folder_path()
        if directory:
            # Wheel preview may have already shown this exact folder in List.
            # RIGHT then hands over control without a second costly refresh.
            import os
            current_folder = getattr(view, 'current_directory', lambda: None)()
            already_open = bool(current_folder and
                os.path.normcase(os.path.normpath(str(current_folder))) ==
                os.path.normcase(os.path.normpath(str(directory))))
            changed = already_open or self.navigate_files_exp_folder(directory)
        else:
            # PCは実フォルダーパスを持たない仮想ルート。
            changed = (panel._is_pc_index(panel.tree.currentIndex())
                       and self.navigate_files_exp_pc())
        if not changed:
            return False
        restore = getattr(view, 'restore_middle_first_row_after_folder_operation', None)
        if callable(restore):
            restore()
        self.remote_focus_area('directory')
        return True

    def remote_list_left_to_exp(self):
        """List → Exp: first/empty row hands control back to breadcrumb Exp.

        The identical boundary rule applies to all Remote placements. Keep
        the List cursor/breadcrumb intact and select the matching Exp row.
        """
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return False
        panel = self._current_remote_files_exp()
        if panel is None:
            return False
        tree = view.middle.tree
        first = next((item for i in range(tree.topLevelItemCount())
                      if (item := tree.topLevelItem(i)) is not None
                      and view.row_data(item) is not None), None)
        # No items == already at the List's left boundary. A zero-row
        # folder must not trap the Remote in Files List.
        if first is not None and tree.currentItem() is not first:
            return False
        origin = getattr(view, '_filesystem_entry_origin', None)
        directory = view.current_directory()
        if not getattr(self, 'exp_auto_expand', True):
            aligned = view.align_files_exp_with_location(panel, expand=False)
        elif origin is not None and directory:
            aligned = panel.remote_select_mounted_directory(
                origin['node'], origin['entry_path'], directory)
        elif getattr(view, '_direct_entry_root', None) and directory:
            panel.ensure_direct_root(view._direct_entry_root)
            aligned = panel.sync_current_directory(directory, prefer_direct=True)
        elif getattr(view, '_registered_root_origin', None) and directory:
            aligned = panel.sync_current_directory(
                directory, preferred_root_id=view._registered_root_origin['root_id'])
        else:
            virtual_folder = getattr(view, '_virtual_directory_node', None)
            if virtual_folder is not None:
                aligned = panel.remote_select_virtual_node(virtual_folder)
            elif directory:
                aligned = panel.sync_current_directory(directory)
            else:
                # パンくずが「PC」の場合は、枝を閉じずにPC行だけを選択する。
                aligned = panel.remote_select_pc_root()
        if not aligned:
            return False
        self.remote_focus_area('files_exp')
        tree = getattr(panel, 'tree', None)
        if tree is not None:
            tree.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    def auto_shuriken_scroll_files_list_target(self):
        """Actual Files List only; independent of Remote visibility/target.

        This is deliberately stricter than a generic QScrollBar lookup:
        no modal, OS context menu, editing, hidden window or other workspace.
        """
        if not self.isVisible() or self.isMinimized():
            return None
        menu_wheel = getattr(self, '_remote_context_wheel', None)
        if (getattr(self, '_remote_text_dialog', None) is not None
                or getattr(self, '_remote_confirmation', None) is not None
                or (menu_wheel is not None and menu_wheel.active
                    and menu_wheel.root.isVisible())
                or QApplication.activePopupWidget() is not None):
            return None
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return None
        tree = view.middle.tree
        if (not tree.isVisible() or not tree.topLevelItemCount()
                or tree.state() == QAbstractItemView.State.EditingState):
            return None
        return tree if tree.verticalScrollBar() is not None else None

    def shuriken_wheel_list_input(self, steps, *, source='list'):
        """Interpret fast repeated Files List wheel as entry to existing shuriken.

        Return True if the wheel event belongs to a running/new flight;
        otherwise leave it untouched for the original hybrid/cursor path.
        """
        shuriken_trace = globals().get('shuriken_trace', lambda *a, **kw: None)
        shuriken_bar_state = globals().get('shuriken_bar_state', lambda *a, **kw: {})
        if not steps or not AUTO_SHURIKEN_ENABLED:
            shuriken_trace('input_skip', reason='zero_or_disabled', source=source, steps=steps)
            return False
        target = self.auto_shuriken_scroll_files_list_target()
        if target is None:
            view = getattr(self, 'expanded_view', None)
            shuriken_trace('input_no_target', source=source, steps=steps,
                           launch_visible=self.isVisible(), minimized=self.isMinimized(),
                           view_visible=view.isVisible() if view is not None else None,
                           workspace=getattr(view, '_workspace_mode', None))
            self._shuriken_wheel_gate.reset()
            return False
        remote = self.remote_window
        pad = getattr(remote, 'scroll_pad', None) if remote is not None else None
        shuriken_trace('input_target', source=source, steps=steps,
                       pointer_warp=getattr(self, 'pointer_warp_enabled', None),
                       flight_active=bool(pad is not None and pad._flight is not None),
                       **shuriken_bar_state(target.verticalScrollBar(),
                                           row_count=(target.topLevelItemCount() if hasattr(target, 'topLevelItemCount') else None)))
        if pad is not None and pad._flight is not None:
            # Flight owns the entire physical event, including any later
            # invalidation. Never leak brake steps to logical row navigation.
            for _ in range(min(abs(int(steps)), 5)):
                if pad._flight is not None:
                    pad.wheel_while_flying('UP' if steps > 0 else 'DOWN')
            shuriken_trace('input_flight_wheel', source=source, steps=steps)
            return True
        direction = self._shuriken_wheel_gate.feed(steps, source=source)
        if not direction:
            return False
        shuriken_trace('input_gate_fired', source=source, steps=steps, direction=direction)
        remote = self.ensure_remote_window()  # Hidden Remote is fine: no button required.
        pad = remote.scroll_pad
        started = bool(pad.start_from_wheel(direction, source=source))
        shuriken_trace('input_start_return', source=source, started=started,
                       direction=direction)
        return started

    def shuriken_keyboard_list_key(self, key, event, pane):
        """4 Page taps launch the same shuriken engine as the physical wheel.

        While flying, Up/Down are wheel notches (travel=accelerate,
        opposite=brake); Page keys cannot trigger folder traversal. Escape
        deliberately lands on the visible row. All changes are List-only.
        """
        view = self.expanded_view
        tree = pane.tree
        gate = getattr(self, '_shuriken_keyboard_gate', None)
        if gate is None:
            return False  # Defensive for early construction/test adapters.
        context = (id(tree), view.current_directory(),
                   id(getattr(view, '_virtual_directory_node', None)))
        page_up = key == Qt.Key.Key_PageUp
        page_down = key == Qt.Key.Key_PageDown
        if not (page_up or page_down):
            gate.reset()  # Consecutive Page presses only.
        remote = getattr(self, 'remote_window', None)
        pad = getattr(remote, 'scroll_pad', None) if remote is not None else None
        if pad is not None and pad._flight is not None:
            if pad._flight_target is not tree:
                return False
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                return bool(pad.wheel_while_flying(
                    'UP' if key == Qt.Key.Key_Up else 'DOWN'))
            if key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                return True  # Do not page/ascend during a flight.
            if key in (Qt.Key.Key_Escape, Qt.Key.Key_Space):
                # Space is a deliberate keyboard landing, exactly like Esc.
                # Outside an active List flight, normal Space behavior stays intact.
                pad._settle()
                return True
            return False
        if not (page_up or page_down):
            return False
        if self.auto_shuriken_scroll_files_list_target() is not tree:
            gate.reset()
            return False
        # Preserve the existing single PageUp at the FIRST row -> parent.
        # If a burst began further down, suppress parent navigation when Qt
        # reaches the first row *mid-gesture* (even before the fourth press).
        first = next((tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                      if view.row_data(tree.topLevelItem(i)) is not None), None)
        at_first = first is not None and tree.currentItem() is first
        pending = gate.pending(context=context)
        if page_up and at_first and not pending:
            gate.reset()
            return False
        direction = 1 if page_up else -1
        fired = gate.feed(direction, context=context,
                          auto_repeat=bool(getattr(event, 'isAutoRepeat', lambda: False)()))
        if fired:
            remote = self.ensure_remote_window()  # Hidden Remote is supported.
            started = bool(remote.scroll_pad.start_from_wheel(fired, source='keyboard'))
            shuriken_trace('keyboard_page_launch', direction=fired, started=started)
            # Even at the edge, the fourth press must not become an accidental
            # folder hop; the unchanged scrollbar simply has no flight room.
            return True
        if page_up and at_first:
            return True  # A continuing burst never goes up a folder.
        return False  # Normal Qt PageUp/PageDown until press #4.

    def stop_auto_shuriken_on_list_click(self):
        """Clicking a file brakes the automatic flight BEFORE Qt activates it."""
        # A click also ends an unfinished 4-tap gesture; the next Page press
        # must start its own clean sequence in the newly selected context.
        gate = getattr(self, '_shuriken_keyboard_gate', None)
        if gate is not None:
            gate.reset()
        remote = self.remote_window
        pad = getattr(remote, 'scroll_pad', None) if remote is not None else None
        if (pad is not None and getattr(pad, '_auto_wheel_flight', False)
                and pad._flight is not None):
            pad._settle()
            return True
        return False

    def remote_scroll_files_list_target(self):
        """Return current Files List tree only while scroll animation is safe.

        The Remote captures this exact widget when released and rechecks it
        for every animation frame. No target hopping or modal side effects.
        """
        if not self.isVisible() or self.isMinimized():
            return None
        menu_wheel = getattr(self, '_remote_context_wheel', None)
        if (getattr(self, '_remote_text_dialog', None) is not None
                or getattr(self, '_remote_confirmation', None) is not None
                or (menu_wheel is not None and menu_wheel.active
                    and menu_wheel.root.isVisible())):
            return None
        view = self.expanded_view
        if (not view.isVisible() or view._workspace_mode != 'files'
                or getattr(self, '_remote_area', None) != 'directory'):
            return None
        tree = view.middle.tree
        if (not tree.isVisible()
                or tree.state() == QAbstractItemView.State.EditingState):
            return None
        return tree if tree.verticalScrollBar() is not None else None

    def remote_scroll_files_list(self, pixels):
        """Scroll the Files List viewport without moving its selected item.

        Unlike the WheelPad's UP/DOWN, this is a viewport scroll only. A
        non-activating Remote may safely scroll Qt's existing scrollbar; it
        never synthesizes mouse-wheel/keyboard events or changes the target.
        Other workspaces/dialogs do not receive scroll commands in this trial.
        """
        if not self.isVisible() or self.isMinimized():
            return
        menu_wheel = getattr(self, '_remote_context_wheel', None)
        if (getattr(self, '_remote_text_dialog', None) is not None
                or getattr(self, '_remote_confirmation', None) is not None
                or (menu_wheel is not None and menu_wheel.active
                    and menu_wheel.root.isVisible())):
            return
        view = self.expanded_view
        if not view.isVisible() or view._workspace_mode != 'files':
            return
        tree = view.middle.tree
        remote = getattr(self, 'remote_window', None)
        pad = getattr(remote, 'scroll_pad', None) if remote is not None else None
        is_auto = (pad is not None and getattr(pad, '_auto_wheel_flight', False)
                   and getattr(pad, '_flight_target', None) is tree
                   and self.auto_shuriken_scroll_files_list_target() is tree)
        if (getattr(self, '_remote_area', None) != 'directory' and not is_auto):
            return
        if (not tree.isVisible()
                or tree.state() == QAbstractItemView.State.EditingState):
            return
        bar = tree.verticalScrollBar()
        if bar is None or not pixels:
            return
        bar.setValue(max(bar.minimum(), min(bar.maximum(), bar.value() + int(pixels))))

    def remote_scroll_files_list_settle(self, stopped_tree):
        """Hand off the stopped viewport to the next ぐりぐり current row.

        Called once on a completed flight or deliberate long-press stop. The
        Qt selection model's NoUpdate keeps all selected filesystem entries
        unchanged (notably any pending Git-commit target). This is NOT a
        click or a file-selection event.
        """
        if (stopped_tree is not self.remote_scroll_files_list_target()
                and stopped_tree is not self.auto_shuriken_scroll_files_list_target()):
            return
        view = self.expanded_view
        if getattr(stopped_tree, 'deliberate_blank_selection', False):
            return
        handed_off = handoff_current_at_scroll_stop(
            stopped_tree, view.row_data,
            QItemSelectionModel.SelectionFlag.NoUpdate)
        # With system-pointer movement OFF, the mouse stays at a fixed screen
        # coordinate while the shuriken moves the List underneath it.  The
        # landing just explicitly made the edge row current; keep that row as
        # the next wheel-follow anchor. Otherwise wheel_middle_at_edge would
        # start over from the row beneath the stationary mouse (typically 5-6
        # rows above the end), making the current seem to loop backwards.
        if handed_off is not None and not self.pointer_warp_enabled:
            viewport = stopped_tree.viewport()
            cursor = QCursor.pos()
            if viewport.rect().contains(viewport.mapFromGlobal(cursor)):
                view._middle_vdi_anchor_pos = cursor

    def shuriken_items(self, hand_index=1):
        """Use authored Launch JSON; one hand_index identifies one Remote button."""
        return configured_entries({'items': self.authored_items}, hand_index)

    def execute_shuriken_item(self, item_id):
        """Reuse the original Launch runner or existing file-context action.

        Never guess a filesystem target. A Git commit requires exactly one
        explicitly selected existing file in Files List and retains its usual
        message-editor and confirmation dialogs.
        """
        if not self.isVisible() or self.isMinimized():
            return
        active = {row.item_id for row in self.shuriken_items(1)}
        if item_id not in active:
            return
        row = next((r for r in self.authored_items if r.get('item_id') == item_id), None)
        if row is None:
            return
        context_action = str(row.get('shuriken_context_action_id') or '')
        if context_action:
            if context_action != 'git_commit_from_zip':
                self.error('未対応の手裏剣コンテキスト操作です: ' + context_action)
                return
            view = self.expanded_view
            if (not view.isVisible() or view._workspace_mode != 'files'):
                self.error('ファイル名でGitコミット：Files Listでファイルを1件選択してください')
                return
            paths = list(view.middle_selected_paths())
            if len(paths) != 1 or not Path(paths[0]).is_file():
                self.error('ファイル名でGitコミット：ファイルを1件だけ選択してください')
                return
            self.perform_filesystem_context_action(context_action, paths[0], 'file')
        elif row.get('launch_actions'):
            self.execute(row)

    def remote_command(self, command):
        """Direct Qt widget/model commands, NEVER SendKeys or QKeyEvent injection."""
        # The central ぐりぐり also emits semantic UP/DOWN/CLICK. While a
        # first-hand confirmation is visible those commands belong solely to
        # its Cancel/OK gate. They must NEVER reach the Files Exp current.
        hand = getattr(getattr(self, 'remote_window', None), 'shuriken_button', None)
        if (getattr(hand, '_pending_confirmation', None) is not None
                and not command.startswith('SHURIKEN_ITEM:')):
            hand.confirmation_remote_command(command)
            return
        # Wheel/arrow/menu actions cancel a pending Exp pad click. In
        # particular the native DOUBLE_CLICK must never run the first CLICK.
        if command.startswith('SHURIKEN_ITEM:'):
            # A flick can finish over a stale transient menu. Selection IDs
            # are validated against current DataJSON before any side effect.
            QTimer.singleShot(0, lambda item_id=command.split(':', 1)[1]:
                              self.execute_shuriken_item(item_id))
            return
        pending_exp_click = getattr(self, '_remote_exp_click_timer', None)
        if pending_exp_click is not None and command != 'CLICK':
            pending_exp_click.stop()
        text_dialog = getattr(self, '_remote_text_dialog', None)
        if text_dialog is not None:
            text_dialog.remote_command(command)
            return
        # Files List's Remote-opened context menu owns the wheel/pad while
        # visible. Its own QAction is the cursor; never navigate the List below.
        # A confirmed question owns the wheel even when it was opened from
        # a Files List right-click menu; a stale QMenu must never steal it.
        confirmation = getattr(self, '_remote_confirmation', None)
        if confirmation is not None:
            confirmation.remote_command(command)
            return
        menu_wheel = getattr(self, '_remote_context_wheel', None)
        if menu_wheel is not None and menu_wheel.command(command):
            return
        if command == 'CLOSE':
            self.hide_remote()
            return
        if command == 'REMOTE_KANA_TOGGLE':
            self.toggle_remote_kana()
            return
        if not self.isVisible() or self.isMinimized():
            self.hide_remote()
            return
        if command == 'SEARCH_RESULT_DOUBLE_CLICK':
            self.remote_search_result_double_click()
            return
        if command == 'MORE_MENU':
            self.update_remote_more_menu()
            self.remote_window.show_more_menu()
            return
        if command == 'REMOTE_SETTINGS':
            # Wait until the Remote QMenu has closed before opening the
            # Launcher settings menu, avoiding Qt popup-to-popup races.
            QTimer.singleShot(0, lambda: self.open_theme_menu_at(self.remote_window.more_button))
            return
        if command == 'REMOTE_CATEGORY_ADD':
            # Reuse the search + QAction after the popup is dismissed, so
            # the native text-input dialog can take focus normally.
            QTimer.singleShot(0, self.history_category_action.trigger)
            return
        if command == 'REMOTE_NEW_WEB_TAB':
            view = self.expanded_view
            if view.isVisible() and view.web_view_active():
                view.web_view.add_tab(self.webview_settings.get(
                    'new_tab_url', 'https://www.google.com/'))
            return
        if command in ('REMOTE_TARGET_EXP', 'REMOTE_TARGET_LIST'):
            view = self.expanded_view
            if not view.isVisible():
                return
            target = 'files_exp' if command == 'REMOTE_TARGET_EXP' else 'directory'
            if view._workspace_mode != 'files':
                # A Remote Files-target click also returns from Browser.
                # Keep the breadcrumb, tree expansion and List selection;
                # the workspace callback must not reset the Files cursor.
                self._remote_preserve_files_selection = True
                try:
                    view.show_files_view()
                finally:
                    self._remote_preserve_files_selection = False
            # Selecting the controller is not a folder navigation/row commit.
            # All Remote placements use the one authoritative operating target.
            setter = getattr(self, 'set_files_operating_target', None)
            if callable(setter):
                setter(target)
            else:  # Lightweight legacy/test-double compatibility.
                self.remote_focus_area(target)
            return
        if command in ('WORKSPACE_FILES', 'WORKSPACE_BROWSER'):
            view = self.expanded_view
            if not view.isVisible():
                return
            if command == 'WORKSPACE_FILES':
                # Workspace switch != HOME: retain the breadcrumb, Files Exp
                # expanded/selected rows, and the Files column-2 current item.
                # Suppress the generic Browser->Files focus handler, which can
                # otherwise select a root row or implicitly select a file.
                self._remote_preserve_files_selection = True
                try:
                    view.show_files_view()
                finally:
                    self._remote_preserve_files_selection = False
                # Restore the previous Files target without changing the
                # breadcrumb or forcing a List item selection.
                setter = getattr(self, 'set_files_operating_target', None)
                if callable(setter):
                    setter(getattr(self, '_files_operating_target', 'directory'))
                else:  # Legacy launcher/test-double fallback.
                    changed = self._remote_area != 'directory'
                    self._remote_area = 'directory'
                    if changed and self.remote_window is not None:
                        self.remote_window.set_area('directory')
                    for name, pane in (('files', view.left), ('directory', view.middle)):
                        tree = pane.tree
                        tree.remote_highlight_mode = True
                        tree.remote_logical_active = name == 'directory'
                        inactive = name != 'directory'
                        if tree.property('remoteInactive') != inactive:
                            tree.setProperty('remoteInactive', inactive)
                            tree.style().unpolish(tree)
                            tree.style().polish(tree)
                        tree.viewport().update()
            elif getattr(self, 'webview_settings', {}).get('mode', 'embedded') == 'external':
                self.info_notice('内部ブラウザーは無効です。右クリックからブックマークを開けます。')
            elif view.switch_workspace('browser'):
                if self.files_root_hidden_mode:
                    # Explicitly preserve hidden Bookmarks on Remote Browser.
                    # Unlike legacy mode, do not call show_browser_bookmarks().
                    view.set_browser_bookmarks_visible(False, persist=False)
                    self.remote_focus_area(self._current_web_body_area())
                else:
                    # The original Bookmark focus rule remains the default.
                    if not view.browser_bookmarks_visible:
                        view.show_browser_bookmarks()
                    self.remote_focus_area('bookmarks')
            return
        if command == 'REMOTE_FAVORITE_SAVE':
            # Exactly the same QToolButton as the breadcrumb heart.
            view = self.expanded_view
            if (view.isVisible() and getattr(view, '_workspace_mode', 'files') == 'files'
                    and view.current_directory() and view.favorite_save.isEnabled()):
                view.favorite_save.click()
            return
        if command == 'REMOTE_URL_FAVORITE_SAVE':
            # Reuse Browser's live address-bar heart. It owns URL validation,
            # duplicate handling, JSON persistence, and enabled state.
            view = self.expanded_view
            if view.isVisible() and view.web_view_active():
                web = view.web_view
                if web is not None and web.favorite_save.isEnabled() and web.current_url_for_favorite():
                    web.favorite_save.click()
            return
        if command == 'CONTEXT_MENU':
            self.remote_context_menu()
            return
        if command == 'REMOTE_CURRENT_FOLDER_MENU':
            self.show_remote_current_folder_menu()
            return
        if command == 'REMOTE_FILES_FIRST_COLUMN_MENU':
            self.show_remote_files_first_column_menu()
            return
        if command == 'REMOTE_BROWSER_BOOKMARK_MENU':
            self.show_remote_browser_bookmark_menu()
            return
        if command == 'BACKGROUND_CONTEXT_MENU':
            # Same action builder as a right-click on Files column 2 blank
            # space.  Use the actual pointer position beside Remote; neither
            # the selected file nor the logical current column is changed.
            view = self.expanded_view
            if view.isVisible() and view.current_directory():
                self.show_expanded_background_paste_menu(QCursor.pos())
            return
        if command == 'REMOTE_FOLDER_DESELECT':
            # This blank band is a List-only control, NOT a target switch.
            if getattr(self, '_files_operating_target', None) != 'directory':
                return
            view = self.expanded_view
            if view.isVisible() and view._workspace_mode == 'files':
                tree = view.middle.tree
                tree.deliberate_blank_selection = True
                tree.clearSelection()
                tree.viewport().update()
                self.remote_focus_area('directory')
            return
        if command == 'FOLDER_UP':
            if self.expanded_view.isVisible():
                self.expanded_view.go_up()
                self.remote_focus_area('directory')
            return
        if command not in ('CLICK', 'DOUBLE_CLICK'):
            self._remote_mouse_last_click = None
            self._remote_mouse_menu_click = None
        expanded = self.expanded_view.isVisible()
        web_active = expanded and getattr(self.expanded_view, 'web_view_active', lambda: False)()
        browser_mode = expanded and web_active and str(self._remote_area or '').startswith(('web_', 'bookmarks'))
        area = self._remote_area or starting_area(
            self._last_focus_area, expanded=expanded, web=web_active,
            web_tab_count=self._web_tab_count(),
            bookmarks_visible=self.expanded_view.browser_bookmarks_visible)
        if command == 'SEARCH_HISTORY':
            if (getattr(self, '_remote_popup_area', None) == 'search_history'
                    and self.history_popup.isVisible()):
                # First click opens the history. A subsequent click on the SAME
                # Remote button confirms the selected row, just like ENTER.
                # Category rows only expand/collapse; no selection is a no-op.
                self.remote_history_command('ENTER')
                return
            self.show_history_popup()
            if self.history_popup.isVisible():
                self._remote_popup_area = 'search_history'
            self.remote_window.set_area(self._remote_popup_area or area)
            return
        if command == 'FOLDER_HISTORY':
            view = self.expanded_view
            if not view.isVisible():
                self.remote_window.set_area('directory')
                return
            # The same Remote button serves Files breadcrumb favorites and
            # Browser address-bar URL favorites; no second remote button.
            if browser_mode:
                web = getattr(view, 'web_view', None)
                if web is None or not view.web_view_active():
                    return  # External browser mode has no embedded address bar.
                if (self._remote_popup_area == 'browser_history'
                        and web.favorite_popup.isVisible()):
                    self.remote_history_command('ENTER')
                    return
                if self._remote_popup_area == 'folder_history':
                    view.hide_favorite_popup()
                elif self._remote_popup_area == 'search_history':
                    self.hide_history_popup()
                self._remote_popup_area = None
                web.toggle_url_favorites()
                if web.favorite_popup.isVisible():
                    self._remote_popup_area = 'browser_history'
                self.remote_window.set_area(self._remote_popup_area or area)
                return
            if (self._remote_popup_area == 'folder_history'
                    and view.favorite_popup.isVisible()):
                self.remote_history_command('ENTER')
                return
            if self._remote_popup_area == 'browser_history' and view.web_view is not None:
                view.web_view.hide_url_favorites()
            self._remote_popup_area = None
            view.toggle_directory_favorites()
            if view.favorite_popup.isVisible():
                self._remote_popup_area = 'folder_history'
            self.remote_window.set_area(self._remote_popup_area or area)
            return
        if command == 'HOME':
            if getattr(self, '_remote_popup_area', None) == 'search_history':
                self.hide_history_popup()
            elif getattr(self, '_remote_popup_area', None) == 'folder_history':
                self.expanded_view.hide_favorite_popup()
            elif getattr(self, '_remote_popup_area', None) == 'browser_history':
                web = getattr(self.expanded_view, 'web_view', None)
                if web is not None:
                    web.hide_url_favorites()
            self._remote_popup_area = None
            self.navigate_home()
            # navigate_home already chooses Exp and synchronizes its cursor;
            # do not immediately overwrite that operating target with List.
            return
        if command == 'SEARCH':
            self.hide_remote()
            # A non-activating Tool can disappear without giving the launcher
            # native foreground status. This is a direct user click: repair the
            # normal-window Z-order before handing control to the IME editor.
            self.raise_()
            if not self.dismiss_on_outside_click:
                windows.raise_normal_window(int(self.winId()))
            self.activateWindow()
            self.focus_search()
            QTimer.singleShot(0, self.focus_search)
            return
        if command in ('TAB', 'BACKTAB') and self.files_root_hidden_mode:
            return  # No column-switch commands in the experimental mode.
        if command in ('TAB', 'BACKTAB'):
            if getattr(self, '_remote_popup_area', None) == 'search_history':
                self.hide_history_popup()
            elif getattr(self, '_remote_popup_area', None) == 'folder_history':
                self.expanded_view.hide_favorite_popup()
            elif getattr(self, '_remote_popup_area', None) == 'browser_history':
                web = getattr(self.expanded_view, 'web_view', None)
                if web is not None:
                    web.hide_url_favorites()
            self._remote_popup_area = None
            # Only the Remote uses this small ring. Keyboard TAB is untouched.
            from remote_navigation import remote_tab_target
            target = remote_tab_target(
                area, expanded=expanded, web=browser_mode,
                backward=(command == 'BACKTAB'))
            if browser_mode and not self.expanded_view.browser_bookmarks_visible:
                self.expanded_view.show_browser_bookmarks()
            self.remote_focus_area(target)
            return
        if command in ('CLICK', 'DOUBLE_CLICK'):
            self.remote_mouse_click(double=command == 'DOUBLE_CLICK')
            return
        if command not in ('UP', 'DOWN', 'LEFT', 'RIGHT', 'ENTER'):
            return
        if getattr(self, '_remote_popup_area', None) and self.remote_history_command(command):
            return
        # A nested cascade is visually in front of the main results. Route
        # the wheel/click to that column before considering the background.
        dispatch_cascade = getattr(self, 'remote_cascade_command', None)
        remote_page = getattr(self, '_remote_page_menu', None)
        try:
            remote_page_visible = remote_page is not None and remote_page.isVisible()
        except RuntimeError:
            # Deleted native CascadeMenu must not block subsequent pad clicks.
            self._on_remote_page_menu_destroyed(id(remote_page))
            remote_page_visible = False
        if (remote_page_visible or not (web_active and str(area).startswith('web_body'))):
            if dispatch_cascade is not None and dispatch_cascade(command):
                return
        if (expanded and not browser_mode and area == 'files_exp'):
            panel = self._current_remote_files_exp()
            if panel is not None:
                if command == 'RIGHT':
                    # Explicit Exp → List handoff still switches the controller.
                    if self.remote_exp_right_to_list():
                        return
                else:
                    # remote_focus_area stops stale previews: call it BEFORE
                    # remote_step so the last wheel notch can arm its timer.
                    self.remote_focus_area('files_exp')
                    if command in ('UP', 'DOWN'):
                        panel.remote_step(-1 if command == 'UP' else 1)
                    elif command == 'LEFT':
                        panel.remote_branch(-1)
                    elif command == 'ENTER':
                        panel.remote_activate_current()
                    return
                self.remote_focus_area('files_exp')
            return
        if (self.files_root_hidden_mode and expanded and not browser_mode
                and area != 'directory'):
            area = 'directory'
            self.remote_focus_area(area)
        step = (-1 if command in ('UP', 'LEFT') else 1)
        if web_active and str(area).startswith('web_body'):
            browser = self.expanded_view.web_view
            if command in ('UP', 'DOWN'):
                browser.scroll_page(step)
            elif command == 'LEFT':
                browser.go_back()
            elif command == 'RIGHT':
                browser.go_forward()
            elif command == 'ENTER':
                browser.focus_page()
            return
        if area in ('workspace_files', 'workspace_browser'):
            if command in ('RIGHT', 'ENTER'):
                mode = 'files' if area == 'workspace_files' else 'browser'
                self.expanded_view.switch_workspace(mode)
            return
        if area == 'search':
            if command == 'ENTER':
                self.hide_remote()
                self.focus_search()
            elif command in ('UP', 'DOWN'):
                self.remote_focus_area('directory' if expanded else 'list')
                self.remote_command(command)
            return
        if area == 'breadcrumb':
            view = self.expanded_view
            if command in ('UP', 'DOWN'):
                view.preview_directory_favorite_steps(step)
            elif command in ('ENTER', 'RIGHT'):
                view.address_bar._submit()
            return
        if area == 'pages':
            if command in ('LEFT', 'RIGHT', 'UP', 'DOWN') and self.tabs.count():
                index = max(0, min(self.tabs.count() - 1,
                                   self.tabs.currentIndex() + step))
                self.tabs.setCurrentIndex(index)
            elif command == 'ENTER':
                self.remote_focus_area('roots' if expanded else 'list')
            return
        if not expanded:
            tree = self.list
            if command in ('UP', 'DOWN'):
                move_tree_selection(tree, step)
                tree.setFocus(Qt.FocusReason.OtherFocusReason)
            elif command == 'LEFT':
                self.go_back()
            elif command in ('RIGHT', 'ENTER'):
                item = tree.currentItem()
                if item is not None:
                    row = item.data(0, Qt.ItemDataRole.UserRole)
                    if row is not None:
                        self.activate(row)
            return
        view = self.expanded_view
        if area == 'roots':
            if not view.root_buttons:
                return
            # The Remote has a logical selection even when Windows focus is
            # elsewhere. It must be authoritative for wheel/arrow/activation.
            current = next((i for i, row in enumerate(view.root_rows)
                            if row.get('item_id') == self._last_root_id), 0)
            if command in ('UP', 'DOWN', 'LEFT', 'RIGHT'):
                current = root_step(current, step, len(view.root_buttons))
                view.focus_root(index=current)
                self._last_root_id = view.root_rows[current].get('item_id')
            else:
                view.root_action(view.root_rows[current], view.root_buttons[current])
            return
        pane = {'files': view.left, 'directory': view.middle,
                'bookmarks': view.right}.get(area)
        if pane is None:
            return
        tree = pane.tree
        if area == 'directory':
            view.ensure_middle_current_selection()
        if command in ('UP', 'DOWN'):
            item = move_tree_selection(tree, step)
            if item is not None and pane is view.left:
                view.choose_files(item, 0)
            return
        if command == 'LEFT':
            if pane is view.middle:
                # The first List row (or 0 items) is the shared Exp boundary.
                if self.remote_list_left_to_exp():
                    return
                target = view.navigate_left_from_middle()
                if target == 'files':
                    self.remote_focus_area('directory' if self.files_root_hidden_mode else 'files')
            elif pane is view.right:
                self.remote_focus_area('workspace_browser')
            # Files first column is already the leftmost folder column.
            return
        item = tree.currentItem()
        if item is None:
            return
        row = view.row_data(item)
        if row is None:
            return
        if command == 'ENTER':
            view.enter_row(pane, item)
            return
        if command == 'RIGHT':
            folder = row.get('item_kind') in ('category', 'directory')
            action = row_right_action(area, folder)
            if action == 'enter_directory_panel':
                view.choose_files(item, 0)
                self.remote_focus_area('directory')
            elif action == 'descend':
                view.navigate_middle(row)
            elif action == 'cascade':
                view.open_cascade(row, tree, item)
            else:
                self.activate(row)

    def minimize_launcher(self):
        """Native minimization; tray/global hotkey can restore this window."""
        if self.dismiss_on_outside_click:
            return  # Legacy mode has no minimize command.
        getattr(self, 'hide_remote', lambda: None)()
        self.hide_history_popup()
        self.expanded_view.hide_favorite_popup()
        if self.menu:
            self.menu.close()
        self._minimize_restore_maximized = self.isMaximized()
        self.showMinimized()

    def set_folder_open_mode(self, mode):
        self.folder_open_mode = read_folder_open_mode(mode)
        self.settings.setValue('folder_open_mode', self.folder_open_mode)
        self.settings.sync()
        self.footer.setText(
            'Files第2列のフォルダーはダブルクリックで開きます。第1列・ブックマークはシングルクリックです。'
            if is_double_click_folder(self.folder_open_mode)
            else 'フォルダーのシングルクリック移動を有効にしました。')

    def set_pointer_warp_enabled(self, enabled):
        """Only an explicit menu selection enables movement of the OS pointer."""
        self.set_vdi_no_cursor_warp(not bool(enabled))

    def set_vdi_no_cursor_warp(self, enabled):
        """Keep the legacy inverse setting key for existing installations."""
        self.vdi_no_cursor_warp = bool(enabled)
        self.pointer_warp_enabled = not self.vdi_no_cursor_warp
        self.settings.setValue('vdi_no_cursor_warp', self.vdi_no_cursor_warp)
        self.settings.sync()
        for warp_enabled, action in getattr(self, 'pointer_warp_mode_actions', {}).items():
            action.setChecked(self.pointer_warp_enabled == warp_enabled)
        if self.pointer_warp_enabled:
            self.close_pointer_warp_notice()
        view = getattr(self, 'expanded_view', None)
        if view is not None:
            view.cancel_bookmark_pointer_follow()
            view._middle_follow_pending = None
            view._files_follow_pending = None
            view._wheel_root_follow_pending = None
            view._middle_vdi_anchor_pos = None
        self._classic_wheel_follow_pending = None
        self.footer.setText(
            'マウスポインター自動移動OFF。ホイールで選択しEnterで実行できます。'
            if enabled else 'マウスポインター自動移動をONにしました。')

    def maybe_show_pointer_warp_notice(self):
        """Show a clickable startup balloon only while the opt-in setting is OFF."""
        if not should_show_pointer_warp_notice(self.settings, self.pointer_warp_enabled):
            return
        if self._pointer_warp_notice is None:
            self._pointer_warp_notice = PointerWarpNotice(
                self.open_pointer_warp_settings, self.suppress_pointer_warp_notice)
        self._pointer_warp_notice.show_near_taskbar()

    def close_pointer_warp_notice(self):
        notice = getattr(self, '_pointer_warp_notice', None)
        if notice is not None:
            notice.close()

    def suppress_pointer_warp_notice(self):
        self.settings.setValue(NOTICE_DISMISSED_KEY, True)
        self.settings.sync()
        self.close_pointer_warp_notice()

    def open_pointer_warp_settings(self):
        """Open the regular user setting; never turn ON merely by clicking a notice."""
        if not self.isVisible() or self.isMinimized():
            self.summon()
        else:
            self.raise_()
            self.activateWindow()
        self.open_theme_menu()
        self.theme_menu.setActiveAction(self.pointer_warp_menu.menuAction())

    def set_color_theme(self, theme):
        resolved = normalize_theme(theme)
        if resolved != self.color_theme:
            self.color_theme = resolved
            self.settings.setValue('appearance_theme', resolved)
            self.settings.sync()
            self.apply_color_theme()
            existing = getattr(self, '_option_settings_window', None)
            if existing is not None and existing.isVisible():
                existing.set_theme(resolved)
            workspace = getattr(self, '_forger_workspace', None)
            if workspace is not None:
                workspace.set_theme(resolved)
        # Do not leave keyboard navigation on a hidden popup/menu button.
        if self.isVisible():
            self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def style_cascade_menu(self, menu):
        """Style generic cascades; preserve the shared context contract.

        CascadeMenu.popup() calls this again after _wire_hybrid_context_menu().
        Never let that final pass erase a context popup's shared icon/row
        geometry or its optional submenu-arrow styling.
        """
        if getattr(menu, '_frb_context_style', False):
            style_context_menu(menu, self.color_theme)
        elif theme_family(self.color_theme) != 'light':
            menu.setStyleSheet('')  # Drop any prior light QSS after switching dark.
            return
        else:
            menu.setStyleSheet(LIGHT_MENU_QSS)
        tree = getattr(menu, 'scroll_tree', None)
        if tree is not None:
            tree.setStyleSheet(LIGHT_CASCADE_TREE_QSS)
            for bar in (tree.verticalScrollBar(), tree.horizontalScrollBar()):
                bar.setStyleSheet(light_scrollbar_qss('#ffffff'))
        app_tree = getattr(menu, 'tree', None)
        if app_tree is not None:
            app_tree.setObjectName('appCascadeTree')
            app_tree.setStyleSheet(LIGHT_CASCADE_TREE_QSS.replace('cascadeScrollView', 'appCascadeTree'))
            for bar in (app_tree.verticalScrollBar(), app_tree.horizontalScrollBar()):
                bar.setStyleSheet(light_scrollbar_qss('#ffffff'))
        edit = getattr(menu, 'filter_edit', None)
        if edit is not None:
            edit.parentWidget().setStyleSheet(LIGHT_COLUMN_FILTER_QSS)

    def update_history_chevron(self):
        """Search/folder-history glyphs share their shape and alignment."""
        self.history_action.setIcon(combo_chevron_icon(theme_family(self.color_theme), offset_x=-1))

    def apply_color_theme(self):
        """Restyle existing widgets without rebuilding search results or pages."""
        light = theme_family(self.color_theme) == 'light'
        colors = theme_palette(self.color_theme)
        self.setStyleSheet(LIGHT_MAIN_QSS if light else self._dark_main_qss)
        self.expanded_view.apply_theme(self.color_theme)
        palette = (('#aac9b6','#e0f1e7','#275943','#cbe7d8') if light
                   else ('#55766c','#314b41','#def1e7','#416559'))
        self.mode_button.setStyleSheet(
            'QPushButton#expandedModeButton { border:1px solid %s; border-radius:11px; '
            'padding:5px 8px; background:%s; color:%s; text-align:center; } '
            'QPushButton#expandedModeButton:hover {background:%s;}' % palette)
        self.mode_button.setIcon(view_mode_icon(
            'classic' if self.view_mode == 'expanded' else 'expanded',
            theme_family(self.color_theme)))
        self.list.set_row_theme(theme_family(self.color_theme))
        self.tabs.setStyleSheet(LIGHT_TABS_QSS if light else PAGE_TABS_QSS)
        self.tabs.set_light_theme(light)
        # Search history uses the Files List's font size and current row
        # density, including when the List is switched to compact mode.
        compact = getattr(self.expanded_view, 'row_density', 'normal') == 'compact'
        self.history_popup.setStyleSheet(history_popup_qss(
            self.color_theme, height=23 if compact else 29,
            vertical_padding=1 if compact else 3, padding=7, font_size=12))
        if getattr(self, 'remote_window', None) is not None:
            self.remote_window.apply_theme(self.color_theme)
        companion = getattr(self, '_remote_kana_companion', None)
        if companion is not None:
            companion.theme_changed()
        self.history_filter.setStyleSheet(
            'QLineEdit#historyFilter { border:1px solid %s; border-radius:6px; '
            'padding:2px 8px; background:%s; color:%s; font-size:13px; }'
            % (('#acc9ba', '#ffffff', '#284338') if light else
               ('#587261', '#1a2927', '#e5ebf3')))
        self.update_history_chevron()
        self.update_header_icons()
        self.update_notice_button.setStyleSheet(
            'QPushButton#headerUpdateNotice {border:0;background:transparent;'
            'padding:0;border-radius:13px;} '
            'QPushButton#headerUpdateNotice:hover {background:%s;}'
            % ('#d8e9dc' if light else '#39554a'))
        self.update_header_tab_width()
        # The global QWidget theme used to paint a pale rectangle behind the
        # brand, despite the titlebar having its own darker green background.
        self.brand_widget.setStyleSheet(
            'QWidget#brandWidget { background:transparent; border:0; } '
            'QLabel#brandIconLabel { background:transparent; border:0; }')
        self.brand_icon_label.setStyleSheet('QLabel#brandIconLabel { background:transparent; border:0; }')
        self.brand_title_label.setStyleSheet('QLabel#brandTitleLabel { background:transparent;color:%s;font-size:18px;font-weight:600;border:0; }'
                                             % ('#20362f' if light else '#eef4ef'))
        header_fill = colors['header']
        subheader_fill = colors['subheader']
        header_line = '#cfddd4' if light else '#455a54'
        # A transparent Qt body can become a *real hole* in the window when
        # Windows reparents the NativeShell HWND as a native child. Paint the
        # body backing explicitly, while retaining the separate outer frame.
        self.main_body.setStyleSheet(
            f'QWidget#mainBody {{ background:{colors["window"]}; border:0; }}')
        self.search_bar.setStyleSheet(
            f'QWidget#searchBar {{ background:{header_fill}; border:0; border-bottom:1px solid {header_line}; }}')
        self.search.setStyleSheet(
            'QLineEdit#mainSearchField { '
            f'background:{colors["search_bg"]};color:{colors["search_fg"]};'
            f'border:1px solid {colors["search_border"]};'
            'border-radius:17px;padding:5px 14px;font-size:15px; } '
            'QLineEdit#mainSearchField[keyboardFocusActive="true"] { '
            f'background:{colors["files_list_active_bg"]};'
            f'border-color:{colors["search_focus"]}; }}')
        self.search_glyph.setStyleSheet(
            'QToolButton#searchGlyph { background:transparent; border:0; padding:0; }')
        self.history_category_button.setStyleSheet(
            'QToolButton#searchHistoryCategoryButton { background:transparent; border:0; '
            'border-radius:7px; padding:0; } '
            f'QToolButton#searchHistoryCategoryButton:hover {{ background:{colors["hover"]}; }}')
        header_hover = '#e4eee8' if light else '#334744'
        header_pressed = '#d7e7df' if light else '#415953'
        frame_border = '#d0dfd7' if light else '#47605a'
        divider = '#c9d8d0' if light else '#4d6660'
        self.theme_button.setStyleSheet(
            f'QPushButton#headerSettingsButton {{ background:transparent; border:0; border-radius:17px; padding:0; }} '
            f'QPushButton#headerSettingsButton:hover {{ background:{header_hover}; }} '
            f'QPushButton#headerSettingsButton:pressed {{ background:{header_pressed}; }}')
        self.page_overflow_button.setStyleSheet(
            f'QPushButton#headerPageOverflow {{ background:{subheader_fill}; '
            f'color:{colors["text"]};border:1px solid {frame_border};'
            f'border-radius:9px;padding:3px 5px;font-size:12px; }} '
            f'QPushButton#headerPageOverflow:hover {{background:{header_hover};}}')
        self.header_divider.setStyleSheet(f'QFrame#headerDivider {{ color:{divider}; background:{divider}; }}')
        common_window_style = (
            f'QPushButton#windowFrameButton, QPushButton#windowCloseButton {{ background:transparent; border:0; border-radius:16px; }} '
            f'QPushButton#windowFrameButton:hover {{ background:{header_hover}; }} '
            f'QPushButton#windowFrameButton:pressed {{ background:{header_pressed}; }} '
            f'QPushButton#windowCloseButton:hover {{ background:#e37d7d; }} '
            f'QPushButton#windowCloseButton:pressed {{ background:#d46565; }}')
        self.minimize_button.setStyleSheet(common_window_style)
        self.maximize_button.setStyleSheet(common_window_style)
        self.close_button.setStyleSheet(common_window_style)
        self.save_history_button.setStyleSheet(
            f'QPushButton#saveHistoryButton {{ background:{"#e6f3eb" if light else "#30493e"}; color:{"#285145" if light else "#e5f1eb"}; '
            f'border:1px solid {"#9fbbaa" if light else "#5c7a70"}; border-radius:9px; padding:3px 10px; font-size:12px; }} '
            f'QPushButton#saveHistoryButton:hover {{ background:{header_hover}; }}')
        self.layout_search_inner_controls()
        # Draw bold-enough, consistently sized Chrome-style outline icons.
        # Native font glyphs (← → ⌂) were too tiny and theme-dependent.
        for button, name in (
                (self.nav_back_button, 'back_arrow'),
                (self.nav_forward_button, 'forward'),
                (self.nav_home_button, 'home')):
            button.setIcon(browser_navigation_icon(name, theme_family(self.color_theme)))
        nav_hover = '#e3f1e9' if light else '#354b50'
        nav_pressed = '#d4e7db' if light else '#496168'
        nav_border = '#cbded2' if light else '#405650'
        # Match Page bar's base color. In particular the *toolbar widget*
        # must not inherit LIGHT_MAIN_QSS's global QWidget background, which
        # showed up as a tinted rectangle around the navigation buttons.
        nav_fill = header_fill
        self.nav_toolbar.setStyleSheet(f'''
            QWidget#navigationToolbar {{ background:transparent; border:0; }}
            QPushButton#navBackButton, QPushButton#navForwardButton,
            QPushButton#navHomeButton {{ background:{nav_fill};
                border:1px solid {nav_border}; border-radius:10px;
                padding:0; margin:0; }}
            QPushButton#navBackButton:hover:!disabled,
            QPushButton#navForwardButton:hover:!disabled,
            QPushButton#navHomeButton:hover:!disabled {{ background:{nav_hover}; }}
            QPushButton#navBackButton:pressed:!disabled,
            QPushButton#navForwardButton:pressed:!disabled,
            QPushButton#navHomeButton:pressed:!disabled {{ background:{nav_pressed}; }}
            QPushButton#navBackButton:disabled,
            QPushButton#navForwardButton:disabled,
            QPushButton#navHomeButton:disabled {{ background:{nav_fill}; color:#9eaea7; }}
        ''')
        self.mode_bar.setStyleSheet(
            f'QWidget#pageBar {{ background:{subheader_fill}; border:0; border-bottom:1px solid {header_line}; }}')
        self.theme_menu.setStyleSheet(LIGHT_MENU_QSS if light else '')
        if hasattr(self, 'tray_menu'):
            self.tray_menu.setStyleSheet(LIGHT_MENU_QSS if light else '')
        QApplication.instance().setStyleSheet(light_scrollbar_qss('#edf5f0') if light
                                              else MAIN_LIST_SCROLLBAR_QSS)
        for view, dark_bg in ((self.list, '#202b29'),
                              (self.history_choices, '#223043')):
            if light:
                light_bg = '#ffffff' if view is self.history_choices else '#f8fbf8'
                for bar in (view.verticalScrollBar(), view.horizontalScrollBar()):
                    bar.setStyleSheet(light_scrollbar_qss(light_bg))
            else:
                apply_scrollbar_theme(view, dark_bg)
        # Data and selected index remain untouched; recolor only description.
        for index in range(self.list.topLevelItemCount()):
            self.list.topLevelItem(index).setForeground(
                1, QColor('#647f71' if light else '#a6b4c7'))
        self.update()

    FRAME_WIDTH = 6
    FRAME_TOP = 8

    def frame_inner_rect(self):
        return QRectF(self.FRAME_WIDTH + .5, self.FRAME_TOP + .5,
                      self.width() - 2 * self.FRAME_WIDTH - 1,
                      self.height() - self.FRAME_TOP - self.FRAME_WIDTH - 1)

    def frame_hit(self, pos):
        return self.rect().contains(pos.toPoint()) and not self.frame_inner_rect().contains(pos)

    @staticmethod
    def saved_dimension(value, default, minimum, maximum):
        try:
            dimension = int(value)
        except (TypeError, ValueError):
            dimension = default
        return max(minimum, min(dimension, maximum))

    def view_size_keys(self):
        # Wide view must never overwrite the user's compact layout dimensions.
        if getattr(self, 'view_mode', 'classic') == 'expanded':
            return 'expanded_window_width', 'expanded_window_height', 1060, 670
        return 'window_width', 'window_height', 390, 440

    def restore_window_height(self):
        bounds = self.screen().availableGeometry()
        _, key, _, default = self.view_size_keys()
        height = self.saved_dimension(self.settings.value(key, default),
                                      default, self.minimumHeight(), bounds.height())
        self.resize(self.width(), height)

    def restore_window_size(self):
        bounds = self.screen().availableGeometry()
        key_w, key_h, default_w, default_h = self.view_size_keys()
        width = self.saved_dimension(self.settings.value(key_w, default_w),
                                     default_w, self.minimumWidth(), bounds.width())
        height = self.saved_dimension(self.settings.value(key_h, default_h),
                                      default_h, self.minimumHeight(), bounds.height())
        # Repair legacy state.ini entries poisoned by the previous behavior:
        # maximizing used to save work-area-sized width AND height. If BOTH
        # dimensions fill the work area, restore this view's sensible default.
        if (width >= bounds.width() - 2 and height >= bounds.height() - 2
                and (default_w < bounds.width() or default_h < bounds.height())):
            width = self.saved_dimension(default_w, default_w,
                                         self.minimumWidth(), bounds.width())
            height = self.saved_dimension(default_h, default_h,
                                          self.minimumHeight(), bounds.height())
        self.resize(width, height)

    def resize_edge(self, pos):
        if not self.rect().contains(pos.toPoint()):
            return None
        # Restore top-edge and both top-corner resize hit zones. Only the
        # 6px perimeter resizes; the remaining title/header area still moves.
        if getattr(self, 'isMaximized', lambda: False)():
            return None
        left = pos.x() < self.FRAME_WIDTH
        right = pos.x() >= self.width() - self.FRAME_WIDTH
        top = pos.y() < self.FRAME_WIDTH
        bottom = pos.y() >= self.height() - self.FRAME_WIDTH
        return '-'.join(edge for hit, edge in ((top, 'top'), (bottom, 'bottom'),
                                                (left, 'left'), (right, 'right')) if hit) or None

    @staticmethod
    def edge_cursor(edge):
        if edge in {'top-left', 'bottom-right'}:
            return Qt.CursorShape.SizeFDiagCursor
        if edge in {'top-right', 'bottom-left'}:
            return Qt.CursorShape.SizeBDiagCursor
        if edge in {'left', 'right'}:
            return Qt.CursorShape.SizeHorCursor
        if edge in {'top', 'bottom'}:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def can_save_normal_window_geometry(self):
        """Never persist maximized dimensions/position as the normal frame."""
        return (not getattr(self, '_maximizing_window', False)
                and not self.isMaximized()
                and not bool(self.windowState() & Qt.WindowState.WindowMaximized))

    def save_window_size(self):
        if not self.can_save_normal_window_geometry():
            return
        key_w, key_h, _, _ = self.view_size_keys()
        self.settings.setValue(key_w, self.width())
        self.settings.setValue(key_h, self.height())
        self.settings.sync()

    def save_window_height(self):
        # Compatibility with existing height-setting callers.
        self.save_window_size()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        gradient = QLinearGradient(0, 0, 0, self.FRAME_TOP)
        top, bottom, outer_line, inner_line, fill, content_line, fine_line, _ = FRAME_COLORS[theme_family(self.color_theme)]
        # Opaque backstop for the narrow content/frame seam. A native WinForms
        # preview must not expose the desktop through an unpainted edge.
        painter.fillRect(self.rect(), QColor(fill))
        gradient.setColorAt(0, QColor(top))
        gradient.setColorAt(1, QColor(bottom))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(outer_line), 1))
        painter.drawRoundedRect(outer, self.CORNER_RADIUS, self.CORNER_RADIUS)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(inner_line), 1))
        painter.drawRoundedRect(outer.adjusted(1, 1, -1, -1), self.CORNER_RADIUS - 1, self.CORNER_RADIUS - 1)
        inner = self.frame_inner_rect()
        painter.setBrush(QColor(fill))
        painter.setPen(QPen(QColor(content_line), 1))
        painter.drawRoundedRect(inner, 3, 3)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(fine_line), 1))
        painter.drawRoundedRect(inner.adjusted(1, 1, -1, -1), 2, 2)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            self.close_cascade_for_main_interaction()
        edge = self.resize_edge(event.position())
        if event.button() == Qt.MouseButton.LeftButton and edge:
            self.hover_timer.stop(); self.pending_menu_item = None
            if self.menu: self.menu.close()
            self._frame_drag = None
            self._size_drag = (edge, event.globalPosition().toPoint(), self.geometry())
            # Chromium needs several frames to resize its backing surface.
            # While dragging a light-theme Browser, show an in-memory frozen
            # webpage preview instead of exposing black right/bottom strips.
            web = getattr(self.expanded_view, 'web_view', None)
            if (self.view_mode == 'expanded'
                    and self.expanded_view.web_view_active()
                    and web is not None):
                web.begin_live_resize()
            event.accept(); return
        if event.button() == Qt.MouseButton.LeftButton and self.frame_hit(event.position()):
            self.hover_timer.stop(); self.pending_menu_item = None
            if self.menu: self.menu.close()
            self._frame_drag = None
            handle = self.windowHandle()
            if not handle or not handle.startSystemMove():
                self._frame_drag = (event.globalPosition().toPoint(), self.pos())
            event.accept(); return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        resize = getattr(self, '_size_drag', None)
        if resize and event.buttons() & Qt.MouseButton.LeftButton:
            edge, origin_pointer, original = resize
            delta = event.globalPosition().toPoint() - origin_pointer
            bounds = self.screen().availableGeometry()
            rect = resize_frame(edge, original.x(), original.y(),
                                original.width(), original.height(), delta.x(), delta.y(),
                                self.minimumWidth(), self.minimumHeight(),
                                bounds.width(), bounds.height())
            self.setGeometry(*rect)
            event.accept(); return
        self.setCursor(self.edge_cursor(self.resize_edge(event.position())))
        drag = getattr(self, '_frame_drag', None)
        if drag and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(drag[1] + event.globalPosition().toPoint() - drag[0])
            event.accept(); return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._frame_drag = None
            if getattr(self, '_size_drag', None):
                self._size_drag = None
                web = getattr(self.expanded_view, 'web_view', None)
                if web is not None:
                    web.end_live_resize()
                self.save_window_size()
                if self.can_save_normal_window_geometry():
                    self.settings.setValue('position', self.pos())
                    self.settings.sync()
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if not getattr(self, '_size_drag', None): self.unsetCursor()
        super().leaveEvent(event)

    def open_header_page_menu(self):
        """Space-saving Page selector for narrow Compact windows only."""
        menu = QMenu(self.page_overflow_button)
        for index in range(self.tabs.count()):
            action = menu.addAction(self.tabs.tabText(index))
            action.setCheckable(True)
            action.setChecked(index == self.tabs.currentIndex())
            action.triggered.connect(
                lambda checked=False, i=index: self.tabs.setCurrentIndex(i))
        install_terminal_menu(menu)
        menu.exec(self.page_overflow_button.mapToGlobal(
            QPoint(0, self.page_overflow_button.height())))

    def update_header_tab_width(self):
        """Keep the main search, Page selection, and controls reachable."""
        width = self.width()
        narrow = width < 780
        self.brand_widget.setVisible(width >= 650)
        # The window still has its close and settings actions at minimum size.
        self.minimize_button.setVisible(
            not self.dismiss_on_outside_click and width >= 720)
        self.maximize_button.setVisible(width >= 720)
        # In expanded Files/Browser view the Page controls are in the
        # workspace strip. Retain the header tabs only for Compact/search.
        # Do not inspect isVisible() here: startup invokes this before
        # the Files/Browser workspace is first shown.  That used to make
        # the legacy header Page controls appear temporarily or persist.
        # Expanded mode owns its Page buttons solely in the workspace strip.
        expanded_workspace = self.view_mode == 'expanded'
        if expanded_workspace:
            self.tabs.hide()
            self.page_overflow_button.hide()
            return
        if narrow:
            self.tabs.hide()
            self.page_overflow_button.show()
            if self.tabs.currentIndex() >= 0:
                self.page_overflow_button.setText(
                    self.tabs.tabText(self.tabs.currentIndex()))
        else:
            self.page_overflow_button.hide()
            self.tabs.show()
            # Qt's native QTabBar scroll arrows handle the remaining width.
            limit = max(130, min(380, width - 750))
            if self.tabs.maximumWidth() != limit:
                self.tabs.setMaximumWidth(limit)

    def update_window_shape(self):
        path=QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),self.CORNER_RADIUS,self.CORNER_RADIUS)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def moveEvent(self, event):
        super().moveEvent(event)
        # Native history Tools no longer inherit their SCREEN position from
        # Launcher; keep their old in-window anchors while dragging Launch.
        if getattr(self, 'history_popup', None) is not None and self.history_popup.isVisible():
            self.position_history_popup()
        expanded = getattr(self, 'expanded_view', None)
        if (expanded is not None and getattr(expanded, 'favorite_popup', None) is not None
                and expanded.favorite_popup.isVisible()):
            expanded.position_directory_favorites()
        # Follow the Launch frame immediately, including the 1.5-column
        # mode where Remote itself is realigned on the next Qt event turn.
        # With kana hidden, Remote retains its original independent placement.
        companion = getattr(self, '_remote_kana_companion', None)
        remote = getattr(self, 'remote_window', None)
        keyboard = getattr(companion, 'window', None) if companion is not None else None
        follow_keyboard = (self.isVisible() and keyboard is not None
                           and keyboard.isVisible())
        delta = event.pos() - event.oldPos()
        if follow_keyboard and not delta.isNull():
            follow = getattr(companion, 'follow_launcher_move', None)
            if callable(follow):
                follow(delta)
        if getattr(self, 'remote_15_mode', False):
            self.queue_remote_15_alignment()
        elif follow_keyboard and remote is not None and remote.isVisible() and not delta.isNull():
            remote.move(remote.pos() + delta)
            # A direct update is necessary on some Windows builds where a
            # programmatic Remote.move does not emit a native MoveEvent.
            reposition = getattr(companion, 'reposition', None)
            if callable(reposition):
                reposition()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, 'remote_15_mode', False):
            self.queue_remote_15_alignment()
        if hasattr(self, 'page_overflow_button') and hasattr(self, 'search_bar'):
            self.update_header_tab_width()
        self.update_window_shape()
        if getattr(self, 'history_popup', None) and self.history_popup.isVisible():
            self.position_history_popup()
        if hasattr(self, 'expanded_view') and self.expanded_view.favorite_popup.isVisible():
            self.expanded_view.position_directory_favorites()
        if (self.isVisible() and hasattr(self, 'settings')
                and self.can_save_normal_window_geometry()):
            key_w, key_h, _, _ = self.view_size_keys()
            self.settings.setValue(key_w, self.width())
            self.settings.setValue(key_h, self.height())

    def showEvent(self, event):
        if self.data is not None:self.reload()
        self.update_window_shape()
        super().showEvent(event)
        # The first Show/Window flag transition may replace the original HWND.
        # RegisterHotKey is bound to an HWND, not a Python Launcher instance.
        if hasattr(self, 'registered_key'):
            QTimer.singleShot(0, self._ensure_launcher_hotkey)
        if getattr(self, 'remote_15_mode', False):
            self.queue_remote_15_alignment(show=True)

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.Type.ActivationChange and self.isActiveWindow()
                and self.data is not None):
            # Studio edits can happen while normal Launch remains visible.
            # Re-stat on return, rather than retaining a stale Page caption.
            QTimer.singleShot(0, self.reload)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, 'maximize_button'):
            self.update_header_icons()

    def row_icon(self, row):
        if row.get('_system_drives_root'):
            # Files Exp's virtual PC uses this exact native computer glyph.
            # Never confuse PC with physical drives (which keep their OS icons).
            return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        source, target = icon_lookup(row)
        # SharePoint/Box/OneDrive placeholders may not pass is_file().  Ask the
        # OS for the association of the extension rather than opening the
        # cloud path.  Cache it once per file type, not once per cloud path.
        key = ('file_type', target) if source == 'type' else (source, target)
        if key not in self.icon_cache:
            if source == 'type':
                # The nonexistent QFileInfo sample can produce a generic glyph
                # for .md, even though Explorer uses the Obsidian association.
                # Ask Windows Shell first; retain Qt fallback on other OSes.
                from windows_file_association_icon import file_type_icon
                type_icon = file_type_icon(target, size=16)
                if type_icon is None or type_icon.isNull():
                    type_icon = self.file_icons.icon(QFileInfo('FRBLaunchTypeSample' + target))
                self.icon_cache[key] = (type_icon if not type_icon.isNull()
                                        else icon('file'))
            elif source == 'path' and (row.get('_icon_file') or row.get('_system_drive')
                                       or Path(target).is_file()):
                self.icon_cache[key] = self.file_icons.icon(QFileInfo(target))
            else:
                self.icon_cache[key] = icon(row.get('icon_key', 'command'))
        return self.icon_cache[key]

    def bookmark_manual_file(self):
        return str(self.settings.value('bookmark_manual_' + self.bookmark_browser, '') or '')

    def update_bookmark_source_action(self):
        # The menu concerns the *selected* browser, not the other browser.
        if hasattr(self, 'bookmark_auto_action'):
            manual = bool(self.bookmark_manual_file())
            self.bookmark_auto_action.setEnabled(manual)
            self.bookmark_auto_action.setToolTip(
                '手動指定したファイルを解除して標準のブックマーク保存先から取得します' if manual
                else '現在、自動取得になっています')

    def pick_bookmark_file(self):
        # Support browser-native Bookmarks JSON and exported HTML.
        path, _ = QFileDialog.getOpenFileName(
            self, 'Chrome / Edge の Bookmarks ファイルを選択',
            str(browser_bookmarks.user_data_directory(self.bookmark_browser) or Path.home()),
            'Chrome / Edge のブックマーク (*.json *.html *.htm);;すべてのファイル (*)')
        if not path:
            return
        # Validate before changing the saved source; an erroneous selection
        # must not destroy the working auto-import state.
        profiles, errors = browser_bookmarks.read(self.bookmark_browser, manual_file=path)
        if errors or not profiles or not any(p['roots'] for p in profiles):
            self.show_launch_notice(QMessageBox.Icon.Warning, 'ブックマーク読込エラー',
                                '指定ファイルを読み込めません。ブラウザの Bookmarks JSON またはエクスポートHTMLを指定してください。\n'
                                + '\n'.join(errors or [path]))
            return
        self.settings.setValue('bookmark_manual_' + self.bookmark_browser, path)
        self.update_bookmark_source_action()
        self.bookmark_signature = None
        self.refresh_bookmarks(force=True)

    def use_auto_bookmarks(self):
        if not self.bookmark_manual_file():
            self.update_bookmark_source_action()
            return
        self.settings.remove('bookmark_manual_' + self.bookmark_browser)
        self.update_bookmark_source_action()
        self.bookmark_signature = None
        self.refresh_bookmarks(force=True)

    def show_bookmark_diagnostics(self):
        browser = self.bookmark_browser
        manual = self.bookmark_manual_file()
        root = browser_bookmarks.user_data_directory(browser)
        try:
            files = browser_bookmarks.bookmark_files(browser, manual_file=manual)
            profiles, errors = browser_bookmarks.read(browser, manual_file=manual)
            total = sum(1 for p in profiles for group in p['roots'] for _ in group['children'])
            lines = [f'ブラウザ: {browser.title()}',
                     f'取得方式: {"指定ファイル" if manual else "自動取得"}',
                     f'標準の保存場所: {root or "不明（LOCALAPPDATA未設定）"}',
                     f'指定ファイル: {manual or "なし"}',
                     f'検出したブックマークファイル（Bookmarks / AccountBookmarks）: {len(files)}件',
                     *[str(path) for path in files],
                     f'読込成功: {len(profiles)}プロフィール / 最上位項目: {total}件']
            if errors:lines += ['読込エラー:', *errors]
            if not files:
                lines += ['保存先が見つかりません。',
                          'ブラウザで chrome://version または edge://version を開き、',
                          '「プロフィール パス」を確認してください。',
                          'そのフォルダーの「Bookmarks」または「AccountBookmarks」、',
                          'もしくはブラウザからエクスポートしたHTMLを指定できます。']
            elif not total:
                lines += ['読み込めましたが表示可能なブックマークが空です。',
                          '別プロフィールや別ブラウザに保存されている可能性があります。']
        except Exception as ex:
            lines = [f'取得診断中にエラー: {ex}']
        self.show_launch_notice(QMessageBox.Icon.Information, 'FRB Launch ブックマーク取得診断', '\n'.join(lines))

    def select_bookmark_browser(self, browser):
        if browser not in browser_bookmarks.BROWSERS:return
        self.bookmark_browser=browser
        self.settings.setValue('bookmark_browser',browser)
        self.update_bookmark_source_action()
        for key,action in self.bookmark_browser_actions.items():
            action.setChecked(key==browser)
        self.bookmark_signature=None
        self.bookmark_profiles=[]
        self.refresh_bookmarks(force=True)

    def refresh_bookmarks(self, force=False):
        # Reads only bookmark files belonging to the selected browser.
        try:
            manual=self.bookmark_manual_file()
            stamp=(manual, browser_bookmarks.signature(self.bookmark_browser,manual_file=manual))
            if not force and stamp==self.bookmark_signature:return
            profiles,errors=browser_bookmarks.read(self.bookmark_browser,manual_file=manual)
            # A temporary read/JSON failure must not wipe the last good catalog.
            if errors and not profiles and self.bookmark_profiles:
                DIAG.warning('BOOKMARK read failed; keeping previous catalog: %s',errors)
                return
            self.bookmark_signature=stamp
            self.bookmark_profiles=profiles
            self.bookmark_errors=errors
            if self.data is not None:
                self.data=browser_bookmarks.attach(self.data,self.bookmark_browser,profiles)
                if self.menu:self.menu.close();self.menu=None
                self.render()
                # The same virtual Files Exp/List also displays transient
                # bookmarks. Rebind its selected folder after a catalog reload.
                self._refresh_virtual_app_catalog()
            if errors:DIAG.warning('BOOKMARK partial read: %s',errors)
            if force:
                count=sum(1 for r in self.data['items'] if r.get('_browser_bookmark') and r.get('item_kind')=='command') if self.data else 0
                self.footer.setText(f'{self.bookmark_browser.title()} のブックマークを更新: {count}件' if count else
                                    f'{self.bookmark_browser.title()} の取得結果が空です。トレイの「ブックマーク取得診断」を確認')
        except Exception as ex:
            DIAG.exception('BOOKMARK refresh failed')
            if force:self.error('ブックマークを取得できません: '+str(ex))

    def _index_expanse(self, value):
        return self.expander().expand(value)

    def _sync_file_index_periodic_timer(self, opts):
        interval = opts['auto_update']['check_interval_minutes']
        timer = self.file_index_check_timer
        if (interval == 0 or opts['update_mode'] != 'auto' or file_index.index_mode(opts) == 'off'
                or getattr(self, '_file_index_startup_pending', False)):
            timer.stop()
            return
        if timer.interval() != interval * 60000:
            timer.setInterval(interval * 60000)
        if not timer.isActive():
            timer.start()

    def startup_refresh_file_index(self):
        self._file_index_startup_pending = False
        self._sync_file_index_periodic_timer(self.file_index_settings)
        self.auto_refresh_file_index()

    def refresh_file_index_after_mutation(self):
        # Startup-only mode must not silently launch another full traversal
        # after a rename/delete. Manual updates remain available.
        if (getattr(self, '_file_index_startup_pending', False) or
                self.file_index_settings.get('auto_update', {}).get('check_interval_minutes', 30) == 0):
            return
        self.refresh_file_index(manual=False)

    def auto_refresh_file_index(self):
        """Lightweight timer; filesystem enumeration runs only in a worker."""
        self.refresh_file_index(manual=False)

    def refresh_file_index(self, manual=True):
        """Refresh independent minimal roots asynchronously; never block the GUI."""
        if self._file_index_cancel.is_set():
            return
        if self.file_index_busy:
            if manual:
                self.tray.showMessage('FRB Launch', 'ファイル索引は更新中です',
                                      QSystemTrayIcon.MessageIcon.Information, 3500)
            return
        try:
            opts = file_index.load_options(self.file_index_options_path)
            self.file_index_settings = opts
            self._sync_file_index_periodic_timer(opts)
            mode = file_index.index_mode(opts)
            if mode == 'off':
                if manual:
                    raise ValueError('ファイル索引は設定JSONで無効になっています（index_mode: off）')
                return
            if not manual and opts['update_mode'] != 'auto':
                return
            # Unavailable registered roots must remain in the desired set:
            # they cannot be mistaken for removed configuration and deleted.
            # Read the latest authored config even if Studio changed it while
            # the launcher stays hidden in the system tray.
            if mode == 'registered':
                index_data = load(CONFIG)
                roots, warnings = file_index.resolve_roots(
                    opts, index_data, Expander(index_data).expand, include_unavailable=True)
            else:
                roots, warnings = file_index.resolve_roots(
                    opts, include_unavailable=True)
            if not roots:
                if manual:
                    raise ValueError('索引対象フォルダーがありません。index_mode と index_folders を確認してください')
                DIAG.warning('FILE_INDEX auto skipped: no configured index roots (mode=%s)', mode)
                return
            self.file_index_busy = True
            self._file_index_manual = manual
            self.file_index_refresh_action.setEnabled(False)
            self.file_index_clear_action.setEnabled(False)
            DIAG.info('FILE_INDEX start mode=%s roots=%s extensions=%s warnings=%s',
                      'manual' if manual else 'auto', roots, opts['extensions'], warnings)
            if manual:
                self.tray.showMessage('FRB Launch', 'ファイル索引を更新中…（ランチャー操作は継続できます）',
                                      QSystemTrayIcon.MessageIcon.Information, 4500)

            def run_index():
                try:
                    stats = file_index.refresh_index(
                        self.file_index_db, roots, opts, force=False,
                        root_warnings=warnings,
                        cancelled=self._file_index_cancel.is_set,
                        on_root=lambda root, result: DIAG.info(
                            'FILE_INDEX root=%s result=%s', root, result))
                    self.file_index_signals.finished.emit(stats)
                except Exception as exc:
                    DIAG.exception('FILE_INDEX failed')
                    self.file_index_signals.failed.emit(str(exc))
            threading.Thread(target=run_index, name='FRBFileIndex', daemon=True).start()
        except Exception as exc:
            if manual:
                self.error('ファイル索引を開始できません: '+str(exc))
            else:
                DIAG.warning('FILE_INDEX auto start failed: %s', exc)

    def file_index_finished(self, stats):
        self.file_index_busy = False
        self.file_index_refresh_action.setEnabled(True)
        self.file_index_clear_action.setEnabled(True)
        DIAG.info('FILE_INDEX complete count=%s changed=%s unchanged=%s failed=%s applied=%s',
                  stats['count'], len(stats['changed_roots']),
                  len(stats['unchanged_roots']), len(stats['failed_roots']), stats['applied'])
        # Root-by-root evidence is essential when an entire drive silently
        # disappears from search despite a successful overall update.
        if stats.get('applied'):
            for root_info in file_index.index_root_status(self.file_index_db):
                DIAG.info('FILE_INDEX root_stats root=%s count=%s excluded=%s',
                          root_info['root_path'], root_info['count'], root_info['excluded'])
                if root_info['count'] == 0:
                    DIAG.warning('FILE_INDEX empty_root root=%s (check scan warnings and hidden attributes)',
                                 root_info['root_path'])
        if self._file_index_manual:
            summary = (f"ファイル索引: {stats['count']:,}件 / 更新{len(stats['changed_roots'])}ルート"
                       f" / 変更なし{len(stats['unchanged_roots'])}ルート"
                       f" / 失敗{len(stats['failed_roots'])}ルート"
                       f" / 警告{len(stats['scan_warnings'])}件")
            self.tray.showMessage('FRB Launch', summary,
                                  QSystemTrayIcon.MessageIcon.Information, 6000)
        if stats['scan_warnings']:
            DIAG.warning('FILE_INDEX warnings: %s', stats['scan_warnings'])
        if stats['changed_roots'] and self.isVisible() and self.search.text().strip() and not self.selection:
            self.render()

    def file_index_failed(self, message):
        self.file_index_busy = False
        self.file_index_refresh_action.setEnabled(True)
        self.file_index_clear_action.setEnabled(True)
        if self._file_index_manual:
            self.error('ファイル索引の更新に失敗（旧索引は維持）: ' + message)
        else:
            DIAG.warning('FILE_INDEX automatic refresh failed (old index retained): %s', message)

    def show_file_index_status(self):
        try:
            self.file_index_settings = file_index.load_options(self.file_index_options_path)
            mode = file_index.index_mode(self.file_index_settings)
        except (OSError, ValueError) as exc:
            self.error('ファイル索引の設定JSONに問題があります: ' + str(exc))
            return
        status = file_index.index_status(self.file_index_db)
        labels = {'registered':'既存設定のフォルダー', 'configured':'index_folders に指定したフォルダー', 'off':'無効'}
        def field(caption, value):
            return dict(type='field', caption=caption, value=str(value))
        sections = [field('現在のモード', f'{mode}（{labels[mode]}）'),
                    field('最大探索深さ', self.file_index_settings.get('max_depth'))]
        if status is None:
            sections.append(dict(type='text', value='まだ索引がありません。トレイの「ファイル索引を今すぐ更新」を実行してください。'))
        else:
            sections.extend([
                field('最終確認/更新', status['updated_at']),
                field('登録 / 除外', f"{status['count']:,}件 / {status['excluded']:,}件"),
                field('自動更新', 'ON' if self.file_index_settings.get('update_mode') == 'auto' else 'OFF'),
                dict(type='list', caption='対象ルート', items=status.get('roots', [])),
            ])
            detail = file_index.index_root_status(self.file_index_db)
            if detail:
                sections.append(dict(type='list', caption='ルート別状態', items=[
                    f"{row['root_path']}: {row['count']}件 / 最終チェック {row['checked_at']}" for row in detail]))
            if status.get('warnings'):
                sections.append(dict(type='list', caption='警告（前回チェック時）', items=status['warnings'], tone='warning'))
        if mode == 'off':
            sections.append(dict(type='warning', value='旧DBが残っていても検索には使用されません。'))
        self.show_launch_notice(QMessageBox.Icon.Information, 'ファイル索引の状態', '', sections=sections)

    def clear_file_index(self):
        """Clear indexed rows safely, preserving the SQLite file and source data."""
        if self.file_index_busy:
            self.show_launch_notice(QMessageBox.Icon.Warning, 'ファイル索引', '索引を更新中です。終了後に再実行してください。')
            return
        answer = self.ask_remote_confirmation(
            'ファイル索引SQLite DBをクリア',
            'ファイル索引DB内の索引データをすべてクリアしますか？\n\n'
            'DBファイル自体は残します。元のファイルや設定JSONは削除しません。\n'
            '必要な場合は「ファイル索引を今すぐ更新」で再作成できます。')
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = file_index.clear_index(self.file_index_db)
            DIAG.info('FILE_INDEX cleared database=%s removed=%s', self.file_index_db, removed)
            if self.isVisible() and self.search.text().strip() and not self.selection:
                self.render()
            self.info_notice('索引データをクリアしました（登録0件）。' if removed
                             else '索引DBは既にありません。')
        except (OSError, sqlite3.Error) as exc:
            DIAG.exception('FILE_INDEX clear failed')
            self.error('ファイル索引DBをクリアできませんでした: ' + str(exc))

    def run_file_path(self, row, path):
        """Index results and expanded folder entries share launch rules."""

        if not os.path.isfile(path):
            self.error('ファイルが見つかりません。パスを確認してください: '+path)
            return
        try:
            studio = self.expander().values.get('studio_root', '')
            if Path(path).suffix.casefold() == '.json' and file_index.generic_editor_json(path, self.generic_document_root(studio)):
                steps = [{'launch_action_type': 'GenericEditor', 'launch_target': str(path)}]
            else:
                steps = file_index.launch_steps(path, studio_root=studio)
            # Literal paths can contain percent signs. Preserve Expander semantics.
            protected = []
            for step in steps:
                protected.append({key: ([v.replace('%', '%%') for v in value] if isinstance(value, list)
                                        else value.replace('%', '%%') if isinstance(value, str) else value)
                                  for key, value in step.items()})
            self.execute({**row, 'launch_actions': protected})
        except Exception as exc:
            self.error('索引ファイルを開けません: '+str(exc))

    def refresh_apps(self):
        if not windows.IS_WINDOWS or self.apps_proc:return
        if not self.data or not any(r.get('launch_source')=='installed_apps' for r in self.data['items']):return
        self.apps_log=STATE/'apps.log'
        append_apps_log(self.apps_log,'SCAN_START','Get-StartApps / Start Menu discovery requested')
        try:
            import uuid
            self.apps_output=STATE/('apps_scan_'+uuid.uuid4().hex+'.json')
            script=LAUNCH_HOME/'scripts'/'Get-LaunchApps.ps1'
            if not script.is_file():raise FileNotFoundError('Get-LaunchApps.ps1が見つかりません: '+str(script))
            self.apps_proc=start_process('powershell.exe',
                ['-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(script),'-OutputPath',str(self.apps_output)],
                str(LAUNCH_HOME),False,log_path=self.apps_log)
            self.apps_started=time.monotonic();self.apps_timer.start()
            DIAG.info('APPS scan started pid=%s log=%s',self.apps_proc.pid,self.apps_log)
            self.footer.setText('アプリ一覧を更新中…')
        except Exception as e:
            DIAG.exception('APPS PowerShell launch failed')
            append_apps_log(self.apps_log,'POWERSHELL_LAUNCH_FAILED',str(e))
            self.apps_proc=None
            self._recover_apps(e)

    def _refresh_virtual_app_catalog(self):
        """Refresh cached apps in Exp and visible List without touching JSON.

        The installed-app scanner updates the runtime catalog independently
        of the authored Launch file. Preserve the virtual folder breadcrumb
        and wheel target while replacing the current app List rows.
        """
        view = getattr(self, 'expanded_view', None)
        if view is not None:
            if getattr(view, '_embedded_files_exp_roots_ready', False):
                view.reload_embedded_files_exp_roots(preserve_state=True)
            current = getattr(view, '_virtual_directory_node', None)
            if current is not None:
                updated = virtual_lookup_node(
                    self.pages, self.authored_items,
                    current.get('page_id'), current.get('item_id') or '',
                    (self.data or {}).get('items', ()))
                if updated is not None:
                    view.show_virtual_launch_directory(updated)
        panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
        if panel is not None:
            panel._save_tree_state()
            panel.set_roots(self._remote_files_first_column_rows(), self.expander().expand)
            panel.restore_previous_tree_state()

    def _apply_apps_scan(self, records, partial=False):
        # Never destroy a valid catalog when a managed PC gives us zero results.
        records=merge_catalog(self.app_records,records,partial)
        if not records:raise ValueError('取得件数が0件のため、以前のアプリ一覧を保持します')
        installed_apps.write_cache(STATE/'apps_cache.json',records)
        self.app_records=records;self.icon_cache.clear()
        self.data=installed_apps.attach(self.data,records)
        self._refresh_virtual_app_catalog()
        if self.menu:self.menu.close()
        self.render()
        if partial:
            self.footer.setText('アプリ一覧を部分更新: '+str(len(records))+'件（詳細: apps.log）')
        else:
            self.footer.setText('アプリ一覧を更新しました: '+str(len(records))+'件')
        append_apps_log(self.apps_log,'SCAN_COMPLETE',f'count={len(records)} partial={partial}')
        DIAG.info('APPS scan complete count=%s partial=%s',len(records),partial)

    def _recover_apps(self, reason):
        """Read ordinary Start Menu links if company policy blocks PowerShell."""
        try:
            raw,warnings=scan_shortcuts()
            for warning in warnings:
                append_apps_log(self.apps_log,'FALLBACK_WARNING',warning)
            records=installed_apps.normalize(raw)
            append_apps_log(self.apps_log,'FALLBACK_SCAN',f'count={len(records)}')
            if not records:
                self.error('アプリ一覧の更新に失敗。既存一覧は保持しました。詳細: '+str(self.apps_log))
                return
            self._apply_apps_scan(records,partial=True)
            DIAG.warning('APPS fallback used because PowerShell scan failed: %s',reason)
        except Exception as e:
            DIAG.exception('APPS fallback failed')
            append_apps_log(self.apps_log,'FALLBACK_FAILED',str(e))
            self.error('アプリ一覧の更新に失敗。既存一覧は保持しました。詳細: '+str(self.apps_log))

    def poll_apps(self):
        proc=self.apps_proc
        if not proc:return
        code=proc.poll()
        if code is None:
            if time.monotonic()-self.apps_started<90:return
            append_apps_log(self.apps_log,'POWERSHELL_TIMEOUT','90 seconds; terminating scan and trying shortcut fallback')
            proc.kill();proc.wait();code=-1
        self.apps_timer.stop();self.apps_proc=None
        try:
            append_apps_log(self.apps_log,'POWERSHELL_EXIT',f'exit_code={code}')
            if code!=0:raise RuntimeError('PowerShell終了コード '+str(code))
            raw=json.loads(self.apps_output.read_text(encoding='utf-8-sig'))
            if not isinstance(raw,dict) or raw.get('version')!=1 or not isinstance(raw.get('apps'),list):
                raise ValueError('アプリ一覧の形式が不正です')
            records=installed_apps.normalize(raw['apps'])
            self._apply_apps_scan(records,partial=bool(raw.get('partial',False)))
        except Exception as e:
            DIAG.exception('APPS PowerShell scan failed; trying Start Menu fallback')
            append_apps_log(self.apps_log,'POWERSHELL_SCAN_FAILED',str(e))
            self._recover_apps(e)
        finally:
            self.apps_output.unlink(missing_ok=True)

    def info_notice(self, message):
        """Nonblocking completion / important notice in the timed footer."""
        self.footer.setText('ℹ️ ' + str(message).replace('\n', ' / '))

    # Launch-owned button dialogs share ONE input guard, regardless of Remote
    # visibility or whether the originating action came from Exp or List.
    def run_launch_button_dialog(self, dialog, buttons=None, editor=None, *, wheel_combo=None):
        # Every newly-created Launch QDialog with a button box uses this one
        # entrance. No feature-specific Remote code or visibility tests.
        if buttons is None:
            buttons = dialog.findChild(QDialogButtonBox)
        if buttons is None:
            raise ValueError('Launch dialog has no QDialogButtonBox')
        if (getattr(self, '_remote_text_dialog', None) is not None or
                getattr(self, '_remote_confirmation', None) is not None):
            raise RuntimeError('別のLaunchダイアログが操作中です')
        adapter = RemoteTextDialog(
            self, dialog, editor, buttons, selection_combo=wheel_combo)
        self._remote_text_dialog = adapter
        self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
        try:
            with processing_display().waiting_for_user():
                return adapter.ask()
        finally:
            self._remote_text_dialog = None
            self._filesystem_dialog_depth = max(
                0, getattr(self, '_filesystem_dialog_depth', 0) - 1)

    def ask_launch_text(self, title, label, *, text='', owner=None):
        dialog = QDialog(self if owner is None else owner.window())
        dialog.setWindowTitle(str(title))
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(str(label), dialog))
        editor = QLineEdit(str(text), dialog)
        editor.setMinimumWidth(360)
        editor.selectAll()
        layout.addWidget(editor)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        state = {'text': str(text)}
        dialog.finished.connect(lambda _result: state.update(text=editor.text()))
        accepted = self.run_launch_button_dialog(dialog, editor=editor)
        return state['text'], accepted

    def ask_launch_choice(self, title, label, choices, current=0, *, owner=None):
        dialog = QDialog(self if owner is None else owner.window())
        dialog.setWindowTitle(str(title))
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(str(label), dialog))
        chooser = FRBHybridComboBox(dialog, launcher=self)
        chooser.addItems(list(choices))
        if chooser.count():
            chooser.setCurrentIndex(max(0, min(int(current), chooser.count() - 1)))
        layout.addWidget(chooser)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        state = {'selection': chooser.currentText()}
        dialog.finished.connect(lambda _result: state.update(selection=chooser.currentText()))
        accepted = self.run_launch_button_dialog(dialog, editor=chooser)
        return state['selection'], accepted

    def show_launch_notice(self, icon_type, title, message, *, owner=None, sections=None):
        """Single-button QMessageBox also uses common Launch click/wheel gate."""
        from message_dialog import build_message_dialog
        dialog = build_message_dialog(self if owner is None else owner.window(),
                                      icon_type, title, message, sections=sections)
        self.run_launch_button_dialog(dialog)

    def ask_remote_confirmation(self, title, message, *, informative='',
                                yes_text=None, no_text=None, rich_text=False,
                                warning=False, information=False, owner=None, sections=None):
        """Safety-first Yes/No used by all Launch-owned simple confirmations.

        The question stays mouse/keyboard accessible, while Remote wheel and
        ● work even though Remote is a separate non-activating Tool window.
        """
        if (getattr(self, '_remote_confirmation', None) is not None or
                getattr(self, '_remote_text_dialog', None) is not None):
            return QMessageBox.StandardButton.No  # Never nest approvals.
        # Native and hybrid context menus must yield their wheel ownership
        # before a potentially destructive confirmation opens.
        menu_wheel = getattr(self, '_remote_context_wheel', None)
        if menu_wheel is not None:
            menu_wheel.stop()
        confirmation = RemoteConfirmation(
            self, title, message, informative, yes_text=yes_text,
            no_text=no_text, rich_text=rich_text, warning=warning,
            information=information, owner=owner, sections=sections)
        self._remote_confirmation = confirmation
        self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
        try:
            with processing_display().waiting_for_user():
                return confirmation.ask()
        finally:
            self._remote_confirmation = None
            self._filesystem_dialog_depth = max(
                0, getattr(self, '_filesystem_dialog_depth', 0) - 1)

    def error(self, message):
        logging.warning('%s', message)
        DIAG.warning('%s',message)
        self.tray.showMessage('FRB Launch', str(message), QSystemTrayIcon.MessageIcon.Warning,6000)
        # High-contrast error marker without changing the ordinary footer theme.
        # QLabel interprets HTML markup while other status messages stay plain.
        self.footer.setText(
            '<span style="color:#e64040; font-weight:600;">❌ '
            + html_escape(str(message)) + '</span>')

    def _ensure_launcher_hotkey(self):
        if (hasattr(self, 'registered_key') and
                int(self.winId()) != getattr(self, '_registered_hotkey_hwnd', 0)):
            self.register_key()

    def register_key(self):
        """Register the normal opener plus all enabled Page-root item keys."""
        hwnd = int(self.winId())
        key = effective_launch_hotkey(self.data or {})
        prior_hwnd = getattr(self, '_registered_hotkey_hwnd', 0)
        if key != self.registered_key or hwnd != prior_hwnd:
            if prior_hwnd:
                windows.unhotkey(prior_hwnd)
            try:
                windows.hotkey(hwnd, key)
                self.registered_key = key
                self._registered_hotkey_hwnd = hwnd
                self.tray.setToolTip('FRB Launch — ' + key)
                DIAG.info('LAUNCH_HOTKEY registered key=%s hwnd=%s', key, hwnd)
            except Exception as exc:
                self.registered_key = ''
                self._registered_hotkey_hwnd = 0
                self.error('起動ショートカット登録失敗: ' + str(exc))
        # A reload is atomic for the document, but Windows may reserve an
        # individual shortcut. Keep the working hotkeys and warn for failures.
        for key_id in self.registered_menu_hotkeys:
            windows.unhotkey(prior_hwnd or hwnd, key_id)
        self.registered_menu_hotkeys = {}
        for index, (item_id, shortcut) in enumerate(menu_shortcuts({
                **self.data, 'items': self.authored_items})):
            hotkey_id = MENU_HOTKEY_ID_START + index
            try:
                windows.hotkey(hwnd, shortcut, hotkey_id)
                self.registered_menu_hotkeys[hotkey_id] = item_id
            except Exception as exc:
                self.error(f'メニューショートカット登録失敗 ({shortcut}): {exc}')

    def reload_shortcuts_if_hidden(self):
        if not self.isVisible() and not self.busy:
            self.reload()

    def reload(self, force=False):
        try:
            stat=CONFIG.stat();stamp=stat.st_mtime_ns
            if not force and stamp==self.mtime and stat.st_size==self.config_size:return
            fresh=load(CONFIG)
            Expander(fresh)  # Validate timezone before swapping the active data.
            self.data=browser_bookmarks.attach(installed_apps.attach(fresh,self.app_records),
                                               self.bookmark_browser,self.bookmark_profiles)
            # Keep the *original* DataJSON rows separate from runtime-merged
            # apps/bookmarks. self.data['items'] is never an authority for
            # deciding what Studio may edit.
            self.authored_items = fresh['items']
            self.mtime=stamp;self.config_size=stat.st_size
            self.tabs.blockSignals(True)
            while self.tabs.count():self.tabs.removeTab(0)
            self.pages=sorted([p for p in fresh['pages'] if p.get('enabled',True)],key=lambda p:p.get('sort_order',0))
            for p in self.pages:self.tabs.addTab(page_display_title(p))
            ids=[p['page_id'] for p in self.pages]
            if self.page_id not in ids:self.page_id=ids[0]
            self.tabs.setCurrentIndex(ids.index(self.page_id));self.tabs.blockSignals(False)
            self.stack=[];self.selection=None;self.checked.clear();self.render()
            # Studio-edited Launch JSON pages/items appear in the virtual Exp
            # tree on the next existing config reload, without filesystem IO.
            view = getattr(self, 'expanded_view', None)
            if view is not None and getattr(view, '_embedded_files_exp_roots_ready', False):
                view.reload_embedded_files_exp_roots(preserve_state=True)
            if view is not None and getattr(view, '_virtual_directory_node', None) is not None:
                current = view._virtual_directory_node
                updated = virtual_lookup_node(
                    self.pages, self.authored_items,
                    current.get('page_id'), current.get('item_id') or '',
                    (self.data or {}).get('items', ()))
                if updated is not None:
                    view.show_virtual_launch_directory(updated)
            exp_panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
            if exp_panel is not None:
                save_state = getattr(exp_panel, '_save_tree_state', None)
                if callable(save_state):
                    save_state()
                exp_panel.set_roots(self._remote_files_first_column_rows(), self.expander().expand)
                exp_panel.restore_previous_tree_state()
            self._nav_reset()
            if hasattr(self,'registered_key'):self.register_key()
            jump_list.register_async(
                fresh, sys.executable, STATE, DIAG,
                force=not self._jump_list_startup_synced)
            self._jump_list_startup_synced = True
        except Exception as e:self.error('設定の読込に失敗: '+str(e))

    def nativeEvent(self, kind, message):
        if windows.IS_WINDOWS:
            msg=wintypes.MSG.from_address(int(message))
            if msg.message==0x0312:
                if msg.wParam == 1:
                    QTimer.singleShot(0, self.summon)
                else:
                    item_id = self.registered_menu_hotkeys.get(int(msg.wParam))
                    if item_id is None:
                        return True, 0
                    QTimer.singleShot(0, lambda target=item_id: self.summon_menu(target))
                return True,0
        return super().nativeEvent(kind,message)

    @staticmethod
    def _selected_item_id(tree):
        item = tree.currentItem()
        if item is None:
            return None
        row = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(row, dict):
            return None
        return row.get('item_id') or row.get('choice_id')

    @staticmethod
    def _focus_tree_row(tree, item_id):
        if not item_id:
            return False
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            row = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(row, dict) and (row.get('item_id') == item_id or
                                          row.get('choice_id') == item_id):
                tree.setCurrentItem(item)
                tree.scrollToItem(item)
                return True
        return False

    def _focus_area_of(self, widget):
        if widget is None:
            return None
        if widget is self.search:
            return 'search'
        if widget is self.tabs:
            return 'pages'
        if widget in (self.list, self.list.viewport()):
            return 'list'
        view = getattr(self, 'expanded_view', None)
        if view is not None:
            return self.expanded_focus_area(widget)
        return None

    def _search_list_focus_context(self, widget):
        """True for Files List and search editing controls.

        A search result List is an operating session: local folder filtering
        and its menus stay inside the session. Main search edits also retain
        the current query; Exp/breadcrumb remain separate destinations.
        """
        if widget is None:
            return False
        view = getattr(self, 'expanded_view', None)
        if view is None:
            return False
        controls = (getattr(self, 'search', None),
                    getattr(self, 'history_popup', None),
                    getattr(getattr(view, 'middle', None), 'tree', None),
                    getattr(view, 'middle_search', None),
                    getattr(view, 'middle_search_history_button', None),
                    getattr(view, 'middle_search_history_menu', None))
        for control in controls:
            if control is not None and (widget is control or
                    (callable(getattr(control, 'isAncestorOf', None)) and
                     control.isAncestorOf(widget))):
                return True
        # Only a context popup that originated from the List inherits its
        # focus. The global Launch-action/settings menus do not.
        for menu in (getattr(self, '_search_list_context_popup', None),
                     getattr(self, '_slash_exp_navigation_menu', None)):
            if menu is None:
                continue
            try:
                if (menu.isVisible() and (widget is menu or
                        menu.isAncestorOf(widget))):
                    return True
            except RuntimeError:
                continue
        return False

    def _search_list_popup_open(self):
        """A visible List-owned Tool/Popup is not a departure from the List."""
        view = getattr(self, 'expanded_view', None)
        menus = (getattr(self, '_search_list_context_popup', None),
                 getattr(self, '_slash_exp_navigation_menu', None),
                 getattr(view, 'middle_search_history_menu', None))
        for menu in menus:
            try:
                if menu is not None and menu.isVisible():
                    return True
            except RuntimeError:
                pass
        return False

    def _finish_search_list_focus_exit(self):
        """Deferred: Qt may report a transient None before opening a QMenu."""
        view = getattr(self, 'expanded_view', None)
        if (view is None or not getattr(view, '_main_search_active', False)):
            self._search_list_focus_session = False
            return False
        if not getattr(self, '_search_list_focus_session', False):
            return False
        focused = QApplication.focusWidget()
        # Alt+Tab and native menu handoff may temporarily have no Qt widget.
        if (focused is None or self._search_list_focus_context(focused)
                or self._search_list_popup_open()):
            return False
        self._search_list_focus_session = False
        return self.clear_global_search_from_list(preserve_focus=True)

    def _track_search_list_focus(self, widget):
        """Dismissing Search View is tied to leaving List, not typing a query."""
        view = getattr(self, 'expanded_view', None)
        if (view is None or not getattr(view, '_main_search_active', False)):
            self._search_list_focus_session = False
            return
        if self._search_list_focus_context(widget):
            if widget is getattr(self, 'search', None):
                return
            self._search_list_focus_session = True
        elif getattr(self, '_search_list_focus_session', False):
            QTimer.singleShot(0, self._finish_search_list_focus_exit)

    def capture_last_focus_change(self, previous, widget):
        # The warm (pink-toned) Files surface follows actual keyboard focus,
        # never the last remembered Remote/Files operating target.
        view = getattr(self, 'expanded_view', None)
        if view is not None and hasattr(view, 'set_files_keyboard_focus_visual'):
            area = (view._files_keyboard_focus_area(widget)
                    if widget is not None else None)
            view.set_files_keyboard_focus_visual(area)
        self._track_search_list_focus(widget)
        # Qt's focusChanged signal catches mouse, Tab and arrow navigation
        # without modifying the legacy eventFilter / menu event routing.
        if self.isVisible() and not self._restoring_last_focus:
            area = self._focus_area_of(widget)
            if area is not None:
                self._last_focus_area = area
                if area == 'roots':
                    view = self.expanded_view
                    if widget in view.root_buttons:
                        index = view.root_buttons.index(widget)
                        self._last_root_id = view.root_rows[index].get('item_id')

    def save_last_current(self):
        """Capture current rows before hiding Remote and its tool popups."""
        view = self.expanded_view
        area = self._last_focus_area or self._saved_focus_state.get('area', 'search')
        # A Qt.Tool cascade lives outside the main widget. Reopen at its
        # exact parent, not at the now-closed popup or the hidden classic list.
        menu = self.menu
        if menu is not None and menu.isVisible():
            opener = getattr(menu, 'return_focus_widget', None)
            anchor = self._focus_area_of(opener)
            if anchor is not None:
                area = anchor
            elif view.isVisible() and self.selection is None:
                # Original classic menu source: main selection was its parent.
                area = 'roots' if self._saved_focus_state.get('area') == 'roots' else 'list'
        root_item_id = None
        if self.selection and self.view_mode == 'expanded':
            # Selection is a temporary classic grid. Resume at the actual
            # first-level opener (e.g. メール宛先) after dismissing it.
            parent = self.selection.get('parent_item_id')
            if any(r.get('item_id') == parent for r in view.root_rows):
                area, root_item_id = 'roots', parent
        if area == 'roots' and root_item_id is None:
            for button, row in zip(view.root_buttons, view.root_rows):
                if button.hasFocus():
                    root_item_id = row.get('item_id')
                    break
            if root_item_id is None and menu is not None:
                opener = getattr(menu, 'return_focus_widget', None)
                if opener in view.root_buttons:
                    root_item_id = view.root_rows[view.root_buttons.index(opener)].get('item_id')
            if root_item_id is None:
                root_item_id = self._last_root_id or self._saved_focus_state.get('item_id')
        # A transient Qt focus loss may clear the middle tree current while the
        # row is still remembered by Files.  Preserve its stable ID only when
        # that memory belongs to the displayed breadcrumb directory.
        middle_id = self._selected_item_id(view.middle.tree)
        remembered = getattr(view, '_middle_current_memory', None)
        if not middle_id and remembered and remembered[0] == view.current_directory():
            middle_id = remembered[1]
        # Only persist stable IDs, never Qt pointers or transient QWidgetItems.
        state = normalize_focus_state({
            'area': area,
            'page_id': self.page_id,
            'mode': self.view_mode,
            'item_id': root_item_id if area == 'roots' else self._selected_item_id(self.list),
            'left_id': self._selected_item_id(view.left.tree),
            'middle_id': middle_id,
            'bookmarks_id': self._selected_item_id(view.right.tree),
            'path_ids': [r.get('item_id') for r in view.path if r.get('item_id')],
            'middle_path': view.current_directory(),
        })
        self._saved_focus_state = state
        self.settings.setValue('last_current', json.dumps(state, ensure_ascii=False))
        self.settings.sync()
        return state

    def restore_last_current(self):
        """Focus previously used Page / root / panel / row after summon()."""
        if not self.isVisible() or not self.data:
            return
        state = normalize_focus_state(self._saved_focus_state)
        view = self.expanded_view
        expanded = view.isVisible()
        area = focus_area_for_reopen(state['area'], expanded=expanded)
        # Explorer-first reopen: non-panel anchors (Page, root button, search)
        # start in the first row of Files column 1, without losing paths.
        first_files_on_reopen = expanded and area not in ('files', 'directory', 'bookmarks')
        if first_files_on_reopen:
            area = 'files'
        if self.files_root_hidden_mode and expanded:
            if view._workspace_mode == 'files' and area in ('files', 'bookmarks'):
                area = 'directory'
            elif view._workspace_mode == 'browser' and area == 'bookmarks':
                area = self._current_web_body_area()
            first_files_on_reopen = False
        self._restoring_last_focus = True
        try:
            if expanded:
                # Restore nested directory path using freshly loaded rows.
                ids = state.get('path_ids', [])
                if ids and view.files_root:
                    path = resolve_path_ids(view.files_root, ids,
                                            self.displayed_children)
                    if path:
                        view.path = path
                        view.refresh_middle()
                # A breadcrumb may have navigated *above* a Files shortcut,
                # where an ordinary item-ID chain cannot resolve. Restore its
                # canonical absolute location when the directory still exists.
                stored_path = state.get('middle_path')
                if stored_path and view.current_directory() != stored_path:
                    from directory_address import directory_row
                    if os.path.isdir(stored_path):
                        view.path = [directory_row(stored_path)]
                        view.refresh_middle()
                if first_files_on_reopen:
                    tree = view.left.tree
                    if tree.topLevelItemCount():
                        tree.setCurrentItem(tree.topLevelItem(0))
                        tree.scrollToItem(tree.topLevelItem(0))
                else:
                    self._focus_tree_row(view.left.tree, state.get('left_id'))
                self._focus_tree_row(view.middle.tree, state.get('middle_id'))
                self._focus_tree_row(view.right.tree, state.get('bookmarks_id'))
                if area == 'roots':
                    view.focus_root(item_id=state.get('item_id'))
                elif area in ('files', 'directory', 'bookmarks'):
                    if (view._workspace_mode == 'files'
                            and self.files_exp_embedded_mode
                            and area in ('files', 'directory')):
                        # The permanent Files Exp is NOT the retired view.left
                        # tree. Focusing that hidden tree is why the first key
                        # after startup did nothing until a mouse click.
                        view._focus_files_keyboard_area(
                            'exp' if area == 'files' else 'list')
                    else:
                        panel = {'files': view.left, 'directory': view.middle,
                                 'bookmarks': view.right}[area]
                        view.focus_panel(panel)
                elif area == 'pages':
                    self.tabs.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
                else:
                    self.search.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
            else:
                self._focus_tree_row(self.list, state.get('item_id'))
                if area == 'pages':
                    self.tabs.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
                elif area == 'list':
                    self.list.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
                else:
                    self.search.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
            self._last_focus_area = area
            if expanded and self.remote_window is not None and self.remote_window.isVisible():
                self.remote_focus_area(area)
            if area == 'roots':
                self._last_root_id = state.get('item_id')
        finally:
            self._restoring_last_focus = False

    def summon(self):
        if self.busy:self.error('処理の完了を待っています');return
        if self.isMinimized():
            self.show_launcher_normal_or_saved()
            self.raise_()
            self.activateWindow()
            return
        if self.isVisible():
            # A visible *background* normal window is not an open launcher
            # from the user's point of view. The global hotkey must summon
            # it, not hide it behind Chrome/Explorer.
            foreground_owned = foreground_owned_by_process()
            if foreground_owned is False:
                before = windows.foreground()
                self.show_launcher_normal_or_saved()
                self.raise_()
                self.activateWindow()
                self.restore_keyboard_focus(
                    expected_foreground=(before, windows.foreground()),
                    reason='hotkey_reveal')
            elif getattr(self, '_cloud_link_handoff', False):
                self.finish_cloud_link_handoff()
                self.raise_()
                self.activateWindow()
            else:
                self.dismiss()
            return
        self.target=windows.foreground();self.reload();self.refresh_bookmarks()
        self.hide_history_popup()
        self.stack=[];self.selection=None;self.checked.clear();self.search.clear();self.render()
        self._nav_reset()
        if not any(s.availableGeometry().intersects(self.frameGeometry()) for s in QApplication.screens()):
            self.move(QApplication.primaryScreen().availableGeometry().center()-self.rect().center())
        self.show_launcher_normal_or_saved();self.raise_();self.activateWindow();self.restore_last_current()

    def summon_menu(self, item_id):
        """Navigate only: never run a command bound to a Page-root shortcut."""
        if self.busy:
            self.error('処理の完了を待っています')
            return
        if not self.isVisible():
            self.target = windows.foreground()
        self.reload()
        row = next((r for r in self.authored_items
                    if r['item_id'] == item_id and r.get('enabled', True)
                    and not r.get('parent_item_id')
                    and any(p['page_id'] == r['page_id'] for p in self.pages)), None)
        if row is None:
            self.error('ショートカット先の項目が見つかりません')
            return
        self.refresh_bookmarks()
        self.hide_history_popup()
        if self.menu:
            self.menu.close()
        self.hover_timer.stop()
        self.pending_menu_item = None
        self.selection = None
        self.checked.clear()
        self.page_id = row['page_id']
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(next(i for i, p in enumerate(self.pages)
                                      if p['page_id'] == row['page_id']))
        self.tabs.blockSignals(False)
        self.stack = [row] if row.get('item_kind') == 'category' else []
        self.search.clear()
        self.render()
        if not self.stack:
            for index in range(self.list.topLevelItemCount()):
                item = self.list.topLevelItem(index)
                if item.data(0, Qt.ItemDataRole.UserRole).get('item_id') == item_id:
                    self.list.setCurrentItem(item)
                    break
        self._nav_reset()
        if not any(screen.availableGeometry().intersects(self.frameGeometry())
                   for screen in QApplication.screens()):
            self.move(QApplication.primaryScreen().availableGeometry().center()
                      - self.rect().center())
        self.show_launcher_normal_or_saved()
        self.raise_()
        self.activateWindow()
        self.list.setFocus()

    def restore_keyboard_focus(self, expected_foreground=None, reason='open', restore_current=True,
                               desktop_input_hwnd=None):
        """Make a mouse-hook-opened Tool window actually accept keyboard input."""
        if not self.isVisible() or (self.menu and self.menu.isVisible()):
            return
        hwnd = int(self.winId())
        before = windows.foreground()
        # The verified desktop gesture may briefly shift foreground from
        # Chrome to Explorer itself while the final mouse event settles.
        # Allow that desktop host ONLY for explicit desktop summons, not for
        # ordinary mouse clicks or a later switch to an unrelated program.
        allowed = expected_foreground
        if reason.startswith('desktop_') and before != hwnd:
            shell = getattr(windows, 'desktop_shell_foreground', lambda: 0)()
            if not shell and desktop_input_hwnd:
                shell = getattr(windows, 'verified_desktop_view_foreground',
                                lambda view: 0)(desktop_input_hwnd)
            if shell == before:
                candidates = (expected_foreground if isinstance(expected_foreground,
                              (tuple, list, set, frozenset)) else (expected_foreground,))
                allowed = tuple(dict.fromkeys((*candidates, shell)))
        active = (before == hwnd or windows.activate_keyboard_window(
            hwnd, expected_foreground=allowed,
            **({'input_window': desktop_input_hwnd} if desktop_input_hwnd else {})))
        if active:
            self.activateWindow()
            if restore_current:
                self.restore_last_current()
        if (reason.startswith('exe_') and not self.dismiss_on_outside_click
                and self.isVisible() and not self.isMinimized()):
            candidates = (allowed if isinstance(allowed, (tuple, list, set, frozenset))
                          else (allowed,))
            if windows.foreground() in (hwnd, *candidates):
                raised = windows.raise_normal_window(hwnd)
                DIAG.info('EXE_OPEN_ZORDER reason=%s raised=%s foreground=%s',
                          reason, raised, windows.foreground())
        DIAG.info('KEYBOARD_FOCUS reason=%s success=%s before=%s after=%s restored_area=%s',
                  reason, active, before, windows.foreground(), self._last_focus_area)

    def dismiss(self, *, force=False):
        # A cross-process Sakura child must not vanish with the parent merely
        # because Launch lost focus or Esc was pressed. Use Preview × or popout.
        studio_panel = getattr(getattr(self, 'expanded_view', None), 'studio_preview', None)
        if not force and studio_panel is not None and getattr(studio_panel, 'sakura_attached', lambda: False)():
            return
        if not force and self.first_hand_confirmation_pending():
            return
        # Capture the Remote's logical Files column BEFORE hide_remote() removes
        # its selection highlighting.  Mouse-only operation does not always
        # send a native Qt focusChanged signal to the selected Files row.
        remote = getattr(self, 'remote_window', None)
        remote_area = (self._remote_area if remote is not None and remote.isVisible()
                       and self._remote_area == 'directory' else None)
        if self.isVisible():
            if remote_area is not None:
                self._last_focus_area = remote_area
            self.save_last_current()
        if force:
            self.hide_remote(force=True)
        else:
            self.hide_remote()
        self.finish_cloud_link_handoff()
        # Never carry a half-finished double-click into the next summon.
        # Delayed delete callbacks must not resurrect a previously hidden UI.
        self._cascade_dismiss_generation = getattr(self, '_cascade_dismiss_generation', 0) + 1
        self.hide_history_popup()
        self.expanded_view.hide_favorite_popup()
        self._pending_mouse_activation = None
        self._pending_mouse_foreground = None
        if self.menu:self.menu.close()
        self.save_window_height()
        self.hover_timer.stop()
        if self.can_save_normal_window_geometry():
            self.settings.setValue('position', self.pos())
        self.settings.setValue('page', self.page_id)
        # QWidget.hide()/show() can preserve WindowMaximized. Clear the flag
        # WHILE hidden so reopening uses the normal geometry, with no flash.
        was_maximized = (self.isMaximized()
                         or bool(self.windowState() & Qt.WindowState.WindowMaximized))
        self.hide()
        if was_maximized:
            self._restore_normal_on_show = True
            # Clear Qt's maximized flag, then explicitly restore the underlying
            # hidden frame: clearing the flag alone may preserve its huge size.
            self._maximizing_window = True
            try:
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMaximized)
                self.restore_window_size()
                saved_pos = self.settings.value('position')
                if saved_pos is not None:
                    self.move(saved_pos)
            finally:
                self._maximizing_window = False

    def begin_cloud_link_handoff(self):
        """Keep Launch open but let native OneDrive/Box share UI appear above it."""
        self._cloud_link_handoff = True
        # Win32 z-order only; removing the Qt Tool flag would hide/recreate
        # the launcher and lose the user's Files/navigation position.
        windows.set_window_topmost(int(self.winId()), False)

    def finish_cloud_link_handoff(self):
        """Reinstate normal Launch z-order after the user comes back to it."""
        if not getattr(self, '_cloud_link_handoff', False):
            return
        self._cloud_link_handoff = False
        if self.isVisible() and self.dismiss_on_outside_click:
            windows.set_window_topmost(int(self.winId()), True)

    def app_state(self, state):
        # Opening an Obsidian pop-out or Sakura document temporarily gives
        # focus to a separate process BEFORE Win32 SetParent completes.
        # Keep Launch visible during this bounded handoff only.
        view = getattr(self, 'expanded_view', None)
        panel = getattr(view, 'studio_preview', None)
        if (panel is not None and
                (getattr(panel, 'external_embedding_pending', lambda: False)()
                 or getattr(panel, 'external_embedded_active', lambda: False)())):
            # Qt can report ApplicationInactive when a reparented Electron
            # child gains focus. Do not dismiss the visible Launch workspace.
            return
        if getattr(self, '_cloud_link_handoff', False):
            # Provider dialog is a separate process. It should own the front
            # while this visible Launcher stays alive behind it. Resume the
            # usual always-on-top behavior only when Launch regains focus.
            if (state == Qt.ApplicationState.ApplicationActive
                    and self.isActiveWindow()):
                self.finish_cloud_link_handoff()
            return
        # A native recycle-bin operation or QMessageBox can briefly deactivate
        # the main Tool window. Do not dismiss its folder menu mid-operation.
        context = getattr(self, '_launch_context_menu', None)
        if (getattr(self, '_filesystem_dialog_depth', 0)
                or QApplication.activeModalWidget() is not None
                or (context is not None and context.isVisible())):
            return
        if state == Qt.ApplicationState.ApplicationInactive and self.isVisible():
            # Showing/clicking a non-activating confirmation Tool may briefly
            # deactivate Launch. Do not interpret that as the user's answer.
            hand = getattr(getattr(self, 'remote_window', None), 'shuriken_button', None)
            if (getattr(hand, '_pending_confirmation', None) is not None
                    or getattr(hand, '_drag_start', None) is not None):
                return
            if getattr(self, 'dismiss_on_outside_click', True):
                hide_remote = getattr(self, 'hide_remote', None)
                if callable(hide_remote):
                    hide_remote()
                self.dismiss()
            else:
                # Keep the main window, but do not strand independent tool
                # columns or history popups above another application.
                self.hide_history_popup()
                if self.menu:
                    self.menu.close()
                self.expanded_view.hide_favorite_popup()

    def page_key(self, event):
        # Only Ctrl+Fn changes Page; plain F2/F5 belong to file operations.
        if event.modifiers()!=Qt.KeyboardModifier.ControlModifier:return False
        index=event.key()-Qt.Key.Key_F1
        if 0<=index<12:
            self.switch_page(index);return True
        return False

    def rename_current_middle_item(self):
        """F2 edits the selected file/folder in Files' second column only."""
        view = self.expanded_view
        if view.isVisible():
            view.rename_selected_middle_item()

    def refresh_current_middle_folder(self):
        """F5 uses the Files reload button's state-preserving operation."""
        view = self.expanded_view
        if view.isVisible():
            view.refresh_files_view()

    def switch_page(self, index):
        if index>=self.tabs.count():return
        self._nav_before_change()
        self._nav_transition = True
        if self.menu:self.menu.close()
        self.hover_timer.stop();self.pending_menu_item=None
        self.stack=[];self.selection=None;self.checked.clear()
        self.tabs.setCurrentIndex(index)
        self.search.clear();self.render();self.search.setFocus()
        self._nav_transition = False
        self._nav_after_change()

    def page_changed(self,index):
        if self.data and index>=0:
            self._nav_before_change()
            self.page_id=self.pages[index]['page_id'];self.stack=[];self.selection=None;self.checked.clear();self.render()
            self._nav_after_change()

    def children(self,row=None):
        if row and row.get('item_kind')=='directory':
            path=Path(self.expander().expand(row['launch_browse_target']))
            result=[]
            for p in sort_browser_entries(path):
                result.append(dict(item_id=str(p),title=p.name,description=str(p),item_kind='directory' if p.is_dir() else 'command',icon_key='folder.yellow' if p.is_dir() else 'file',launch_browse_target=str(p),launch_actions=[{'launch_action_type':'Open','launch_target':str(p)}],_file=str(p),**({'_browse_file': str(p)} if p.is_file() else {})))
            return result
        parent=row['item_id'] if row else ''
        return sorted([x for x in self.data['items'] if x.get('enabled',True) and not x.get('shuriken_only', False) and x['page_id']==(row['page_id'] if row else self.page_id) and x.get('parent_item_id','')==parent],key=lambda x:x.get('sort_order',0))

    def displayed_children(self, parent):
        """Skip redundant singleton folder levels for browser bookmarks only."""
        return visible_bookmark_children(parent, self.children)

    def set_list_column_mode(self, searching):
        """Use separate persistent widths for the ordinary menu and search.

        The main menu has a hidden header: its first/second-column boundary
        is a draggable grip and the second column fills the available space.
        Search mode retains both independently draggable header sections.
        """
        mode = 'result' if searching else 'main'
        if self._column_mode == mode:
            return
        self._column_mode = mode
        self._main_width_drag = None
        self._main_column_hover = False
        self.list.viewport().unsetCursor()
        self.list.viewport().update()
        self._applying_column_layout = True
        try:
            if searching:
                for column, default in ((0, 180), (1, 180)):
                    saved = self.saved_dimension(
                        self.settings.value(f'result_width_{column}', default),
                        default, 70, 2000)
                    self.list.setColumnWidth(column, saved)
            else:
                first = self.saved_dimension(self.settings.value('main_width_0', 235),
                                             235, 70, 2000)
                self.list.setColumnWidth(0, first)
                self.fill_main_second_column()
        finally:
            self._applying_column_layout = False

    def fill_main_second_column(self):
        """Keep the main menu at two full-width columns without a header."""
        if getattr(self, '_column_mode', None) != 'main':
            return
        viewport_width = self.list.viewport().width()
        if viewport_width < 150:  # Not laid out yet (during construction).
            return
        minimum = 70
        first = self.list.columnWidth(0)
        if first > viewport_width - minimum:
            first = max(minimum, viewport_width - minimum)
            self.list.setColumnWidth(0, first)
        second = max(minimum, viewport_width - first)
        if self.list.columnWidth(1) != second:
            self.list.setColumnWidth(1, second)

    def save_result_column_width(self, column, old_width, new_width):
        # Presentation settings only; never mutate the Launch DataJSON.
        if getattr(self, '_applying_column_layout', False) or new_width < 70:
            return
        if self._column_mode == 'result' and column in (0, 1):
            self.settings.setValue(f'result_width_{column}', new_width)
        elif self._column_mode == 'main' and column == 0:
            self.settings.setValue('main_width_0', new_width)
            self._applying_column_layout = True
            try:
                self.fill_main_second_column()
            finally:
                self._applying_column_layout = False

    def _main_divider_hit(self, x):
        if (self._column_mode != 'main' or getattr(self, 'selection', None) is not None
                or self.list.viewport().width() < 150):
            return False
        divider = self.list.columnViewportPosition(1)
        return abs(x - divider) <= 6

    def handle_main_column_resize(self, event):
        """Resize hidden-header columns by dragging the boundary in the list.

        The event filter is installed on the viewport. All unrelated row
        interactions (selection, launch, order drag) fall through unchanged.
        """
        kind = event.type()
        viewport = self.list.viewport()
        if kind == QEvent.Type.Resize:
            if self._column_mode == 'main' and not self._applying_column_layout:
                self._applying_column_layout = True
                try:
                    self.fill_main_second_column()
                finally:
                    self._applying_column_layout = False
            return False
        if kind == QEvent.Type.Leave and self._main_width_drag is None:
            self._main_column_hover = False
            viewport.unsetCursor()
            viewport.update()
            return False
        if kind not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress,
                        QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            return False
        x = event.position().toPoint().x()
        dragging = self._main_width_drag is not None
        hot = dragging or self._main_divider_hit(x)
        if hot != self._main_column_hover:
            self._main_column_hover = hot
            viewport.update()
        if hot:
            viewport.setCursor(Qt.CursorShape.SplitHCursor)
        else:
            viewport.unsetCursor()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and hot:
            self._main_width_drag = (x, self.list.columnWidth(0))
            viewport.grabMouse()
            self.hover_timer.stop()
            self.pending_menu_item = None
            event.accept()
            return True
        if kind == QEvent.Type.MouseMove and dragging:
            start_x, start_width = self._main_width_drag
            width = max(70, min(viewport.width() - 70, start_width + x - start_x))
            if width != self.list.columnWidth(0):
                self.list.setColumnWidth(0, width)
            event.accept()
            return True
        if kind == QEvent.Type.MouseButtonRelease and dragging and event.button() == Qt.MouseButton.LeftButton:
            self._main_width_drag = None
            viewport.releaseMouse()
            self.settings.setValue('main_width_0', self.list.columnWidth(0))
            event.accept()
            return True
        if kind == QEvent.Type.MouseButtonDblClick and hot:
            event.accept()
            return True
        return False

    def sort_search_column(self, column):
        if column not in (0, 1) or not self.search.text().strip():
            return
        if self.result_sort_column == column:
            self.result_sort_desc = not self.result_sort_desc
        else:
            self.result_sort_column = column
            self.result_sort_desc = False
        self.settings.setValue('result_sort_column', column)
        self.settings.setValue('result_sort_desc', self.result_sort_desc)
        # Never rely on QTreeWidget.sortItems() while Qt sorting is disabled.
        # Rebuild from explicitly sorted visible column values.
        self.render()

    def apply_search_sort(self):
        if self.result_sort_column < 0 or not self.search.text().strip():
            return
        set_list_sort(self.list.header(), self.result_sort_column, self.result_sort_desc)
        # Items are already sorted by sort_search_pairs() before insertion.

    def _read_expanded_options(self):
        # Configuration chooses IDs, never displayed captions or ViewDef.
        path = LAUNCH_HOME / 'config' / 'expanded_view_options.json'
        try:
            import json
            if path.is_file():
                return normalize_options(json.loads(path.read_text(encoding='utf-8-sig')))
        except (OSError, ValueError) as exc:
            DIAG.warning('EXPANDED_VIEW invalid config: %s', exc)
        return normalize_options(None)

    def toggle_expanded_view(self):
        self.set_view_mode('classic' if self.view_mode == 'expanded' else 'expanded')

    def set_view_mode(self, mode):
        if mode not in ('classic', 'expanded') or mode == self.view_mode:
            return
        self.save_window_size()
        if self.menu:
            self.menu.close()
        self.hide_history_popup()
        self.view_mode = mode
        self.settings.setValue('view_mode', mode)
        self.settings.sync()
        self.restore_window_size()
        geometry = self.screen().availableGeometry()
        x = max(geometry.left(), min(self.x(), geometry.right() - self.width() + 1))
        y = max(geometry.top(), min(self.y(), geometry.bottom() - self.height() + 1))
        self.move(x, y)
        self.render()
        self.search.setFocus()

    def prepare_browser_before_first_show(self):
        """Initialize the embedded Browser while the launcher is still hidden.

        Creating Qt WebEngine while the main window is visible can cause a
        native-window flash.  Preloading after Files is shown only moves that
        flash from the Browser click to startup, so do it before any show().
        """
        if self.webview_settings.get('mode') != 'embedded':
            return
        if self.isVisible() or self.expanded_view.web_view is not None:
            return
        try:
            self.expanded_view.prewarm_browser()
        except Exception:
            # The launcher must remain usable even without Qt WebEngine.
            DIAG.exception('BROWSER_PREWARM before first show failed')

    def update_expanded_visibility(self):
        if not hasattr(self, 'expanded_view') or self.data is None:
            return
        self.expanded_options = self._read_expanded_options()
        targets = expanded_targets(self.data.get('items', []), self.expanded_options)
        active = should_expand(view_mode=self.view_mode, page_id=self.page_id,
                               query=self.search.text(), stack=self.stack,
                               selection=self.selection, options=self.expanded_options,
                               available=targets is not None)
        # A global query in Browser/other workspaces still uses the legacy
        # list; do not silently switch away from an active Browser session.
        if self.search.text().strip() and self.expanded_view._workspace_mode != 'files':
            active = False
        if active:
            roots, left, right = targets
            query = self.search.text().strip()
            # Leaving a search must NOT rebuild Files Exp: a mouse click in
            # Exp already selected its destination, and set_roots() would
            # replace that QModelIndex with the previous folder/first root.
            # Restore just the List presentation when underlying DATA is the
            # same; a genuinely reloaded JSON still gets the full refresh.
            same_data = (self.expanded_view.isVisible() and
                         getattr(self.expanded_view, '_search_data_ref', None) is self.data)
            leaving_search = (not query and same_data and
                              getattr(self.expanded_view, '_main_search_active', False))
            if not query:
                self.expanded_view.leave_global_search_results()
            # Search edits update only one List projection. Rebuilding Files
            # Exp/buttons on *every typed character* is both slow and can
            # reset the keyboard/mouse target. A new DATA object still forces
            # a full refresh to pick up reloaded Launch JSON.
            cached = (query and same_data and
                      getattr(self.expanded_view, '_main_search_active', False))
            if leaving_search:
                self.expanded_view.refresh_middle(presentation_only=True)
            elif not cached:
                self.expanded_view.refresh(roots, left, right, self.expanded_options)
            if query and self.selection is None:
                self.expanded_view.show_global_search_results(
                    getattr(self, '_global_search_result_pairs', ()),
                    self.search.text().strip())
            self.footer.setText(
                '↑↓ 選択   → 進む   ← 第2列先頭   Enter 実行   Esc 閉じる'
                if self.files_root_hidden_mode and self.expanded_view._workspace_mode == 'files'
                else '↑↓ 選択   → 進む   ← 戻る   Enter 実行   Tab エリア切替   Esc 閉じる')
        self.list.setVisible(not active)
        if not active:
            self.expanded_view.leave_global_search_results()
            self.expanded_view.hide_favorite_popup()
        self.expanded_view.setVisible(active)
        self.update_header_tab_width()
        self.update_files_item_count()
        self._nav_update_buttons()
        showing_classic = self.view_mode == 'expanded'
        self.mode_button.setText('Compact' if showing_classic else 'Three-layer')
        self.mode_button.setIcon(view_mode_icon('classic' if showing_classic else 'expanded',
                                                self.color_theme))
        self.mode_button.setToolTip(
            'Files／Browserの設定Pageで展開ビューを使えます' if self.view_mode == 'expanded'
            and self.page_id != self.expanded_options['page_id'] else
            '従来表示とFiles／ブックマーク同時表示を切替')
        self.compact_mode_action.setText(
            'Compact表示へ切り替え' if self.view_mode == 'expanded'
            else 'Files／Browser表示へ切り替え')

    def open_expanded_cascade(self, row, widget, item=None):
        # Transient deep menu reuses Launcher's existing actions/keyboard logic.
        if self.menu:
            self.menu.close()
        self.hover_timer.stop()
        menu_type = AppCascadeMenu if row.get('launch_source') == 'installed_apps' else CascadeMenu
        self.menu = menu_type(parent=self, launcher=self)
        self.menu.open_mode = 'keyboard'
        self.menu.compact_files_cascade = (row.get('item_kind') == 'directory'
                                           and not row.get('launch_source') == 'browser_bookmarks')
        # Only Three-layer bookmark cascades use the slimmer popup. Nested
        # children inherit the limit; all other popup widths remain untouched.
        view = getattr(self, 'expanded_view', None)
        is_bookmark = (view is not None and widget is view.right.tree)
        self.menu.bookmark_navigation = (is_bookmark or bool(
            row.get('_browser_bookmark') or row.get('launch_source') == 'browser_bookmarks'))
        if is_bookmark:
            self.menu.bookmark_compact_width = True
            self.menu.setMaximumWidth(min(self.menu.maximumWidth(), round(CASCADE_MAX_WIDTH * 0.7)))
        # Remember the exact expanded root button / panel row for Left-to-back.
        self.menu.return_focus_widget = widget
        self.menu.return_focus_item = item
        self.fill_cascade(self.menu, row)
        if isinstance(widget, QTreeWidget) and item is not None:
            rect = widget.visualItemRect(item)
            pos = widget.viewport().mapToGlobal(QPoint(widget.viewport().width() - 2, rect.top()))
        else:
            # First-level horizontal root buttons open directly BELOW their
            # own LEFT edge (ZIP -> ZIP), not from the button's right edge.
            # CascadeMenu.popup() already clamps the popup to the screen.
            pos = widget.mapToGlobal(QPoint(0, widget.height()))
        self.menu.popup(pos)
        self.menu.setFocus()

    def render(self,*args):
        if not self.data:return
        # A person chosen in global search opens a recipient picker. Keep it
        # while the new query still finds someone in the same choice group,
        # allowing multi-recipient selection. If the user searches for an
        # unrelated file/app/folder, return to normal *global* search instead
        # of leaving an empty recipient-only result list and selection toolbar.
        # This runs after the existing IME search debounce, never on preedit.
        query = self.search.text().strip()
        if self.selection is not None and self._global_selection_query is not None:
            choices = (choice for choice in self.data.get('launch_choices', ())
                       if choice.get('enabled', True) and
                       choice.get('group_id') == self.selection.get('launch_selection_group_id'))
            if leave_global_choice_selection(query, self._global_selection_query, choices):
                self.selection = None
                self.checked.clear()
                self._global_selection_query = None
                self._global_selection_choice_ids = None
        # Stop this brief reaction when switching pages, views or search terms.
        self.hide_root_left_feedback()
        self.hover_timer.stop();self.pending_menu_item=None
        self.selection_tools.setVisible(self.selection is not None)
        self.selection_send_button.setEnabled(bool(self.selection and self.checked))
        query=self.search.text().strip()
        self.set_list_column_mode(bool(query))
        self.list.setHeaderHidden(not bool(query))
        self.list.header().setSortIndicatorShown(bool(query) and self.result_sort_column >= 0)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if query else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.clear_row_hover()
        self.list.set_wheel_current_visual(False)
        self._classic_wheel_edge_active = False
        self._classic_wheel_remainder = 0
        self.list.blockSignals(True);self.list.clear()
        self.list.order_enabled=not query and not self.selection and not (self.stack and (self.stack[-1]['item_kind']=='directory' or self.stack[-1].get('launch_source') in {'installed_apps','browser_bookmarks'} or self.stack[-1].get('_browser_bookmark'))) 
        self.list.order_rows=[]
        self.list.order_page=self.page_id
        self.list.order_parent=self.stack[-1]['item_id'] if self.stack else ''
        try:
            if self.selection:
                candidates=sorted([c for c in self.data.get('launch_choices',[]) if c.get('enabled',True) and c['group_id']==self.selection['launch_selection_group_id']],key=lambda c:c.get('sort_order',0))
                # Search display fields, not serialized JSON: a choice_id like
                # import_mail_000004 must not make se001 match '(003 or 004)'.
                # A global query may have matched only the owner's folder
                # path (e.g. "SE部"), not a contact's own name/address. After
                # clicking a checkbox, keep the exact original hit rows;
                # subsequent queries still filter the contact fields normally.
                visible_choices = filtered_selection_choices(
                    candidates, query, self._global_selection_query,
                    self._global_selection_choice_ids)
                pairs=[(c,'') for c in visible_choices]
            elif query:
                pairs=searchable_rows(self.data, query, bookmark_browser=self.bookmark_browser)
                try:
                    self.file_index_settings = file_index.load_options(self.file_index_options_path)
                except (OSError, ValueError) as exc:
                    DIAG.warning('FILE_INDEX search options invalid: %s', exc)
                    self.file_index_settings = {'index_mode': 'off', 'enabled': False}
                if file_index.index_mode(self.file_index_settings) != 'off':
                    for hit in file_index.search_index(
                            self.file_index_db, query,
                            self.file_index_settings['search_limit'],
                            entry_type='both'):
                        # Folder hits are derived from eligible file rows.
                        is_folder = hit['extension'] == ''
                        if is_folder:
                            row = dict(item_id='__folder_index_'+hit['path'],
                                       title=hit['name'], description=hit['directory'],
                                       item_kind='directory', icon_key='folder.yellow',
                                       _file=hit['path'],
                                       launch_browse_target=hit['path'],
                                       launch_actions=[{'launch_action_type':'Open',
                                                        'launch_target':hit['path']}])
                            pairs.append((row, 'フォルダー索引'))
                        else:
                            row = dict(item_id='__file_index_'+hit['path'],
                                       title=hit['name'], description=hit['directory'],
                                       item_kind='command', icon_key='file',
                                       _indexed_file=hit['path'], _file=hit['path'])
                            pairs.append((row, 'ファイル索引'))
            else:pairs=[(x,'') for x in (self.displayed_children(self.stack[-1]) if self.stack else self.children())]
            if query and self.result_sort_column in (0, 1):
                pairs = sort_search_pairs(pairs, self.result_sort_column,
                                          self.result_sort_desc, selection=bool(self.selection))
            # The classic QTreeWidget is still the source of truth for the
            # legacy Mail/JSON-selection flow. Files List consumes this SAME
            # result set through a display projection, not another search.
            self._global_search_result_pairs = (list(pairs) if query and
                                                self.selection is None else [])
            if self.list.order_enabled:self.list.order_rows=[row for row,path in pairs]
            for row,path in pairs:
                title, desc = display_columns(row, path, selection=bool(self.selection))
                # Selection mode uses a QLineEdit as the sole visible painter
                # for column 1.  Keeping desc as QTreeWidgetItem text would
                # paint a second, overlapping line of emojis beneath the
                # transparent editor.  The source row and tooltip keep desc.
                q=QTreeWidgetItem([title, '' if self.selection else desc]);q.setData(0,Qt.ItemDataRole.UserRole,row)
                q.setToolTip(0,row['title']);q.setToolTip(1,row.get('description','') if row.get('_browser_bookmark') else desc)
                q.setIcon(0,self.row_icon(row))
                q.setForeground(1,QColor('#647f71' if self.color_theme == 'light' else '#a6b4c7'))
                if self.selection or row.get('_search_selection_owner'):
                    q.setFlags(q.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                    q.setCheckState(0,Qt.CheckState.Checked if self.selection and row['choice_id'] in self.checked else Qt.CheckState.Unchecked)
                self.list.addTopLevelItem(q)
                if self.selection:
                    # A read-only editor (not a label) lets users select just
                    # part of a long emoji/text value and Ctrl+C/right-click
                    # Copy, without editing Launch's JSON or checking the row.
                    # Only the selection palette gets these editors: the normal
                    # menu/search list keeps its native hover/reorder behavior.
                    description = QLineEdit(desc, self.list)
                    description.setObjectName('choiceDescriptionReadonly')
                    description.setReadOnly(True)
                    description.setFrame(False)
                    description.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
                    description.setCursor(Qt.CursorShape.IBeamCursor)
                    description.setToolTip(desc)
                    description.setStyleSheet(
                        'QLineEdit#choiceDescriptionReadonly {'
                        'background:transparent; border:none; border-radius:0;'
                        'margin:0; padding:0 2px;'
                        'color:' + ('#47675a' if self.color_theme == 'light' else '#b4c9c5') + ';'
                        'selection-background-color:#669dde;'
                        'selection-color:#ffffff; }')
                    self.list.setItemWidget(q, 1, description)
            # Sort only matched search results.  Ordinary groups retain their
            # persisted manual sort_order and mouse drag operations.
            if query:self.apply_search_sort()
            if self.list.topLevelItemCount():self.list.setCurrentItem(self.list.topLevelItem(0))
            self.footer.setText(('↑↓ 移動  →/Space 選択  ← 戻る  F12 入力  '+str(len(self.checked))+'件') if self.selection else (' / '.join(x['title'] for x in self.stack) or '↑↓ 選択   → 展開/実行   Enter 実行   Ctrl+F1〜F12 / Ctrl+PageUp/Down Page切替'))
        except Exception as e:self.error(e)
        finally:self.list.blockSignals(False)
        self.update_expanded_visibility()

    def check_changed(self,item,col):
        if not self.selection:
            row = item.data(0, Qt.ItemDataRole.UserRole)
            if row and row.get('_search_selection_owner'):
                self.activate(row)
            return
        if self.selection:
            key=item.data(0,Qt.ItemDataRole.UserRole)['choice_id']
            if item.checkState(0)==Qt.CheckState.Checked:self.checked.add(key)
            else:self.checked.discard(key)
            self.footer.setText(f'↑↓ 移動  →/Space 選択  ← 戻る  F12 入力  {len(self.checked)}件')
            self.selection_send_button.setEnabled(bool(self.checked))

    def select_all(self, selected):
        if not self.selection:return
        # Only affect the currently visible/filter-matched candidates.
        # Preserve checks outside the current filter for deliberate multi-step
        # selections; never silently select or clear hidden recipients.
        visible_ids = {self.list.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)['choice_id']
                       for i in range(self.list.topLevelItemCount())}
        self.checked = update_visible_checks(self.checked, visible_ids, selected)
        self.render()
        self.list.setFocus()

    def _nav_state(self):
        current = self.list.currentItem()
        row = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        return dict(page_id=self.page_id, stack=tuple(self.stack),
                    selection=self.selection, checked=frozenset(self.checked),
                    global_selection_query=(self._global_selection_query if self.selection else None),
                    global_selection_choice_ids=(self._global_selection_choice_ids if self.selection else None),
                    query=self.search.text(), current_item_id=row.get('item_id') if row else None,
                    focus=('tabs' if self.tabs.hasFocus() else
                           'search' if self.search.hasFocus() else 'list'))

    def _nav_update_buttons(self):
        explorer = (hasattr(self, 'expanded_view') and
                    self.expanded_view.isVisibleTo(self))
        if hasattr(self, 'nav_forward_button'):
            self.nav_forward_button.setVisible(explorer)
            self.nav_forward_button.setEnabled(
                explorer and self.expanded_view.directory_history.can_forward)
        self.nav_back_button.setEnabled(
            self.expanded_view.directory_history.can_back
            if explorer else self.view_history.can_back)
        self.nav_back_button.setToolTip(
            'Filesのフォルダー履歴を戻る' if explorer else '前の画面に戻る')
        # Home is always available even if currently at the root.
        self.nav_home_button.setEnabled(bool(getattr(self, 'pages', None)))

    def _nav_reset(self):
        self._nav_search_timer.stop()
        self.view_history.reset(self._nav_state())
        self._nav_update_buttons()

    def _nav_flush_search(self):
        self._nav_search_timer.stop()
        if self._nav_restoring or self._nav_transition or not self.data:
            return
        self.view_history.push(self._nav_state())
        self._nav_update_buttons()

    def _nav_before_change(self):
        if self._nav_restoring or self._nav_transition:
            return
        self._nav_flush_search()
        self.view_history.update_current(self._nav_state())

    def _nav_after_change(self):
        if self._nav_restoring or self._nav_transition:
            return
        self._nav_search_timer.stop()
        self.view_history.push(self._nav_state())
        self._nav_update_buttons()

    def _nav_restore(self, state):
        self._nav_search_timer.stop()
        self._nav_restoring = True
        try:
            self.hide_history_popup()
            self.hover_timer.stop()
            self.pending_menu_item = None
            if self.menu:
                self.menu.close()
            # A configuration reload invalidates the history, so all row
            # objects here belong to the current data snapshot.
            page_ids = [page['page_id'] for page in self.pages]
            if state['page_id'] not in page_ids:
                return
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(page_ids.index(state['page_id']))
            self.tabs.blockSignals(False)
            self.page_id = state['page_id']
            self.stack = list(state['stack'])
            self.selection = state['selection']
            self.checked = set(state['checked'])
            self._global_selection_query = state.get('global_selection_query')
            self._global_selection_choice_ids = state.get('global_selection_choice_ids')
            self.search.setText(state['query'])
            self.render()
            target_id = state.get('current_item_id')
            for index in range(self.list.topLevelItemCount()):
                item = self.list.topLevelItem(index)
                row = item.data(0, Qt.ItemDataRole.UserRole)
                if row and row.get('item_id') == target_id:
                    self.list.setCurrentItem(item)
                    break
            focus = state.get('focus')
            if focus == 'tabs':
                self.tabs.setFocus(Qt.FocusReason.ShortcutFocusReason)
            elif focus == 'search':
                self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
            else:
                self.list.setFocus(Qt.FocusReason.ShortcutFocusReason)
        finally:
            self._nav_restoring = False
            self._nav_update_buttons()

    def navigate_back(self):
        if self.expanded_view.isVisible():
            self.expanded_view.history_back()
            return
        self._nav_flush_search()
        state = self.view_history.back()
        if state is not None:
            self._nav_restore(state)
        else:
            self._nav_update_buttons()

    def navigate_forward(self):
        """Only the Explorer directory stack has a Forward action."""
        if self.expanded_view.isVisible():
            self.expanded_view.history_forward()

    def open_bookmark_web_view(self, row):
        """Route bookmark URLs to WebView ONLY when embedded mode is enabled."""
        if self.webview_settings.get('mode') != 'embedded':
            return False  # Existing Open action handles the external browser.
        if (not self.expanded_view.isVisible() or
                not self.expanded_view.is_bookmark_row(row)):
            return False
        url = bookmark_web_url(row)
        if not url:
            return False
        # A bookmark picked in a nested cascade must honor the same choice
        # as a direct click in the left Bookmarks pane. Remote Browser's own
        # popup destination is handled separately in run_menu_item().
        if getattr(self.expanded_view, 'bookmark_new_tab', False):
            return self.expanded_view.show_web_url(url, new_tab=True)
        return self.expanded_view.show_web_url(url, new_tab=False)

    def navigate_home(self):
        if not self.data or not self.pages:
            return
        # HOME is a location change, not a filter applied inside the Search
        # Location. Clear the main query for toolbar, physical Home key and
        # Remote alike BEFORE selecting the configured Exp root.
        search = getattr(self, 'search', None)
        if search is not None and search.text().strip():
            self._live_search_timer.stop()
            self.hide_history_popup()
            search.clear()
        # A selection palette (emoji / recipients) or a classic Page can hide
        # the Files workspace even while Three-layer mode is selected. HOME
        # still means Files Exp home, not Page[0] (ZIP / Quick). Restore the
        # configured workspace Page before applying the existing HOME contract.
        if getattr(self, 'view_mode', None) == 'expanded' and not self.expanded_view.isVisible():
            options = self._read_expanded_options()
            workspace_page = options.get('page_id')
            page_index = next((i for i, page in enumerate(self.pages)
                               if page.get('page_id') == workspace_page
                               and page.get('enabled', True)), None)
            if page_index is not None:
                self._nav_before_change()
                self._nav_restoring = True
                try:
                    self.hide_history_popup()
                    if self.menu:
                        self.menu.close()
                    self.hover_timer.stop()
                    self.pending_menu_item = None
                    self.stack = []
                    self.selection = None
                    self.checked.clear()
                    self._global_selection_query = None
                    self._global_selection_choice_ids = None
                    self.page_id = workspace_page
                    self.tabs.blockSignals(True)
                    self.tabs.setCurrentIndex(page_index)
                    self.tabs.blockSignals(False)
                    self.search.clear()
                    self.render()
                finally:
                    self._nav_restoring = False
                self._nav_after_change()
        if self.expanded_view.isVisible():
            # HOME contract (both Launch and Remote): close ALL Files Exp
            # branches, select the first visible Exp root, then show that
            # root's children in Files column 2. Browser tabs remain intact.
            # Reset the tree BEFORE selecting the first row so stale expanded
            # descendants and a previous current folder cannot survive HOME.
            view = self.expanded_view
            view.show_files_view()
            panel = None
            if self.files_exp_embedded_mode:
                panel = view.embedded_files_exp
                if not view._embedded_files_exp_roots_ready:
                    view.reload_embedded_files_exp_roots()
            else:
                remote = getattr(self, 'remote_window', None)
                candidate = getattr(remote, 'files_exp_panel', None)
                panel = candidate if (candidate is not None and candidate.isVisible()) else None
            if panel is not None:
                panel.reset_to_roots()  # Rebuild collapsed roots; persist reset.
            target = (panel.select_first_root_for_home()
                      if panel is not None else None)
            navigated = False
            if target is not None:
                kind, directory = target
                if kind == 'pc':
                    navigated = self.navigate_files_exp_pc()
                elif kind == 'folder':
                    navigated = self.navigate_files_exp_folder(directory)
                elif kind == 'virtual':
                    navigated = self.navigate_virtual_launch_folder(directory)
            if not navigated:
                # Compatibility fallback for configurations with no Files Exp
                # model (classic/hidden first column, no Remote open).
                first = view.left.tree.topLevelItem(0)
                if first is not None:
                    view.left.tree.setCurrentItem(first)
                    view.choose_files(first, 0)
            # HOME always leaves the controller in the selected Exp row.
            # In particular, do not focus Files List merely because the
            # embedded first column is enabled.
            self.remote_focus_area('files_exp' if panel is not None else
                                   ('directory' if self.files_root_hidden_mode else 'files'))
            # The controller highlight alone is not Qt keyboard focus. HOME
            # must leave a real caret/selection in the FIRST Exp row so the
            # very next Down immediately moves through folders.
            if (panel is not None and panel.isVisible()
                    and getattr(panel, 'tree', None) is not None):
                panel.tree.setFocus(Qt.FocusReason.ShortcutFocusReason)
            # HOME from either the main toolbar or Remote returns the floating
            # controller to the BOTTOM of the 1.5-column lane, not its old
            # saved/dragged location. Do not reopen a Remote closed with ×.
            if getattr(self, 'remote_15_mode', False):
                self.queue_remote_15_alignment()
            return
        self._nav_before_change()
        self._nav_restoring = True
        try:
            self.hide_history_popup()
            if self.menu:
                self.menu.close()
            self.hover_timer.stop()
            self.pending_menu_item = None
            self.stack = []
            self.selection = None
            self.checked.clear()
            self.page_id = self.pages[0]['page_id']
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(0)
            self.tabs.blockSignals(False)
            self.search.clear()
            self.render()
            self.list.setFocus(Qt.FocusReason.ShortcutFocusReason)
        finally:
            self._nav_restoring = False
        self._nav_after_change()

    def go_back(self):
        # A selection opened from the expanded Page's first-level menu
        # temporarily switches to the classic choice grid.  When Left (or
        # the on-screen Back button) dismisses that grid, return keyboard
        # focus to its *own* opener, e.g. メール宛先, not the hidden classic list.
        # Only direct first-level children qualify: nested menus retain their
        # established one-level-back behaviour and classic mode is unchanged.
        expanded_return_root = None
        if (self.selection and self.view_mode == 'expanded' and not self.stack
                and not self.search.text().strip()):
            parent_id = self.selection.get('parent_item_id')
            view = getattr(self, 'expanded_view', None)
            if (parent_id and view is not None
                    and any(row.get('item_id') == parent_id for row in view.root_rows)):
                expanded_return_root = parent_id
        self._nav_before_change()
        if self.selection:
            self.selection = None; self.checked.clear()
        elif self.stack:
            self.stack.pop()
        self.search.clear(); self.render()
        if expanded_return_root and self.expanded_view.isVisible():
            self.expanded_view.focus_root(item_id=expanded_return_root)
        else:
            self.list.setFocus()
        self._nav_after_change()

    def hide_root_left_feedback(self):
        """Dismiss the harmless left-edge reaction when the view changes."""
        timer = getattr(self, '_root_left_feedback_timer', None)
        if timer is not None:
            timer.stop()
        bubble = getattr(self, '_root_left_feedback', None)
        if bubble is not None:
            bubble.hide()

    def show_root_left_feedback(self):
        """Brief, silent balloon for Left at the root's first row.

        It is a child of the list viewport, not an OS tooltip/popup: it never
        acquires keyboard focus and never interferes with Page-tab arrows.
        """
        bubble = getattr(self, '_root_left_feedback', None)
        if bubble is None:
            bubble = QLabel('🎺 ぱふぅ〜！！', self.list.viewport())
            bubble.setObjectName('rootLeftFeedback')
            bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bubble.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bubble.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._root_left_feedback = bubble
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(bubble.hide)
            self._root_left_feedback_timer = timer
        if self.color_theme == 'light':
            bubble.setStyleSheet('QLabel#rootLeftFeedback { '
                'background:#ecf5ff; color:#263f58; border:1px solid #85adcf; '
                'border-radius:12px; padding:7px 13px; font-size:15px; '
                'font-weight:600; }')
        else:
            bubble.setStyleSheet('QLabel#rootLeftFeedback { '
                'background:#2f4961; color:#f3f8ff; border:1px solid #85aed8; '
                'border-radius:12px; padding:7px 13px; font-size:15px; '
                'font-weight:600; }')
        bubble.adjustSize()
        viewport = self.list.viewport()
        current = self.list.currentItem()
        row_rect = self.list.visualItemRect(current) if current is not None else QRect()
        # Sit just below the first row, towards its right side. Keep the
        # balloon completely inside the viewport on narrow windows.
        x = max(4, min(viewport.width() - bubble.width() - 4,
                       (viewport.width() - bubble.width()) // 2))
        y = max(4, min(viewport.height() - bubble.height() - 4,
                       row_rect.bottom() + 6))
        bubble.move(x, y)
        bubble.show()
        bubble.raise_()
        self._root_left_feedback_timer.start(800)

    def at_root_first_row(self):
        """Only the unfiltered root's actual first row has a left edge."""
        return (self.in_root_page_navigation()
                and self.list.topLevelItemCount() > 0
                and self.list.currentItem() is self.list.topLevelItem(0))

    def record_main_hover_motion(self, point, now=None):
        """Keep a short, viewport-local mouse trail; no synthetic events."""
        now = time.monotonic() if now is None else now
        recent = [(t, p) for t, p in getattr(self, '_main_hover_motion', ())
                  if now - t <= .18]
        recent.append((now, point))
        self._main_hover_motion = recent[-20:]

    def main_hover_heading_to_cascade(self):
        """Protect diagonal travel into an open right-hand column only."""
        recent = getattr(self, '_main_hover_motion', ())
        if len(recent) < 2:
            return False
        start, end = recent[0][1], recent[-1][1]
        dx, dy = end.x() - start.x(), end.y() - start.y()
        return dx >= 10 and dx * 2 >= abs(dy)

    def hover(self,q,col):
        if getattr(self, '_classic_wheel_processing', False):
            return  # Scrolling beneath a fixed cursor is not a real hover.
        if self.selection or QApplication.mouseButtons() & Qt.MouseButton.LeftButton or getattr(self.list,'order_dragging',False):return
        current = self.menu if self.menu is not None and self.menu.isVisible() else None
        # Hovering from one root row to another should use the configured
        # latency. A longer protection window is only needed when the cursor
        # is actually travelling diagonally toward the existing child column.
        switching = current is not None and current.owner_item is not q
        if not switching:
            self.list.setCurrentItem(q)
        self.pending_menu_item=q
        delay = int(self.data.get('launch_hover_delay_ms',250))
        if switching and self.main_hover_heading_to_cascade():
            delay = max(delay, 650)
        self.hover_timer.start(delay)

    def open_hover(self):
        q=self.pending_menu_item
        if q and self.isVisible():
            row=q.data(0,Qt.ItemDataRole.UserRole)
            if row.get('item_kind') in {'category','directory'}:
                if self.list.itemAt(self.list.viewport().mapFromGlobal(QCursor.pos()))==q:
                    self.list.setCurrentItem(q)
                    self.cascade(row,q,"hover")

    def check_hover_menus(self, pos=None, now=None):
        # When a context menu owns the pointer, the underlying cascade must
        # remain visible and highlighted, not time out as if mouse left it.
        context = getattr(self, '_launch_context_menu', None)
        if getattr(self, '_filesystem_dialog_depth', 0) or (context is not None and context.isVisible()):
            return
        pos=QCursor.pos() if pos is None else pos
        now=time.monotonic() if now is None else now
        remote = getattr(self, 'remote_window', None)
        if (remote is not None and remote.isVisible()
                and remote.rect().contains(remote.mapFromGlobal(pos))):
            # A hover-opened cascade must survive travel back to the remote;
            # a menu is dismissed by explicit commands, not the wheel hotspot.
            column = self.menu
            while column is not None and column.isVisible():
                column.outside_since = None
                column = column.child
            return
        # Stop delayed opens as soon as their originating row is left.
        if self.pending_menu_item and self.list.itemAt(self.list.viewport().mapFromGlobal(pos))!=self.pending_menu_item:
            self.hover_timer.stop();self.pending_menu_item=None
        menu=self.menu
        while menu and menu.isVisible():
            if menu.hover_timer.isActive() and menu.actionAt(menu.mapFromGlobal(pos))!=menu.activeAction():menu.hover_timer.stop()
            if menu.open_mode == "hover":
                related=False;desc=menu
                while desc and desc.isVisible():
                    if desc.rect().contains(desc.mapFromGlobal(pos)):related=True;break
                    desc=desc.child
                parent=menu.parentWidget()
                if isinstance(parent,CascadeMenu):
                    related=related or (parent.isVisible() and parent.actionAt(parent.mapFromGlobal(pos))==menu.owner_action)
                elif menu.owner_item:
                    viewport_pos = self.list.viewport().mapFromGlobal(pos)
                    related = related or self.list.visualItemRect(menu.owner_item).contains(viewport_pos)
                    # A pending switch is a mouse *hover*, not a click. While
                    # crossing neighbouring rows toward the open menu, do not
                    # retire the old column ahead of the longer hover delay.
                    related = related or (self.hover_timer.isActive() and
                        self.pending_menu_item is not None and
                        self.list.itemAt(viewport_pos) is self.pending_menu_item)
                if related:menu.outside_since=None
                elif menu.outside_since is None:menu.outside_since=now
                elif now-menu.outside_since >= (
                        .8 if (menu.owner_item is not None and
                               self.list.viewport().rect().contains(
                                   self.list.viewport().mapFromGlobal(pos))) else .25):
                    # Crossing the main list on the way to a tool column must
                    # not dismiss it. Normal departure outside the launcher
                    # keeps the original 250ms responsiveness.
                    menu.close();break
            menu=menu.child

    def persist_order(self, ids, page, parent, selected):
        try:
            self.data,self.mtime=save_order(CONFIG,self.mtime,page,parent,ids)
            self.authored_items=self.data['items']
            self.data=browser_bookmarks.attach(installed_apps.attach(self.data,self.app_records),self.bookmark_browser,self.bookmark_profiles)
            self.render()
            for i in range(self.list.topLevelItemCount()):
                q=self.list.topLevelItem(i)
                if q.data(0,Qt.ItemDataRole.UserRole)['item_id']==selected:self.list.setCurrentItem(q);break
            def refresh(menu):
                if not menu:return
                if menu.child and menu.child.isVisible():
                    refresh(menu.child);return
                if menu.isVisible() and menu.order_enabled:
                    if menu.child:menu.child.close()
                    context=menu.order_context;menu.clear_local_filter();menu.clear();menu.openers.clear()
                    self.fill_cascade(menu,context)
                    # Rebuilding a currently visible column must also restore
                    # its permanently displayed search bar.
                    menu._ensure_local_filter()
                    for action in menu.actions():
                        if action.data() and action.data()['item_id']==selected:menu.setActiveAction(action);break
                else:refresh(menu.child)
            QTimer.singleShot(0,lambda:refresh(self.menu))
            self.footer.setText('表示順を保存しました')
            return True
        except Exception as e:
            self.error('表示順を保存できません: '+str(e));return False

    def initialize_search_ime(self):
        """Initialize default IME without interrupting a history-to-search handoff."""
        if getattr(self, '_history_ime_handoff', False):
            # A Japanese preedit is already underway; forcing halfwidth English
            # on the deferred FocusIn callback would break its composition.
            self._history_ime_handoff = False
            return
        if self.search.hasFocus():
            initialize_halfwidth_english(int(self.search.winId()))

    def focus_search(self, select=True):
        self.hide_history_popup()
        self.hover_timer.stop();self.pending_menu_item=None
        if self.menu:self.menu.close()
        self.activateWindow();self.search.setFocus()
        if select:self.search.selectAll()

    def fill_cascade(self, menu, parent):
        if isinstance(menu,AppCascadeMenu):
            menu.populate(self.children(parent));return
        menu.order_enabled=parent['item_kind']=='category' and parent.get('launch_source') not in {'installed_apps','browser_bookmarks','remote_files_roots','remote_browser_bookmark_roots'} and not parent.get('_browser_bookmark')
        menu.order_page=parent.get('page_id',self.page_id)
        menu.order_parent=parent.get('item_id','')
        menu.order_context=parent
        menu.order_rows=[]
        try:
            if parent.get('launch_source') == 'remote_files_roots':
                # The first column belongs to ExpandedLauncherView, not to
                # the current breadcrumb or a separate configuration tree.
                rows = self._remote_files_first_column_rows()
            elif parent.get('launch_source') == 'remote_browser_bookmark_roots':
                # Exactly the visible Browser bookmark entries, retaining
                # their underlying row identities for nested folder / URL use.
                rows = self._remote_browser_bookmark_rows()
            elif getattr(menu, 'remote_folder_navigation', False) and parent.get('_system_drives_root'):
                # "PC" is a virtual root. Expanded Files resolves it to real
                # drive rows, so re-use that same resolver here.
                rows = self.expanded_view.browser_rows(parent)
            else:
                rows = self.displayed_children(parent)
            if parent.get('launch_source') == 'remote_page':
                rows = visible_remote_page_roots(rows)
            for row in rows:
                folder = row['item_kind'] in {'category','directory'}
                metrics = menu.fontMetrics()
                label, tooltip = cascade_label(
                    row, parent['item_kind'], max(120, menu.maximumWidth() - CASCADE_TEXT_RESERVE),
                    lambda text, width: metrics.elidedText(text, Qt.TextElideMode.ElideRight, width),
                    metrics.horizontalAdvance)
                action = menu.addAction(self.row_icon(row), label)
                action.setToolTip(tooltip)
                action.setData(row)
                if menu.order_enabled:menu.order_rows.append(row)
                if folder:
                    def open_child(mode="keyboard", m=menu, r=row, a=action):
                        # A renamed folder changes QAction.data while this
                        # open callback remains installed. Resolve the CURRENT
                        # row when navigating rather than capturing a dead path.
                        if getattr(m, 'remote_folder_navigation', False):
                            latest = a.data()
                            if isinstance(latest, dict):
                                r = latest
                        if m.child:m.child.close();m.child.deleteLater()
                        m.child=(RemoteFolderCascade if getattr(m, 'remote_folder_navigation', False)
                                 else AppCascadeMenu if r.get('launch_source')=='installed_apps'
                                 else CascadeMenu)(parent=m,launcher=self)
                        if hasattr(m, 'remote_popup_bounds'):
                            m.child.remote_popup_bounds = m.remote_popup_bounds
                        m.child.open_mode=mode;m.child.owner_action=a
                        m.child.bookmark_navigation = getattr(m, 'bookmark_navigation', False)
                        m.child.remote_page_navigation = getattr(m, 'remote_page_navigation', False)
                        m.child.compact_files_cascade = getattr(m, 'compact_files_cascade', False)
                        if getattr(m, 'remote_folder_navigation', False):
                            m.child.remote_folder_root = m.remote_folder_root or m
                        if getattr(m, 'bookmark_compact_width', False):
                            m.child.bookmark_compact_width = True
                            m.child.setMaximumWidth(min(m.child.maximumWidth(),
                                                       round(CASCADE_MAX_WIDTH * 0.7)))
                        self.fill_cascade(m.child,r)
                        # Anchor to the *visible parent menu's* right edge,
                        # not actionGeometry's width (which can be stale after
                        # a local filter or an oversized scroll adaptation).
                        action_rect = m.actionGeometry(a)
                        m.child.popup(m.mapToGlobal(QPoint(m.width() - 1, action_rect.top())))
                        m.child.setFocus()
                    menu.openers[action]=open_child
                    action.triggered.connect(lambda checked=False, fn=open_child:fn())
                else:
                    action.triggered.connect(lambda checked=False,r=row:self.run_menu_item(r))
            if (parent['item_kind']=='directory'
                    and not getattr(menu, 'remote_folder_navigation', False)):
                menu.addSeparator()
                open_folder_action = menu.addAction('このフォルダーを開く',
                                                     lambda: self.run_menu_item(parent))
                # Unlike regular rows, this utility action carries no item data.
                # Right-arrow is the same explicit execution as Enter/click.
                open_folder_action.setProperty('launch_right_arrow_executes', True)
            if menu.isEmpty():
                if parent.get('launch_source')=='browser_bookmarks':
                    menu.addAction('取得結果が空です（取得診断を開く）',self.show_bookmark_diagnostics)
                    menu.addAction('Bookmarksファイルを指定する',self.pick_bookmark_file)
                else:
                    menu.addAction('項目なし').setEnabled(False)
        except Exception as e:menu.addAction(str(e)).setEnabled(False)

    def _ask_overwrite(self, destination, conflicts):
        """Explicit approval for replacing matching files / merging folders."""
        shown = '\n'.join('・' + path.name for path in conflicts[:8])
        if len(conflicts) > 8:
            shown += f'\nほか {len(conflicts) - 8} 件'
        self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
        try:
            return self.ask_remote_confirmation(
                '同名の項目があります',
                f'貼り付け先: {destination}\n\n'
                f'次の {len(conflicts)} 件は既に存在します。\n{shown}\n\n'
                '同名ファイルは上書きし、同名フォルダーは中身を統合しますか？\n'
                '（フォルダー内の無関係なファイルは削除しません）') == QMessageBox.StandardButton.Yes
        finally:
            self._filesystem_dialog_depth -= 1

    def _warn_ambiguous_paste_target(self, message):
        """Tell the user why Paste was blocked; do not touch clipboard/files."""
        self.error(str(message))
        self.show_launch_notice(QMessageBox.Icon.Warning, '貼り付け先を1つ選択してください', str(message))

    @contextmanager
    def filesystem_progress(self, verb, total):
        """One shared indicator for bulk paste/delete; always closed on error."""
        previous = getattr(self, '_filesystem_busy', False)
        self._filesystem_busy = True
        try:
            with processing_display(FilesOperationProgress).display(
                    PROGRESS, verb=verb, total=total, parent=self) as advance:
                yield advance
        finally:
            self._filesystem_busy = previous

    def paste_with_progress(self, plan, *, move=False, overwrite=False):
        """Modal UI, nonblocking worker, no second Paste while running.

        The caller keeps control of clipboard cleanup and view refresh AFTER
        completion, exactly as before. Exceptions keep their original type.
        """
        with self.filesystem_progress('移動' if move else 'コピー', len(plan)) as advance:
            worker = FilesPasteWorker(plan, move, overwrite, self)
            loop = QEventLoop(self)
            outcome = {}

            def success(count):
                outcome['count'] = count
                loop.quit()

            def failure(exc):
                outcome['exception'] = exc
                loop.quit()

            worker.step.connect(advance)
            worker.succeeded.connect(success)
            worker.failed.connect(failure)
            # Start after the nested event loop begins; a tiny copy can finish
            # immediately without racing the loop's first exec().
            QTimer.singleShot(0, worker.start)
            loop.exec()
            worker.wait()
            if 'exception' in outcome:
                raise outcome['exception']
            return outcome['count']

    def _record_transfer_result(self, destination, names):
        """Show a short, confirmed paste highlight shared with Files Exp.

        Paste feedback is *not* a selection or clipboard state. It must end
        automatically even if the user does nothing after the paste.
        Restart one timer per successful paste rather than stacking callbacks
        that might prematurely clear a newer operation's feedback.
        """
        self._latest_pasted_paths = tuple(pasted_paths_for(destination, names))
        panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
        if panel is not None:
            panel.refresh_transfer_visuals()
        embedded = getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None)
        if embedded is not None:
            embedded.refresh_transfer_visuals()
        timer = getattr(self, '_paste_feedback_timer', None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._clear_previous_paste_feedback)
            self._paste_feedback_timer = timer
        timer.start(2500)

    def files_exp_panels(self):
        """Companion and in-window tree share filesystem events, not state.

        The embedded tree may be present even when Remote is never created.
        Avoid treating either panel's transient selection as the write target.
        """
        remote_panel = getattr(getattr(self, 'remote_window', None),
                               'files_exp_panel', None)
        embedded_panel = getattr(getattr(self, 'expanded_view', None),
                                 'embedded_files_exp', None)
        return tuple(panel for panel in (remote_panel, embedded_panel)
                     if panel is not None)

    def notify_folder_mutation(self, *directories):
        """Notify the companion of filesystem changes from EVERY Launch UI.

        Reload only affected, already-visible branches. Unopened branches
        remain lazy and all unrelated expansion state remains intact.
        """
        panels = tuple(panel for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))()
                       if panel.isVisible())
        if not panels:
            return
        seen = set()
        for directory in directories:
            if not directory:
                continue
            folder = Path(directory)
            if not folder.is_dir():
                folder = folder.parent
            key = path_key(folder)
            if key in seen or not folder.is_dir():
                continue
            seen.add(key)
            for panel in panels:
                panel.refresh_directory_branch(str(folder))

    def refresh_main_files_cut_visuals(self):
        """Use the same pending-cut visual in both native Files columns."""
        view = getattr(self, 'expanded_view', None)
        if view is None:
            return
        mime = QApplication.clipboard().mimeData()
        cut = {path_key(p) for p in (clipboard_sources(mime)
                                    if is_cut_clipboard(mime) else ())}
        for pane in (view.left, view.middle):
            tree = pane.tree
            for index in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(index)
                row = view.row_data(item)
                if not row or row.get('item_kind') != 'directory':
                    continue
                raw_path = row.get('launch_browse_target') or row.get('_file')
                if not raw_path:
                    continue
                try:
                    resolved = self.expander().expand(str(raw_path))
                except (OSError, ValueError):
                    continue
                base = self.row_icon(row)
                was_cut = bool(item.data(0, Qt.ItemDataRole.UserRole + 9))
                is_cut = path_key(resolved) in cut
                if is_cut:
                    base = CascadeMenu._subdued_icon(base)
                    if not was_cut:
                        item.setForeground(0, QBrush(QColor('#9ca8af')))
                        item.setData(0, Qt.ItemDataRole.UserRole + 9, True)
                elif was_cut:
                    # Restore an explicit readable text color. Some Windows
                    # Qt styles do not recover drive names after setForeground
                    # with an empty/default QBrush().
                    normal_text = theme_palette(self.color_theme)['text']
                    item.setForeground(0, QBrush(QColor(normal_text)))
                    item.setData(0, Qt.ItemDataRole.UserRole + 9, False)
                item.setIcon(0, base)
        # This is only an icon change; never touch active row/selection.

    def refresh_files_exp_directory(self, directory):
        """Rescan a folder in Files Exp, preserving expanded paths and cursor."""
        for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))():
            panel.refresh_directory_branch(str(directory))

    def refresh_folder_information(self, directory):
        """One explicit Refresh action shared by Files and Remote menus."""
        target = Path(directory)
        if not target.is_dir():
            self.error('更新するフォルダーが見つかりません: ' + str(target))
            return False
        self.refresh_files_exp_directory(target)
        view = getattr(self, 'expanded_view', None)
        if view is not None and view.isVisible():
            current = view.current_directory()
            if current:
                try:
                    belongs = (path_key(current) == path_key(target) or
                               Path(current).resolve().is_relative_to(target.resolve()))
                except (OSError, ValueError):
                    belongs = False
                if belongs:
                    view.refresh_middle()
        # Refresh is itself a completed context action. Show fresh contents
        # in Files/Exp, but never re-open a floating menu after dismissal.
        self.footer.setText('最新の情報に更新しました: ' + str(target))
        return True

    def _clear_previous_paste_feedback(self):
        """End the prior operation's visual result, not its clipboard data.

        Every new filesystem operation starts a fresh feedback cycle. Apply it
        to the whole visible cascade chain: a highlighted row may be in a
        nested directory rather than the menu receiving the new action.
        """
        timer = getattr(self, '_paste_feedback_timer', None)
        if timer is not None:
            timer.stop()
        self._latest_pasted_paths = ()
        panel = getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None)
        if panel is not None:
            panel.refresh_transfer_visuals()
        embedded = getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None)
        if embedded is not None:
            embedded.refresh_transfer_visuals()
        menu = getattr(self, 'menu', None)
        while menu is not None:
            if getattr(menu, '_pasted_feedback_paths', ()):
                menu._pasted_feedback_paths = ()
                menu._refresh_transfer_visuals()
            menu = getattr(menu, 'child', None)

    def paste_into_directory(self, menu, *, destination_override=None):
        """Paste into the folder displayed by the cascade or right-clicked."""
        context = menu._folder_container_row()
        if context is None:
            return
        # A new paste replaces the preceding operation's highlighted result,
        # even when overwrite is cancelled or the paste later fails.
        reset = getattr(self, '_clear_previous_paste_feedback', None)
        if callable(reset):
            reset()
        try:
            destination = (Path(destination_override) if destination_override is not None
                           else Path(self.expander().expand(context['launch_browse_target'])))
            if not destination.is_dir():
                raise ValueError('貼り付け先のフォルダーが存在しません: ' + str(destination))
            clipboard = QApplication.clipboard()
            mime = clipboard.mimeData()
            sources = clipboard_sources(mime)
            move = is_cut_clipboard(mime)
            virtual = is_virtual_file_clipboard(mime) and (
                not sources or any(not src.exists() for src in sources))
            if virtual:
                names = virtual_clipboard_names(mime)
                preflight_virtual_destination(destination, names, allow_existing=True)
                existing = {entry.name.casefold(): entry for entry in destination.iterdir()}
                conflicts = [existing[name.casefold()] for name in names or ()
                             if name.casefold() in existing]
                if conflicts and not self._ask_overwrite(destination, conflicts):
                    return
                before = {path.name.casefold() for path in destination.iterdir()}
                # The Shell can show a second overwrite prompt for ZIP members.
                # Suppress it ONLY when known name conflicts were explicitly
                # approved in Launch. Unknown clipboard names keep native UI.
                with processing_display().display(CURSOR):
                    paste_virtual_shell_items(destination, overwrite_confirmed=bool(conflicts))
                if names:
                    names_done = names
                else:
                    names_done = [p.name for p in destination.iterdir()
                                  if p.name.casefold() not in before]
                self.footer.setText(f'ZIP内の項目をコピーしました → {destination}')
            else:
                plan = (make_paste_plan(destination, sources, allow_existing=True)
                        if move else make_paste_plan(destination, sources,
                                                     allow_existing=True,
                                                     duplicate_in_place=True))
                conflicts = paste_conflicts(plan)
                if conflicts and not self._ask_overwrite(destination, conflicts):
                    return
                run_progress = getattr(self, 'paste_with_progress', None)
                if callable(run_progress):
                    count = run_progress(plan, move=move, overwrite=bool(conflicts))
                else:
                    count = paste_items(plan, move=move, overwrite=bool(conflicts))
                names_done = [item.target.name for item in plan]
                if move:
                    clipboard.clear()
                self.info_notice(f'{count}件を{"移動" if move else "コピー"}しました → {destination}')
            menu._pasted_feedback_paths = pasted_paths_for(destination, names_done)
            # Move changes *both* folder trees. Capture source parents from the
            # successful plan rather than looking at the clipboard after clear().
            moved_from = (moved_source_parent_directories(plan, move=True)
                          if move and not virtual else ())
            self.refresh_files_exp_directory(destination)
            # The destination gains the moved entries; each source parent loses
            # them. Reconcile both visible tree branches after a confirmed MOVE.
            if move and not virtual:
                for source_parent in moved_from:
                    if path_key(source_parent) != path_key(destination):
                        self.refresh_files_exp_directory(source_parent)
            report = getattr(self, '_record_transfer_result', None)
            if callable(report):
                report(destination, names_done)
        except (OSError, ValueError) as exc:
            DIAG.exception('DIRECTORY_PASTE target=%s', context.get('launch_browse_target'))
            self.error('貼り付けできませんでした: ' + str(exc))

    def _directory_menu_for_path(self, directory):
        """Find a currently created folder column that shows this directory."""
        menu = self.menu
        wanted = path_key(directory)
        while isinstance(menu, CascadeMenu):
            context = menu._folder_container_row()
            if context is not None:
                try:
                    actual = self.expander().expand(context['launch_browse_target'])
                    if path_key(actual) == wanted:
                        return menu
                except (ValueError, KeyError):
                    pass
            menu = menu.child
        return None

    def restore_launcher_for_transfer_review(self):
        """Re-arm the ordinary launcher's show/dismiss lifecycle after a modal.

        A modal recycle-bin confirmation (or Windows Shell ZIP paste) may hide
        the main Qt.Tool window. Replacing its separate floating folder column
        while the main window stays hidden creates an orphan: the desktop mouse
        hook only regards a visible launcher as dismissible. Restore the EXISTING
        launcher, without calling summon() (which toggles visibility / resets
        navigation), before reopening the refreshed column.
        """
        if not self.isVisible():
            self.show()
            self.raise_()
            self.activateWindow()

    def refresh_pasted_directory(self, previous, *, reopen=False, focus_pasted=False,
                                 review_deleted=False):
        """Replace a directory column in place, preserving tree/search/scroll."""
        if not previous.isVisible() and not reopen:
            return
        context = previous._folder_container_row()
        if context is None:
            return
        # The main Tool window must own the floating cascade. A modal action
        # can hide the main window even though this asynchronous refresh runs.
        self.restore_launcher_for_transfer_review()
        origin = previous.pos()
        query = previous.filter_edit.text() if previous.filter_edit is not None else ''
        scroll = (previous.scroll_tree.verticalScrollBar().value()
                  if previous.scroll_tree is not None else 0)
        parent = previous.parentWidget()
        is_nested = isinstance(parent, CascadeMenu)
        replacement = CascadeMenu(parent=parent if is_nested else self, launcher=self)
        # A delete confirmation moves the mouse to the modal dialog, outside
        # the old hover column. Keep the result visible until user dismissal;
        # hover mode would otherwise close it in 250ms before it can be read.
        replacement.open_mode = 'keyboard' if review_deleted else previous.open_mode
        replacement._delete_review_visible = review_deleted
        replacement._pasted_feedback_paths = (
            getattr(previous, '_pasted_feedback_paths', ()) if focus_pasted else ())
        replacement.owner_action = previous.owner_action
        replacement.owner_item = previous.owner_item
        replacement.outside_since = None
        if is_nested:
            parent.child = replacement
            if reopen and not parent.isVisible():
                parent.show()
        else:
            self.menu = replacement
        previous.close()
        previous.deleteLater()
        self.fill_cascade(replacement, context)
        replacement.popup(origin)
        if query and replacement.filter_edit is not None:
            replacement.filter_edit.setText(query)
        if replacement.scroll_tree is not None:
            if focus_pasted:
                def reveal_new_rows(tree=replacement.scroll_tree):
                    for index in range(tree.topLevelItemCount()):
                        item = tree.topLevelItem(index)
                        action = item.data(0, Qt.ItemDataRole.UserRole)
                        if (not item.isHidden() and action is not None
                                and action.property('launch_transfer_state') == 'pasted'):
                            tree.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
                            return
                QTimer.singleShot(0, reveal_new_rows)
            else:
                QTimer.singleShot(0, lambda t=replacement.scroll_tree, y=scroll:
                                  t.verticalScrollBar().setValue(y))
        replacement.setFocus()

    def refresh_deleted_directory(self, menu):
        """After confirmed deletion, SHOW the refreshed folder column.

        A QMenu parented to a Qt.Tool column can become temporarily hidden
        while QMessageBox or the row's context QMenu owns focus.  Visibility,
        focus and dismiss-generation checks at this point are NOT evidence of
        user dismissal: they previously skipped refresh altogether.

        Reuse the exact same replacement path as successful Paste.  That path
        restores the folder, query, scroll and normal close behaviour.
        """
        if menu is None:
            return
        self.refresh_pasted_directory(menu, reopen=True, focus_pasted=False,
                                      review_deleted=True)

    def run_menu_item(self, row):
        root = getattr(self, 'menu', None)
        def execute():
            if (getattr(root, 'remote_browser_bookmark_roots', False)
                    and self.webview_settings.get('mode') == 'embedded'):
                url = bookmark_web_url(row)
                if url and self.expanded_view.show_web_url(
                        url, new_tab=getattr(root, 'remote_bookmark_new_tab', True)):
                    return
            self.activate(row)
        if root is not None:
            finish_selection(root, execute)
        else:
            processing_display().run(execute)

    def cascade(self,row,q=None,mode="keyboard"):
        self.hover_timer.stop();self.pending_menu_item=None
        previous = getattr(self, 'menu', None)
        if previous is getattr(self, '_remote_page_menu', None) and previous is not None:
            self.close_remote_page_menu()
        if previous is not None:
            try:
                previous.close()
                previous.deleteLater()
            except RuntimeError:
                pass  # No further operations on a previously deleted QMenu.
        self.menu=(AppCascadeMenu if row.get('launch_source')=='installed_apps' else CascadeMenu)(parent=self,launcher=self)
        self.menu.open_mode=mode;self.menu.owner_item=q or self.list.currentItem()
        self.menu.compact_files_cascade = (row.get('item_kind') == 'directory')
        self.fill_cascade(self.menu,row)
        # Experimental main-Page layout: start the first popup at the
        # title/description divider, overlapping the description column.
        # The saved main-column width controls this divider dynamically.
        # Search/selection modes keep their original viewport-right anchor;
        # nested cascades continue to open at their parent popup's right edge.
        viewport = self.list.viewport()
        rect = self.list.visualItemRect(q or self.list.currentItem())
        main_columns = self._column_mode == 'main' and self.selection is None
        divider = self.list.columnViewportPosition(1) if main_columns else None
        anchor_x = main_cascade_anchor_x(viewport.width(), divider, main_columns=main_columns)
        pos = viewport.mapToGlobal(QPoint(anchor_x, rect.top()))
        self.menu.popup(pos);self.menu.setFocus()

    def activate(self,row):
        if not row:return
        self.record_session_search()
        self._session_edit_draft = None
        # Global URL search hits open inside Launch's Browser, not Chrome.
        # Only a sole URL Open action qualifies; local files and scripts keep
        # their original launch behavior. External Web mode remains external.
        if self.open_search_url_in_browser(row):
            return
        file_path = row.get('_indexed_file') or row.get('_browse_file')
        if file_path:
            self.run_file_path(row, file_path)
            return
        if not self.selection and row.get('_search_selection_owner'):
            self._nav_before_change()
            # Enter/Space on a global-search hit joins its original selection
            # group. Keep the search text, so the selected person stays visible.
            owner_id = row['_search_selection_owner']
            owner = next((item for item in self.data['items']
                          if item['item_id'] == owner_id and item.get('enabled', True)), None)
            if owner is None:return
            # Snapshot global hits *before* rendering the recipient picker;
            # parent-folder terms can match every member of a contact group.
            self._global_selection_choice_ids = global_choice_ids_in_results(
                (self.list.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                 for i in range(self.list.topLevelItemCount())), owner_id)
            self.selection = owner
            self.checked = {row['choice_id']}
            self._global_selection_query = self.search.text().strip()
            self.render()
            self.list.setFocus()
            self._nav_after_change()
            return
        if self.selection:
            q=self.list.currentItem();q.setCheckState(0,Qt.CheckState.Unchecked if q.checkState(0)==Qt.CheckState.Checked else Qt.CheckState.Checked);return
        kind=row.get('item_kind')
        if kind=='category':
            self._nav_before_change()
            self.stack.append(row);self.search.clear();self.render();self.list.setFocus()
            self._nav_after_change()
            return
        if kind=='selection':
            self._nav_before_change()
            self.selection=row;self.checked.clear();self._global_selection_query=None;self._global_selection_choice_ids=None;self.search.clear();self.render();self.list.setFocus()
            self._nav_after_change()
            return
        self.execute(row)

    def open_search_url_in_browser(self, row):
        """Route a global-search URL hit to the embedded workspace safely."""
        if (not self.search.text().strip() or self.selection is not None or
                self.webview_settings.get('mode') != 'embedded' or
                row.get('_indexed_file') or row.get('_browse_file')):
            return False
        # Search results obey the same policy as authored Open actions:
        # an explicit external-browser choice must not be hijacked.
        steps = row.get('launch_actions') or []
        if len(steps) != 1 or not registered_embedded_url(steps[0]):
            return False
        url = bookmark_web_url(row)
        if not url:
            return False
        # Clear the search to recover the Files/Browser workspace before
        # activating WebView. Never discard the search if Browser is absent.
        prior_query = self.search.text()
        if self.view_mode != 'expanded':
            self.set_view_mode('expanded')
        self.search.clear()
        if self.expanded_view.isVisible() and self.expanded_view.show_web_url(
                url, new_tab=True):
            return True
        self.search.setText(prior_query)
        return False

    def confirm_selection(self):
        if not self.selection or not self.checked:return
        row=self.selection
        choices=sorted([c for c in self.data['launch_choices'] if c['choice_id'] in self.checked],key=lambda c:c.get('sort_order',0))
        value=join_selection_values(row, choices)
        self.execute(row,{row.get('launch_selection_result_name','recipients'):value})

    def activate_after_mouse_release(self, row, expected_foreground):
        """Launch only after the final UP of a mouse double-click is delivered.

        A Qt Tool window can be visible/on top without owning keyboard focus.
        Before spawning a GUI child, request foreground for the launcher only
        if the user has not switched to some other application in the meantime.
        The existing execute() method then grants foreground to the child.
        """
        if not self.isVisible() or self.busy:
            return
        if windows.IS_WINDOWS:
            hwnd = int(self.winId())
            before = windows.foreground()
            if before != hwnd:
                restored = windows.activate_keyboard_window(
                    hwnd, expected_foreground=expected_foreground)
                DIAG.info('MOUSE_LAUNCH_FOCUS before=%s expected=%s restored=%s after=%s',
                          before, expected_foreground, restored, windows.foreground())
        self.activate(row)

    def remember_search(self, value=None):
        """Only an explicit human action promotes a query to persistent history."""
        text = self.search.text() if value is None else value
        try:
            if self.search_history.remember(text):
                DIAG.info('SEARCH_HISTORY saved keyword=%s', normalize_keyword(text))
            self.session_history.remove(text)
            if self._session_edit_draft == normalize_keyword(text):
                self._session_edit_draft = None
            # Do not re-render/rebuild history while a Japanese IME is active.
        except OSError:
            DIAG.exception('SEARCH_HISTORY save failed')

    def search_user_edited(self, value):
        """textEdited precedes textChanged for real edits (including IME commits).

        Programmatic setText/clear stays synchronous to protect navigation and
        existing callers. Only actual typing is coalesced into one heavy search.
        """
        self._search_user_edit_pending = True
        if self._session_edit_draft is not None:
            # A pause during the *same edit* is not a new completed query.
            # Replace its volatile draft instead of accumulating substrings.
            self.session_history.remove(self._session_edit_draft)
            self._session_edit_draft = None

    def render_settled_search(self):
        """Never run SQLite or rebuild the list during Japanese IME preedit."""
        if getattr(self, 'composing', False):
            self._live_search_timer.start(235)
            return
        # Live search only updates DATA/VIEW. Do not move keyboard focus
        # until an explicit Enter or search-history selection commits it.
        self.render()

    def focus_settled_global_search_results(self):
        """Enter/history only: commit focus to the Files search List."""
        view = getattr(self, 'expanded_view', None)
        if (view is None or not view.isVisible() or
                getattr(view, '_workspace_mode', None) != 'files' or
                not getattr(view, '_main_search_active', False) or
                not self.search.text().strip() or
                getattr(self, 'selection', None) is not None or
                getattr(self, 'composing', False) or
                QApplication.activeModalWidget() is not None):
            return False
        view._focus_files_keyboard_area('list')
        return True

    def clear_global_search_from_list(self, *, preserve_focus=False):
        """Leave a Search Location via Backspace or a genuine List focus exit.

        Backspace keeps the keyboard in List; focus-exit must NOT steal it back
        from Exp, breadcrumb, or toolbar.
        """
        view = getattr(self, 'expanded_view', None)
        if (view is None or not getattr(view, '_main_search_active', False)
                or not self.search.text().strip()):
            return False
        self._live_search_timer.stop()
        self.hide_history_popup()
        self.search.clear()  # Existing render restores the folder Location.
        self._search_list_focus_session = False
        if (not preserve_focus and view.isVisible() and
                getattr(view, '_workspace_mode', None) == 'files'):
            view._focus_files_keyboard_area('list')
        return True

    def flush_live_search(self):
        """Finish deferred results before the user navigates or clicks a hit."""
        if self._live_search_timer.isActive() and not getattr(self, 'composing', False):
            self._live_search_timer.stop()
            self.render()

    def record_session_search(self):
        """Collect settled queries with zero JSON I/O or history UI rebuilding."""
        if getattr(self, 'composing', False):
            return
        text = normalize_keyword(self.search.text())
        if not text or self.session_history.has(text):
            return
        if self.session_history.remember(text, self.search_history.keywords):
            self._session_edit_draft = text

    def search_text_changed(self, value):
        # Any actual edit (including an IME commit or paste) wins over history.
        # Qt's preedit remains untouched; no file I/O is performed on typing.
        if self.history_popup.isVisible():
            self.hide_history_popup()
        if '/' in value:
            cursor = self.search.cursorPosition()
            cleaned = value.replace('/', '')
            self.search.setText(cleaned)
            self.search.setCursorPosition(max(0, cursor - value[:max(0, cursor)].count('/')))
            return
        self._session_history_timer.stop()
        was_user_edit = self._search_user_edit_pending
        self._search_user_edit_pending = False
        # A clear or focus change completes the prior query without needing a
        # manual registration. The RAM-only record cannot pollute saved JSON.
        previous = self._last_search_value
        self._last_search_value = value
        if not value.strip() and previous.strip() and not getattr(self, 'composing', False):
            self.session_history.remember(previous, self.search_history.keywords)
            self._session_edit_draft = None
        visible = bool(value.strip())
        if self.save_history_button.isVisible() != visible:
            self.save_history_button.setVisible(bool(value.strip()))
            self.layout_search_inner_controls()
        self._live_search_timer.stop()
        if visible:
            self._session_history_timer.start()
        if was_user_edit and visible:
            # One search for a burst of keystrokes instead of rebuilding the
            # Qt list and synchronously querying SQLite on every IME commit.
            japanese = any(ord(ch) > 127 for ch in value)
            self._live_search_timer.start(235 if japanese else 135)
        else:
            # Programmatic selection, clear and navigation remain immediate.
            self.render()
        if not self._nav_restoring and not self._nav_transition:
            self._nav_search_timer.start()

    def position_history_popup(self):
        if not hasattr(self, 'history_popup'):
            return
        # The header magnifier can open the SAME history below itself. The
        # main search field and Remote retain their original popup anchor.
        source = getattr(self, '_history_popup_anchor', None)
        if source is not None and source.isVisible():
            anchor = source.mapTo(self, QPoint(0, source.height() + 4))
            x, y = anchor.x(), anchor.y()
            width = min(max(330, self.search.width()), max(1, self.width() - x - 12))
        else:
            anchor = self.search.mapTo(self, QPoint(0, self.search.height() + 4))
            x, y = anchor.x(), anchor.y()
            width = self.search.width()
        # In 1.5-column Files mode, keep the history clear of the floating
        # Remote: anchor its LEFT EDGE to the Files List column, not the
        # magnifier, search edit, breadcrumb, or Remote window.
        files_view = getattr(self, 'expanded_view', None)
        if (getattr(self, 'remote_15_mode', False) and files_view is not None
                and files_view.isVisible()
                and getattr(files_view, '_workspace_mode', '') == 'files'):
            list_title = getattr(files_view, 'files_list_title_box', None)
            if list_title is not None and list_title.isVisible():
                x = list_title.mapTo(self, QPoint(0, 0)).x()
                width = min(width, max(1, self.width() - x - 12))
        footer_top = self.footer.mapTo(self, QPoint(0, 0)).y()
        available = popup_available_height(self.height(), y, footer_top)
        # 31px CSS row + vertical padding; header buttons and frame margins.
        # Open/closed categories have different visible row counts.
        height = popup_tree_height(self.history_choices, self.history_visible_rows(),
                                   minimum_row_height=35, chrome_height=48 + 33,
                                   available_height=available)
        # This is now a native top-level tool window: geometry is SCREEN
        # coordinates, not Launcher-child coordinates.
        origin = self.mapToGlobal(QPoint(x, y))
        self.history_popup.setGeometry(origin.x(), origin.y(), width, height)

    def populate_history_popup(self, selected=None):
        """Folders are visual containers; original keyword text stays intact."""
        self.search_categories.sync(self.search_history.keywords)
        tree = self.history_choices
        tree.blockSignals(True)
        tree.clear()
        # Keep the temporary header visible even at 0 entries: inserting it
        # later would shift every saved category and break spatial memory.
        categories = [(SESSION_HISTORY, '一時履歴（終了時に消去）'), (UNCATEGORIZED, '未分類')] + [
            (category['id'], category['name']) for category in self.search_categories.categories]
        first_keyword = None
        selected_row = None
        for category_id, label in categories:
            is_session = category_id == SESSION_HISTORY
            words = (list(self.session_history.keywords) if is_session else
                     self.search_categories.group_items(category_id))
            expanded = self.session_history_expanded if is_session else self.search_categories.expanded(category_id)
            marker = '▾' if expanded else '▸'
            folder = QTreeWidgetItem([f'{marker}  {label}  ({len(words)})', '⋯' if category_id != UNCATEGORIZED else ''])
            folder.setData(0, ROLE_KIND, 'category')
            folder.setData(0, ROLE_ID, category_id)
            folder.setIcon(0, self.history_clock_icon if is_session else icon('category'))
            folder.setToolTip(0, '一時履歴：Launch終了で消去／ドラッグしてカテゴリーへ保存' if is_session else
                              'クリックで開閉／ドラッグでカテゴリー並び替え' if category_id != UNCATEGORIZED
                              else '未分類（削除・移動不可）／クリックで開閉')
            folder.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
            font = folder.font(0); font.setBold(True); folder.setFont(0, font)
            folder.setForeground(0, QBrush(QColor('#547b69' if theme_family(self.color_theme) == 'light' else '#bad5c6')))
            if category_id in (UNCATEGORIZED, SESSION_HISTORY):
                folder.setFlags(folder.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
            tree.addTopLevelItem(folder)
            for keyword in words:
                row = QTreeWidgetItem([keyword, '×'])
                row.setData(0, ROLE_KIND, 'keyword')
                row.setData(0, ROLE_ID, category_id)
                row.setIcon(0, self.history_clock_icon)
                row.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
                row.setToolTip(0, keyword + '  — クリックで検索／ドラッグで移動・並び替え')
                row.setToolTip(1, '履歴を削除')
                row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
                folder.addChild(row)
                if first_keyword is None and expanded:
                    first_keyword = row
                if keyword == selected:
                    selected_row = row
            folder.setExpanded(expanded)
        if selected_row is not None:
            # Selected rows in collapsed folders would otherwise be invisible.
            if selected_row.parent() is not None and selected_row.parent().isExpanded():
                tree.setCurrentItem(selected_row)
            else:
                tree.setCurrentItem(selected_row.parent())
        elif first_keyword is not None:
            tree.setCurrentItem(first_keyword)
        elif tree.topLevelItemCount():
            tree.setCurrentItem(tree.topLevelItem(0))
        tree.blockSignals(False)
        # A category move/delete recreates items; reapply only visual filters.
        self.filter_history_popup()
        if self.history_popup.isVisible():
            self.position_history_popup()

    def filter_history_popup(self, _value=None):
        """Filter currently displayed history without touching saved positions.

        Closed folders temporarily expand on matches. The original expanded
        flags are restored when the local query is cleared; signals stay
        blocked so searching never writes category JSON.
        """
        tree = self.history_choices
        query = self.history_filter.text().strip()
        filtering = bool(query)
        tree.blockSignals(True)
        try:
            first_match = None
            for index in range(tree.topLevelItemCount()):
                folder = tree.topLevelItem(index)
                category_id = folder.data(0, ROLE_ID)
                if category_id == SESSION_HISTORY:
                    label = '一時履歴（終了時に消去）'
                    was_expanded = self.session_history_expanded
                else:
                    group = self.search_categories.get(category_id)
                    label = group['name'] if group is not None else '未分類'
                    was_expanded = self.search_categories.expanded(category_id)
                category_match = filtering and matches_history_filter(label, query)
                count = 0
                for j in range(folder.childCount()):
                    row = folder.child(j)
                    match = not filtering or category_match or matches_history_filter(row.text(0), query)
                    row.setHidden(not match)
                    if match:
                        count += 1
                        if first_match is None and filtering:
                            first_match = row
                folder.setHidden(filtering and not category_match and count == 0)
                folder.setExpanded((category_match or count > 0) if filtering else was_expanded)
                # Retain real counts and original category ordering while filtering.
                folder.setText(0, f'{"▾" if folder.isExpanded() else "▸"}  {label}  ({folder.childCount()})')
            if filtering and first_match is not None:
                tree.setCurrentItem(first_match)
                tree.scrollToItem(first_match, QAbstractItemView.ScrollHint.EnsureVisible)
            elif filtering:
                tree.setCurrentItem(None)
            # When filtered, visible row indices differ from the stored order.
            # Do not allow drag/drop to silently reorder unseen entries.
            tree.setDragEnabled(not filtering)
            tree.setAcceptDrops(not filtering)
            tree.viewport().setAcceptDrops(not filtering)
        finally:
            tree.blockSignals(False)
        if self.history_popup.isVisible():
            self.position_history_popup()

    def history_visible_rows(self):
        """Flatten only visible folders/entries for wheel and keyboard."""
        tree = self.history_choices
        visible = []
        for index in range(tree.topLevelItemCount()):
            folder = tree.topLevelItem(index)
            if folder.isHidden():
                continue
            visible.append(folder)
            if folder.isExpanded():
                visible.extend(folder.child(j) for j in range(folder.childCount()))
        return [row for row in visible if not row.isHidden()]

    def add_history_category(self, checked=False):
        name, accepted = self.ask_launch_text('検索履歴カテゴリー', 'カテゴリー名を入力:')
        if not accepted:
            return
        try:
            identifier = self.search_categories.create(name)
            if identifier is None:
                self.show_launch_notice(QMessageBox.Icon.Information, 'カテゴリー', '名前が空、重複、または長すぎます。')
                return
            self.show_history_popup()
            folder = self.history_category_row(identifier)
            if folder is not None:
                self.history_choices.setCurrentItem(folder)
                self.history_choices.scrollToItem(folder)
        except OSError:
            DIAG.exception('SEARCH_HISTORY create category failed')
            self.show_launch_notice(QMessageBox.Icon.Warning, 'カテゴリー', 'カテゴリーを保存できませんでした。')

    def history_category_row(self, category_id):
        for i in range(self.history_choices.topLevelItemCount()):
            row = self.history_choices.topLevelItem(i)
            if row.data(0, ROLE_ID) == category_id:
                return row
        return None

    def set_all_history_categories(self, expanded):
        try:
            self.session_history_expanded = bool(expanded)
            self.search_categories.expand_all(expanded)
            self.populate_history_popup()
            self.history_choices.setFocus(Qt.FocusReason.ShortcutFocusReason)
        except OSError:
            DIAG.exception('SEARCH_HISTORY expand all failed')

    def update_history_folder_marker(self, item):
        category_id = item.data(0, ROLE_ID)
        group = self.search_categories.get(category_id)
        name = ('一時履歴（終了時に消去）' if category_id == SESSION_HISTORY else
                group['name'] if group is not None else '未分類')
        item.setText(0, f'{"▾" if item.isExpanded() else "▸"}  {name}  ({item.childCount()})')

    def history_category_expanded(self, item):
        if item.data(0, ROLE_KIND) == 'category':
            self.update_history_folder_marker(item)
            if self.history_filter.text().strip():
                self.position_history_popup()
                return
            try:
                if item.data(0, ROLE_ID) == SESSION_HISTORY:
                    self.session_history_expanded = True
                else:
                    self.search_categories.set_expanded(item.data(0, ROLE_ID), True)
            except OSError:
                DIAG.exception('SEARCH_HISTORY expand failed')
            if self.history_popup.isVisible():
                self.position_history_popup()

    def history_category_collapsed(self, item):
        if item.data(0, ROLE_KIND) == 'category':
            self.update_history_folder_marker(item)
            if self.history_filter.text().strip():
                self.position_history_popup()
                return
            try:
                if item.data(0, ROLE_ID) == SESSION_HISTORY:
                    self.session_history_expanded = False
                else:
                    self.search_categories.set_expanded(item.data(0, ROLE_ID), False)
            except OSError:
                DIAG.exception('SEARCH_HISTORY collapse failed')
            if self.history_popup.isVisible():
                self.position_history_popup()

    def history_category_context_menu(self, point=None, item=None):
        tree = self.history_choices
        item = item or (tree.itemAt(point) if point is not None else tree.currentItem())
        if item is None or item.data(0, ROLE_KIND) != 'category':
            return
        identifier = item.data(0, ROLE_ID)
        if identifier in (UNCATEGORIZED, SESSION_HISTORY):
            return
        group = self.search_categories.get(identifier)
        if group is None:
            return
        menu = QMenu(tree)
        rename_action = menu.addAction('カテゴリー名を変更...')
        delete_action = menu.addAction('カテゴリーを削除（履歴は未分類へ）...')
        pos = tree.viewport().mapToGlobal(point) if point is not None else tree.viewport().mapToGlobal(tree.visualItemRect(item).center())
        chosen = menu.exec(pos)
        if chosen is None:
            return
        with processing_display().display(CURSOR):
            try:
                if chosen == rename_action:
                    name, accepted = self.ask_launch_text('カテゴリー名変更', '新しい名前:', text=group['name'])
                    if accepted and name.strip() and not self.search_categories.rename(identifier, name):
                        self.show_launch_notice(QMessageBox.Icon.Information, 'カテゴリー', '同じ名前のカテゴリーがあるか、変更できない名前です。')
                    elif accepted:
                        self.populate_history_popup()
                elif chosen == delete_action:
                    answer = self.ask_remote_confirmation('カテゴリー削除',
                        f'「{group["name"]}」を削除しますか？\n中の検索履歴は未分類へ移動します。')
                    if answer == QMessageBox.StandardButton.Yes:
                        self.search_categories.delete(identifier)
                        self.populate_history_popup()
            except OSError:
                DIAG.exception('SEARCH_HISTORY category edit failed')
        if chosen is not None and not self.history_popup.isVisible():
            self.show_history_popup()

    def history_structure_changed(self, kind, value, destination, index):
        try:
            if kind == 'category':
                self.search_categories.move_category(value, index)
            elif kind == 'keyword':
                if self.session_history.has(value):
                    # Dragging a volatile entry is an explicit save decision.
                    if destination == SESSION_HISTORY:
                        return  # Session entries keep their insertion positions.
                    if self.search_history.remember(value):
                        self.search_categories.sync(self.search_history.keywords)
                    if value in self.search_history.keywords:
                        # A no-op move (e.g. saved at 未分類 position 0) is
                        # still a successful promotion, not a duplicate.
                        self.search_categories.move_keyword(value, destination, index)
                        self.session_history.remove(value)
                        self._session_edit_draft = None
                elif destination != SESSION_HISTORY:
                    self.search_categories.move_keyword(value, destination, index)
            self.populate_history_popup(value if kind == 'keyword' else None)
            if kind == 'category':
                row = self.history_category_row(value)
                if row is not None:
                    self.history_choices.setCurrentItem(row)
        except OSError:
            DIAG.exception('SEARCH_HISTORY category drag failed')
            self.populate_history_popup()

    def show_history_popup(self, *, anchor=None):
        if not self.isVisible():
            return
        self._history_popup_anchor = anchor
        compact = getattr(self.expanded_view, 'row_density', 'normal') == 'compact'
        self.history_popup.setStyleSheet(history_popup_qss(
            self.color_theme, height=23 if compact else 29,
            vertical_padding=1 if compact else 3, padding=7, font_size=12))
        if self.menu:
            self.menu.close()
        self.hover_timer.stop(); self.pending_menu_item = None
        self.expanded_view.hide_favorite_popup()
        self.populate_history_popup()
        self.position_history_popup()
        self.history_popup.show()
        self.history_popup.raise_()
        self.expanded_view.refresh_guest_popup_priority()
        # Showing a non-modal history overlay must NOT steal focus/IME input.
        # The user explicitly clicks the small local filter to edit it.
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def hide_history_popup(self, focus_search=False):
        if not hasattr(self, 'history_popup'):
            return
        was_visible = self.history_popup.isVisible()
        close_menu_tree(self.history_popup)
        self.expanded_view.refresh_guest_popup_priority()
        self._history_popup_anchor = None
        # Start each invocation with the full history; local filter is not a
        # global search and must not silently hide entries on next open.
        if self.history_filter.text():
            self.history_filter.clear()
        self._search_history_wheel_delta = 0
        self._search_history_warp_generation += 1
        if was_visible and focus_search and self.isVisible():
            self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _dismiss_histories_when_inactive(self, state):
        """Close transient history windows on focus leaving FRB Launch.

        A Qt.Tool remains an independent HWND; an outside Windows app cannot
        be observed by the Launcher-local mouse event filter. Do not dismiss
        while focus moves between Launch and its owned popup widgets.
        """
        if state == Qt.ApplicationState.ApplicationActive:
            return
        if getattr(self, 'history_popup', None) is not None and self.history_popup.isVisible():
            self.hide_history_popup()
        exp = getattr(self, 'expanded_view', None)
        if (exp is not None and getattr(exp, 'favorite_popup', None) is not None
                and exp.favorite_popup.isVisible()):
            exp.hide_favorite_popup()

    def toggle_history_popup(self):
        if self.history_popup.isVisible():
            self.hide_history_popup(focus_search=True)
        else:
            self.show_history_popup()

    def select_history_keyword(self):
        row = self.history_choices.currentItem()
        if row is None or not (self.search_history.keywords or self.session_history.keywords):
            return
        if row.data(0, ROLE_KIND) == 'category':
            row.setExpanded(not row.isExpanded())
            return
        keyword = row.text(0)
        if keyword not in self.search_history.keywords and not self.session_history.has(keyword):
            return
        self.hide_history_popup()
        with processing_display().display(CURSOR):
            self.search.setText(keyword)  # Existing live textChanged search is the only search path.
            self.search.setCursorPosition(len(keyword))
            if self.list.topLevelItemCount():
                self.list.setCurrentItem(self.list.topLevelItem(0))
            if not self.focus_settled_global_search_results():
                self.list.setFocus(Qt.FocusReason.ShortcutFocusReason)
            DIAG.info('SEARCH_HISTORY selected keyword=%s', keyword)

    def change_history_row(self, value, action):
        try:
            if action == 'delete':
                if self.session_history.has(value):
                    self.session_history.remove(value)
                    if self._session_edit_draft == value:
                        self._session_edit_draft = None
                    selected = None
                else:
                    index = self.search_history.keywords.index(value)
                    if not self.search_history.remove(value):
                        return
                    self.search_categories.sync(self.search_history.keywords)
                    remaining = self.search_history.keywords
                    selected = remaining[min(index, len(remaining)-1)] if remaining else None
            else:
                return
            self.populate_history_popup(selected)
            self.history_choices.setFocus(Qt.FocusReason.ShortcutFocusReason)
        except (OSError, ValueError):
            DIAG.exception('SEARCH_HISTORY update failed')

    def history_reordered(self, order):
        try:
            if not self.search_history.reorder(order):
                self.populate_history_popup()
        except OSError:
            DIAG.exception('SEARCH_HISTORY drag reorder failed')
            self.populate_history_popup()

    def history_row_clicked(self, item, column):
        if item.data(0, ROLE_KIND) == 'category':
            if column == 0:
                item.setExpanded(not item.isExpanded())
            elif column == 1:
                self.history_category_context_menu(item=item)
            return
        if not (self.search_history.keywords or self.session_history.keywords):
            return
        value = item.text(0)
        if column == 0:
            self.history_choices.setCurrentItem(item)
            self.select_history_keyword()
        elif column == 1:
            self.change_history_row(value, 'delete')

    def wheel_search_history(self, obj, event):
        """Wheel on search input opens history, then moves rows and pointer.

        Moving over a history entry never runs the search; only a click/Enter
        commits it. The delete column remains outside the pointer target.
        """
        if (obj not in (self.search, self.history_choices,
                        self.history_choices.viewport()) or
                event.modifiers() != Qt.KeyboardModifier.NoModifier or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return False
        if not self.history_popup.isVisible():
            if obj is not self.search or not (self.search_history.keywords or self.session_history.keywords):
                return False
            self.show_history_popup()
        pending, steps = wheel_steps(self._search_history_wheel_delta,
                                     event.angleDelta().y(), event.pixelDelta().y())
        self._search_history_wheel_delta = pending
        if not steps:
            return True
        tree = self.history_choices
        visible = self.history_visible_rows()
        count = len(visible)
        if count == 0:
            return True
        current = visible.index(tree.currentItem()) if tree.currentItem() in visible else -1
        target = visible[history_target_index(current, count, steps)]
        tree.setCurrentItem(target)
        tree.scrollToItem(target, QAbstractItemView.ScrollHint.EnsureVisible)
        origin = QCursor.pos()
        self._search_history_warp_generation += 1
        generation = self._search_history_warp_generation
        QTimer.singleShot(0, lambda: (
            warp_to_history_row(tree, target, origin, QCursor)
            if (self.pointer_warp_enabled and
                generation == self._search_history_warp_generation) else None))
        return True

    def handle_history_input_method(self, obj, event):
        """Close history on the FIRST Japanese IME preedit, before commit.

        The history tree owns focus for Up/Down/Enter, but it must not swallow
        composition events intended as a new main-search query. Preserve the
        actual Qt input-method event instead of converting it to key presses.
        """
        if (event.type() != QEvent.Type.InputMethod or
                not self.history_popup.isVisible() or
                obj not in (self.search, self.history_choices,
                            self.history_choices.viewport()) or
                not (event.preeditString() or event.commitString())):
            return False
        from_history_list = obj is not self.search
        self.hide_history_popup()
        if from_history_list:
            # FocusIn normally schedules halfwidth-English initialization.
            # During a Japanese composition that delayed reset must be skipped.
            self._history_ime_handoff = True
            self.search.setFocus(Qt.FocusReason.OtherFocusReason)
            QApplication.sendEvent(self.search, event)
            event.accept()
            return True
        # Let QLineEdit process its native InputMethod event normally.
        return False

    def handle_history_event(self, obj, event):
        # Keep popup key handling ahead of the launcher's Enter/Right handlers:
        # the first Enter must search, the NEXT Enter may activate a result.
        popup_input = obj in (self.history_choices, self.history_choices.viewport())
        local_filter_input = obj is getattr(self, 'history_filter', None)
        if event.type() == QEvent.Type.MouseButtonPress and obj in (
                self.list.viewport(), self.tabs) and self.history_popup.isVisible():
            self.hide_history_popup()
            return False
        if event.type() != QEvent.Type.KeyPress:
            return False
        key = event.key()
        modifiers = event.modifiers()
        # The launcher owns F3 even when focus is in its history filter or
        # a Files/Bookmarks panel. Do not change the query or search history.
        if key == getattr(Qt.Key, 'Key_F3', None) and modifiers == Qt.KeyboardModifier.NoModifier:
            self.focus_search()
            event.accept()
            return True
        if getattr(self, 'composing', False):
            return False
        if local_filter_input and self.history_popup.isVisible():
            if key == Qt.Key.Key_Escape:
                if self.history_filter.text():
                    self.history_filter.clear()
                else:
                    self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
                event.accept()
                return True
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                visible = [row for row in self.history_visible_rows()
                           if row.data(0, ROLE_KIND) == 'keyword']
                if visible:
                    current = self.history_choices.currentItem()
                    target = next_wrapped(visible, current,
                                          -1 if key == Qt.Key.Key_Up else 1)
                    self.history_choices.setCurrentItem(target)
                    self.history_choices.scrollToItem(target)
                event.accept()
                return True
            return False  # Native QLineEdit editing and IME preedit.
        if (obj in (self.search, self.list, self.tabs) or popup_input) and (
                event.text() == '/' or (key == Qt.Key.Key_Slash and not event.text())) and modifiers in (
                    Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            self.toggle_history_popup()
            event.accept()
            return True
        if (obj is self.search and not self.history_popup.isVisible()
                and key == Qt.Key.Key_Down
                and modifiers == Qt.KeyboardModifier.NoModifier):
            # First Down opens history without moving the search result list.
            # Following Downs reuse the same visible-row navigation below.
            self.show_history_popup()
            event.accept()
            return True
        if obj is self.search and self.history_popup.isVisible() and modifiers == Qt.KeyboardModifier.NoModifier:
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                visible = self.history_visible_rows()
                if visible:
                    row = next_wrapped(visible, self.history_choices.currentItem(),
                                       -1 if key == Qt.Key.Key_Up else 1)
                    self.history_choices.setCurrentItem(row)
                    self.history_choices.scrollToItem(row)
                event.accept()
                return True
            if key == Qt.Key.Key_Escape:
                self.hide_history_popup(focus_search=True)
                event.accept()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.select_history_keyword()
                event.accept()
                return True
        if (obj is self.search and not self.history_popup.isVisible()
                and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and modifiers == Qt.KeyboardModifier.NoModifier):
            # Typing (including English live filtering) stays in the editor.
            # Only the explicit Enter commits the Search Location to Files List.
            self.flush_live_search()
            if self.focus_settled_global_search_results():
                self.record_session_search()
                self._session_edit_draft = None
                event.accept()
                return True
        if not popup_input or not self.history_popup.isVisible():
            return False
        if key == Qt.Key.Key_Escape:
            self.hide_history_popup(focus_search=True)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Right, Qt.Key.Key_Tab):
            self.select_history_keyword()
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            visible = self.history_visible_rows()
            if visible:
                offset = -1 if key == Qt.Key.Key_Up else 1
                row = self.history_choices.currentItem()
                next_row = next_wrapped(visible, row, offset)
                self.history_choices.setCurrentItem(next_row)
                self.history_choices.scrollToItem(next_row)
        elif key == Qt.Key.Key_Left:
            row = self.history_choices.currentItem()
            if row is not None:
                if row.data(0, ROLE_KIND) == 'category':
                    row.setExpanded(False)
                elif row.parent() is not None:
                    self.history_choices.setCurrentItem(row.parent())
        elif key == Qt.Key.Key_Delete:
            row = self.history_choices.currentItem()
            if row is not None and row.data(0, ROLE_KIND) == 'keyword':
                self.change_history_row(row.text(0), 'delete')
        elif key == Qt.Key.Key_Backspace:
            self.hide_history_popup()
            self.search.setFocus()
            self.search.backspace()
        else:
            # No typing into the history list; return to searching on a normal key.
            if event.text() and not (modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
                self.hide_history_popup()
                self.search.setFocus()
                QApplication.sendEvent(self.search, QKeyEvent(event.type(), key, modifiers, event.text()))
            else:
                return False
        event.accept()
        return True

    def in_root_page_navigation(self):
        """Only the unfiltered Page root includes its tab in Up/Down travel."""
        return (not self.search.text().strip() and not self.stack
                and self.selection is None)

    def move_root_page_selection(self, direction, *, from_tab=False):
        """Page tab -> rows -> Page tab, without changing the selected Page."""
        selectable = [self.list.topLevelItem(i)
                      for i in range(self.list.topLevelItemCount())
                      if not self.list.topLevelItem(i).isHidden()
                      and not self.list.topLevelItem(i).isDisabled()]
        destination, row = next_page_ring_target(
            selectable, self.list.currentItem(), direction, on_tab=from_tab)
        if destination == 'tab':
            self.tabs.setFocus(Qt.FocusReason.TabFocusReason)
        else:
            self.list.setCurrentItem(row)
            self.list.scrollToItem(row)
            self.list.setFocus(Qt.FocusReason.TabFocusReason)

    def visible_cascade_for_keyboard(self):
        """Deepest open column, used when a Qt.Tool menu did not gain focus.

        Tool windows intentionally do not grab the mouse, but on Windows they
        may leave keyboard focus on the main QTreeWidget.  Route those keys to
        the visible cascade rather than executing the main-window selection.
        """
        menu = getattr(self, 'menu', None)
        if menu is None or not menu.isVisible():
            return None
        while menu.child is not None and menu.child.isVisible():
            menu = menu.child
        return menu

    def close_cascade_for_main_interaction(self):
        """ESC-equivalent dismissal, without fabricating key or mouse events.

        With tool-window cascade columns, the launcher receives the original
        press even if a column is open; no global hit-test or event replay is
        needed. Closing here lets the *same* right-click open Properties.
        """
        self.hover_timer.stop()
        self.pending_menu_item = None
        if self.menu is not None and self.menu.isVisible():
            # Prevent a pending delete-dialog refresh from reopening a column
            # that was intentionally dismissed by an outside click.
            self._cascade_dismiss_generation = getattr(self, '_cascade_dismiss_generation', 0) + 1
            self.menu.close()  # CascadeMenu.hideEvent also closes all children.

    def page_empty_area_can_open_context(self, viewport_pos):
        """Only the region strictly BELOW the last visible main Page row.

        Empty cells, reorder rows, tab/search/footer and blank space beside a
        row are NOT the page background.  Context on an actual row is handled
        independently from this guard.
        """
        if self.selection or self.stack or self.search.text().strip():
            return False
        if self.list.itemAt(viewport_pos) is not None:
            return False
        for i in range(self.list.topLevelItemCount() - 1, -1, -1):
            item = self.list.topLevelItem(i)
            if not item.isHidden():
                rect = self.list.visualItemRect(item)
                return rect.isValid() and viewport_pos.y() > rect.bottom()
        return True   # An empty Page has no last row.

    def expanded_focus_area(self, obj):
        """Identify the active keyboard region, never the hidden classic tree."""
        if not self.expanded_view.isVisible():
            return None
        if obj is self.search:
            return 'search'
        if obj is self.tabs:
            return 'pages'
        if obj is self.expanded_view.files_mode_tab:
            return 'workspace_files'
        if obj is self.expanded_view.browser_mode_tab:
            return 'workspace_browser'
        if obj in (self.expanded_view.address_bar.editor, self.expanded_view.address_bar):
            return 'breadcrumb'
        web = getattr(self.expanded_view, 'web_view', None)
        if web is not None and getattr(self.expanded_view, 'web_view_active', lambda: False)():
            if obj is web.tabs.tabBar():
                return self._current_web_body_area()
            for i in range(web.tabs.count()):
                widget = web.tabs.widget(i)
                # The embedded webpage owns Tab inside HTML inputs/forms.
                # Avoid treating WebEngine's child widgets as Launcher controls.
                if obj is widget:
                    return f'web_body:{i}'
        if obj in self.expanded_view.root_buttons:
            return 'roots'
        exp = getattr(self.expanded_view, 'embedded_files_exp', None)
        if (exp is not None and self.expanded_view._workspace_mode == 'files'
                and obj in (exp.tree, exp.tree.viewport())):
            return 'files'  # The persistent/restore-compatible Exp area.
        for name, pane in (('files', self.expanded_view.left),
                           ('directory', self.expanded_view.middle),
                           ('bookmarks', self.expanded_view.right)):
            if obj is pane.tree or obj is pane.tree.viewport():
                return name
        return None

    def expanded_focus_key(self, obj, event):
        """Tab switches areas; arrows are deliberately NOT area traversal."""
        # The Files workbench has its own six-stop focus ring. The global Qt
        # filter normally catches it first; this is a safe fallback for
        # widgets which dispatch to Launcher's legacy object filter directly.
        view = self.expanded_view
        if (view.isVisible() and getattr(view, '_workspace_mode', None) == 'files'):
            files_keys = getattr(view, 'keyboard_files_shortcuts', None)
            if callable(files_keys) and files_keys(obj, event):
                return True
        area = self.expanded_focus_area(obj)
        if area is None:
            return False
        if event.key() not in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            return False
        if area == 'search' and (getattr(self, 'composing', False) or
                                 (getattr(self, 'history_popup', None) is not None
                                  and self.history_popup.isVisible())):
            return False  # IME/history candidate keys belong to the search UI.
        mods = event.modifiers()
        if mods not in (Qt.KeyboardModifier.NoModifier,
                        Qt.KeyboardModifier.ShiftModifier):
            return False
        backward = (event.key() == Qt.Key.Key_Backtab or
                    bool(mods & Qt.KeyboardModifier.ShiftModifier))
        view = self.expanded_view
        web_active = getattr(view, 'web_view_active', lambda: False)()
        order = navigation_order(expanded=True, web=(view._workspace_mode == 'browser'),
                                 web_tab_count=self._web_tab_count(),
                                 bookmarks_visible=view.browser_bookmarks_visible)
        area = normalize_area(area, order, current_tab=(
            view.web_view.tabs.currentIndex() if web_active else 0))
        target = tab_target(area, backward=backward, order=order)
        if self.files_root_hidden_mode:
            hidden_areas = {'files', 'bookmarks'}
            for _ in range(len(order)):
                if target not in hidden_areas:
                    break
                target = tab_target(target, backward=backward, order=order)
        if target == 'search':
            self.search.setFocus(Qt.FocusReason.TabFocusReason)
        elif target == 'pages':
            view.files_mode_tab.setFocus(Qt.FocusReason.TabFocusReason)
        elif target == 'workspace_files':
            view.middle.tree.setFocus(Qt.FocusReason.TabFocusReason)
        elif target == 'workspace_browser':
            if web_active:
                view.web_view.tabs.setFocus(Qt.FocusReason.TabFocusReason)
            else:
                view.middle.tree.setFocus(Qt.FocusReason.TabFocusReason)
        elif target == 'roots':
            view.focus_root()
        elif target == 'breadcrumb':
            view.address_bar.begin_edit()
        elif target == 'files':
            view.focus_panel(view.left)
        elif target == 'directory':
            view.focus_panel(view.middle)
        elif str(target).startswith('web_body:') and web_active:
            view.web_view.tabs.setCurrentIndex(int(target.split(':', 1)[1]))
            view.web_view.focus_page()
        elif target == 'bookmarks':
            self._focus_bookmark_first()
        event.accept()
        return True

    def execute_expanded_root_shortcut(self, index):
        """Dispatch by *current displayed order*, not hardcoded item names."""
        view = self.expanded_view
        if (not view.isVisible() or not 0 <= index < len(view.root_rows)
                or index >= len(view.root_buttons)):
            return
        button = view.root_buttons[index]
        if button.isVisible():
            view.toolbar_scroller.ensureWidgetVisible(button)
        view.root_action(view.root_rows[index], button)

    def expanded_root_key(self, button, event):
        """First-level horizontal button strip: Left/Right select, Down enters."""
        if not self.expanded_view.isVisible() or button not in self.expanded_view.root_buttons:
            return False
        if self.page_key(event):
            event.accept()
            return True
        key = event.key()
        if event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        view = self.expanded_view
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            index = view.root_buttons.index(button)
            target = root_step(index, -1 if key == Qt.Key.Key_Left else 1,
                               len(view.root_buttons))
            view.focus_root(index=target)
        elif key == Qt.Key.Key_Up:
            self.tabs.setFocus(Qt.FocusReason.TabFocusReason)
        elif key == Qt.Key.Key_Down:
            row = view.root_rows[view.root_buttons.index(button)]
            if row.get('item_id') == view.files_root.get('item_id'):
                view.focus_panel(view.middle if self.files_root_hidden_mode else view.left)
            elif row.get('item_id') == view.bookmarks_root.get('item_id'):
                if self.files_root_hidden_mode:
                    self.remote_focus_area(self._current_web_body_area())
                else:
                    view.focus_panel(view.right)
            elif row.get('item_kind') in ('category', 'directory'):
                view.open_cascade(row, button)
            else:
                # Down means "choose" in the first-level strip, including
                # leaf commands such as Settings (same action as Enter).
                view.root_action(row, button)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            row = view.root_rows[view.root_buttons.index(button)]
            view.root_action(row, button)
        elif key == Qt.Key.Key_Escape:
            if self.menu and self.menu.isVisible():
                self.menu.close()
            else:
                self.dismiss()
        else:
            return False
        event.accept()
        return True

    def expanded_tab_key(self, event):
        """Page Left/Right retains its original meaning; Down enters roots."""
        if not self.expanded_view.isVisible():
            return False
        if self.page_key(event):
            event.accept()
            return True
        if event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.expanded_view.focus_root(index=(0 if event.key() == Qt.Key.Key_Down else
                                                len(self.expanded_view.root_buttons) - 1))
            event.accept()
            return True
        return False

    def expanded_tree_key(self, tree, event):
        if not self.expanded_view.isVisible():
            return False
        pane = next((p for p in (self.expanded_view.left, self.expanded_view.middle,
                                  self.expanded_view.right)
                     if p.tree is tree or p.tree.viewport() is tree), None)
        if pane is None:
            return False
        # Physical Windows Menu/App key is intentionally a no-op. Catch it
        # BEFORE editing guards or native QTreeWidget context-menu behavior.
        if event.key() == getattr(Qt.Key, 'Key_Menu', None):
            event.accept()
            return True
        # A filename QLineEdit owns Enter while editing. Do not dispatch
        # that same key through the normal expanded Files activation route.
        if (pane is self.expanded_view.middle and
                (getattr(pane.tree, '_rename_enter_guard', False) or
                 (hasattr(pane.tree, 'state') and
                  pane.tree.state() == QAbstractItemView.State.EditingState))):
            self._shuriken_keyboard_gate.reset()
            return False
        if self.page_key(event):
            event.accept()
            return True
        key = event.key()
        if (pane is self.expanded_view.middle
                and getattr(self.expanded_view, '_workspace_mode', 'files') == 'files'
                and key == getattr(Qt.Key, 'Key_Insert', None)
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            self.stop_auto_shuriken_on_list_click()
            pane.tree._frb_shift_anchor = None
            self.expanded_view.clear_middle_row_for_folder_operation(
                focus_reason=Qt.FocusReason.ShortcutFocusReason)
            event.accept()
            return True
        if (event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and key == Qt.Key.Key_F):
            self.focus_search()
            event.accept()
            return True
        if (pane is self.expanded_view.middle
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier):
            if key in (Qt.Key.Key_C, Qt.Key.Key_V):
                selected = pane.tree.selectedItems()
                current = selected[0] if selected else None
                row = self.expanded_view.row_data(current) if current is not None else None
                node = (row or {}).get('_launch_virtual_node') or (
                    getattr(self.expanded_view, '_virtual_directory_node', None) if not selected else None)
                target = virtual_studio_target(node, self.pages, self.authored_items)
                if target is not None:
                    identities = (self._selected_launch_json_items(node, strict=True)
                                  if selected and target['kind'] == 'item' else None)
                    self.launch_json_clipboard_shortcut(key, target['page_id'], target.get('item_id', ''),
                                                        allow_source=bool(selected), identities=identities)
                    event.accept()
                    return True
                if node is not None and getattr(self.expanded_view, '_virtual_directory_node', None) is not None:
                    # A projected/runtime row is not a physical path or a
                    # writable registration. Never fall back to partial copy.
                    event.accept()
                    return True
            if key in (Qt.Key.Key_C, Qt.Key.Key_X):
                self.copy_expanded_selected_paths(cut=(key == Qt.Key.Key_X))
                event.accept()
                return True
            if key == Qt.Key.Key_V:
                self.paste_into_expanded_directory()
                event.accept()
                return True
        # Conventional forward shortcut; Right alone still enters a folder.
        if (pane in (self.expanded_view.left, self.expanded_view.middle) and
                event.modifiers() == Qt.KeyboardModifier.AltModifier and
                key == Qt.Key.Key_Right):
            self.expanded_view.history_forward()
            event.accept()
            return True
        # Explorer-standard Shift+Up/Down range selection in Files List.
        # The ordinary Exp/List arrows are custom-handled below, so allowing
        # Shift keys to fall through Qt alone can drop the range anchor when
        # focus is restored from the floating Remote or a third-column host.
        if (pane is self.expanded_view.middle and
                event.modifiers() == Qt.KeyboardModifier.ShiftModifier and
                key in (Qt.Key.Key_Up, Qt.Key.Key_Down)):
            tree_widget = pane.tree
            rows = [tree_widget.topLevelItem(i)
                    for i in range(tree_widget.topLevelItemCount())]
            rows = [item for item in rows if item is not None and not item.isHidden()
                    and not item.isDisabled()]
            if rows:
                current = tree_widget.currentItem()
                anchor = getattr(tree_widget, '_frb_shift_anchor', None)
                if anchor not in rows:
                    anchor = current if current in rows else rows[0]
                    tree_widget._frb_shift_anchor = anchor
                index = rows.index(current) if current in rows else rows.index(anchor)
                target = rows[max(0, min(len(rows) - 1, index +
                           (1 if key == Qt.Key.Key_Down else -1)))]
                first, last = sorted((rows.index(anchor), rows.index(target)))
                # Keep current row and selected *range* separate. No folder
                # activation, no extra mouse click and no Ctrl selection loss.
                tree_widget.setCurrentItem(target, 0,
                    QItemSelectionModel.SelectionFlag.NoUpdate)
                tree_widget.clearSelection()
                for selected_row in rows[first:last + 1]:
                    selected_row.setSelected(True)
                tree_widget.scrollToItem(target)
            event.accept()
            return True
        if event.modifiers() != Qt.KeyboardModifier.NoModifier:
            if pane is self.expanded_view.middle:
                self._shuriken_keyboard_gate.reset()
            return False
        if pane is self.expanded_view.middle and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            pane.tree._frb_shift_anchor = None
        view = self.expanded_view
        keyboard_shuriken = getattr(self, 'shuriken_keyboard_list_key', None)
        if (pane is view.middle and callable(keyboard_shuriken)
                and keyboard_shuriken(key, event, pane)):
            event.accept()
            return True
        if key == getattr(Qt.Key, 'Key_Delete', None) and pane is view.middle:
            self.delete_expanded_selected_paths()
            event.accept()
            return True
        if key == getattr(Qt.Key, 'Key_PageUp', None) and pane is view.middle:
            # Native PageUp reaches the first row on the first press. Press
            # it AGAIN at the first row to ascend the physical/virtual folder
            # hierarchy, using the existing protected go_up() route.
            tree_widget = pane.tree
            first = next((tree_widget.topLevelItem(i)
                          for i in range(tree_widget.topLevelItemCount())
                          if view.row_data(tree_widget.topLevelItem(i)) is not None), None)
            if first is not None and tree_widget.currentItem() is first:
                view.go_up(keep_middle_focus=True)
                # On an authored root (e.g. My Work) go_up changes the
                # *visual* operating target to Exp without Qt focus. This
                # physical keyboard PageUp must hand off BOTH. Ordinary
                # ascent into a real parent keeps the familiar List focus.
                if getattr(self, '_files_operating_target', None) == 'files_exp':
                    handoff = getattr(view, '_focus_files_keyboard_area', None)
                    if callable(handoff):
                        handoff('exp')
                event.accept()
                return True
            return False  # Qt's real PageUp scrolling/selection.
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            selected = move_tree_selection(pane.tree, -1 if key == Qt.Key.Key_Up else 1)
            if selected is not None and pane is view.left:
                # Preview follows Files selection, but keyboard focus stays left.
                view.choose_files(selected, 0)
        elif key == Qt.Key.Key_Escape:
            if self.menu and self.menu.isVisible():
                self.menu.close()
            else:
                self.dismiss()
        elif key == Qt.Key.Key_Left:
            if pane is view.middle:
                # Fixed Exp column: List ← first lands on its first row,
                # then the next ← hands off to the same Exp selection used
                # by the physical Remote.  Do not navigate visit history or
                # strand keyboard focus on the hidden legacy Files pane.
                if (getattr(self, 'files_exp_embedded_mode', False)
                        and self.remote_list_left_to_exp()):
                    panel = self._current_remote_files_exp()
                    if panel is not None:
                        panel.tree.setFocus(Qt.FocusReason.TabFocusReason)
                    target = 'files_exp'
                else:
                    target = view.navigate_left_from_middle()
                # The Remote can remain open while the user uses the real
                # keyboard. Keep its independent routing target in sync.
                remote = getattr(self, 'remote_window', None)
                if remote is not None and remote.isVisible():
                    self._remote_area = target
                    remote.set_area(target)
            elif pane is view.right:
                # Bookmarks' adjacent column is Files' active directory.
                view.focus_panel(view.middle)
            # Files first column is already the leftmost folder column.
            # The top-left Back button alone navigates visit history.
        elif key == Qt.Key.Key_Right:
            item = pane.tree.currentItem()
            if pane is view.middle:
                # List-only: Right is a keyboard right-click, NOT Enter.
                # After Insert/tonton, the last currentItem is only a passive
                # outline. Open the CURRENT FOLDER menu, not that stale file.
                if getattr(pane.tree, 'deliberate_blank_selection', False):
                    lane = getattr(view, 'middle_back_lane', None)
                    position = (lane.mapToGlobal(lane.rect().center())
                                if lane is not None else
                                pane.tree.viewport().mapToGlobal(QPoint(12, 12)))
                    view.show_list_background_context(position)
                    context = getattr(self, '_launch_context_menu', None)
                    if context is not None and context.isVisible():
                        context._frb_keyboard_opened = True
                # For a real selected row, retain existing multi-select,
                # rename and near-filename context positioning.
                elif item is not None and view.row_data(item) is not None:
                    rect = pane.tree.visualItemRect(item)
                    point = rect.center()
                    # Put the operation menu near the *visible filename*,
                    # rather than at the horizontal center of a wide List.
                    # This changes presentation only: context_menu() still
                    # resolves the EXACT same current row and selection.
                    header_fn = getattr(pane.tree, 'header', None)
                    if callable(header_fn) and hasattr(item, 'text'):
                        header = header_fn()
                        if (hasattr(header, 'sectionViewportPosition') and
                                hasattr(header, 'sectionSize')):
                            column_left = header.sectionViewportPosition(0)
                            column_right = column_left + header.sectionSize(0)
                            anchor_x = _row_text_anchor_local_x(
                                pane.tree, cell_left=column_left,
                                cell_right=column_right,
                                label=item.text(0), gap=28)
                            if rect.left() < anchor_x < rect.right():
                                point = QPoint(anchor_x, rect.center().y())
                    position = pane.tree.viewport().mapToGlobal(point)
                    view.context_menu(pane, point, global_pos=position)
                    context = getattr(self, '_launch_context_menu', None)
                    if context is not None and context.isVisible():
                        context._frb_keyboard_opened = True
            elif item is not None:
                row = view.row_data(item)
                if row is not None:
                    is_folder = row.get('item_kind') in ('category', 'directory')
                    name = 'files' if pane is view.left else 'bookmarks'
                    action = row_right_action(name, is_folder)
                    if action == 'enter_directory_panel':
                        view.choose_files(item, 0)
                        view.focus_panel(view.middle)
                    elif action == 'cascade':
                        view.open_cascade(row, pane.tree, item)
                    else:
                        view.launcher.activate(row)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Insert/tonton intentionally left NO selected child. The passive
            # cursor must not open a stale file merely because Enter was hit.
            if not (pane is view.middle and
                    getattr(pane.tree, 'deliberate_blank_selection', False)):
                item = pane.tree.currentItem()
                if item is not None:
                    view.enter_row(pane, item)
        else:
            # Keep ordinary Qt shortcuts/text editing out of classic hidden grid.
            return False
        event.accept()
        return True

    def wheel_classic_menu(self, event, scroll_before=None, scroll_after=None):
        """Compact WAN: native Target Flow first, Cursor Follow at the edge.

        ReorderTree.wheelEvent supplies the actual before/after scrollbar
        values. The optional no-scroll arguments preserve the legacy menu
        selection entry point for existing callers/tests.
        """
        if (self.view_mode not in ('classic', 'expanded') or not self.list.isVisible()
                or (self.view_mode == 'expanded' and
                    (getattr(self, 'expanded_view', None) is None or
                     self.expanded_view.isVisible()))
                or event.modifiers() != Qt.KeyboardModifier.NoModifier):
            return False
        angle = event.angleDelta().y()
        pixels = event.pixelDelta().y()
        if not angle and not pixels:
            return False
        tree = self.list
        items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                 if not tree.topLevelItem(i).isHidden()
                 and not tree.topLevelItem(i).isDisabled()]
        if not items:
            return True
        native_scroll = scroll_before is not None and scroll_after is not None
        if (native_scroll and QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return False  # Never change the selection mid-drag.
        viewport = tree.viewport() if native_scroll else None
        pointer = QCursor.pos() if native_scroll else None
        local = viewport.mapFromGlobal(pointer) if native_scroll else None
        under_pointer = (tree.itemAt(local) if native_scroll
                         and viewport.rect().contains(local) else None)

        if native_scroll and scroll_before != scroll_after:
            # Existing native scroll keeps the pointer stationary while rows
            # move beneath it. Select the actual item now beneath the pointer.
            self._classic_wheel_edge_active = False
            self._classic_wheel_remainder = 0
            if under_pointer in items and under_pointer is not tree.currentItem():
                self.hover_timer.stop()
                self.pending_menu_item = None
                tree.setCurrentItem(under_pointer)
            if under_pointer in items:
                if hasattr(tree, 'set_wheel_current_visual'):
                    tree.set_wheel_current_visual(True)
                row = under_pointer.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(row, dict) and row.get('item_kind') in ('category', 'directory'):
                    # Debounce previews while rows stream under the pointer.
                    self.pending_menu_item = under_pointer
                    self.hover_timer.start(max(230, int(self.data.get('launch_hover_delay_ms', 250))))
                elif self.menu is not None and self.menu.isVisible():
                    self.hover_timer.stop()
                    self.pending_menu_item = None
                    self.menu.close()
            return True

        steps, self._classic_wheel_remainder = wheel_motion(
            angle, pixels, getattr(self, '_classic_wheel_remainder', 0))
        if not steps:
            return True
        direction = -steps  # wheel down -> following row
        if native_scroll:
            bar = tree.verticalScrollBar()
            if not can_follow_at_edge(scroll_before, scroll_after,
                                      bar.minimum(), bar.maximum(), direction):
                self._classic_wheel_remainder = 0
                return False
            # Never teleport a cursor that has left the Compact list.
            if not viewport.rect().contains(local):
                return False
        previous = tree.currentItem()
        anchor = (previous if getattr(self, '_classic_wheel_edge_active', False)
                  or not native_scroll else under_pointer or previous)
        selected = wheel_neighbor(items, anchor, direction)
        if selected is None:
            return True
        self.hover_timer.stop()
        self.pending_menu_item = None
        if selected is anchor:
            return True
        tree.setCurrentItem(selected)
        tree.scrollToItem(selected)
        if hasattr(tree, 'set_wheel_current_visual'):
            tree.set_wheel_current_visual(True)
        self._classic_wheel_edge_active = native_scroll
        row = selected.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(row, dict) and row.get('item_kind') in ('category', 'directory'):
            self.cascade(row, selected, 'keyboard')
        elif self.menu is not None and self.menu.isVisible():
            self.menu.close()
        if native_scroll:
            self.schedule_classic_wheel_pointer_follow(selected, pointer)
        return True

    def schedule_classic_wheel_pointer_follow(self, item, original_pos):
        """Defer cursor motion until Qt has settled the selected row geometry."""
        self._classic_wheel_follow_pending = (item, original_pos)
        if not getattr(self, '_classic_wheel_follow_scheduled', False):
            self._classic_wheel_follow_scheduled = True
            QTimer.singleShot(0, self.follow_classic_wheel_pointer)

    def follow_classic_wheel_pointer(self):
        """Move only vertically when the pointer is still over the old list."""
        self._classic_wheel_follow_scheduled = False
        pending = getattr(self, '_classic_wheel_follow_pending', None)
        self._classic_wheel_follow_pending = None
        if not getattr(self, 'pointer_warp_enabled', True):
            return
        if pending is None:
            return
        item, original_pos = pending
        tree = self.list
        if (self.view_mode not in ('classic', 'expanded') or not tree.isVisible()
                or tree.currentItem() is not item
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        pointer = QCursor.pos()
        if pointer != original_pos:  # Human moved the mouse in the meantime.
            return
        viewport = tree.viewport()
        local = viewport.mapFromGlobal(pointer)
        if not viewport.rect().contains(local):
            return
        bounds = tree.visualItemRect(item)
        target = cursor_target((viewport.width(), viewport.height()),
                               (bounds.left(), bounds.top(), bounds.width(), bounds.height()),
                               local.x())
        if target is None:
            return
        destination = viewport.mapToGlobal(QPoint(*target))
        if destination != pointer:
            QCursor.setPos(destination)

    def focus_first_page_from_header_space(self, obj, event):
        """Focus the leftmost Page button when the Page row background is clicked.

        Real tab hits are handled by FocusPageTabBar and navigation/view-mode
        buttons retain their own click actions. No page change on right click.
        """
        if (obj is not self.mode_bar or event.type() != QEvent.Type.MouseButtonPress
                or event.button() != Qt.MouseButton.LeftButton
                or self.tabs.count() == 0):
            return False
        self.close_cascade_for_main_interaction()
        self.tabs.setCurrentIndex(0)
        self.tabs.setFocus(Qt.FocusReason.MouseFocusReason)
        event.accept()
        return True

    def eventFilter(self,obj,event):
        # Legacy event-filter test doubles do not implement newer handlers.
        if (getattr(self, 'handle_history_input_method', None) and
                self.handle_history_input_method(obj, event)):
            return True
        if (event.type() == QEvent.Type.Wheel and
                self.wheel_search_history(obj, event)):
            event.accept()
            return True
        # The middle viewport is already filtered here for keyboard/navigation.
        # Handle its invisible Back hit areas before Qt sends itemClicked,
        # without installing competing wheel filters on the same viewport.
        view = getattr(self, 'expanded_view', None)
        if (view is not None and view.isVisible() and
                view.handle_middle_back_double_click(obj, event)):
            return True
        if self.focus_first_page_from_header_space(obj, event):
            return True
        # Compact WAN needs the native scroll result first. ReorderTree.wheelEvent
        # calls wheel_classic_menu *after* Qt has moved the scrollbar. Older
        # tree implementations still use the legacy event-filter route.
        if (obj in (self.list, self.list.viewport())
                and event.type() == getattr(QEvent.Type, 'Wheel', None)
                and not getattr(self.list, 'adaptive_compact_wheel', False)
                and self.wheel_classic_menu(event)):
            event.accept()
            return True
        if (obj is self.list.viewport() and
                event.type() == getattr(QEvent.Type, 'MouseButtonPress', None) and
                event.button() in (Qt.MouseButton.LeftButton,
                                   Qt.MouseButton.RightButton)):
            self.close_cascade_for_main_interaction()
        if obj is self.list.viewport():
            if event.type() == getattr(QEvent.Type, 'MouseMove', None):
                self.record_main_hover_motion(event.position().toPoint())
            # Qt/Windows sometimes delivers ContextMenu to the parent, rather
            # than the tree's viewport. Capture the right-button interaction
            # here and hit-test the actual row on the *first* click.
            if (event.type() in (getattr(QEvent.Type, 'MouseButtonPress', None),
                                   QEvent.Type.MouseButtonRelease)
                    and event.button() == getattr(Qt.MouseButton, 'RightButton', None)):
                if event.type() == getattr(QEvent.Type, 'MouseButtonPress', None):
                    self._launcher_context_press = True
                elif getattr(self, '_launcher_context_press', False):
                    self._launcher_context_press = False
                    item = self.list.itemAt(event.position().toPoint())
                    row = item.data(0, Qt.ItemDataRole.UserRole) if item else None
                    if item is not None and row is not None:
                        self.list.setCurrentItem(item)
                    if row is not None or self.page_empty_area_can_open_context(event.position().toPoint()):
                        self.show_launch_context_menu(event.globalPosition().toPoint(), row)
                event.accept()
                return True
            if event.type() == getattr(QEvent.Type, 'ContextMenu', None):
                # No duplicate menu after handling the mouse button release.
                # Virtual search results never invoke Windows's OS menu.
                event.accept()
                return True
        if obj is getattr(self, 'search', None) and event.type() == QEvent.Type.Resize:
            self.layout_search_inner_controls()
        if obj is getattr(self, 'search', None) and event.type() == QEvent.Type.FocusOut:
            self.flush_live_search()
            self.record_session_search()
            self._session_edit_draft = None
        if obj is getattr(self, "search", None) and event.type() == QEvent.Type.FocusIn:
            # Qt may move the native caret HWND after FocusIn dispatch; defer
            # once, and do not touch input state while the user keeps focus.
            QTimer.singleShot(0, self.initialize_search_ime)
        if (obj is getattr(self, 'search', None) and
                event.type() == getattr(QEvent.Type, 'MouseButtonPress', None) and
                event.button() == Qt.MouseButton.LeftButton):
            # A normal click edits the existing query; history has its own
            # chevron, wheel and keyboard triggers.
            if self.history_popup.isVisible():
                self.hide_history_popup()
        # Qt.Tool cascade columns do not monopolize keyboard focus.  On some
        # Windows setups the key event still lands in the main list/search/tabs
        # after the user selects a cascade row.  Give visible columns keyboard
        # ownership without changing their non-grabbing mouse behavior.
        if (event.type() == getattr(QEvent.Type, 'KeyPress', None)
                and obj is self.list and not self.expanded_view.isVisible()
                and event.key() == getattr(Qt.Key, 'Key_Delete', None)
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and not self.selection):
            item = self.list.currentItem()
            row = item.data(0, Qt.ItemDataRole.UserRole) if item else None
            kind, path = resolve_context_target(row, self.authored_items)
            if kind in ('file', 'folder') and path:
                self.perform_filesystem_context_action('delete', path, kind)
                event.accept()
                return True
        if (event.type() == getattr(QEvent.Type, 'KeyPress', None)
                and obj in (self.list, self.tabs)):
            # Never steal keystrokes from the MAIN search QLineEdit.  When a
            # cascade is open, it must still support Japanese IME composition,
            # Left/Right caret movement, Home/End, and ordinary text editing.
            column = self.visible_cascade_for_keyboard()
            if column is not None and QApplication.activePopupWidget() is None:
                column.keyPressEvent(event)
                event.accept()
                return True
        if (event.type() == getattr(QEvent.Type, 'InputMethod', None)
                and obj in (self.list, self.tabs)):
            # IME pre-edit is not a printable KeyPress.  Relay it explicitly
            # when a non-grabbing Qt.Tool cascade owns the keyboard so the
            # inline QLineEdit can be created BEFORE the first commit.
            column = self.visible_cascade_for_keyboard()
            if column is not None and QApplication.activePopupWidget() is None:
                column.inputMethodEvent(event)
                event.accept()
                return True
        if obj is self.list.viewport():
            # Headerless main-menu columns have an invisible draggable grip.
            # Handle before double-click activation, but leave all other row
            # actions to the existing event path.
            if getattr(self, '_column_mode', None) == 'main' and self.handle_main_column_resize(event):
                return True
            if (event.type()==QEvent.Type.MouseButtonDblClick
                    and event.button()==Qt.MouseButton.LeftButton):
                item = self.list.itemAt(event.position().toPoint())
                if item is not None:
                    # Consume Qt's double-click activation on mouse DOWN.
                    # The same row is activated exactly once on mouse UP.
                    self._pending_mouse_activation = item.data(0,Qt.ItemDataRole.UserRole)
                    self._pending_mouse_foreground = windows.foreground()
                    DIAG.info('MOUSE_ACTIVATION queued item=%s',
                              self._pending_mouse_activation.get('item_id'))
                    event.accept()
                    return True
                # Double-click on empty submenu space remains Back.
                if self.stack or self.selection is not None:
                    self.go_back()
                    event.accept()
                    return True
            if (event.type()==QEvent.Type.MouseButtonRelease
                    and event.button()==Qt.MouseButton.LeftButton
                    and self._pending_mouse_activation is not None):
                row = self._pending_mouse_activation
                expected = self._pending_mouse_foreground
                self._pending_mouse_activation = None
                self._pending_mouse_foreground = None
                # Deliver this release to Windows *before* creating the child.
                QTimer.singleShot(0, lambda r=row, fg=expected:
                                  self.activate_after_mouse_release(r,fg))
                event.accept()
                return True
        if (event.type() == QEvent.Type.KeyPress and hasattr(self, 'expanded_view')
                and self.expanded_view.isVisible()
                and self.expanded_view._workspace_mode == 'files'
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                and event.key() == Qt.Key.Key_G):
            self.expanded_view.show_directory_favorites()
            event.accept()
            return True
        if event.type() == QEvent.Type.KeyPress and hasattr(self, 'expanded_view'):
            view = self.expanded_view
            expanded_sources = (view.root_buttons + [view.address_bar.editor] + [pane.tree for pane in
                (view.left, view.middle, view.right)] + [pane.tree.viewport() for pane in
                (view.left, view.middle, view.right)])
            if view.isVisible() and obj in expanded_sources:
                # A Qt.Tool cascade can leave real keyboard focus in the panel.
                # Its deeper rows must own arrows/Enter/Esc until dismissed.
                column = self.visible_cascade_for_keyboard()
                if column is not None and QApplication.activePopupWidget() is None:
                    column.keyPressEvent(event)
                    event.accept()
                    return True
            if self.expanded_focus_key(obj, event):
                return True
            if self.expanded_root_key(obj, event):
                return True
            if obj is self.tabs and self.expanded_tab_key(event):
                return True
            for panel in (self.expanded_view.left, self.expanded_view.middle,
                          self.expanded_view.right):
                if obj in (panel.tree, panel.tree.viewport()) and self.expanded_tree_key(obj, event):
                    return True
        # Legacy mouse-event test stubs reuse this method without a full UI.
        if getattr(self, 'handle_history_event', None) and self.handle_history_event(obj, event):
            return True
        if obj==self.tabs:
            if (event.type()==QEvent.Type.KeyPress
                    and event.modifiers()==Qt.KeyboardModifier.NoModifier):
                key=event.key()
                if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                    direction = 1 if key == Qt.Key.Key_Down else -1
                    if self.in_root_page_navigation():
                        self.move_root_page_selection(direction, from_tab=True)
                    else:
                        # Search / submenus retain list-only wrap navigation.
                        move_tree_selection(self.list, direction)
                        self.list.setFocus(Qt.FocusReason.TabFocusReason)
                    event.accept();return True
                if key in (Qt.Key.Key_Left,Qt.Key.Key_Right):
                    index=max(0,min(self.tabs.count()-1,self.tabs.currentIndex()+(1 if key==Qt.Key.Key_Right else -1)))
                    if self.tabs.count():self.tabs.setCurrentIndex(index)
                    event.accept();return True
            return super().eventFilter(obj,event)
        if event.type()==QEvent.Type.KeyPress:
            k=event.key();ctrl=bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if (ctrl and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                    and k == Qt.Key.Key_H and self.expanded_view.isVisible()
                    and self.expanded_view._workspace_mode == 'files'):
                # Ctrl+H opens LOCAL Files List search history immediately.
                # The existing Up/Down/Enter menu cursor stays in charge.
                self.expanded_view.show_middle_search_history()
                event.accept()
                return True
            if (ctrl and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                    and k == Qt.Key.Key_G and self.expanded_view.isVisible()
                    and self.expanded_view._workspace_mode == 'files'):
                # Ctrl+G opens the saved breadcrumb *folder* history. The
                # existing tree owns Up/Down/Enter and Escape afterwards.
                self.expanded_view.show_directory_favorites()
                event.accept()
                return True
            if ctrl and k in (Qt.Key.Key_C, Qt.Key.Key_X, Qt.Key.Key_V):
                # Non-grabbing Qt.Tool cascades can leave focus on the main
                # tree. Only an *actually focused* search field owns text
                # clipboard keys; otherwise route to the folder column.
                editor_focused = (obj is self.search and self.search.hasFocus())
                if not editor_focused:
                    cascade = self.visible_cascade_for_keyboard()
                    if cascade is not None and cascade.handle_file_shortcut(k, event.modifiers()):
                        event.accept()
                        return True
                    if (k in (Qt.Key.Key_C, Qt.Key.Key_V)
                            and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                            and obj in (self.list, self.list.viewport())):
                        current = self.list.currentItem()
                        row = current.data(0, Qt.ItemDataRole.UserRole) if current else None
                        origin, _ = resolve_context_target(row, self.authored_items)
                        if origin == 'studio':
                            canonical = authored_cascade_row(row, self.authored_items)
                            if self.launch_json_clipboard_shortcut(k, canonical['page_id'], canonical['item_id']):
                                event.accept()
                                return True
            if ctrl and k==Qt.Key.Key_F:
                self.focus_search();return True
            # When the caret is in the main search editor, cursor navigation
            # must NEVER close/open the still-visible folder cascade.  Qt's
            # QLineEdit handles arrows (including Ctrl+Left/Right) natively.
            if obj is self.search and k in (
                    Qt.Key.Key_Left, Qt.Key.Key_Right,
                    Qt.Key.Key_Home, Qt.Key.Key_End):
                return False
            if self.page_key(event):return True
            # IME owns its pre-edit and candidate keystrokes.
            if getattr(self,'composing',False):return False
            if self.selection and k==Qt.Key.Key_A and (ctrl or
                    bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)):
                self.select_all(not bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier));return True
            # The search box ALWAYS owns Space for text input, including while
            # recipient checkboxes are visible. The list keeps its own Space
            # checkbox shortcut below; Enter also works from the search box.
            # Silent endpoint reaction; Page-tab Left/Right stays unchanged.
            if (k == Qt.Key.Key_Left and obj is self.list
                    and event.modifiers() == Qt.KeyboardModifier.NoModifier
                    and self.at_root_first_row()):
                self.show_root_left_feedback()
                event.accept()
                return True
            if k==Qt.Key.Key_Left and (self.selection or obj==self.list or not self.search.text()):
                self.go_back();return True
            if k==Qt.Key.Key_Right and self.selection and event.modifiers()==Qt.KeyboardModifier.NoModifier:
                # In a recipient-choice list, Right means Enter: toggle the
                # highlighted checkbox. Preserve cursor movement while typing
                # a non-empty search query in QLineEdit.
                if obj==self.list or (obj==self.search and not self.search.text()):
                    q=self.list.currentItem()
                    if q:self.activate(q.data(0,Qt.ItemDataRole.UserRole))
                    event.accept();return True
            if k==Qt.Key.Key_Right and not self.selection and (obj==self.list or not self.search.text()):
                q=self.list.currentItem()
                if q:
                    row=q.data(0,Qt.ItemDataRole.UserRole)
                    if row.get('item_kind') in {'category','directory'}:self.cascade(row,q)
                    else:self.activate(row)
                return True
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                if obj is self.search:
                    self.flush_live_search()
                direction = 1 if k == Qt.Key.Key_Down else -1
                if self.in_root_page_navigation():
                    # Main Page navigation includes the current Page tab as
                    # one stop between the first and last menu entries.
                    self.move_root_page_selection(direction)
                else:
                    # Search results, selection screens and submenus loop
                    # only within their visible list rows.
                    move_tree_selection(self.list, direction)
                    self.list.setFocus()
                event.accept()
                return True
            if k==Qt.Key.Key_Escape:
                # Qt.Tool columns sometimes leave real keyboard focus on the
                # main grid. First Esc should close the visible column, not
                # clear the global search or dismiss the whole launcher.
                active_column = self.visible_cascade_for_keyboard()
                if active_column is not None and not (obj is self.search and self.search.hasFocus()):
                    active_column.close()
                    event.accept()
                    return True
                if self.search.text():self.search.clear()
                elif self.selection or self.stack:
                    self._nav_before_change()
                    if self.selection:self.selection=None
                    elif self.stack:self.stack.pop()
                    self.render()
                    self._nav_after_change()
                else:self.dismiss()
                return True
            if ctrl and k in (Qt.Key.Key_PageUp,Qt.Key.Key_PageDown):
                self.tabs.setCurrentIndex((self.tabs.currentIndex()+(1 if k==Qt.Key.Key_PageDown else -1))%self.tabs.count());return True
            if k==Qt.Key.Key_F12:self.confirm_selection();return True
            if k in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
                self.flush_live_search()
                self.record_session_search()
                self._session_edit_draft = None
                q=self.list.currentItem()
                if q:self.activate(q.data(0,Qt.ItemDataRole.UserRole))
                return True
            if obj==self.list:
                if k==Qt.Key.Key_Right and self.list.currentItem() and not self.selection:
                    q=self.list.currentItem();r=q.data(0,Qt.ItemDataRole.UserRole)
                    if r['item_kind'] in {'category','directory'}:self.cascade(r,q)
                    return True
                if k==Qt.Key.Key_Left:
                    if self.stack:
                        self._nav_before_change()
                        self.stack.pop();self.render()
                        self._nav_after_change()
                    return True
                if k==Qt.Key.Key_Space:
                    current=self.list.currentItem()
                    if current:
                        hit=current.data(0,Qt.ItemDataRole.UserRole)
                        if self.selection or (hit and hit.get('_search_selection_owner')):
                            self.activate(hit)
                            return True
                if event.text() and not ctrl and not event.modifiers() & Qt.KeyboardModifier.AltModifier:
                    self.search.setFocus();QApplication.sendEvent(self.search,QKeyEvent(event.type(),k,event.modifiers(),event.text()));return True
                if k==Qt.Key.Key_Backspace:self.search.setFocus();self.search.backspace();return True
        if obj==self.list and event.type()==QEvent.Type.InputMethod:
            self.search.setFocus();QApplication.sendEvent(self.search,event);return True
        if obj==self.search and event.type()==QEvent.Type.InputMethod:
            self.composing=bool(event.preeditString())
        return super().eventFilter(obj,event)

    def open_option_settings(self, checked=False):
        """Open the existing options editor after the selection boundary."""
        if getattr(self, '_option_settings_pending', False):
            return
        self._option_settings_pending = True
        try:
            close_menu_tree(self.theme_menu)
            QTimer.singleShot(0, self._show_option_settings_after_menu_close)
        except Exception:
            self._option_settings_pending = False
            raise

    def _show_option_settings_after_menu_close(self):
        """Reuse an open options dialog or open the one shared editor host."""
        try:
            # Options always owns the Files third column on Windows, even
            # when the independent 'embed_studio' guest preference is OFF.
            # That preference is about Studio NativeShell, not the Options
            # editor. Compact / unsupported hosts retain the Qt dialog.
            view = getattr(self, 'expanded_view', None)
            if view is not None and view.isVisible() and os.name == 'nt':
                view.show_files_view()
                if view.show_option_settings_preview(
                        LAUNCH_HOME, STATE,
                        self.expander().values.get('studio_root', '')):
                    return
                # A live Studio guest may require an asynchronous release,
                # or it may refuse to yield the third column. Never create a
                # competing standalone Options window behind that guest.
                self.info_notice('第3列の画面切替を完了できませんでした。既存画面を保持します。')
                return
            existing = getattr(self, '_option_settings_window', None)
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
            from option_settings_window import OptionSettingsWindow
            studio_root = self.expander().values.get('studio_root', '')
            dialog = OptionSettingsWindow(LAUNCH_HOME, STATE, studio_root=studio_root, parent=self, theme=self.color_theme,
                                          confirm_close=self.ask_remote_confirmation,
                                          show_notice=self.show_launch_notice)
            self._option_settings_window = dialog
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        except Exception as exc:
            self.error('オプション設定を起動できません: ' + str(exc))
        finally:
            self._option_settings_pending = False

    def reset_launch_settings(self):
        """Tray-only explicit reset; the existing backup BAT owns backup."""
        answer = self.ask_remote_confirmation(
            'FRB Launch 設定ファイルの初期化',
            'メニュー、Page、変数、選択候補を含む frb_launch_data.json を\n'
            '同梱テンプレートの内容へ戻します。\n'
            'AppDataのstate.ini・UserConfig・WebViewプロファイルは変更しません。\n'
            '既存バックアップBATで退避できた場合にだけ初期化します。\n\n'
            '初期化を実行しますか？', warning=True)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            archive = reset_launch_data(LAUNCH_HOME, STATE)
        except Exception as exc:
            self.show_launch_notice(QMessageBox.Icon.Warning,
                                    '設定ファイルの初期化に失敗',
                                    'User設定は初期化していません。\n' + str(exc))
            return
        self.show_launch_notice(QMessageBox.Icon.Information,
                                'FRB Launch 設定初期化',
                                '初期化しました。次回起動から反映されます。\n'
                                'バックアップ: ' + str(archive) + '\n\n'
                                '終了後、Launchを再起動してください。')
        self.quit()

    def launch_configuration_studio(self, *, item_id=None, new_category=False,
                                    page_properties=False, page_id=None):
        """Open the authored Launch DataJSON.  UI never edits the JSON itself."""
        if not self.data:
            return
        studio_root = editor_studio_root(
            self.data, self.expander().values.get('studio_root', ''))
        exe = Path(studio_root) / 'NativeShell' / '_publish' / 'FRBStudio.NativeShell.exe'
        if not exe.is_file():
            self.error('Studioくんの実行ファイルが見つかりません: ' + str(exe)
                       + '\n新Studioフォルダーで cmd_compile_NativeShell.bat を実行してください。')
            return
        args = ['--open-json=' + str(CONFIG),
                '--studio-theme=light',
                '--launch-home=' + str(Path(LAUNCH_HOME).resolve()),
                '--launch-view-def=' + str((Path(LAUNCH_HOME) / 'defs' / 'launch' /
                                          'frb_launch_maintenance_view_def_v0_1.json').resolve())]
        target_page_id = str(page_id if page_id is not None else self.page_id)
        if new_category:
            args.append('--launch-new-category=' + target_page_id)
        elif page_properties:
            # Files Exp Page root may be on a different Page from current tab.
            # Studio treats Page as a virtual group header in its item grid.
            args.append('--launch-page-id=' + target_page_id)
        elif item_id:
            args.append('--launch-item-id=' + str(item_id))
        else:
            return
        # Launch's authored menu configuration is the *same* NativeShell;
        # pass its existing flags into Files' third-column host unchanged.
        view = getattr(self, 'expanded_view', None)
        from third_column_host_options import embedded_editor_enabled
        if (view is not None and view.isVisible()
                and embedded_editor_enabled(LAUNCH_HOME, 'studio')):
            view.show_files_view()
            target = (str(CONFIG), str(exe), str(studio_root), tuple(args[1:]))
            if view.show_studio_preview(target):
                return
        self.execute({
            'item_id': '__launch_context_studio',
            'title': 'Studioくんでメニュー設定を編集',
            'launch_actions': [{
                'launch_action_type': 'Run',
                'launch_program': str(exe),
                'launch_arguments': args,
                'launch_working_directory': studio_root,
                'launch_wait_for_exit': False
            }]
        })

    def _paste_context_destination(self, context_parent=None):
        """Use the CURRENT folder, never the right-clicked file's path.

        Search results have no implied destination, so paste remains disabled.
        """
        if isinstance(context_parent, CascadeMenu):
            container = context_parent._folder_container_row()
            if container:
                try:
                    target = Path(self.expander().expand(container['launch_browse_target']))
                    if target.is_dir():
                        return 'cascade'
                except (KeyError, ValueError, OSError):
                    pass
        if (context_parent is self and self.expanded_view.isVisible()):
            path = self.expanded_view.current_directory()
            if path and Path(path).is_dir():
                return 'expanded'
        return None

    def _context_paste_enabled(self, context_parent=None):
        if not self._paste_context_destination(context_parent):
            return False
        mime = QApplication.clipboard().mimeData()
        return bool(clipboard_sources(mime)) or is_virtual_file_clipboard(mime)

    def _paste_from_context_menu(self, context_parent=None, *, target_folder=None):
        # Explicit right-click folders bypass the middle grid's selected rows.
        # Both paste cores validate the final target before writing to disk.
        if target_folder is None and not self._context_paste_enabled(context_parent):
            return
        if self._paste_context_destination(context_parent) == 'cascade':
            if target_folder is None:
                self.paste_into_directory(context_parent)
            else:
                self.paste_into_directory(context_parent, destination_override=target_folder)
        elif target_folder is None:
            self.paste_into_expanded_directory()
        else:
            self.paste_into_expanded_directory(destination_override=target_folder)

    def can_rename_remote_folder(self, directory):
        """Never rename a registered shortcut root, drive, or filesystem root."""
        path = Path(directory)
        if not path.is_dir() or path.parent == path:
            return False
        try:
            from remote_files_exp_roots import registered_folder_roots
            roots = registered_folder_roots(self._remote_files_first_column_rows(),
                                            self.expander().expand)
            registered = {path_key(r['path']) for r in roots if r.get('path')}
            if path_key(path) in registered:
                return False
            from system_drives import drive_rows
            drives = {path_key(r['launch_browse_target']) for r in drive_rows()}
            return path_key(path) not in drives
        except (OSError, ValueError, TypeError, KeyError):
            return False

    def can_delete_remote_folder(self, directory):
        """Protect all registered roots, drives and their ancestors.

        A folder *under* a registered root is still a normal folder and can
        be deleted.  Moving (cutting) a protected root is also prohibited.
        """
        if not self.can_rename_remote_folder(directory):
            return False
        candidate = Path(directory)
        try:
            from remote_files_exp_roots import registered_folder_roots
            from system_drives import drive_rows
            roots = registered_folder_roots(self._remote_files_first_column_rows(),
                                             self.expander().expand)
            protected = [r['path'] for r in roots if r.get('path')]
            protected.extend(r['launch_browse_target'] for r in drive_rows())
            candidate_key = path_key(candidate)
            for entry in protected:
                protected_key = path_key(entry)
                # Compare canonical, case-folded paths: Windows filenames are
                # case insensitive and a folder name can be supplied in a
                # different case from the saved JSON shortcut.
                if (protected_key == candidate_key or
                        protected_key.startswith(candidate_key.rstrip('/') + '/')):
                    return False
            return True
        except (OSError, ValueError, TypeError, KeyError):
            return False

    def _after_folder_deleted(self, deleted_path, *, previous_current=None):
        """Navigate from a removed folder to its *parent*, not a sibling row.

        Capture the breadcrumb BEFORE recycle-bin work: after deleting the
        directory, rendering/selection repair can already have cleared it.
        The Files breadcrumb drives Files Exp selection through the existing
        on_files_directory_changed notification, without a second navigation
        source or a spurious history entry for a missing folder.
        """
        deleted = Path(deleted_path)
        current = (previous_current if previous_current is not None else
                   self.expanded_view.current_directory())
        deleted_key = path_key(deleted)
        current_key = path_key(current) if current else ''
        affected = bool(current_key and
                        (current_key == deleted_key or
                         current_key.startswith(deleted_key.rstrip('/') + '/')))
        parent = str(deleted.parent)
        panels = getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))()
        # Tree pruning may cause Qt to put the current row on the next sibling.
        # Suppress that incidental selection and restore the exact parent.
        for panel in panels:
            panel.reflect_deleted_folder(str(deleted))
        notify = getattr(self, 'notify_folder_mutation', None)
        if callable(notify):
            notify(parent)
        view = self.expanded_view
        if view.isVisible() and affected and Path(parent).is_dir():
            view.go_to_directory(parent)
            for panel in panels:
                if panel.isVisible():
                    panel.sync_current_directory(parent)
        elif view.isVisible() and current_key == path_key(parent):
            view.refresh_middle()

    def begin_remote_rename_after_menu(self, directory):
        """Dismiss the popup BEFORE focusing Files Exp's inline editor."""
        processing_display().run(lambda: self.rename_remote_folder(directory))

    def rename_remote_folder(self, directory):
        """One Rename command for Files Exp and Remote's current-folder menu.

        Prefer the inline tree editor when the requested folder is selected.
        Otherwise use the same validated filesystem rename as Files.
        """
        if not self.can_rename_remote_folder(directory):
            return False
        for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))():
            if panel.isVisible() and panel.can_rename_folder(directory):
                return panel.begin_folder_rename(directory)
        path = Path(directory)
        name, accepted = self.ask_launch_text('名前の変更', '新しい名前:', text=path.name)
        if not accepted or name == path.name:
            return False
        try:
            new_path = str(rename_file_or_folder(path, name))
        except (OSError, ValueError) as exc:
            self.error('名前を変更できませんでした: ' + str(exc))
            return False
        panels = getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))()
        for panel in panels:
            panel.reflect_external_folder_rename(directory, new_path)
        self.on_files_exp_folder_renamed(directory, new_path)
        self.notify_folder_mutation(path.parent)
        return True

    def rename_remote_cascade_entry(self, target, kind, source_menu=None):
        """Rename inside its *visible cascade row*, not in a separate dialog."""
        if source_menu is not None:
            if not source_menu.isVisible():
                return False
            return source_menu.begin_inline_rename(target, kind)
        path = Path(target)
        if kind == 'folder' and not self.can_rename_remote_folder(path):
            return False
        if not (path.is_dir() if kind == 'folder' else path.is_file()):
            self.error('名前を変更できませんでした: 対象が見つかりません')
            return False
        name, accepted = self.ask_launch_text('名前の変更', '新しい名前:', text=path.name)
        if not accepted or name == path.name:
            return False
        if kind == 'file' and Path(name).suffix.casefold() != path.suffix.casefold():
            answer = self.ask_remote_confirmation(
                '拡張子の変更', 'ファイルの拡張子が変わります。名前を変更しますか？')
            if answer != QMessageBox.StandardButton.Yes:
                return False
        try:
            new_path = str(rename_file_or_folder(path, name))
        except (OSError, ValueError) as exc:
            self.error('名前を変更できませんでした: ' + str(exc))
            return False
        # A cached cascade row still refers to the old name. Reopen the folder
        # list on demand using fresh disk entries, without rewriting DataJSON.
        self.close_remote_folder_menu()
        if kind == 'folder':
            for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))():
                panel.reflect_external_folder_rename(path, new_path)
            self.on_files_exp_folder_renamed(str(path), new_path)
        else:
            if self.expanded_view.isVisible() and self.expanded_view.current_directory() == str(path.parent):
                self.expanded_view.refresh_middle()
            self.footer.setText(f'名前を変更しました: {path.name} → {Path(new_path).name}')
        if self.file_index_settings.get('enabled', True) and not self.file_index_busy:
            QTimer.singleShot(0, lambda: self.refresh_file_index_after_mutation())
        return True

    def commit_remote_inline_rename(self, old_path, new_name, kind):
        """One validated filesystem mutation shared by Remote cascade editors."""
        path = Path(old_path)
        if kind == 'folder' and not self.can_rename_remote_folder(path):
            raise ValueError('登録フォルダーやドライブの名前は変更できません')
        if not (path.is_dir() if kind == 'folder' else path.is_file()):
            raise ValueError('対象が見つかりません')
        if kind == 'file' and Path(new_name).suffix.casefold() != path.suffix.casefold():
            answer = self.ask_remote_confirmation(
                '拡張子の変更', 'ファイルの拡張子が変わります。名前を変更しますか？')
            if answer != QMessageBox.StandardButton.Yes:
                return None
        new_path = str(rename_file_or_folder(path, new_name))
        if kind == 'folder':
            for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))():
                panel.reflect_external_folder_rename(path, new_path)
            # Renaming a child should not jump the breadcrumb away from its
            # parent just because the user edited a submenu row.
            current = self.expanded_view.current_directory()
            if current and os.path.normcase(current) == os.path.normcase(str(path)):
                # The current folder itself moved. Keep the editing cascade
                # alive until its row/editor has finished updating; the normal
                # breadcrumb observer would otherwise close it mid-commit.
                previous_navigation = getattr(self, '_remote_folder_navigation', False)
                self._remote_folder_navigation = True
                try:
                    self.on_files_exp_folder_renamed(str(path), new_path)
                finally:
                    self._remote_folder_navigation = previous_navigation
            else:
                from folder_sort_preferences import transfer_directory_sort
                from middle_folder_filter import SORT_LABELS
                transfer_directory_sort(self.settings, str(path), new_path, SORT_LABELS)
        if (self.expanded_view.isVisible() and
                os.path.normcase(str(self.expanded_view.current_directory() or '')) ==
                os.path.normcase(str(path.parent))):
            self.expanded_view.refresh_middle()
        self.footer.setText(f'名前を変更しました: {path.name} → {Path(new_path).name}')
        if self.file_index_settings.get('enabled', True) and not self.file_index_busy:
            QTimer.singleShot(0, lambda: self.refresh_file_index_after_mutation())
        return new_path

    def show_expanded_background_paste_menu(self, global_pos, *, remote_folder_list=False,
                                            files_exp_rename_target=None,
                                            studio_properties_item_id=None,
                                            return_menu=False):
        """One JSON-defined folder menu for the Files background and Remote.

        A Files Exp right-click binds EVERY action to its own folder, never
        to whichever row happens to be highlighted in the main Files grid.
        The Remote adds only Filesリスト and 新規作成 (not filesystem verbs).
        """
        # A / terminal context targets its own explicit directory even if
        # Files List currently shows a virtual Page without a physical path.
        if not (files_exp_rename_target or self.expanded_view.current_directory()):
            return False
        try:
            definitions = load_context_menus(CONTEXT_MENU_OPTIONS)['folder']
        except (OSError, ValueError, KeyError) as exc:
            self.error('コンテキストメニュー定義が不正です: ' + str(exc))
            return False
        explicit_target = str(files_exp_rename_target) if files_exp_rename_target else None
        target_directory = str(explicit_target or self.expanded_view.current_directory())
        if not Path(target_directory).is_dir():
            self.error('操作対象のフォルダーが見つかりません: ' + target_directory)
            return False
        menu = self._create_files_context_menu(self)
        # Width floor is owned by the shared context-menu presentation.
        if remote_folder_list:
            if explicit_target is None:
                menu = self._apply_remote_popup_bounds(menu)
            menu.remote_context_root = True
            menu.open_mode = 'keyboard'
            menu.remote_target_directory = explicit_target
            folder_list_action = menu.addAction('Filesリスト')
            menu.folder_list_action = folder_list_action
            folder_list_action.setIcon(self.file_icons.icon(QFileInfo(target_directory)))
            folder_list_action.setData({'item_kind': 'category', 'item_id': 'remote-folder-list'})
            menu.openers[folder_list_action] = (
                lambda mode='hover', m=menu, a=folder_list_action:
                self._open_remote_folder_cascade(m, a, None, mode))
            folder_list_action.triggered.connect(
                lambda checked=False, a=folder_list_action: menu.openers[a]('refresh'))
            self._remote_folder_opener = menu
            self._remote_folder_root_menu = None
            self._remote_folder_source_path = os.path.normcase(os.path.normpath(target_directory))
            self._remote_folder_popup_pos = global_pos
            menu.aboutToHide.connect(lambda m=menu: self._remote_folder_opener_hidden(m))
            menu.addSeparator()

        # Pointer-opened Files List menus keep their navigation even if the
        # floating Remote is hidden. Files Exp's physical folder menu does not.

        # Context definitions determine order, labels and grouping.  The
        # special New submenu follows Paste / Treasure, and Filesリスト stays above them.
        # There must never be an alternate Remote-only copy/delete implementation.
        folder_entries = visible_context_entries(definitions)
        folder_ids = [d['action_id'] for d in folder_entries if d.get('action_id')]
        new_after = 'treasure_explore' if 'paste' in folder_ids and 'treasure_explore' in folder_ids and folder_ids.index('treasure_explore') == folder_ids.index('paste') + 1 else 'paste'
        for definition in folder_entries:
            if definition.get('type') == 'separator':
                menu.addSeparator()
                continue
            action_id = definition['action_id']
            if action_id == 'expand_exp_to_breadcrumb':
                if remote_folder_list:  # Exp/Remote menu is not a List command.
                    continue
                action = menu.addAction(definition['title'],
                    lambda checked=False: QTimer.singleShot(
                        50, self.expand_exp_to_breadcrumb))
                menu.setMinimumWidth(255)
                menu.setMaximumWidth(270)
            elif action_id == 'refresh_directory':
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, p=target_directory:
                    QTimer.singleShot(0, lambda: self.refresh_folder_information(p)))
            elif action_id == 'paste':
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, p=(target_directory if remote_folder_list
                                             else explicit_target):
                    self._paste_from_context_menu(self, target_folder=p))
                action.setEnabled(self._context_paste_enabled(self))
            elif action_id == 'rename':
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, p=target_directory:
                    QTimer.singleShot(0, lambda: self.begin_remote_rename_after_menu(p)))
                # Keep the same menu rows as a selected folder; an empty
                # background never implicitly renames the current directory.
                action.setEnabled(bool(remote_folder_list) and
                                  self.can_rename_remote_folder(target_directory))
            elif action_id == 'delete':
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, p=target_directory:
                    self.perform_filesystem_context_action('delete', p, 'folder'))
                action.setEnabled(bool(remote_folder_list) and
                                  self.can_delete_remote_folder(target_directory))
            elif action_id == 'properties' and studio_properties_item_id:
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, iid=studio_properties_item_id:
                    QTimer.singleShot(0, lambda: self.launch_configuration_studio(item_id=iid)))
                # The root is also a real folder. Preserve Windows properties
                # under an explicit name rather than silently removing them.
                windows_action = menu.addAction(
                    'Windowsのプロパティ',
                    lambda checked=False, p=target_directory:
                    self.perform_filesystem_context_action('properties', p, 'folder'))
                windows_action.setIcon(context_action_icon('properties'))
            elif action_id in ('copy', 'cut'):
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, a=action_id, p=target_directory:
                    self.perform_filesystem_context_action(a, p, 'folder'))
                action.setEnabled(bool(remote_folder_list) and
                                  (action_id != 'cut' or
                                   self.can_delete_remote_folder(target_directory)))
            else:
                action = menu.addAction(
                    definition['title'],
                    lambda checked=False, a=action_id, p=target_directory:
                    self.perform_filesystem_context_action(a, p, 'folder'))
            action.setIcon(context_action_icon(action_id))
            action.setIconVisibleInMenu(True)
            if action_id == new_after:
                menu.addSeparator()
                if explicit_target is None:
                    new_submenu = self.expanded_view.add_lane_new_submenu(menu)
                else:
                    new_submenu = self.expanded_view.add_lane_new_submenu(
                        menu, target_directory=explicit_target)
                if new_submenu is not None:
                    # New-file submenu actions must not dismiss the inline
                    # filename editor, including in the ordinary blank menu.
                    menu.new_submenu_action = new_submenu.menuAction()
        if studio_properties_item_id and remote_folder_list:
            # The authored Files root itself only. Its filesystem children
            # use the ordinary filesystem menu with NO Launch submenu.
            registration_row = next((r for r in self.authored_items
                if r.get('item_id') == studio_properties_item_id
                and r.get('item_kind') == 'directory'), None)
            if registration_row:
                menu.addSeparator()
                launch_sub = menu.addMenu('Launch Menu')
                menu.launch_submenu_action = launch_sub.menuAction()
                launch_sub.setIcon(context_action_icon('new_category'))
                # Files roots are directory leaves; Add creates a sibling in
                # their authored category, never a child beneath directory.
                self._add_registration_menu_actions(
                    launch_sub, registration_row['page_id'],
                    registration_row.get('parent_item_id') or '', allow_file=False)
                future_edit = launch_sub.addAction('簡易編集...')
                future_edit.setIcon(context_action_icon('rename'))
                future_edit.triggered.connect(
                    lambda checked=False, pg=registration_row['page_id'], iid=studio_properties_item_id:
                    QTimer.singleShot(0, lambda: self.launch_simple_edit_action(pg, iid)))
                detail = launch_sub.addAction('詳細編集...')
                detail.setIcon(context_action_icon('properties'))
                detail.triggered.connect(
                    lambda checked=False, iid=studio_properties_item_id:
                    QTimer.singleShot(0, lambda: self.launch_configuration_studio(item_id=iid)))
                self._add_launch_copy_actions(launch_sub, registration_row['page_id'],
                                              registration_row['item_id'])
                unregister = launch_sub.addAction('登録解除...')
                unregister.setIcon(context_action_icon('delete'))
                unregister.triggered.connect(
                    lambda checked=False, pg=registration_row['page_id'], iid=studio_properties_item_id:
                    QTimer.singleShot(0, lambda: self.launch_unregister_action(pg, iid)))
        # Ignore repeated or trailing dividers when a subset is disabled.
        actions = menu.actions()
        for current, later in zip(actions, actions[1:]):
            if current.isSeparator() and later.isSeparator():
                current.setVisible(False)
        if actions and actions[-1].isSeparator():
            actions[-1].setVisible(False)
        if return_menu:
            # / navigation owns the native QAction submenu connection.
            # Do not popup or overwrite the global context-menu controller.
            return menu
        self._launch_context_menu = menu
        menu.aboutToHide.connect(lambda m=menu: self._forget_launch_context_menu(m))
        self._wire_hybrid_context_menu(
            menu, column='exp' if remote_folder_list and explicit_target is not None
            else 'list')
        menu.popup(global_pos)
        return True

    def add_open_with_submenu(self, parent_menu, title, path):
        """Right-opening app list; native chooser remains the final fallback."""
        submenu = parent_menu.addMenu(str(title).rstrip('…').rstrip('.').strip())
        submenu.setObjectName('expandedOpenWithSubmenu')
        submenu.setIcon(context_action_icon('open_with'))
        try:
            applications = discover_open_with_apps(path)
        except (OSError, ValueError) as exc:
            DIAG.warning('OPEN_WITH app discovery failed file=%s error=%s', path, exc)
            applications = []
        for application in applications:
            action = submenu.addAction(application.title)
            # Remote's delayed activation must survive a dismissed native
            # QMenu; retain the intended operation independent of QAction.
            if hasattr(action, 'setData'):
                action.setData(('open_with_app', str(path), application.executable))
            action.setIcon(self.file_icons.icon(QFileInfo(application.executable)))
            action.triggered.connect(
                lambda checked=False, filename=str(path), exe=application.executable:
                self.open_file_with_selected_app(filename, exe))
        if applications:
            submenu.addSeparator()
        else:
            unavailable = submenu.addAction('（起動可能な候補が見つかりません）')
            unavailable.setEnabled(False)
        other = submenu.addAction('別のプログラムを選択…')
        if hasattr(other, 'setData'):
            other.setData(('open_with_dialog', str(path)))
        other.setIcon(context_action_icon('open_with'))
        other.triggered.connect(
            lambda checked=False, filename=str(path):
            self.perform_filesystem_context_action('open_with', filename, 'file'))
        return submenu

    def open_file_with_selected_app(self, path, executable):
        """A direct Open With choice never changes the default application."""
        try:
            # Registry entries can become stale while a menu is open.
            if not Path(path).is_file():
                raise FileNotFoundError('対象ファイルが見つかりません: ' + str(path))
            if not Path(executable).is_file():
                raise FileNotFoundError('アプリが見つかりません: ' + str(executable))
            # Legacy Tool mode must give the new app the foreground. Normal
            # window mode keeps Launch visible and allows the app above it.
            if getattr(self, 'dismiss_on_outside_click', True):
                self.dismiss()
            open_file_with_app(path, executable)
        except (OSError, ValueError, RuntimeError) as exc:
            self.error('プログラムから開けませんでした: ' + str(exc))

    def show_launch_context_menu(self, global_pos, row=None, *, context_parent=None,
                                 selected_paths=None, force_search_context=False,
                                 list_context=False, exp_context=False,
                                 return_menu=False):
        """Choose context actions by authoritative source, not displayed item ID."""
        if not self.data:
            return False
        if (self.selection and not force_search_context
                and not getattr(context_parent, 'remote_folder_navigation', False)):
            return False
        origin, path = resolve_context_target(row, self.authored_items)
        # Main-search results use a safe, shared filesystem context menu.
        # The Files pane/cascade still use their own existing commands.
        search_result = (bool(force_search_context) or
                         (bool(self.search.text().strip())
                          and context_parent is None and selected_paths is None))
        if search_result and origin == 'studio':
            from context_menu_resolver import resolve_search_context_target
            origin, path = resolve_search_context_target(
                row, self.authored_items, lambda target: self.expander().expand(target))
        if row is None:
            if self.stack or self.search.text().strip():
                return False
            menu = self._create_files_context_menu(
                context_parent if context_parent is not None else self)
            created = menu.addAction('新規作成（カテゴリー）',
                                     lambda: self.launch_configuration_studio(new_category=True))
            props = menu.addAction('詳細編集...',
                                   lambda: self.launch_configuration_studio(page_properties=True))
            if created is not None:
                created.setIcon(context_action_icon('new_category'))
            if props is not None:
                props.setIcon(context_action_icon('properties'))
            self._add_launch_copy_actions(menu, self.page_id, allow_source=False)
        elif origin == 'studio':
            menu = self._create_files_context_menu(
                context_parent if context_parent is not None else self)
            props = menu.addAction('詳細編集...',
                                   lambda checked=False, item_id=row['item_id']: self.launch_configuration_studio(item_id=item_id))
            if props is not None:
                props.setIcon(context_action_icon('properties'))
            canonical = authored_cascade_row(row, self.authored_items)
            if canonical is not None:
                self._add_launch_copy_actions(menu, canonical['page_id'], canonical['item_id'])
                self._add_registered_filesystem_open_action(menu, canonical)
        elif origin in ('file', 'folder'):
            # The expanded middle pane passes its actual selection, rather
            # than silently acting on the one row that was right-clicked.
            if selected_paths is not None and len(selected_paths) > 1:
                try:
                    entries = load_context_menus(CONTEXT_MENU_OPTIONS)['file']
                except (OSError, ValueError, KeyError) as exc:
                    self.error('コンテキストメニュー定義が不正です: ' + str(exc))
                    return False
                menu = self._create_files_context_menu(
                    context_parent if context_parent is not None else self)
                batch = tuple(selected_paths)
                batch_allowed = {'copy', 'cut', 'paste', 'copy_full_path', 'copy_file_name', 'delete'}
                for definition in visible_context_entries(entries, batch_allowed):
                    action_id = definition.get('action_id')
                    if definition.get('type') == 'separator':
                        menu.addSeparator()
                        continue
                    if action_id == 'paste':
                        action = menu.addAction(definition['title'],
                            lambda checked=False, parent=context_parent:
                            self._paste_from_context_menu(parent))
                        action.setEnabled(self._context_paste_enabled(context_parent))
                    else:
                        action = menu.addAction(
                            f'{definition["title"]}（{len(batch)}件）',
                            lambda checked=False, a=action_id, ps=batch:
                            self.perform_filesystem_batch_action(a, ps))
                    action.setIcon(context_action_icon(action_id))
                    action.setIconVisibleInMenu(True)
                self.hover_timer.stop()
                self.pending_menu_item = None
                self._launch_context_menu = menu
                menu.aboutToHide.connect(lambda m=menu: self._forget_launch_context_menu(m))
                if return_menu:
                    return menu
                self._wire_hybrid_context_menu(
                    menu, column='list' if list_context else 'exp' if exp_context else None)
                menu.popup(global_pos)
                return True
            try:
                actions = load_context_menus(CONTEXT_MENU_OPTIONS)[origin]
            except (OSError, ValueError, KeyError) as exc:
                self.error('コンテキストメニュー定義が不正です: ' + str(exc))
                return False
            menu = self._create_files_context_menu(
                context_parent if context_parent is not None else self)
            from commander.viewdef import companion_viewdef
            from script_execution import SCRIPT_ACTIONS, supports_script
            allowed = {d['action_id'] for d in actions if d.get('action_id')
                       and not (d['action_id'] in SCRIPT_ACTIONS and not supports_script(path))
                       and not (d['action_id'] == 'commander_run' and
                                companion_viewdef(path) is None)
                       and not (d['action_id'] == 'extract_all' and Path(path).suffix.casefold() != '.zip')
                       and not (d['action_id'] == 'quick_dive' and Path(path).suffix.casefold() not in ('.json', '.md', '.db', '.sqlite', '.sqlite3'))}
            if search_result:
                # Search is a navigation/lookup surface, not a file editor.
                # Keep menu labels/order configured in JSON while suppressing
                # cut/paste/delete/rename (and script/write operations).
                from context_menu_config import visible_search_context_entries
                definitions = visible_search_context_entries(actions, origin, allowed)
            else:
                definitions = visible_context_entries(actions, allowed)
            if search_result and origin == 'folder':
                action = menu.addAction('Launch内で開く',
                    lambda checked=False, p=path: self.open_search_folder_in_launch(p))
                action.setIcon(context_action_icon('open_explorer'))
                action.setIconVisibleInMenu(True)
                if definitions:
                    menu.addSeparator()
            definition_ids = [d['action_id'] for d in definitions if d.get('action_id')]
            new_after = 'treasure_explore' if 'paste' in definition_ids and 'treasure_explore' in definition_ids and definition_ids.index('treasure_explore') == definition_ids.index('paste') + 1 else 'paste'
            for definition in definitions:
                if definition.get('type') == 'separator':
                    menu.addSeparator()
                    continue
                action_id = definition['action_id']
                if action_id == 'expand_exp_to_breadcrumb':
                    if not list_context or search_result:
                        continue  # Never add this List-only command to Exp/Search.
                    action = menu.addAction(definition['title'],
                        lambda checked=False: QTimer.singleShot(
                            50, self.expand_exp_to_breadcrumb))
                    menu.setMinimumWidth(255)
                    menu.setMaximumWidth(270)
                elif action_id == 'paste':
                    action = menu.addAction(definition['title'],
                        lambda checked=False, parent=context_parent,
                               clicked=path if origin == 'folder' else None:
                        self._paste_from_context_menu(parent, target_folder=clicked)
                        if clicked is not None else self._paste_from_context_menu(parent))
                    action.setEnabled(self._context_paste_enabled(context_parent))
                elif action_id == 'rename' and getattr(context_parent, 'remote_folder_navigation', False):
                    # Remote's actual folder/file list is NOT a search result.
                    # Keep the same JSON-defined rename position as Files.
                    action = menu.addAction(definition['title'],
                        lambda checked=False, p=path, k=origin, source=context_parent:
                        QTimer.singleShot(0, lambda:
                            processing_display().run(
                                lambda: self.rename_remote_cascade_entry(p, k, source))))
                    action.setProperty('frb_handoff_to_selection_host', True)
                    if origin == 'folder':
                        action.setEnabled(self.can_rename_remote_folder(path))
                elif action_id == 'open_with' and origin == 'file':
                    # Native Explorer uses a right-hand menu here, not an
                    # immediate modal chooser. Keep the OS chooser as the
                    # last entry for handlers the registry cannot launch.
                    self.add_open_with_submenu(menu, definition['title'], path)
                    continue
                elif (action_id == 'open_parent_folder' and origin == 'file'
                      and search_result):
                    # Main-search file results jump into *Launch's* Files pane.
                    # The normal Files-column action keeps its old OS behavior.
                    action = menu.addAction(definition['title'],
                        lambda checked=False, p=path:
                        self.open_search_file_parent_in_launch(p))
                else:
                    action = menu.addAction(definition['title'],
                        lambda checked=False, a=action_id, p=path, k=origin:
                        self.perform_filesystem_context_action(a, p, k))
                if action_id == new_after:
                    if (origin == 'folder' and not search_result
                            and selected_paths is not None):
                        # The Files list and its blank background present
                        # one consistent folder menu (including New).  Here
                        # the explicit clicked folder owns the creation.
                        menu.addSeparator()
                        new_submenu = self.expanded_view.add_lane_new_submenu(
                            menu, target_directory=str(path))
                        if new_submenu is not None:
                            menu.new_submenu_action = new_submenu.menuAction()
                if action is not None:
                    if origin == 'folder' and action_id in ('cut', 'delete'):
                        action.setEnabled(self.can_delete_remote_folder(path))
                    action.setIcon(context_action_icon(action_id))
                    action.setIconVisibleInMenu(True)
            if menu.isEmpty():
                return False
        else:
            # Imported bookmarks/apps have no context menu, even though they
            # happen to be merged into self.data['items'] for display/search.
            return False
        self.hover_timer.stop()
        self.pending_menu_item = None
        if return_menu:
            # The / navigator will attach this native context menu under
            # its selected leaf; never position it as a detached window.
            return menu
        self._launch_context_menu = menu
        # Do not keep a stale Python wrapper after a cascade tool-window is
        # closed/deleted. Hover polling must not ask a deleted QMenu if visible.
        if hasattr(menu, 'aboutToHide'):
            menu.aboutToHide.connect(lambda m=menu: self._forget_launch_context_menu(m))
        self._wire_hybrid_context_menu(
            menu, column='list' if list_context else 'exp' if exp_context else None)
        menu.popup(global_pos)
        return True

    def _forget_launch_context_menu(self, menu):
        if getattr(self, '_launch_context_menu', None) is menu:
            self._launch_context_menu = None

    def delete_expanded_selected_paths(self):
        """Delete key uses exactly the same guarded recycle-bin action as right-click.

        Multiple selected files use the shared batch confirmation. Never
        interpret an unselected current/hovered row as permission to delete.
        """
        view = self.expanded_view
        tree = view.middle.tree
        if (not view.isVisible() or
                tree.state() == QAbstractItemView.State.EditingState):
            return False
        paths = view.middle_selected_paths()
        if not paths:
            return False
        if len(paths) > 1:
            self.perform_filesystem_batch_action('delete', paths)
        else:
            path = Path(paths[0])
            self.perform_filesystem_context_action(
                'delete', str(path), 'folder' if path.is_dir() else 'file')
        return True

    def copy_expanded_selected_paths(self, *, cut=False):
        paths = self.expanded_view.middle_selected_paths()
        if not paths:
            return False
        self.perform_filesystem_batch_action('cut' if cut else 'copy', paths)
        return True

    def perform_filesystem_batch_action(self, action_id, paths):
        """Apply common file actions to the entire real-path selection."""
        # Keep frameless Qt.Tool visible across Windows recycle-bin focus loss.
        # Retain the guard until the queued view refresh has settled.
        if action_id == 'delete':
            self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
        try:
            # Context source was validated when the menu opened; check again.
            targets = []
            seen = set()
            for value in paths:
                source = Path(value)
                if source.is_symlink():
                    raise ValueError('リンクの一括操作には対応していません')
                path = source.resolve(strict=True)
                if not (path.is_file() or path.is_dir()):
                    raise ValueError('通常のファイル・フォルダーのみ操作できます')
                key = str(path).casefold()
                if key not in seen:
                    seen.add(key)
                    targets.append(path)
            if not targets:
                return
            if action_id in ('cut', 'delete'):
                forbidden = [p for p in targets if p.is_dir() and not self.can_delete_remote_folder(p)]
                if forbidden:
                    raise ValueError('登録フォルダー・保護対象は移動・削除できません: ' + str(forbidden[0]))
            self._clear_previous_paste_feedback()
            if action_id in ('copy_full_path', 'copy_file_name'):
                lines = (str(path) if action_id == 'copy_full_path' else path.name
                         for path in targets)
                QApplication.clipboard().setText('\n'.join(lines))
                self.footer.setText(f'{len(targets)}件の{ "フルパス" if action_id == "copy_full_path" else "ファイル名" }をコピーしました')
            elif action_id in ('copy', 'cut'):
                mime = QMimeData()
                mime.setUrls([QUrl.fromLocalFile(str(path)) for path in targets])
                mime.setData('application/x-qt-windows-mime;value="Preferred DropEffect"',
                             (2 if action_id == 'cut' else 1).to_bytes(4, 'little'))
                QApplication.clipboard().setMimeData(mime)
                self.footer.setText(f'{len(targets)}件を{"切り取り" if action_id == "cut" else "コピー"}しました')
            elif action_id == 'delete':
                current_before_delete = self.expanded_view.current_directory()
                listed = '\n'.join('・' + p.name for p in targets[:8])
                if len(targets) > 8:
                    listed += f'\nほか {len(targets) - 8} 件'
                answer = self.ask_remote_confirmation(
                    '複数項目をごみ箱へ移動',
                    f'{len(targets)}件をごみ箱へ移動しますか？\n\n{listed}')
                if answer != QMessageBox.StandardButton.Yes:
                    return
                finished = 0
                removed_directories = []
                with self.filesystem_progress('ごみ箱へ移動', len(targets)) as advance:
                    for path in targets:
                        advance(finished, len(targets), path.name)
                        was_directory = path.is_dir()
                        move_to_recycle_bin(path)
                        if was_directory:
                            removed_directories.append(path)
                        finished += 1
                        advance(finished, len(targets), path.name)
                self.info_notice(f'{finished}件をごみ箱へ移動しました')
            else:
                raise ValueError('複数選択で未対応の操作です: ' + action_id)
        except (OSError, ValueError) as exc:
            self.error('複数項目を操作できませんでした: ' + str(exc))
        finally:
            if action_id == 'delete':
                # Also recover navigation on partial failure. Only successfully
                # recycled folders are removed from the tree.
                for removed in locals().get('removed_directories', ()):
                    self._after_folder_deleted(
                        str(removed),
                        previous_current=locals().get('current_before_delete'))
                    self.notify_folder_mutation(removed.parent)
                # Refresh even after a partially successful recycle batch.
                if locals().get('finished', 0) and self.expanded_view.isVisible():
                    QTimer.singleShot(0, self.expanded_view.refresh_middle)
                # Native shell activation may arrive after the API returns.
                QTimer.singleShot(650, self._finish_batch_delete_guard)

    def _finish_batch_delete_guard(self):
        self._filesystem_dialog_depth = max(
            0, getattr(self, '_filesystem_dialog_depth', 0) - 1)

    def paste_into_expanded_directory(self, *, destination_override=None):
        """Paste to the selected folder (breadcrumb only when none selected)."""
        # Local import keeps this responsibility independently testable without
        # loading Windows/PySide6; it runs before any disk-writing operation.
        from paste_destination import choose_paste_destination, AmbiguousPasteTarget
        destination_text = (destination_override if destination_override is not None
                            else self.expanded_view.current_directory())
        if not destination_text:
            return
        try:
            selected = (() if destination_override is not None else
                        self.expanded_view.middle_selected_paths()
                        if hasattr(self.expanded_view, 'middle_selected_paths') else ())
            destination = choose_paste_destination(destination_text, selected)
            clipboard = QApplication.clipboard()
            mime = clipboard.mimeData()
            sources = clipboard_sources(mime)
            move = is_cut_clipboard(mime)
            virtual = is_virtual_file_clipboard(mime) and (
                not sources or any(not src.exists() for src in sources))
            if virtual:
                names = virtual_clipboard_names(mime)
                preflight_virtual_destination(destination, names, allow_existing=True)
                existing = {entry.name.casefold(): entry for entry in destination.iterdir()}
                conflicts = [existing[name.casefold()] for name in names or ()
                             if name.casefold() in existing]
                if conflicts and not self._ask_overwrite(destination, conflicts):
                    return
                before = {p.name.casefold() for p in destination.iterdir()}
                with processing_display().display(CURSOR):
                    paste_virtual_shell_items(destination, overwrite_confirmed=bool(conflicts))
                count = len(names) if names else sum(
                    p.name.casefold() not in before for p in destination.iterdir())
                self.info_notice(f'{count}件をZIPから貼り付けました → {destination}')
            else:
                plan = (make_paste_plan(destination, sources, allow_existing=True)
                        if move else make_paste_plan(destination, sources,
                                                     allow_existing=True,
                                                     duplicate_in_place=True))
                conflicts = paste_conflicts(plan)
                if conflicts and not self._ask_overwrite(destination, conflicts):
                    return
                run_progress = getattr(self, 'paste_with_progress', None)
                if callable(run_progress):
                    count = run_progress(plan, move=move, overwrite=bool(conflicts))
                else:
                    count = paste_items(plan, move=move, overwrite=bool(conflicts))
                if move:
                    clipboard.clear()
                self.info_notice(f'{count}件を{"移動" if move else "コピー"}しました → {destination}')
            # Only successful transfers count as pasted results. When the
            # clipboard is changed by Windows/Explorer the pending cut state
            # is automatically cleared by the common clipboard signal.
            report = getattr(self, '_record_transfer_result', None)
            if callable(report):
                if not virtual:
                    report(destination, [item.target.name for item in plan])
                else:
                    report(destination, names or ())
            # A move removes entries from the original parents as well as
            # adding them to the target. Keep all other expanded branches.
            moved_from = (moved_source_parent_directories(plan, move=True)
                          if move and not virtual else ())
            self.refresh_files_exp_directory(destination)
            # The destination gains the moved entries; each source parent loses
            # them. Reconcile both visible tree branches after a confirmed MOVE.
            if move and not virtual:
                for source_parent in moved_from:
                    if path_key(source_parent) != path_key(destination):
                        self.refresh_files_exp_directory(source_parent)
            self.expanded_view.refresh_middle()
        except AmbiguousPasteTarget as exc:
            self._warn_ambiguous_paste_target(exc)
        except (OSError, ValueError) as exc:
            DIAG.exception('EXPANDED_DIRECTORY_PASTE target=%s', destination_text)
            self.error('貼り付けできませんでした: ' + str(exc))

    def extract_all_zip(self, path):
        """Prefer Windows Explorer's wizard; supply a Qt fallback if absent."""
        self.begin_cloud_link_handoff()  # Avoid putting Windows dialog behind Qt.Tool.
        try:
            if invoke_windows_extract_all(path):
                self.footer.setText('Windowsの「すべて展開」を起動しました。展開先を確認してください')
                return
        except Exception:
            self.finish_cloud_link_handoff()
            raise
        self.finish_cloud_link_handoff()
        # The Extract All shell verb is not registered on every Windows build.
        # Use a constrained local dialog, never silently unzip on a single click.
        dialog = QDialog(self)
        dialog.setWindowTitle('すべて展開...')
        form = QVBoxLayout(dialog)
        form.addWidget(QLabel('展開先のフォルダーを指定してください。', dialog))
        folder_row = QHBoxLayout()
        destination = QLineEdit(str(default_extract_destination(path)), dialog)
        folder_row.addWidget(destination)
        browse = QPushButton('参照...', dialog)
        folder_row.addWidget(browse)
        form.addLayout(folder_row)
        show_files = QCheckBox('完了時に展開先を表示する', dialog)
        show_files.setChecked(True)
        form.addWidget(show_files)
        actions = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog)
        actions.button(QDialogButtonBox.StandardButton.Ok).setText('展開')
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        form.addWidget(actions)
        def choose_folder():
            chosen = QFileDialog.getExistingDirectory(
                dialog, '展開先フォルダー', str(Path(path).parent))
            if chosen:
                destination.setText(str(Path(chosen) / Path(path).stem))
        browse.clicked.connect(choose_folder)
        dialog.setMinimumWidth(500)
        if not self.run_launch_button_dialog(dialog, actions, destination):
            return
        dest_text = destination.text().strip()
        if not dest_text:
            raise ValueError('展開先を指定してください')
        with processing_display().display(CURSOR):
            extracted = safe_extract_zip(path, dest_text)
        self.footer.setText(f'ZIPを展開しました → {extracted}')
        if show_files.isChecked():
            open_file_explorer(extracted)
        if (self.expanded_view.isVisible() and
                self.expanded_view.current_directory() == str(extracted.parent)):
            self.expanded_view.refresh_middle()

    def open_search_folder_in_launch(self, folder):
        """Open a search result folder itself, using existing Files navigation."""
        return self.open_search_file_parent_in_launch(folder, directory=True)

    def open_search_file_parent_in_launch(self, filename, *, directory=False):
        """Open a search file's parent or the matched folder in Launch Files.

        The Files panel owns breadcrumb updates and the shared 100-stop
        back/forward history, so there is no second history writer.
        """
        from directory_address import directory_row

        parent = Path(filename) if directory else Path(filename).parent
        if not parent.is_dir():
            self.error('保存先フォルダーが見つかりません: ' + str(parent))
            return False

        options = self._read_expanded_options()
        targets = expanded_targets(self.data.get('items', []), options) if self.data else None
        page_index = next((index for index, page in enumerate(self.pages)
                           if page['page_id'] == options['page_id']), None)
        if not options['enabled'] or targets is None or page_index is None:
            self.error('Launch内のFilesビューが利用できません。表示設定を確認してください')
            return False

        # A QMenu action may still own the focus. Close only transient popups;
        # the launcher stays open and its filesystem navigation history lives on.
        context = getattr(self, '_launch_context_menu', None)
        if context is not None:
            context.close()
        self.close_cascade_for_main_interaction()
        self.hide_history_popup()
        self.hover_timer.stop()
        self.pending_menu_item = None
        self.stack = []
        self.selection = None
        self.checked.clear()
        self.page_id = options['page_id']
        self.tabs.blockSignals(True)
        try:
            self.tabs.setCurrentIndex(page_index)
        finally:
            self.tabs.blockSignals(False)

        # When coming from a search, no Files pane is shown yet. Prepare the
        # target BEFORE render() activates it: do not record an unrelated
        # default/previous first-column folder as an intermediate history stop.
        self.expanded_view.path = [directory_row(str(parent))]
        if self.view_mode != 'expanded':
            self.set_view_mode('expanded')
        self.search.clear()
        self.render()
        if not self.expanded_view.isVisible():
            self.error('Launch内のFilesビューを開けませんでした')
            return False
        # Reuse the ordinary internal folder navigation (focus + breadcrumb).
        # Its refresh is deduplicated by DirectoryNavigationHistory.record().
        if not self.expanded_view.go_to_directory(str(parent)):
            self.error('Launch内でフォルダーを開けませんでした: ' + str(parent))
            return False
        # The destination list has been freshly populated. Highlight the
        # original search hit (not its parent or the first item), and scroll
        # it into view without changing directory history again.
        selected = (self.expanded_view.select_middle_file(filename)
                    if not directory else False)
        self.footer.setText(('Launch内でファイルを選択しました: ' + str(filename))
                            if selected else
                            ('Launch内でフォルダーを開きました: ' + str(parent)))
        return True

    def perform_filesystem_context_action(self, action_id, target, kind):
        """Display belongs to JSON; filesystem work belongs to OS action helpers."""
        try:
            path = Path(target)
            # Index/search contents can change after a context menu opens.
            if not path.exists():
                self.error('ファイルまたはフォルダーが見つかりません: ' + str(path))
                return
            if (kind == 'file' and not path.is_file()) or (kind == 'folder' and not path.is_dir()):
                self.error('対象の種類が変更されています: ' + str(path))
                return
            if kind == 'folder' and action_id in ('cut', 'delete'):
                if not self.can_delete_remote_folder(path):
                    self.error('登録フォルダー・ドライブ・保護対象の親フォルダーは移動・削除できません: ' + str(path))
                    return
            # Copy/cut/delete/rename (and other file actions) start a new
            # interaction: do not leave the previous paste's teal rows visible.
            # Clipboard cut state is separately controlled by the OS clipboard.
            reset = getattr(self, '_clear_previous_paste_feedback', None)
            if callable(reset):
                reset()
            if action_id == 'treasure_explore':
                if kind == 'folder':
                    QTimer.singleShot(0, lambda p=path: self.open_treasure_explorer(p))
                return
            if action_id == 'quick_dive':
                if kind == 'file' and path.suffix.casefold() in ('.json', '.md', '.db', '.sqlite', '.sqlite3'):
                    QTimer.singleShot(0, lambda p=path: self.open_quick_dive(p))
                return
            if action_id in ('copy', 'cut'):
                # QMimeData local file URLs interoperate with Explorer and with
                # the existing directory paste button. Mark cut as MOVE, not COPY.
                mime = QMimeData()
                mime.setUrls([QUrl.fromLocalFile(str(path.resolve()))])
                mime.setData('application/x-qt-windows-mime;value="Preferred DropEffect"',
                             (2 if action_id == 'cut' else 1).to_bytes(4, 'little'))
                QApplication.clipboard().setMimeData(mime)
                self.footer.setText(f'{path.name} を{"切り取り" if action_id == "cut" else "コピー"}しました')
            elif action_id == 'refresh_directory' and kind == 'folder':
                self.refresh_folder_information(path)
            elif action_id == 'delete':
                # A deleted current folder must not be resolved again AFTER
                # the OS has removed it.  Remember its old breadcrumb now.
                current_before_delete = self.expanded_view.current_directory()
                visible_menu = self._directory_menu_for_path(path.parent)
                self.hover_timer.stop()
                self.pending_menu_item = None
                self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
                try:
                    answer = self.ask_remote_confirmation(
                        'ごみ箱へ移動',
                        f'次の{"フォルダー" if kind == "folder" else "ファイル"}を削除しますか？\n\n{path}\n\n'
                        'Windowsのごみ箱へ移動します。ごみ箱に対応しない場所ではOSの警告を確認してください。')
                    if answer != QMessageBox.StandardButton.Yes:
                        return
                    with self.filesystem_progress('ごみ箱へ移動', 1) as advance:
                        advance(0, 1, path.name)
                        move_to_recycle_bin(path)
                        advance(1, 1, path.name)
                finally:
                    # Windows native recycle-bin and Qt.Tool focus events can
                    # arrive AFTER the modal dialog returns. The previous
                    # immediate decrement dismissed the whole launcher.
                    QTimer.singleShot(900, lambda: setattr(
                        self, '_filesystem_dialog_depth',
                        max(0, getattr(self, '_filesystem_dialog_depth', 0) - 1)))
                # Move the breadcrumb and Files Exp to the real parent BEFORE
                # refreshing/rebuilding any file views or popup columns.
                if kind == 'folder':
                    self._after_folder_deleted(
                        str(path), previous_current=current_before_delete)
                # A delete refresh does not carry over old paste highlights.
                # Do not reopen a popup for a directory that was just removed.
                # Keep the refreshed parent as the Files breadcrumb.
                deleted_current_folder = (kind == 'folder' and
                    current_before_delete is not None and
                    (path_key(current_before_delete) == path_key(path) or
                     path_key(current_before_delete).startswith(path_key(path).rstrip('/') + '/')))
                if deleted_current_folder:
                    context_menu = getattr(self, '_launch_context_menu', None)
                    if context_menu is not None:
                        context_menu.close()
                elif visible_menu is not None:
                    # The row context QMenu may still own Qt focus when the
                    # modal confirmation exits. Close it FIRST so the new
                    # folder column is not hidden by its subsequent cleanup.
                    context_menu = getattr(self, '_launch_context_menu', None)
                    if context_menu is not None:
                        context_menu.close()
                    # Never skip the visual confirmation just because the old
                    # Qt.Tool popup temporarily became invisible in the dialog.
                    QTimer.singleShot(0, lambda m=visible_menu:
                                      self.refresh_deleted_directory(m))
                else:
                    # Files in the expanded middle panel have no classic
                    # CascadeMenu; refresh that live panel rather than losing
                    # it through a main-list render during shell deactivation.
                    if (getattr(self, 'expanded_view', None) is not None and
                            self.expanded_view.isVisible() and
                            self.expanded_view.current_directory() == str(path.parent)):
                        QTimer.singleShot(0, self.expanded_view.refresh_middle)
                    elif not deleted_current_folder:
                        self.render()
                if self.file_index_settings.get('enabled', True) and not self.file_index_busy:
                    QTimer.singleShot(0, lambda: self.refresh_file_index_after_mutation())
                self.info_notice(f'削除を完了しました: {path.name}')
            elif action_id in ('copy_full_path', 'copy_path'):
                QApplication.clipboard().setText(str(path))
            elif action_id == 'copy_file_name':
                QApplication.clipboard().setText(path.name)
            elif action_id == 'copy_cloud_link':
                # The provider's native copy-link dialog is NOT a child of
                # this Qt.Tool window. Allow it above Launch temporarily;
                # keep Launch visible and preserve its Files/navigation state.
                self.begin_cloud_link_handoff()
                try:
                    invoked = request_native_copy_link(path)
                    if invoked:
                        self.footer.setText('Windowsへリンクのコピーを依頼しました。コピー結果・共有範囲をご確認ください')
                    else:
                        # Older shell APIs cannot enumerate all Windows 11
                        # cloud-provider verbs; Explorer remains the fallback.
                        select_in_explorer(path)
                        self.footer.setText('エクスプローラーから「リンクのコピー」を選択してください')
                except Exception:
                    self.finish_cloud_link_handoff()
                    raise
            elif action_id == 'extract_all' and kind == 'file':
                if not is_extractable_zip(path):
                    raise ValueError('すべて展開はZIPファイルのみ対象です')
                self.extract_all_zip(path)
            elif action_id == 'open_with' and kind == 'file':
                # The legacy topmost Tool window must yield to Windows' native
                # chooser. A normal keep-visible window can stay behind it.
                if getattr(self, 'dismiss_on_outside_click', True):
                    self.dismiss()
                open_with_windows_dialog(path)
            elif action_id == 'open_parent_folder' and kind == 'file':
                open_parent_folder(path)
            elif action_id == 'open_parent_terminal' and kind == 'file':
                open_parent_powershell(path)
            elif action_id == 'commander_run' and kind == 'file':
                from commander.launch_adapter import launch_workspace_root, guarded_open
                # Let the native context QMenu finish closing BEFORE the
                # new top-level dialog claims keyboard focus on Windows.
                workspace = launch_workspace_root(self, path)
                QTimer.singleShot(75, lambda p=path, root=workspace:
                    guarded_open(self, p, root))
            elif action_id == 'run_in_powershell' and kind == 'file':
                run_in_powershell(path)
            elif action_id == 'run_with_completion' and kind == 'file':
                self.script_completion_controller().submit(path)
            elif action_id == 'open_explorer':
                open_file_explorer(path)
            elif action_id == 'open_terminal':
                open_folder_terminal(path)
            elif action_id == 'properties':
                # FRB Launch is a permanently topmost Qt.Tool window. Native
                # Native property sheets are not topmost. In keep-visible mode,
                # drop Launch's topmost z-order until the user returns; in the
                # legacy hide mode retain the original dismiss behavior.
                if getattr(self, 'dismiss_on_outside_click', True):
                    self.dismiss()
                    show_windows_properties(path)
                else:
                    self.begin_cloud_link_handoff()
                    try:
                        show_windows_properties(path)
                    except Exception:
                        self.finish_cloud_link_handoff()
                        raise
            elif action_id == 'git_commit_from_zip':
                self.git_commit_using_filename(path)
            elif action_id == 'rename':
                name, accepted = self.ask_launch_text('名前の変更', '新しい名前:', text=path.name)
                if not accepted or name == path.name:
                    return
                if kind == 'file' and Path(name).suffix.casefold() != path.suffix.casefold():
                    answer = self.ask_remote_confirmation(
                        '拡張子の変更',
                        'ファイルの拡張子が変わります。名前を変更しますか？')
                    if answer != QMessageBox.StandardButton.Yes:
                        return
                new_path = rename_file_or_folder(path, name)
                if kind == 'folder':
                    for panel in getattr(self, 'files_exp_panels', lambda: tuple(
            panel for panel in (
                getattr(getattr(self, 'remote_window', None), 'files_exp_panel', None),
                getattr(getattr(self, 'expanded_view', None), 'embedded_files_exp', None))
            if panel is not None))():
                        panel.reflect_external_folder_rename(str(path), str(new_path))
                    self.notify_folder_mutation(path.parent)
                # Source columns may hold the old path; safely close them and
                # refresh the current page/search result after a successful rename.
                self.close_cascade_for_main_interaction()
                self.render()
                if self.file_index_settings.get('enabled', True) and not self.file_index_busy:
                    QTimer.singleShot(0, lambda: self.refresh_file_index_after_mutation())
            else:
                raise ValueError('未対応の操作: ' + str(action_id))
        except (OSError, ValueError, RuntimeError) as exc:
            DIAG.exception('FILESYSTEM_CONTEXT action=%s target=%s', action_id, target)
            self.error('操作を実行できませんでした: ' + str(exc))

    def script_completion_controller(self):
        from script_completion_ui import ScriptCompletionController
        controller = getattr(self, '_script_completion_controller', None)
        if controller is None:
            controller = ScriptCompletionController(QApplication.instance(),
                STATE / 'ScriptRunLogs', lambda: theme_family(self.color_theme) != 'light',
                retention_options=LOG_RETENTION_OPTIONS)
            self._script_completion_controller = controller
        return controller

    def git_commit_using_filename(self, selected_path):
        """Ask a human for the Git repository; filename is message text only."""
        try:
            if not Path(selected_path).is_file():
                raise ValueError('存在するファイルだけが対象です（フォルダーは対象外）')
            options = read_git_commit_options(GIT_COMMIT_OPTIONS)
            if options.get('version') != 2:
                raise ValueError('Git設定をversion=2（リポジトリ一覧）へ更新してください')
            if not options['enabled']:
                raise ValueError('Gitコミット機能は設定で無効になっています')

            # The source filename is NEVER used to infer a repository.
            # Selection starts blank for EVERY commit (even if there is only one).
            dialog = QDialog(self)
            dialog.setWindowTitle('Gitコミット先とメッセージ')
            form = QVBoxLayout(dialog)
            form.setContentsMargins(14, 12, 14, 12)
            form.setSpacing(8)
            form.addWidget(QLabel('コミット先リポジトリ（必ず選択）:', dialog))
            repository_selector = QComboBox(dialog)
            repository_selector.setMinimumWidth(510)
            repository_selector.addItem('選択してください...', '')
            for entry in options['repositories']:
                repository_selector.addItem(
                    f'{entry["name"]}  [{entry["path"]}]', entry['id'])
            repository_selector.setCurrentIndex(0)
            form.addWidget(repository_selector)
            form.addWidget(QLabel('選択ファイルの名前（編集できます）:', dialog))
            message_editor = QLineEdit(dialog)
            message_editor.setText(Path(selected_path).name)
            message_editor.setMinimumWidth(510)
            message_editor.selectAll()
            form.addWidget(message_editor)
            actions = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
                dialog)
            actions.accepted.connect(dialog.accept)
            actions.rejected.connect(dialog.reject)
            form.addWidget(actions)
            dialog.setMinimumWidth(680)
            dialog.resize(720, dialog.sizeHint().height())
            accepted = self.run_launch_button_dialog(
                dialog, actions, repository_selector, wheel_combo=repository_selector)
            if not accepted:
                return
            chosen_id = repository_selector.currentData()
            message = message_editor.text()
            # Validate the explicit choice BEFORE reading any repository state.
            selected_options = selected_git_commit_options(options, chosen_id)
            if not message.strip():
                raise ValueError('コミットメッセージは空にできません')
            preview = git_commit_preview(selected_options)
            visible_changes = '\n'.join(preview['changes'][:12])
            if len(preview['changes']) > 12:
                visible_changes += f'\n...ほか {len(preview["changes"])-12} 件'
            answer = self.ask_remote_confirmation(
                'Gitコミットの確認',
                '選択したGitリポジトリの変更をコミットしますか？',
                informative=(f'リポジトリ: {preview["repository"]}\n'
                             f'コミットメッセージ: {message}\n'
                             f'変更候補: {len(preview["changes"])} 件\n\n'
                             f'{visible_changes}\n\n'
                             '※ 選択ファイルはメッセージの元になるだけで、コミット対象の限定・追加はしません。\n'
                             + ('未追跡ファイルも対象です。' if preview['include_untracked']
                                else '未追跡ファイルは追加しません。')))
            if answer != QMessageBox.StandardButton.Yes:
                return
            committed = processing_display(FilesOperationProgress).run_background(
                lambda: commit_tracked_changes(preview['repository'], message,
                                               include_untracked=preview['include_untracked']),
                MESSAGE, verb='Gitコミット', parent=self)
            self.info_notice('Gitコミット完了：' + committed)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            DIAG.exception('GIT_COMMIT_FROM_FILENAME path=%s', selected_path)
            self.error('Gitコミットできませんでした: ' + str(exc))

    def contextMenuEvent(self, event):
        # The root QWidget cannot distinguish page content from its tab,
        # search box, footer or reordering overlay. The ONLY background menu
        # entry point is the QTreeWidget viewport guard above.
        event.accept()

    def open_target(self,target,browser="",profile=""):
        if browser.lower() == 'chrome' and not profile:windows.open_chrome(target);return
        if browser.lower() in ('chrome','edge'):
            windows.open_browser(target,browser.lower(),profile)
            return
        if file_index.logos_document_json(target):
            self.open_logos_console(work=True, document_path=str(Path(target).resolve()))
            return
        if not windows.IS_WINDOWS:raise RuntimeError('起動操作はWindowsで利用できます')
        if target.lower().startswith('shell:'):
            import subprocess
            subprocess.Popen(['explorer.exe',target])
        else:
            # ShellExecute's default current directory is not guaranteed to
            # be the script's directory (especially from an indexed search).
            # Pass it explicitly for batch files; keep other Open behavior.
            path = Path(target)
            if path.suffix.casefold() in ('.bat', '.cmd') and path.is_file():
                os.startfile(target, cwd=str(path.resolve().parent))
            else:
                os.startfile(target)

    def expander(self, values=None):
        ex=Expander(self.data,QApplication.clipboard().text(),values or {})
        ex.values.update(launch_data=str(CONFIG),launch_dir=str(ROOT),launch_home=str(LAUNCH_HOME),launch_scripts=str(LAUNCH_HOME/'scripts'))
        # Portable bundle or FRB_Apps sibling Studio takes priority over a
        # stale absolute path saved in Launch JSON. Never rewrite user data.
        # Menus, Run actions, Change Core and file routes share this value.
        bundled = bundled_studio_root(LAUNCH_HOME)
        if bundled is not None:
            ex.values['studio_root'] = bundled
        return ex

    def open_registered_step_in_browser(self, step):
        """Run a plain authored HTTP(S) Open in a NEW embedded Browser tab.

        Explicit Chrome/Edge destinations and all non-URL operations retain
        their existing execution path. Resolve/validate BEFORE changing UI.
        """
        if self.webview_settings.get('mode') != 'embedded':
            return False
        url = registered_embedded_url(step)
        if not url:
            return False
        options = getattr(self, 'expanded_options', {}) or {}
        browser_page = options.get('page_id')
        page_index = next((i for i, page in enumerate(self.pages)
                           if page.get('page_id') == browser_page), None)
        if page_index is None:
            return False  # No Files/Browser workspace is configured.
        view = self.expanded_view
        if not view._ensure_web_view():
            return False  # Qt WebEngine unavailable; use original URL opener.
        # Browser lives in the expanded Files page, not in the classic menu.
        if self.page_id != browser_page:
            self.switch_page(page_index)
        elif self.stack or self.selection is not None:
            self.stack = []
            self.selection = None
            self.checked.clear()
            self.render()
        if self.view_mode != 'expanded':
            self.set_view_mode('expanded')
        if self.search.text():
            self.search.clear()
        self.update_expanded_visibility()
        if not view.isVisible():
            return False
        return bool(view.show_web_url(url, new_tab=True))

    def _resolve_registered_shell_shortcut(self, row):
        """Resolve missing tracked files without touching physical .lnk files.

        A successful relocation is saved via Studio Change Core; never edit
        JSON directly. Old entries without tracking data use legacy behavior.
        """
        update = tracking_target_update(row)
        if update is None:
            return row
        new_path, new_blob = update
        page_id, item_id = str(row.get('page_id') or ''), str(row.get('item_id') or '')
        if not page_id or not item_id:
            raise ShellLinkError('追跡項目の登録IDが見つかりません')
        current, sha = read_item_for_edit(CONFIG, page_id, item_id)
        if not matches_original_tracking(current, row):
            raise ShellLinkError('Studio側でショートカットが編集されました。再読み込みしてください')
        changes = update_record_changes(current, new_path, new_blob)
        try:
            studio = studio_core_root(LAUNCH_HOME, self.expander().values.get('studio_root', ''))
            plan = prepare_update(CONFIG, studio, page_id, item_id, changes, base_sha256=sha)
            commit_update(plan)
        except (RegistrationError, OSError, ValueError) as exc:
            # Tracking succeeded, but Studio may be temporarily unavailable.
            # Launch the located file rather than rendering the shortcut inert;
            # never bypass Change Core by editing JSON here.
            DIAG.warning('SHELL_LINK_SAVE_PENDING item=%s reason=%s', item_id, exc)
            self.info_notice('ファイルは追跡できましたが、Launch登録情報の保存に失敗しました')
        # Only a local execution snapshot is changed; main data refreshes via
        # the pre-existing config reload, outside the active launch sequence.
        result = dict(row)
        result['launch_actions'] = [dict(a) for a in row['launch_actions']]
        result['launch_actions'][0]['launch_target'] = new_path
        result['launch_shell_link_data'] = new_blob
        DIAG.info('SHELL_LINK_RESOLVED item=%s', item_id)
        return result

    def _try_registered_editor_preview(self, step, studio_root):
        """Offer one menu document to the existing Files third-column hosts.

        The host retains all HWND/IME/Z-order responsibility. Do not dismiss
        Launch, spawn a second editor or convert unsupported Run operations.
        """
        view = getattr(self, 'expanded_view', None)
        if (view is None or not view.isVisible()
                or getattr(view, '_workspace_mode', None) != 'files'
                or getattr(self, 'view_mode', None) != 'expanded'):
            return False
        # Generic documents must be classified against the actual editor runtime,
        # before legacy Studio or VSCode can claim an external ViewDef JSON.
        if step.get('launch_action_type') in ('Open', 'GenericEditor') and not step.get('launch_browser') and not step.get('launch_browser_profile'):
            filename = step.get('launch_target', '')
            if isinstance(filename, str) and filename.casefold().endswith('.json'):
                from file_index import logos_document_json
                if logos_document_json(filename):
                    return False  # Logos opens in its own window via the ordinary queue.
            if isinstance(filename, str) and filename.casefold().endswith('.md') and step.get('launch_action_type') == 'Open':
                from third_column_host_options import markdown_editor
                if markdown_editor(LAUNCH_HOME) == 'forger':
                    return view.show_generic_document_preview(filename)
            if isinstance(filename, str) and filename.casefold().endswith('.json') and file_index.generic_editor_json(filename, self.generic_document_root(studio_root)):
                return view.show_generic_document_preview(filename)
        from registered_editor_preview import registered_editor_preview
        preview = registered_editor_preview(step, studio_root)
        if preview is None:
            return False
        from third_column_host_options import embedded_editor_enabled
        if preview.kind == 'studio':
            if not embedded_editor_enabled(LAUNCH_HOME, 'studio'):
                return False
            accepted = view.show_studio_preview(preview.target)
        else:
            target = preview.target
            if target.app == 'sakura':
                from sakura_guest_bridge import enabled as guest_enabled
                allowed = guest_enabled()
            elif target.app == 'vscode':
                from vscode_guest_bridge import enabled as guest_enabled
                allowed = guest_enabled()
            else:
                allowed = embedded_editor_enabled(LAUNCH_HOME, target.app)
            if not allowed:
                return False
            from external_preview_route import dedicated_editor_available, find_vault_root
            if (target.app == 'obsidian' and find_vault_root(target.path) is None):
                return False  # Vault-outside notes keep their normal window.
            if not dedicated_editor_available(target):
                return False
            accepted = view.show_external_preview(target)
        if accepted:
            DIAG.info('REGISTERED_THIRD_COLUMN kind=%s app=%s',
                      preview.kind, getattr(preview.target, 'app', 'studio'))
        return bool(accepted)

    def execute(self,row,values=None):
        DIAG.info('ITEM id=%s title=%s busy=%s',row.get('item_id'),row.get('title'),self.busy)
        if self.busy:return
        self._clipboard_job_title = str(row.get('title') or '')
        # In Three-layer mode, URLs (including deep bookmark menu actions)
        # open inside Launch. Files, scripts and classic-mode actions are intact.
        if self.open_bookmark_web_view(row):
            return
        try:
            row = self._resolve_registered_shell_shortcut(row)
            ex=self.expander(values)
            # Resolve all values before any side effects.
            self.queue=[]
            studio_root = getattr(ex, 'values', {}).get('studio_root', '')
            expanded_steps = []
            for raw in row.get('launch_actions',[]):
                step={k:([ex.expand(a) for a in val] if k=='launch_arguments' else ex.expand(val) if isinstance(val,str) else val) for k,val in raw.items()}
                expanded_steps.append(step)
                # Directly registered local files must behave exactly like
                # file-index hits and expanded-folder files. In particular, a
                # Studio-managed JSON opens via --open-json instead of the OS
                # file association. Authored Run/browser actions remain intact.
                if (step.get('launch_action_type') == 'Open' and not step.get('launch_browser') and not step.get('launch_browser_profile')
                        and isinstance(step.get('launch_target'), str) and step['launch_target'].casefold().endswith('.json')
                        and file_index.generic_editor_json(step['launch_target'], self.generic_document_root(studio_root))):
                    self.queue.append({'launch_action_type': 'GenericEditor', 'launch_target': step['launch_target']})
                elif (step.get('launch_action_type') == 'Open' and not step.get('launch_browser') and not step.get('launch_browser_profile')
                        and isinstance(step.get('launch_target'), str) and step['launch_target'].casefold().endswith('.md')):
                    from third_column_host_options import markdown_editor
                    if markdown_editor(LAUNCH_HOME) == 'forger':
                        self.queue.append({'launch_action_type': 'GenericEditor', 'launch_target': step['launch_target']})
                    else:
                        self.queue.extend(file_index.route_registered_open_step(step, studio_root))
                else:
                    self.queue.extend(file_index.route_registered_open_step(step, studio_root))
            # The editor route must inspect the ORIGINAL authored action:
            # route_registered_open_step can turn a plain .md/.json Open into
            # Run, and the ordinary Run queue must remain unchanged on refusal.
            # Multi-step jobs always use the original sequential semantics.
            if (len(expanded_steps) == 1 and
                    getattr(self, '_try_registered_editor_preview',
                            lambda *_: False)(expanded_steps[0], studio_root)):
                self.queue.clear()
                return
            # A user-authored URL without an explicit external destination
            # opens in a NEW Launch Browser tab. Never dismiss Launch first;
            # its Browser needs to be visible. Multi-step commands retain the
            # established queue semantics (no silent action reordering).
            if (len(self.queue) == 1 and
                    self.open_registered_step_in_browser(self.queue[0])):
                self.queue.clear()
                return
            # A single authored Open of a *folder* is navigation within the
            # Launch Files workspace, not Windows Explorer. Resolve after
            # expansion, before dismiss/busy/OS dispatch; multi-step jobs and
            # explicit external-browser actions keep their original meaning.
            folder_target = embedded_folder_target(self.queue)
            if folder_target is not None:
                self.queue.clear()
                self.open_search_folder_in_launch(folder_target)
                return
            self.busy=True;DIAG.info('QUEUE steps=%s',len(self.queue))
            hide_after_launch = getattr(self, 'dismiss_on_outside_click', True)
            if should_start_before_dismiss(self.queue):
                # GUI children inherit foreground permission when started
                # while Launch is active, regardless of its display mode.
                self._foreground_handoff_pending = True
                DIAG.info('FOREGROUND_HANDOFF starting GUI child before UI transition')
                self.next_step()
                if self.busy and hide_after_launch:
                    self.dismiss()
            else:
                self._foreground_handoff_pending = False
                if hide_after_launch:
                    # Preserve the original Tool-mode hide-then-launch delay.
                    self.dismiss()
                    QTimer.singleShot(180, self.next_step)
                else:
                    # Normal-window mode stays visible. Let Qt close any
                    # context menu first, then run without an extra delay.
                    QTimer.singleShot(0, self.next_step)
        except Exception as e:
            DIAG.exception('PREPARE failed');self.error(e)

    def generic_document_root(self, configured):
        from launch_option_runtime import find_studio_root
        return find_studio_root(LAUNCH_HOME, configured) or configured

    def generic_document_session(self, filename):
        key = os.path.normcase(str(Path(filename).resolve()))
        sessions = getattr(self, '_generic_document_windows', {})
        if key in sessions or any(os.path.normcase(str(getattr(s, '_document_path', ''))) == key for s in sessions.values()):
            return getattr(self, '_forger_workspace', None)
        return None

    def redock_generic_document(self, widget):
        """Explicit return from a live desktop document, never reopen from disk."""
        if (self.generic_document_session(widget._document_path) is not widget
                or widget._close_pending or widget._close_approved):
            return False
        view = getattr(self, 'expanded_view', None)
        if (view is None or self.view_mode != 'expanded' or view.isHidden()):
            message = 'Launchの3列表示を開いてから、もう一度「FRB Launchへ戻す」を押してください。'
            getattr(widget, '_show_status', widget.label.setText)(message)
            return False
        if not self.isVisible() or self.isMinimized():
            self.show_launcher_normal_or_saved()
        view.show_files_view()
        self.raise_()
        self.activateWindow()
        return view.show_generic_document_preview(str(widget._document_path), existing_widget=widget)

    def open_quick_dive(self, filename):
        try:
            from option_settings_window import OptionSettingsWindow
            old = getattr(self, '_quick_dive_window', None)
            if old is not None:
                old.close()
            dialog = OptionSettingsWindow(LAUNCH_HOME, STATE,
                studio_root=self.expander().values.get('studio_root', ''), parent=self,
                theme=self.color_theme, confirm_close=self.ask_remote_confirmation,
                show_notice=self.show_launch_notice, quick_dive_path=filename)
            self._quick_dive_window = dialog
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            def forget(*_):
                if getattr(self, '_quick_dive_window', None) is dialog:
                    self._quick_dive_window = None
            dialog.destroyed.connect(forget)
        except Exception as exc:
            self.error('ちょい掘り！を起動できません: ' + str(exc))

    def open_treasure_explorer(self, folder=None):
        """Open the same read-only explorer from folder or global menus.

        The existing host needs a valid directory for its mode contract;
        treasure sources themselves are independent of that directory.
        """
        try:
            from option_settings_window import OptionSettingsWindow
            target = Path(LAUNCH_HOME if folder is None else folder).resolve(strict=True)
            if not target.is_dir():
                raise ValueError('フォルダーを指定してください。')
            old = getattr(self, '_quick_dive_window', None)
            if old is not None:
                old.close()
            dialog = OptionSettingsWindow(LAUNCH_HOME, STATE,
                studio_root=self.expander().values.get('studio_root', ''), parent=self,
                theme=self.color_theme, confirm_close=self.ask_remote_confirmation,
                show_notice=self.show_launch_notice, treasure_folder=target)
            self._quick_dive_window = dialog
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            def forget(*_):
                if getattr(self, '_quick_dive_window', None) is dialog:
                    self._quick_dive_window = None
            dialog.destroyed.connect(forget)
        except Exception as exc:
            self.error('宝箱から探索を起動できません: ' + str(exc))

    def open_generic_document(self, filename, *, dock=False):
        startup_started = time.monotonic()
        from option_settings_window import OptionSettingsWindow
        path = Path(filename).resolve(strict=True)
        key = os.path.normcase(str(path))
        windows_by_path = getattr(self, '_generic_document_windows', {})
        self._generic_document_windows = windows_by_path
        from forger_workspace import ForgerWorkspace
        workspace = getattr(self, '_forger_workspace', None)
        if workspace is not None and (workspace._close_pending or workspace._close_approved):
            raise RuntimeError('文書の終了確認中です。')
        existing_key = next((k for k,s in windows_by_path.items() if k == key or os.path.normcase(str(getattr(s, '_document_path', ''))) == key), None)
        if existing_key is not None:
            workspace.select(existing_key)
            if not dock:
                self._show_forger_workspace(workspace)
            return workspace
        from remote_files_exp_roots import registered_folder_roots
        from registered_root_studio import verified_registered_root
        expand = self.expander().expand
        exp_options = self.expanded_options or {}
        files_page = str(exp_options.get('page_id') or 'system')
        files_anchor = str(exp_options.get('files_item_id') or 'folders')
        exp_roots = []
        for candidate in registered_folder_roots(self._remote_files_first_column_rows(), expand):
            source = verified_registered_root(candidate, self.pages, self.authored_items, expand)
            if source and str(source.get('page_id')) == files_page and str(source.get('parent_item_id') or '') == files_anchor:
                exp_roots.append(candidate)
        created = workspace is None
        if created:
            workspace = ForgerWorkspace(theme=self.color_theme,
                confirm=self.ask_remote_confirmation, notice=self.show_launch_notice,
                redock=self.redock_generic_document, open_document=self.open_generic_document,
                validate_document=lambda f: (Path(f).is_file() and Path(f).suffix.casefold() == '.md') or file_index.generic_editor_json(f, self.generic_document_root(self.expander().values.get('studio_root', ''))),
                session_closed=lambda k: windows_by_path.pop(k, None),
                pick_files=self.pick_forger_documents)
        try:
            dialog = OptionSettingsWindow(LAUNCH_HOME, STATE,
                studio_root=self.expander().values.get('studio_root', ''), parent=workspace,
                theme=self.color_theme, document_path=path,
                confirm_close=self.ask_remote_confirmation,
                show_notice=self.show_launch_notice,
                redock_document=self.redock_generic_document,
                run_action=self.run_forge_action, git_options=GIT_COMMIT_OPTIONS, exp_roots=exp_roots,
                workspace=workspace, startup_started=startup_started)
            dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            workspace.add_session(dialog)
        except Exception:
            if created:
                workspace.deleteLater()
            raise
        windows_by_path[key] = dialog
        if created:
            self._forger_workspace = workspace
            workspace.destroyed.connect(lambda *_: self._forget_forger_workspace(workspace))
        if not dock:
            self._show_forger_workspace(workspace)
        return workspace

    def pick_forger_documents(self, owner, title, directory, file_filter):
        # Native picker shares Launch's no-dismiss guard while its window owns focus.
        self._filesystem_dialog_depth = getattr(self, '_filesystem_dialog_depth', 0) + 1
        try:
            return QFileDialog.getOpenFileNames(owner, title, directory, file_filter)
        finally:
            self._filesystem_dialog_depth -= 1

    def _forget_forger_workspace(self, workspace):
        if getattr(self, '_forger_workspace', None) is workspace:
            self._forger_workspace = None

    def _show_forger_workspace(self, workspace):
        if workspace.is_desktop():
            workspace.show_desktop()
            return
        view = getattr(self, 'expanded_view', None)
        panel = getattr(view, 'studio_preview', None)
        if panel is not None and getattr(panel, '_generic_widget', None) is workspace:
            if view.isVisible() and getattr(view, '_workspace_mode', None) == 'files' and panel.isVisible():
                workspace.show()
                workspace.view.setFocus()
            else:
                panel.pop_out_generic_document()
        else:
            workspace.show_desktop()

    def run_forge_action(self, document, request, owner):
        from forge_action_host import run_document_action
        return run_document_action(document, request, owner=owner,
            confirm=self.ask_remote_confirmation,
            controller=self.script_completion_controller(), launch_home=LAUNCH_HOME,
            git_options=GIT_COMMIT_OPTIONS)

    def next_step(self):
        if not self.queue:self.busy=False;DIAG.info('COMPLETE');return
        step=self.queue.pop(0)
        try:
            kind=step['launch_action_type']
            DIAG.info('STEP type=%s remaining=%s',kind,len(self.queue))
            if kind in {'SendKey','ClipboardCopy'}:
                if kind=='SendKey':windows.restore(self.target)
                QApplication.clipboard().setText(step.get('launch_text',''))
                # Report the completed clipboard write (not an unverified
                # SendKeys paste) in the existing transient footer. Applies
                # to dates/templates and recipient/emoji selection alike.
                self.info_notice('クリップボードにコピーしました：' +
                                 str(getattr(self, '_clipboard_job_title', '') or '選択した文字列'))
                if kind=='SendKey':windows.paste(self.target)
            elif kind=='Open':
                if step.get('launch_browser_profile'):self.open_target(step['launch_target'],step.get('launch_browser',''),step['launch_browser_profile'])
                elif step.get('launch_browser'):self.open_target(step['launch_target'],step['launch_browser'])
                else:self.open_target(step['launch_target'])
            elif kind=='LogosConsole':
                self.open_logos_console(work=True, document_path=step.get('launch_logos_document'))
            elif kind=='GenericEditor':
                self.open_generic_document(step['launch_target'])
            elif kind=='Run':
                program=step['launch_program'];args=studio_launch_arguments(program, step.get('launch_arguments',[]))
                # BAT/CMD always starts in its own folder, including an
                # authored cmd.exe /d /c script. Unrelated Run steps retain
                # their configured working directories.
                cwd=(batch_script_working_directory(program,args)
                     or step.get('launch_working_directory') or str(ROOT))
                args,transcript=wifi_transcript_arguments(program,args,STATE)
                DIAG.info('RUN program=%s cwd=%s console=%s wait=%s transcript=%s',program,cwd,step.get('launch_show_console',False),step.get('launch_wait_for_exit',False),transcript)
                self.proc = start_process(program, args, cwd, step.get('launch_show_console',False))
                DIAG.info('PROCESS started pid=%s',getattr(self.proc,'pid',None))
                if getattr(self, '_foreground_handoff_pending', False):
                    self._foreground_handoff_pending = False
                    try:
                        granted = windows.allow_child_foreground(getattr(self.proc, 'pid', None))
                        DIAG.info('FOREGROUND_HANDOFF pid=%s granted=%s',
                                  getattr(self.proc, 'pid', None), granted)
                    except OSError as focus_error:
                        # The child has already started. Foreground permission
                        # is best effort: never report the launch as failed.
                        DIAG.warning('FOREGROUND_HANDOFF denied: %s', focus_error)
                if step.get('launch_wait_for_exit'):
                    self.timedout=False
                    self.process_started=time.monotonic()
                    self.process_timeout=int(step.get('launch_timeout_ms',30000))/1000
                    if not hasattr(self,'process_timer'):
                        self.process_timer=QTimer(self)
                        self.process_timer.setInterval(100)
                        self.process_timer.timeout.connect(self.poll_process)
                    self.process_timer.start();return
            QTimer.singleShot(100,self.next_step)
        except Exception as e:
            DIAG.exception("STEP failed");self.fail(str(e))

    def poll_process(self):
        code=self.proc.poll()
        if code is None:
            if not self.timedout and time.monotonic()-self.process_started >= self.process_timeout:
                self.queue=[];self.timedout=True
                self.error('タイムアウトしました。後続処理を中止し、実行中の処理が終了するまで待ちます')
            return
        DIAG.info('PROCESS exited code=%s timedout=%s',code,self.timedout)
        prune_diagnostics()
        self.process_timer.stop()
        if self.timedout:self.busy=False;return
        if code!=0:self.fail(f'外部処理の終了コード: {code}（トレイの「ログフォルダーを開く」で詳細を確認）')
        else:self.next_step()

    def fail(self,message):
        self._foreground_handoff_pending = False
        self.queue=[];self.busy=False
        if hasattr(self,'process_timer'):self.process_timer.stop()
        self.error(message)

    def closeEvent(self, event):
        # Title-bar × is an explicit user request, not an outside-click.
        # Keep a docked Sakura HWND parented (no implicit pop-out/WM_CLOSE),
        # but allow Launch itself to hide in the tray as it always did.
        event.ignore()
        self.dismiss(force=True)

    def _remove_application_event_filters(self):
        """Detach Launcher-owned filters from the longer-lived QApplication.

        A parented QObject filter is not a safe reference to keep on qApp:
        during interpreter/Qt teardown its Python wrapper can outlive the
        underlying C++ Launcher. The cleanup is intentionally idempotent.
        """
        if getattr(self, '_application_filters_removed', False):
            return
        self._application_filters_removed = True
        app = QApplication.instance()
        if app is None:
            return
        for name in ('_cascade_outside_click_filter',
                     '_history_outside_click_filter',
                     '_frame_cursor_reset_filter',
                     '_normal_click_activation_filter'):
            filt = getattr(self, name, None)
            if filt is not None:
                try:
                    if qt_object_is_valid(filt):
                        app.removeEventFilter(filt)
                except RuntimeError:
                    # Qt might already be destroying an individual filter.
                    pass

    def open_logos_console(self, real=False, *, work=False, document_path=None):
        from logos_launch import open_host, create_window, create_git_bridge
        key = ('document', str(document_path)) if document_path is not None else 'work' if work else real
        windows = getattr(self, '_logos_windows', None)
        if windows is None:
            windows = self._logos_windows = {}
        window = windows.get(key)
        if window is not None:
            if window.isMinimized():
                window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
            window.raise_(); window.activateWindow()
            return
        host = bridge = None
        try:
            bridge = create_git_bridge(self, GIT_COMMIT_OPTIONS) if work else None
            host = open_host(LAUNCH_HOME, STATE, self.expander().values.get('studio_root', ''), real=real, git_runner=bridge.call if bridge else None, document_path=document_path)
            def closed(window):
                if windows.get(key) is window:
                    windows.pop(key, None)
            window = create_window(host, closed, self.settings, real=real, bridge=bridge)
            windows[key] = window
            window.show(); window.raise_(); window.activateWindow()
        except Exception as exc:
            if host is not None:
                host.close()
            if bridge is not None and bridge.stop():
                bridge.deleteLater()
            self.error('FRB Logos Console: ' + str(exc))

    def quit(self):
        if getattr(self, '_quick_dive_window', None) is not None:
            self._quick_dive_window.close()
        if getattr(self, '_generic_document_windows', {}):
            self.info_notice('文書編集ウィンドウを保存・終了してからLaunchを終了してください。')
            return
        # A cross-process WinForms editor must be undocked before Qt destroys
        # the host HWND. Never terminate Studio with potentially unsaved data.
        view = getattr(self, 'expanded_view', None)
        if view is not None and hasattr(view, 'release_studio_preview'):
            if view.release_studio_preview() is False:
                return
        for window in list(getattr(self, '_logos_windows', {}).values()):
            if not window.close():
                return
        self._file_index_cancel.set()
        if self.apps_proc:
            self.apps_proc.kill();self.apps_proc.wait();self.apps_output.unlink(missing_ok=True)
        for hotkey_id in self.registered_menu_hotkeys:
            windows.unhotkey(int(self.winId()), hotkey_id)
        windows.unhotkey(int(self.winId()));self.dismiss(force=True);self.tray.hide()
        self._remove_application_event_filters()
        QApplication.quit()




class LaunchStartupSplash(QWidget):
    """Compact native splash shown only during the first visible startup."""

    _RADIUS = 12

    def __init__(self, light):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint)
        self._light = bool(light)
        self._headline_font = QFont('Segoe UI', 10)
        self._subtitle_font = QFont('Segoe UI', 9)
        self._headline = 'FRB Launch  起動中...'
        self._subtitle = '画面を準備しています'
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(340, 112)
        self.setWindowTitle(self._headline)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 55))
        self.setGraphicsEffect(shadow)

    def showEvent(self, event):
        screen = QApplication.primaryScreen()
        if screen is not None:
            geometry = screen.availableGeometry()
            self.move(geometry.center().x() - self.width() // 2,
                      geometry.center().y() - self.height() // 2)
        super().showEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        outer = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(outer, self._RADIUS, self._RADIUS)
        gradient = QLinearGradient(0, outer.top(), 0, outer.bottom())
        if self._light:
            gradient.setColorAt(0, QColor(222, 237, 227))
            gradient.setColorAt(1, QColor(183, 205, 190))
            border = QColor(167, 191, 177)
            fill = QColor(246, 250, 247)
            outline = QColor(187, 206, 193)
            headline = QColor(36, 74, 59)
            subtitle = QColor(89, 119, 104)
        else:
            gradient.setColorAt(0, QColor(104, 116, 107))
            gradient.setColorAt(1, QColor(55, 71, 62))
            border = QColor(193, 203, 192)
            fill = QColor(32, 43, 41)
            outline = QColor(101, 122, 112)
            headline = QColor(235, 241, 238)
            subtitle = QColor(170, 188, 180)
        painter.fillPath(path, gradient)
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path)
        inner = QRectF(5.5, 5.5, self.width() - 11.0, self.height() - 11.0)
        inner_path = QPainterPath()
        inner_path.addRoundedRect(inner, self._RADIUS - 4, self._RADIUS - 4)
        painter.fillPath(inner_path, fill)
        painter.setPen(QPen(outline, 1.0))
        painter.drawPath(inner_path)
        painter.setPen(headline)
        painter.setFont(self._headline_font)
        painter.drawText(QRect(16, 28, self.width() - 32, 28),
                         Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextSingleLine,
                         self._headline)
        painter.setPen(subtitle)
        painter.setFont(self._subtitle_font)
        painter.drawText(QRect(16, 59, self.width() - 32, 25),
                         Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextSingleLine,
                         self._subtitle)


def should_show_startup_splash(requested_jump_item, silent_start):
    return requested_jump_item is not None or not silent_start


def load_startup_splash_light():
    settings = QSettings(str(STATE / 'state.ini'), QSettings.IniFormat)
    theme = normalize_theme(settings.value('appearance_theme', 'dark'))
    return theme_family(theme) == 'light'


def report_desktop_startup_ready(hook_active):
    """Source-run console notice; called once Qt can dispatch events."""
    if getattr(sys, 'frozen', False) or sys.stdout is None:
        return
    if hook_active:
        message = '[READY] FRB Launch 起動完了！ デスクトップをダブルクリックできます。'
        fallback = '[READY] FRB Launch - Double-click the desktop to open.'
    else:
        message = '[WARN] FRB Launch 起動完了。ただしデスクトップダブルクリックは利用できません。'
        fallback = '[WARN] FRB Launch started; desktop double-click is unavailable.'
    try:
        try:
            print(message, flush=True)
        except UnicodeEncodeError:
            print(fallback, flush=True)
    except (OSError, ValueError):
        # A closed/redirected development console must not affect Launch.
        pass


def main():
    requested_jump_item = jump_list.requested_item(sys.argv[1:])
    silent_start = '--silent' in sys.argv[1:]
    # Set an explicit identity BEFORE creating any taskbar windows/Jump Lists.
    try:
        jump_list.set_process_app_id()
    except Exception:
        DIAG.exception('JUMP_LIST app identity unavailable')
    # Qt must not interpret Launch-specific switches as Qt options.
    qt_args = [sys.argv[0]] + [arg for arg in sys.argv[1:]
                              if not arg.startswith(jump_list.IPC_SWITCH)
                              and arg not in ('--silent', '--preview')]
    app=QApplication(qt_args);app.setQuitOnLastWindowClosed(False)
    # Safety net for scrollbars added in future Qt widgets/menus. Existing
    # themed views override the track color to match their own surface.
    app.setStyleSheet(MAIN_LIST_SCROLLBAR_QSS)
    app.setWindowIcon(application_icon())
    # One user/session-local instance, independent of its installation directory.
    name='FRBLaunch-'+os.environ.get('USERNAME',os.environ.get('USER','default'))
    lock=QLockFile(str(STATE/'instance.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        # An automatic startup must not wake an already-running instance.
        if silent_start and not requested_jump_item:
            return 0
        payload = (jump_list.ipc_command(requested_jump_item)
                   if requested_jump_item else b'show\n')
        client=QLocalSocket();client.connectToServer(name)
        if client.waitForConnected(1500):
            client.write(payload)
            client.waitForBytesWritten(1000)
        return 0
    QLocalServer.removeServer(name)
    server=QLocalServer()
    if not server.listen(name):raise RuntimeError(server.errorString())
    # First install only: seed menu preferences; never reset an existing user state.
    ensure_initial_state_ini(LAUNCH_HOME / 'defaults' / 'state.ini', STATE / 'state.ini')
    startup_splash = None
    if should_show_startup_splash(requested_jump_item, silent_start):
        startup_splash = LaunchStartupSplash(load_startup_splash_light())
        startup_splash.show()
        app.processEvents()

    def close_startup_splash():
        nonlocal startup_splash
        if startup_splash is None:
            return
        startup_splash.close()
        startup_splash.deleteLater()
        startup_splash = None

    from third_column_host_options import initialize_app_embedding_runtime
    try:
        initialize_app_embedding_runtime(LAUNCH_HOME)
        window=Launcher()
        # Prime Qt WebEngine before any launcher window is shown.  Unlike a
        # delayed on-screen warm-up, this avoids shifting the first-use flash
        # from the Browser click to the already-visible Files screen.
        window.prepare_browser_before_first_show()
    except Exception:
        close_startup_splash()
        raise
    # Independent of the main window's initial hidden/tray state. Do not
    # show the notice again within this process unless explicitly requested.
    QTimer.singleShot(1500, window.maybe_show_pointer_warp_notice)
    QTimer.singleShot(2200, window.check_updates_quietly)
    # CLaunch-style: double-click empty desktop wallpaper to open the launcher.
    # Keep a strong reference for the whole Qt event loop and release on exit.
    # Desktop double-click support is optional: a Windows API/COM error must
    # never prevent the launcher itself from starting (tray/hotkey still work).
    desktop_click = None
    desktop_hook_active = False
    def open_from_desktop(click=None):
        DIAG.info('DESKTOP_OPEN_CALLBACK visible_before=%s minimized=%s',
                  window.isVisible(), window.isMinimized())
        # An unchanged visible Launch will not receive another showEvent.
        # Picking it up from the desktop should still reflect Studio edits.
        reload_current = getattr(window, 'reload', None)
        if callable(reload_current):
            reload_current()
        source_foreground = windows.foreground()
        was_hidden = not window.isVisible() or window.isMinimized()
        if was_hidden:
            window.summon()  # Tray-hidden and native-minimized states.
        elif not window.dismiss_on_outside_click or getattr(window, 'remote_on_desktop_double_click', False):
            # Ordinary-window mode: desktop double-click is an explicit summon,
            # even when the launcher is already visible behind another app.
            # Never call summon() here; that toggles a visible window off.
            window.raise_()
            window.activateWindow()
        else:
            # Legacy always-on-top mode already has a visible launcher.
            return
        # Qt can change foreground while showing/raising the window. Record
        # both sides of that operation, but NEVER trust an arbitrary window
        # which becomes foreground later in one of the delayed callbacks.
        after_show = windows.foreground()
        expected_foreground = (source_foreground if after_show == source_foreground
                               else (source_foreground, after_show))
        # Explorer received the final mouse event. Give Windows time to
        # finish it before requesting keyboard focus for the launcher.
        # A visible normal window must retain its current Files navigation;
        # restore_last_current() is only needed after a hidden-window summon.
        def complete_desktop_open(reason, restore):
            # No newer mouse/keyboard input is allowed after the verified
            # desktop gesture.  In particular, don't reactivate Launch over
            # Chrome after the user has actively returned to Chrome.
            if click is not None and not windows.desktop_click_still_last_input(click.tick):
                DIAG.info('DESKTOP_ACTIVATE_CANCELLED reason=%s last_input_changed', reason)
                return
            # The first pass restores saved focus. The retry must not
            # overwrite navigation the user has already begun via the remote.
            restore_on_pass = (restore and reason == 'desktop_first'
                               if getattr(window, 'remote_on_desktop_double_click', False)
                               else restore)
            window.restore_keyboard_focus(
                expected_foreground, reason, restore_current=restore_on_pass,
                **({'desktop_input_hwnd': click.view} if click is not None else {}))
            if not window.dismiss_on_outside_click and window.isVisible():
                # Explicit native Z-order repair.  Qt.raise_() and focus
                # activation are separate operations on Windows; background
                # Chrome/Explorer can otherwise visually cover the Launcher.
                raised = windows.raise_normal_window(int(window.winId()))
                DIAG.info('DESKTOP_ZORDER reason=%s raised=%s active=%s foreground=%s',
                          reason, raised, window.isActiveWindow(), windows.foreground())
            # One popup per desktop gesture, after the first native activation
            # pass. Do not reopen after the user has begun another operation.
            if reason == 'desktop_first' and getattr(window, 'remote_on_desktop_double_click', False):
                point = (QPoint(click.x, click.y) if click is not None else QCursor.pos())
                window.show_remote_at(point)

        for delay, reason in ((0, 'desktop_first'), (120, 'desktop_retry')):
            QTimer.singleShot(delay, lambda r=reason, restore=was_hidden:
                              complete_desktop_open(r, restore))
        DIAG.info('DESKTOP_OPEN_RESULT visible=%s active=%s',
                  window.isVisible(), window.isActiveWindow())
        QTimer.singleShot(400, lambda: DIAG.info(
            'DESKTOP_OPEN_AFTER_400MS visible=%s active=%s foreground=%s',
            window.isVisible(), window.isActiveWindow(), windows.foreground()))
    def launcher_surface_visible():
        # Folder cascades are independent Qt.Tool windows. If the main Tool
        # window is temporarily hidden by a native modal operation, the mouse
        # hook must still consider the surviving cascade dismissible.
        if window.isVisible():
            return True
        menu = getattr(window, 'menu', None)
        try:
            return menu is not None and menu.isVisible()
        except RuntimeError:
            # Qt may have destroyed a column whose Python wrapper still exists.
            return False

    def remote_folder_popup_visible():
        # The new filesystem columns are Qt.Tool windows, not Qt.Popup.
        # They must close on an outside click in either main window mode.
        for name in ('_remote_folder_root_menu', '_remote_folder_opener'):
            candidate = getattr(window, name, None)
            if candidate is not None:
                try:
                    if candidate.isVisible():
                        return True
                except RuntimeError:
                    pass  # A native popup may have just been destroyed.
        return False

    def remote_visible():
        remote = getattr(window, 'remote_window', None)
        try:
            return remote is not None and remote.isVisible()
        except RuntimeError:
            return False

    def remote_page_popup_visible():
        page = getattr(window, '_remote_page_menu', None)
        try:
            return page is not None and page.isVisible()
        except RuntimeError:
            return False

    def focus_docked_external_on_mouse_release(x, y):
        """Temporary third-column diagnostic on native mouse release.

        Keep the existing callback and focus policy unchanged.  Record state
        before and after it, plus later Z-order samples to catch the 160-ms
        overlay synchronizer if it reverts the workspace stacking.
        """
        preview = getattr(getattr(window, 'expanded_view', None),
                          'studio_preview', None)
        attached = getattr(preview, '_attached', None)
        guest_key = getattr(preview, '_external_key', None)
        guest_type = str(guest_key[0]) if isinstance(guest_key, (list, tuple)) and guest_key else 'none'
        if guest_type not in ('obsidian', 'vscode', 'sakura'):
            return
        from guest_zorder_trace import write as trace_guest
        sequence = int(getattr(window, '_guest_trace_sequence', 0)) + 1
        window._guest_trace_sequence = sequence
        point = (x, y)

        def capture(stage, **fields):
            # The editor may be closed/detached before a delayed sample runs.
            # Logging must never introduce a new UI failure.
            try:
                panel_visible = int(bool(preview and preview.isVisible()))
            except (RuntimeError, ValueError):
                panel_visible = -1
            try:
                trace_guest(stage, overlay=attached if getattr(attached, 'is_ime_overlay', False) else None,
                            sequence=sequence, point=point, editor=guest_type,
                            panel_visible=panel_visible, **fields)
            except Exception:
                pass

        capture('qt_dispatch')
        if preview is None or not preview.isVisible():
            capture('skip', reason='panel_hidden')
            return
        try:
            outcome = bool(preview.focus_external_after_native_click(x, y))
            capture('qt_handled', action=int(outcome))
        except (OSError, RuntimeError, ValueError) as focus_error:
            capture('qt_exception', exception=type(focus_error).__name__)
            DIAG.warning('EXTERNAL_NATIVE_FOCUS_FAILED: %s', focus_error)
        # Read-only delayed probes; never activate or raise any window.
        for ms in (100, 350):
            QTimer.singleShot(ms, lambda delay=ms: capture('after_delay', delay_ms=delay))

    def dismiss_from_outside_click():
        quick = getattr(window, '_quick_dive_window', None)
        if quick is not None and (quick._airgrid_contains(QCursor.pos()) or
                                  (quick.isVisible() and quick.frameGeometry().contains(QCursor.pos()))):
            return
        # A new external editor window is in transit to the third-column
        # native host. A temporary OS focus switch isn't an outside action.
        preview = getattr(getattr(window, 'expanded_view', None),
                          'studio_preview', None)
        if (preview is not None and
                (getattr(preview, 'external_embedding_pending', lambda: False)()
                 or getattr(preview, 'external_embedded_active', lambda: False)())):
            # Docked Electron is a child of the Launch workspace, not a
            # desktop outside click. Explicit Preview × still closes it.
            return
        # This non-modal notification is part of FRB Launch's own UI, even
        # though it is displayed in a separate Tool window.
        notice = getattr(window, '_pointer_warp_notice', None)
        if notice is not None and notice.isVisible() and notice.frameGeometry().contains(QCursor.pos()):
            return
        # The native hook sees desktop/other-app clicks even when a no-focus
        # Remote Tool window generates no Qt activation change.  One rule:
        # Remote and Launcher now share ONE persisted outside-click policy.
        # Keep-visible retains both surfaces when another app is clicked.
        if (getattr(window, '_filesystem_dialog_depth', 0)
                or getattr(window, '_cloud_link_handoff', False)
                or QApplication.activeModalWidget() is not None):
            return
        # Native hook does not recognize the floating OK/Cancel Tool as part
        # of the Remote rectangle. Confirmation is locked until a response.
        hand = getattr(getattr(window, 'remote_window', None), 'shuriken_button', None)
        if (getattr(hand, '_pending_confirmation', None) is not None
                or getattr(hand, '_drag_start', None) is not None):
            return
        if remote_visible():
            if window.dismiss_on_outside_click:
                DIAG.info('REMOTE_OUTSIDE_CLICK_HIDE')
                window.hide_remote()
                if launcher_surface_visible():
                    window.dismiss()
            return
        if remote_folder_popup_visible() or remote_page_popup_visible():
            DIAG.info('REMOTE_POPUP_OUTSIDE_CLICK_CLOSE')
            window.close_remote_folder_menu()
            window.close_remote_page_menu()
            return
        if launcher_surface_visible() and window.dismiss_on_outside_click:
            DIAG.info('OUTSIDE_CLICK_DISMISS')
            window.dismiss()

    try:
        desktop_click = DesktopDoubleClick(
            open_from_desktop, DIAG,
            on_outside_click=dismiss_from_outside_click,
            is_launcher_visible=lambda: (remote_visible() or remote_folder_popup_visible()
                                         or remote_page_popup_visible()
                                         or (launcher_surface_visible()
                                             and window.dismiss_on_outside_click)),
            defer_wallpaper_outside=lambda: window.remote_on_desktop_double_click,
            on_embedded_mouse_release=focus_docked_external_on_mouse_release,
        )
        desktop_hook_active = desktop_click.start()
        DIAG.info('DESKTOP_DOUBLE_CLICK_HOOK active=%s', desktop_hook_active)
    except Exception:
        desktop_hook_active = False
        DIAG.exception('DESKTOP_DOUBLE_CLICK_HOOK unavailable; launcher will keep running')
        if desktop_click is not None:
            try:
                desktop_click.stop()
            except Exception:
                DIAG.exception('DESKTOP_DOUBLE_CLICK_HOOK cleanup failed')
        desktop_click = None
    pending_ipc = {}  # Keep sockets alive until the complete message arrives.

    def request_executable_open_focus(before, reason):
        """Windows double-click/second-instance IPC: activate the shown Tool.

        Showing/raising a Qt.Tool can still leave Explorer keyboard-active.
        Reuse the guarded desktop-focus recovery, but only for an EXPLICIT
        executable invocation. A later unrelated foreground app is never
        eligible for focus takeover.
        """
        after = windows.foreground()
        expected = (before, after)
        input_tick = windows.last_user_input_tick()

        def complete_open(why, keep):
            # Do not re-raise over a newer user operation (including a click
            # within the same Chrome window) while the deferred retry waits.
            if input_tick is not None and windows.last_user_input_tick() != input_tick:
                return
            window.restore_keyboard_focus(expected, why, restore_current=keep)

        for delay, suffix, restore in ((0, 'first', True),
                                       (120, 'retry', False)):
            QTimer.singleShot(delay, lambda why=f'{reason}_{suffix}', keep=restore:
                              complete_open(why, keep))

    def finish_ipc(sock):
        if sock not in pending_ipc:
            return
        payload = bytes(pending_ipc[sock]) + bytes(sock.readAll())
        pending_ipc.pop(sock, None)
        sock.disconnectFromServer()
        sock.deleteLater()
        try:
            action, item_id = jump_list.parse_ipc_command(payload)
            before = windows.foreground()
            if action == 'show-menu':
                window.summon_menu(item_id)  # Validate id/page/enabled; never execute.
            elif not window.isVisible() or window.isMinimized():
                window.summon()
            else:
                window.raise_();window.activateWindow()
            request_executable_open_focus(before, 'exe_ipc')
        except (ValueError, UnicodeError):
            DIAG.warning('JUMP_LIST invalid IPC command rejected')

    def wake():
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            if not sock:
                continue
            pending_ipc[sock] = bytearray()
            def receive(socket=sock):
                if socket not in pending_ipc:
                    return
                pending_ipc[socket].extend(bytes(socket.readAll()))
                if b'\n' in pending_ipc[socket] or len(pending_ipc[socket]) > 2048:
                    finish_ipc(socket)
            sock.readyRead.connect(receive)
            sock.disconnected.connect(lambda socket=sock: finish_ipc(socket))
    server.newConnection.connect(wake)
    if requested_jump_item:
        QTimer.singleShot(0, lambda: (window.summon_menu(requested_jump_item),
                                      close_startup_splash()))
    elif not silent_start:
        # Normal EXE/source invocation is an explicit request to open Launch.
        # Reuse the former --preview path, including guarded focus recovery.
        # A Jump List invocation already has its own targeted opening above.
        initial_foreground = windows.foreground()
        # Close the non-activating splash before showing/activating the main
        # window; a later splash close must not undo the foreground handoff.
        close_startup_splash()
        window.summon()
        request_executable_open_focus(initial_foreground, 'exe_startup')
    else:
        close_startup_splash()
    # Report only after initialization and once Qt starts dispatching events.
    # Do not announce readiness from the BAT or merely from process creation.
    if not getattr(sys, 'frozen', False) and sys.stdout is not None:
        QTimer.singleShot(0, lambda: report_desktop_startup_ready(desktop_hook_active))
    try:
        result=app.exec()
    finally:
        if desktop_click is not None:
            desktop_click.stop()
        server.close();lock.unlock()
    return result

if __name__=='__main__':
    try:sys.exit(main())
    except Exception:
        logging.exception('Startup failed')
        DIAG.exception('Startup failed')
        if QApplication.instance():QMessageBox.critical(None,'FRB Launch','起動に失敗しました。LOCALAPPDATA/FRBLaunch/error.logを確認してください。')
        raise
