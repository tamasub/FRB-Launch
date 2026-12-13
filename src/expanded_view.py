"""Optional three-layer launcher view: Page -> root actions -> parallel panels.

This is a QWidget INSIDE the main window (never a second Qt.Tool popup).
All rows/actions are supplied by Launcher and use its existing menu data.
"""
from menu_lifecycle import close_menu_tree, finish_selection, install_terminal_menu
from processing_display import processing_display
from PySide6.QtCore import Qt, QPoint, QPointF, QSize, QTimer, QEvent, QRectF, QFileInfo, QFileSystemWatcher, Signal, QMimeData
from PySide6.QtGui import QKeyEvent, QDrag, QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap, QLinearGradient, QPen, QPalette, QCursor
from PySide6.QtWidgets import (QApplication, QFrame, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QTreeWidget, QTreeWidgetItem, QHeaderView, QAbstractItemView,
    QScrollArea, QSplitter, QSizePolicy, QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox, QComboBox, QDialog, QStackedWidget, QToolButton, QMenu, QFileIconProvider, QStyledItemDelegate, QAbstractItemDelegate, QStyleOptionViewItem, QStyle)

from finger_zero_keys import finger_zero_action
from launch_action_menu_model import is_ctrl_menu_key
from file_drag import ExternalFileDragTree

from visible_directory_watch import (
    normalized_watch_path, breadcrumb_parent_watches, physical_crumb_paths,
    stat_directory_identity, relocated_crumb_directory)
from directory_address import (breadcrumb_segments, compact_segments,
                               directory_row, row_directory, normalized_directory)
from browser_nav_icons import browser_navigation_icon
from directory_navigation_history import DirectoryNavigationHistory
from expanded_left_navigation import matching_first_row
from popup_sizing import popup_available_height, popup_tree_height
from system_drives import drive_rows, pc_preview_row
from expanded_view_model import toolbar_roots, root_wheel_target
from expanded_selection import context_paths, physical_paths
from middle_selection_guard import repair_middle_selection, row_key
from clipboard_paste import clipboard_sources
from virtual_clipboard_paste import is_virtual_file_clipboard
from context_menu_resolver import resolve_context_target
from context_menu_actions import rename_file_or_folder
from pathlib import Path
import os
from middle_folder_filter import SORT_LABELS, filter_sort_folder_rows, sort_mode_for_header
from list_sort_header import ExplorerSortHeader, set_list_sort
from middle_column_presentation import (FILES_HEADERS, LAUNCH_HEADERS,
    virtual_description, virtual_item_kind)
from folder_sort_preferences import (DEFAULT_SORT, load_directory_sort,
                                     save_directory_sort)
from folder_header_preferences import (apply_header_layout, capture_header_layout,
                                       header_layout_key, load_header_layout,
                                       save_header_layout)
from windows_shellnew import discover_shellnew, suggest_name, create_new_item
from forger_templates import DEFAULT_TEMPLATE, template_root, template_entries, template_label, checked_template
from folder_favorites import FolderFavorites
from files_list_search_history import FilesListSearchHistory
from combo_chevron_icon import combo_chevron_icon
from reorderable_tree import ReorderablePopupTree
from bookmark_cursor_follow import cursor_target, is_warp_generated_mouse_move
from wheel_adaptive import wheel_steps, can_follow_at_edge, monotonic_edge_anchor
from navigation_wrap import move_tree_selection
from shuriken_trace import trace as shuriken_trace, bar_state as shuriken_bar_state
from list_wheel_parity import (
    LIST_WHEEL_MATCH_REMOTE, LIST_WHEEL_HYBRID_ENABLED,
    LIST_WHEEL_SCROLL_PIXELS_PER_NOTCH,
    consume_remote_like_wheel, plan_hybrid_scroll)
from wheel_edge_hold import EdgeWheelHold
from wheel_zone_navigation import WheelZoneNavigation
from workspace_tab_geometry import workspace_tab_line_segments
from history_wheel_navigation import history_target_index, warp_to_history_row
from bookmark_menu import expanded_bookmark_rows
from launch_virtual_tree import (virtual_list_rows, virtual_lookup_node,
                                 virtual_exp_presentation, virtual_item_identity,
                                 virtual_studio_target)
from location_model import search_breadcrumb, search_list_rows
from launch_menu_registration import mime_sources
from launch_json_move import MOVE_MIME, encode_source, decode_source, drop_placement, move_destination_allowed
from launch_drop_indicator import LaunchDropIndicator
from launch_appearance import (theme_palette, theme_family, scrollbar_for_theme,
                               history_popup_qss, bookmark_section_colors)


MIDDLE_BACK_LANE_WIDTH = 24  # Left-edge operation lane beside the file grid.


class _WorkspaceSeamOverlay(QWidget):
    """Draw the selected tab and the content seam as ONE continuous contour.

    Previously the selected QPushButton drew its own vertical border while a
    separate 2px strip drew a horizontal line. Those strokes cannot produce a
    joined rounded corner and leave visible 1px stubs / missing arcs.
    This transparent overlay owns the ENTIRE contour, over the tab children.
    """

    def __init__(self, strip):
        super().__init__(strip)
        self.strip = strip
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, event):
        super().paintEvent(event)
        strip = self.strip
        end = float(strip.width()) - 0.5
        if strip._end_provider is not None:
            bound = strip._end_provider()
            if bound is not None:
                end = min(end, float(bound) - 0.5)
        # The horizontal stroke must STOP where the content pane's rounded
        # upper-right arc begins, not extend straight through that arc.
        if strip._corner_end_provider is not None:
            corner_end = strip._corner_end_provider()
            if corner_end is not None:
                end = min(end, float(corner_end) - 11.5)
        if end <= 0.5:
            return
        y = float(self.height()) - 0.5
        active = strip._selected_tab
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(strip._underline_color, 1.0,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        outline = QPainterPath()
        outline.moveTo(0.5, y)
        if active is None or not active.isVisible():
            outline.lineTo(end, y)
        else:
            rect = active.geometry()
            left = float(rect.left()) + 0.5
            right = float(rect.right()) + 0.5
            top = float(rect.top()) + 0.5
            # Top corner curves are inside the selected button; lower curves
            # fan OUT into the content rule (like a browser-tab joint).
            top_radius = min(11.0, max(1.0, (right - left) / 4))
            left_radius = min(7.0, max(0.0, left - 1.0))
            right_radius = min(7.0, max(0.0, end - right - 1.0))
            k = 0.55228475   # cubic approximation of a quarter circle
            outline.lineTo(max(0.5, left - left_radius), y)
            if left_radius > 0:
                outline.cubicTo(left - (1-k)*left_radius, y,
                                left, y - (1-k)*left_radius,
                                left, y - left_radius)
            else:
                outline.lineTo(left, y)
            outline.lineTo(left, top + top_radius)
            outline.cubicTo(left, top + (1-k)*top_radius,
                            left + (1-k)*top_radius, top,
                            left + top_radius, top)
            outline.lineTo(right - top_radius, top)
            outline.cubicTo(right - (1-k)*top_radius, top,
                            right, top + (1-k)*top_radius,
                            right, top + top_radius)
            outline.lineTo(right, y - right_radius)
            if right_radius > 0:
                outline.cubicTo(right, y - (1-k)*right_radius,
                                right + (1-k)*right_radius, y,
                                right + right_radius, y)
            else:
                outline.lineTo(right, y)
            outline.lineTo(end, y)
        painter.drawPath(outline)
        painter.end()


class _WorkspaceTabStrip(QWidget):
    """Mouse-transparent top contour spanning tab corners and underline."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._selected_tab = None
        self._underline_color = QColor('#bbd8c7')
        self._end_provider = None
        self._corner_end_provider = None
        self._seam_overlay = _WorkspaceSeamOverlay(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Full height is essential: selected-tab top corners and lower joined
        # corners must be drawn by the same painter, above the QPushButtons.
        self._seam_overlay.setGeometry(0, 0, self.width(), self.height())
        self.refresh_underline()

    def refresh_underline(self):
        self._seam_overlay.raise_()
        self._seam_overlay.update()

    def set_selected_tab(self, button):
        self._selected_tab = button
        self.refresh_underline()

    def set_underline_color(self, value):
        self._underline_color = QColor(value)
        self.refresh_underline()

    def set_underline_end_provider(self, provider):
        """Browser rule ends at the Web pane boundary, not at Bookmarks."""
        self._end_provider = provider
        self.refresh_underline()

    def set_corner_end_provider(self, provider):
        """Join the content pane's own top-right curve with no straight stub."""
        self._corner_end_provider = provider
        self.refresh_underline()


class _WorkspaceTopRightOutline(QWidget):
    """Visible antialiased outer corner where QSS border-top is intentionally 0.

    This overlay lives ABOVE the header or Web frame's stylesheet; otherwise
    the header's opaque background obscures a border drawn by its parent.
    """

    def __init__(self, host, radius=11):
        super().__init__(host)
        self._host = host
        self._radius = radius
        self._color = QColor('#bbd8c7')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._host.installEventFilter(self)
        self.update_geometry()

    def update_geometry(self):
        r = self._radius
        self.setGeometry(max(0, self._host.width() - r - 1), 0, r+1, r+2)
        self.raise_()
        self.update()

    def set_outline_color(self, color):
        self._color = QColor(color)
        self.update_geometry()

    def eventFilter(self, obj, event):
        if obj is self._host and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.update_geometry()
        return False

    def paintEvent(self, event):
        super().paintEvent(event)
        r = float(self._radius)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(self._color, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        curve = QPainterPath()
        # Top horizontal becomes the rounded upper-right vertical outline.
        curve.moveTo(0.5, 0.5)
        curve.cubicTo(r*0.55228475, 0.5, r+0.5, r*(1-0.55228475),
                      r+0.5, r+0.5)
        painter.drawPath(curve)
        painter.end()


class _BackLaneWidget(QWidget):
    """Fixed-width operation lane at the LEFT of the Files second-column grid.

    Public-release polish removed the old right-edge separator so the lane and
    the lower blank Files List viewport read as one L-shaped area.  The lane
    still remains outside the QTreeWidget viewport, so it cannot select a file
    or become an accidental paste/rename target.
    """

    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.view = view

    def paintEvent(self, event):
        # Intentionally blank: keep the lane visually merged with Files List.
        super().paintEvent(event)


class _FilesHistoryButton(QToolButton):
    """Native click/double-click separation, matching Remote's history key.

    A click on the first release of a double-click must not select/confirm a
    search history row before the actual double-click executes its result.
    """
    double_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._double_pending = False

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._double_pending = True
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if self._double_pending and event.button() == Qt.MouseButton.LeftButton:
            self._double_pending = False
            if self.rect().contains(event.position().toPoint()):
                self.double_clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def _files_history_icon(theme):
    """A small, theme-aware magnifier consistent with the Launch search icon."""
    pix = QPixmap(48, 48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor('#647c70' if theme_family(theme) == 'light' else '#e3eee7'))
    pen.setWidthF(1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawEllipse(QRectF(5, 4, 13, 13))
    painter.drawLine(QPointF(16, 16), QPointF(20, 20))
    painter.end()
    return QIcon(pix)


def _files_list_keyword_history_icon(theme):
    """Small clock/history glyph matching the breadcrumb 30px toolbutton."""
    pix = QPixmap(48, 48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    color = '#647c70' if theme_family(theme) == 'light' else '#e3eee7'
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QRectF(3, 3, 17, 17))
    painter.drawLine(QPointF(11.5, 6.0), QPointF(11.5, 11.5))
    painter.drawLine(QPointF(11.5, 11.5), QPointF(15.0, 13.5))
    painter.end()
    return QIcon(pix)


def header_icon(kind, theme):
    """Panel badges. Preserve the original folder; render the ribbon at true HiDPI."""
    if kind != 'bookmark':
        # Exact pre-2026-10-24-19:07 folder silhouette and logical size.
        # Do not scale the painter: the previous green cropped shape was an
        # unintended extra painter transform atop devicePixelRatio(2).
        pix = QPixmap(28, 28)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#8cbf68' if theme == 'light' else '#a7d785'))
        p.drawRoundedRect(3, 8, 22, 16, 3, 3)
        p.drawRoundedRect(5, 5, 11, 8, 2, 2)
        p.end()
        return QIcon(pix)

    # 2x backing pixels, 28 logical pixels; Qt handles the DPR automatically.
    # The sample has a soft green rounded top and a clear centred V-notch.
    pix = QPixmap(56, 56)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    ribbon = QPainterPath()
    ribbon.moveTo(6.5, 4.0)
    ribbon.cubicTo(5.0, 4.0, 4.0, 5.2, 4.0, 6.7)
    ribbon.lineTo(4.0, 24.5)
    ribbon.cubicTo(4.0, 25.3, 4.9, 25.7, 5.5, 25.2)
    ribbon.lineTo(14, 19.5)
    ribbon.lineTo(22.5, 25.2)
    ribbon.cubicTo(23.1, 25.7, 24, 25.3, 24, 24.5)
    ribbon.lineTo(24, 6.7)
    ribbon.cubicTo(24, 5.2, 23, 4, 21.5, 4)
    ribbon.closeSubpath()
    # Keep the color quiet and close to the mint screenshot, not glossy.
    gradient = QLinearGradient(4, 4, 24, 26)
    gradient.setColorAt(0, QColor('#59b895' if theme == 'light' else '#83d2b5'))
    gradient.setColorAt(1, QColor('#3ca586' if theme == 'light' else '#56b898'))
    p.setBrush(gradient)
    p.drawPath(ribbon)
    p.end()
    return QIcon(pix)


class _NavigationChevronDelegate(QStyledItemDelegate):
    """Quiet, small chevron with an intentional right-side inset."""

    def __init__(self, parent=None, right_inset=20):
        super().__init__(parent)
        self.right_inset = right_inset

    def createEditor(self, parent, option, index):
        # Column 1 is a navigation glyph, never a filename editor.
        return None

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if not index.data(Qt.ItemDataRole.UserRole):
            return
        center_x = option.rect.right() - self.right_inset  # leave the middle Back lane clear
        center_y = option.rect.center().y()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(option.palette.color(QPalette.ColorRole.Text), 1.6,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        chevron = QPainterPath()
        chevron.moveTo(center_x - 2.5, center_y - 4)
        chevron.lineTo(center_x + 2, center_y)
        chevron.lineTo(center_x - 2.5, center_y + 4)
        painter.drawPath(chevron)
        painter.restore()


def link_icon(theme):
    """Mint link badge inspired by the mockup; rendered as vectors at any DPI."""
    pix = QPixmap(24, 24)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#a4e5d5' if theme == 'light' else '#468e7d'))
    painter.drawRoundedRect(1, 1, 22, 22, 5, 5)
    pen = painter.pen()
    pen.setColor(QColor('#176d61' if theme == 'light' else '#e0fff0'))
    pen.setWidthF(1.9)
    pen.setStyle(Qt.PenStyle.SolidLine)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(5, 11, 9, 7)
    painter.drawEllipse(10, 6, 9, 7)
    painter.drawLine(10, 14, 15, 10)
    painter.end()
    return QIcon(pix)


def density_lines_icon(theme):
    """Three crisp horizontal strokes centered like the Web nav icons."""
    # The Web navigation glyphs share a 24x24 logical vector canvas.
    # The HiDPI pixmap provides the 2x scale implicitly (as in
    # browser_nav_icons.py). Paint in 24px logical coordinates: the old
    # strokes occupied only the upper-left of the oversized physical canvas.
    pix = QPixmap(48, 48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor('#425750' if theme == 'light' else '#d5e3ed'), 2.0)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for y in (7, 12, 17):
        painter.drawLine(QPointF(5.5, y), QPointF(18.5, y))
    painter.end()
    return QIcon(pix)


class _ReadOnlyMetadataDelegate(QStyledItemDelegate):
    """Display file properties without allowing Qt to edit their cells.

    QTreeWidgetItem's ItemIsEditable flag applies to the whole row, so the
    SelectedClicked rename trigger would otherwise make the date, size and
    file-type columns editable as well as the filename.
    """

    def createEditor(self, parent, option, index):
        return None


class _InlineRenameDelegate(QStyledItemDelegate):
    """Keep the editor text exactly the same size as its surrounding row."""

    def createEditor(self, parent, option, index):
        editor = super().createEditor(parent, option, index)
        if isinstance(editor, QLineEdit):
            editor.setObjectName('inlineRenameEditor')
            editor.setFont(option.font)
            pixels = option.font.pixelSize()
            if pixels <= 0:
                pixels = parent.font().pixelSize()
            # The generic application QLineEdit rule is 15px, whereas the
            # expanded list uses 13px. Override the generic stylesheet here.
            editor.setStyleSheet(
                'QLineEdit#inlineRenameEditor { '
                f'font-size:{pixels if pixels > 0 else 13}px; '
                'padding:0px 3px; }')
        return editor

    def eventFilter(self, obj, event):
        """Enter commits the filename ONLY; it must never activate the row.

        QTreeWidget.itemActivated (and the launcher's Enter keyboard router)
        otherwise may treat the same Enter as a request to open the file,
        which dismisses the FRB Launch window. Intercept at the actual Qt
        editor, where both SelectedClicked and context-menu renames arrive.
        """
        if (isinstance(obj, QLineEdit)
                and obj.objectName() == 'inlineRenameEditor'
                and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            tree = self.parent()
            if isinstance(tree, QTreeWidget):
                # Guard synchronous AND shortly deferred itemActivated signals.
                # Epoch protects a newer edit from an older release timer.
                tree._rename_enter_epoch = getattr(tree, '_rename_enter_epoch', 0) + 1
                epoch = tree._rename_enter_epoch
                tree._rename_enter_guard = True
                def release_guard():
                    if getattr(tree, '_rename_enter_epoch', None) == epoch:
                        tree._rename_enter_guard = False
                QTimer.singleShot(120, release_guard)
            self.commitData.emit(obj)
            self.closeEditor.emit(obj, QAbstractItemDelegate.EndEditHint.NoHint)
            event.accept()
            return True
        return super().eventFilter(obj, event)

    def paint(self, painter, option, index):
        """Leave native icon/background painting intact for drive entries.

        The actual drive name is painted *last* in _SeparatedFileTree.drawRow:
        on Windows, the delegate's text sub-element can be clipped to an empty
        rectangle by the platform/QSS combination. Non-drive rows remain
        completely native and still support inline rename.
        """
        row = index.data(Qt.ItemDataRole.UserRole)
        if index.column() != 0 or not isinstance(row, dict) or not row.get('_system_drive'):
            super().paint(painter, option, index)
            return
        native = QStyleOptionViewItem(option)
        self.initStyleOption(native, index)
        native.text = ''  # Do not draw a duplicate beneath the final label.
        style = native.widget.style() if native.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem,
                          native, painter, native.widget)



class _MiddleDetailsDelegate(_InlineRenameDelegate):
    """File name and muted right-aligned date/size in the SAME name column.

    This preserves the separate chevron column and existing inline rename.
    """
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        detail = index.data(Qt.ItemDataRole.UserRole + 2) or ''
        if detail and index.column() == 0:
            mode = index.data(Qt.ItemDataRole.UserRole + 3) or ''
            meta_width = 130 if mode == 'date' else 90
            # The default delegate initializes its option afresh in paint(),
            # so elision belongs HERE, not in a temporary paint() option.
            space = max(12, option.rect.width() - meta_width - 40)
            option.text = option.fontMetrics.elidedText(
                option.text, Qt.TextElideMode.ElideRight, space)

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.column() != 0:
            return
        detail = index.data(Qt.ItemDataRole.UserRole + 2) or ''
        if not detail:
            return
        mode = index.data(Qt.ItemDataRole.UserRole + 3) or ''
        width = 130 if mode == 'date' else 90
        painter.save()
        font = QFont(option.font)
        if font.pointSizeF() > 0:
            font.setPointSizeF(max(7.5, font.pointSizeF() - 1.0))
        painter.setFont(font)
        theme = getattr(self.parent(), 'details_theme', 'light')
        painter.setPen(QColor('#71877f' if theme == 'light' else '#9faea8'))
        rect = option.rect.adjusted(0, 0, -9, 0)
        rect.setLeft(max(rect.left(), rect.right() - width))
        painter.drawText(rect, Qt.AlignmentFlag.AlignRight |
                         Qt.AlignmentFlag.AlignVCenter, str(detail))
        painter.restore()


def middle_sort_icon(theme, mode='name'):
    """Compact, HiDPI-safe sort icons: A/Z, calendar, or size bars + direction.

    The 48px backing image has DPR=2, so QPainter coordinates MUST remain
    within the 24x24 logical canvas (the old icon drew beyond a 20x20 canvas).
    """
    mode = mode if mode in SORT_LABELS else 'name'
    pix = QPixmap(48, 48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    color = QColor('#426b58' if theme == 'light' else '#d5e8dc')
    pen = QPen(color, 1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if mode == 'name':
        # Recognisable alphabetical sorting, rather than anonymous lines.
        font = QFont('Segoe UI')
        font.setPixelSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(1.5, 1.0, 12, 11),
                         Qt.AlignmentFlag.AlignCenter, 'A')
        painter.drawText(QRectF(1.5, 12, 12, 11),
                         Qt.AlignmentFlag.AlignCenter, 'Z')
    elif mode.startswith('date'):
        # Calendar silhouette and two day markers.
        painter.drawRoundedRect(QRectF(2.5, 5, 13.5, 15), 2, 2)
        painter.drawLine(QPointF(2.8, 10), QPointF(15.5, 10))
        painter.drawLine(QPointF(6, 3.6), QPointF(6, 7))
        painter.drawLine(QPointF(12.2, 3.6), QPointF(12.2, 7))
        painter.drawPoint(QPointF(7, 14))
        painter.drawPoint(QPointF(11.5, 14))
    else:
        # Three horizontal file-size bars, different lengths on purpose.
        painter.drawLine(QPointF(3, 6), QPointF(8, 6))
        painter.drawLine(QPointF(3, 12), QPointF(11, 12))
        painter.drawLine(QPointF(3, 18), QPointF(15, 18))

    # Name order is A -> Z; descending goes down, ascending goes up.
    ascending = mode in ('date_asc', 'size_asc')
    painter.drawLine(QPointF(20, 5), QPointF(20, 19))
    if ascending:
        painter.drawLine(QPointF(16.8, 8.3), QPointF(20, 5))
        painter.drawLine(QPointF(23.2, 8.3), QPointF(20, 5))
    else:
        painter.drawLine(QPointF(16.8, 15.7), QPointF(20, 19))
        painter.drawLine(QPointF(23.2, 15.7), QPointF(20, 19))
    painter.end()
    return QIcon(pix)


class _SeparatedFileTree(ExternalFileDragTree):
    """Inset, hairline row separators and a passive current-row outline."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.separator_color = QColor('#eaf0eb')
        self.separator_inset = 12
        self.separator_width = 0.65
        self.inactive_current_border = QColor('#8fc7ab')
        self.remote_logical_active = False
        self.remote_highlight_mode = False
        self.adaptive_wheel_callback = None  # Only enabled on Files middle pane.
        self.remote_parity_wheel_callback = None  # Experimental List-only A/B switch.
        # The outline remembers the previous row without selecting it. A real
        # blank click intentionally leaves the middle pane with no selection.
        self.deliberate_blank_selection = False
        self.blank_clicked = None
        self._preview_double_release_pending = False
        self._launch_drop_indicator = LaunchDropIndicator(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        self._launch_drop_indicator.paint()

    def dragLeaveEvent(self, event):
        self._launch_drop_indicator.clear()
        super().dragLeaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        # Browser bookmarks and authored HTTP(S) URL leaves preview in Files.
        # Consume the native double click BEFORE Qt emits activated:
        # Enter and non-URL double clicks retain their existing routes.
        callback = getattr(self, 'bookmark_preview_double_click', None)
        if event.button() == Qt.MouseButton.LeftButton and callable(callback):
            item = self.itemAt(event.position().toPoint())
            if item is not None and callback(item.data(0, Qt.ItemDataRole.UserRole)):
                # QTreeWidget can emit activated on the release following a
                # double-click. Consume that release as well, so the URL is
                # NOT opened a second time in the full Browser workspace.
                self._preview_double_release_pending = True
                QTimer.singleShot(900, self._clear_preview_double_release)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _clear_preview_double_release(self):
        self._preview_double_release_pending = False

    def _launch_drop_target(self, event):
        callback = getattr(self, 'launch_registration_resolver', None)
        return callback(event.position().toPoint(), event.mimeData()) if callable(callback) else False

    def startDrag(self, supported_actions):
        resolver = getattr(self, 'launch_move_source_resolver', None)
        identity = resolver(self.currentItem()) if callable(resolver) else None
        if identity is not None:
            mime = QMimeData()
            mime.setData(MOVE_MIME, encode_source(*identity))
            drag = QDrag(self)
            drag.setMimeData(mime)
            try:
                drag.exec(Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
            finally:
                self._launch_drop_indicator.clear()
            return
        # Preserve existing COPY drags for real files; they are NEVER Move.
        super().startDrag(supported_actions)

    def _launch_move_target(self, event):
        resolver = getattr(self, 'launch_move_drop_resolver', None)
        return (resolver(event.position().toPoint(), event.mimeData(), event.source())
                if callable(resolver) else None)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MOVE_MIME):
            placement = self._launch_move_target(event)
            self._launch_drop_indicator.update(placement, event.position().toPoint())
            # Accept the trusted drag session even when it enters over an
            # invalid row. Later dragMove/drop still validate the placement.
            if placement is not None or (callable(getattr(self, 'launch_move_sender_valid', None))
                    and self.launch_move_sender_valid(event.source())):
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                event.ignore()
            return
        self._launch_drop_indicator.clear()
        if self._launch_drop_target(event) is not False:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(MOVE_MIME):
            placement = self._launch_move_target(event)
            self._launch_drop_indicator.update(placement, event.position().toPoint())
            if placement is not None:
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                event.ignore()
            return
        self._launch_drop_indicator.clear()
        if self._launch_drop_target(event) is not False:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        self._launch_drop_indicator.clear()
        if event.mimeData().hasFormat(MOVE_MIME):
            placement = self._launch_move_target(event)
            callback = getattr(self, 'launch_move_drop_handler', None)
            if placement is not None and callable(callback) and callback(
                    event.mimeData(), placement, sender=event.source()):
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                event.ignore()
            return
        target = self._launch_drop_target(event)
        if target is False:
            event.ignore()
            return
        callback = getattr(self, 'launch_registration_handler', None)
        if callable(callback) and callback(target, event.mimeData()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def wheelEvent(self, event):
        # List-only experiment: the same current-row navigation as the Remote
        # ぐりぐり button. All other trees keep their existing native WAN flow.
        remote_parity = self.remote_parity_wheel_callback
        if remote_parity is not None and remote_parity(event):
            event.accept()
            return
        # Preserve native smooth scrolling first; only the actual change in
        # scrollbar position may trigger WAN's cursor-follow fallback.
        scrollbar = self.verticalScrollBar()
        before = scrollbar.value()
        super().wheelEvent(event)
        callback = self.adaptive_wheel_callback
        if callback is not None and callback(event, before, scrollbar.value()):
            event.accept()

    def mousePressEvent(self, event):
        # Mouse selection starts a new Shift+arrow anchor. The old anchor must
        # never bleed into a fresh click elsewhere in Files List.
        if (event.button() == Qt.MouseButton.LeftButton and
                not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)):
            self._frb_shift_anchor = None
        # Freeze automatic shuriken before a normal List click is handled.
        # Manual Remote shuriken and other tree columns are unaffected.
        stop_auto = getattr(self, 'shuriken_stop_on_action', None)
        if (callable(stop_auto) and event.button() in
                (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton)):
            stop_auto()
        if (self.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
                and event.button() == getattr(Qt.MouseButton, 'LeftButton', None)
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and self.itemAt(event.position().toPoint()) is None):
            # Unlike a click on an item, blank-space click must NOT select a
            # fallback row. Keep currentItem() only as a passive outline.
            self.deliberate_blank_selection = True
            self.clearSelection()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            if callable(self.blank_clicked):
                self.blank_clicked()
            self.viewport().update()
            event.accept()
            return
        if (event.button() == getattr(Qt.MouseButton, 'LeftButton', None)
                and self.itemAt(event.position().toPoint()) is not None):
            self.deliberate_blank_selection = False
        if (self.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
                and event.button() == Qt.MouseButton.RightButton):
            # Qt's default right-press can silently ClearAndSelect. Keep all
            # selected rows if clicked inside the selection, like Explorer.
            item = self.itemAt(event.position().toPoint())
            if item is not None and not item.isSelected():
                self.clearSelection()
                self.setCurrentItem(item)
                item.setSelected(True)
            # ContextMenu event is dispatched separately by Qt; never send
            # this right press through QTreeWidget's selection handler.
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if (self._preview_double_release_pending
                and event.button() == Qt.MouseButton.LeftButton):
            self._clear_preview_double_release()
            event.accept()
            return
        if (self.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
                and event.button() == Qt.MouseButton.RightButton):
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.viewport().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.viewport().update()

    def _column_is_focused(self):
        """A rename editor is part of the middle pane's keyboard focus."""
        focused = QApplication.focusWidget()
        return bool(self.hasFocus() or
                    (focused is not None and self.isAncestorOf(focused)))

    def drawRow(self, painter, option, index):
        # Bookmarks section labels must remain visually distinct even under
        # QTreeWidget::item QSS (which can override QTreeWidgetItem backgrounds).
        # Paint *only* these non-action rows after Qt's standard delegate draw,
        # keeping all normal row hover/selection/WAN behavior unchanged.
        if (getattr(self.parentWidget(), 'kind', None) == 'bookmark'
                and index.isValid() and not index.parent().isValid()):
            item = self.topLevelItem(index.row())
            if (item is not None and
                    item.data(0, Qt.ItemDataRole.UserRole + 1)):
                super().drawRow(painter, option, index)
                if option.rect.isValid():
                    palette = bookmark_section_colors(self.parentWidget()._theme)
                    painter.save()
                    full_width = self.viewport().width()
                    rect = option.rect
                    # Fill edge-to-edge: a crisp band reads as a group heading,
                    # not another bookmark or an accidentally selected row.
                    painter.fillRect(0, rect.top(), full_width, rect.height(),
                                     QColor(palette['background']))
                    painter.fillRect(0, rect.top(), 4, rect.height(),
                                     QColor(palette['accent']))
                    painter.fillRect(4, rect.bottom(), max(0, full_width - 4), 1,
                                     QColor(palette['divider']))
                    label_font = QFont(self.font())
                    label_font.setBold(True)
                    painter.setFont(label_font)
                    painter.setPen(QColor(palette['text']))
                    label_rect = rect.adjusted(13, 0, -6, 0)
                    painter.drawText(label_rect,
                                     Qt.AlignmentFlag.AlignVCenter |
                                     Qt.AlignmentFlag.AlignLeft,
                                     painter.fontMetrics().elidedText(
                                         item.text(0), Qt.TextElideMode.ElideRight,
                                         max(0, label_rect.width())))
                    painter.restore()
                return
        # Draw the native selected-row fill only for the active pane; the
        # inactive pane's stylesheet suppresses it. Current rows in either
        # pane retain a thin outline as a passive keyboard-position memory.
        # In multi-select, every green filled row ALSO receives a green outline.
        super().drawRow(painter, option, index)
        if not option.rect.isValid():
            return
        # Always render the actual Windows volume name over the native row.
        # In some Qt/Windows styles the delegate's text rectangle collapses
        # even though its shell icon, date and type are present. Drawing here
        # (AFTER all per-column delegates) prevents the label being masked.
        if index.column() == 0:
            item = self.topLevelItem(index.row())
            row = item.data(0, Qt.ItemDataRole.UserRole) if item else None
            if isinstance(row, dict) and row.get('_system_drive'):
                name = str(row.get('title') or item.text(0) or '')
                if name:
                    painter.save()
                    font = QFont(self.font())
                    painter.setFont(font)
                    theme = getattr(self, '_drive_name_theme', 'light')
                    painter.setPen(QColor('#e5ebf3' if theme == 'dark' else '#284238'))
                    # 19px icon plus padding; keep the label wholly inside
                    # column 0 without spilling into the date column.
                    x = option.rect.left() + max(32, self.iconSize().width() + 12)
                    width = max(0, self.columnWidth(0) - (x - option.rect.left()) - 12)
                    if width:
                        text = painter.fontMetrics().elidedText(
                            name, Qt.TextElideMode.ElideRight, width)
                        painter.drawText(QRectF(x, option.rect.top(), width,
                                                option.rect.height()),
                                         Qt.AlignmentFlag.AlignLeft |
                                         Qt.AlignmentFlag.AlignVCenter, text)
                    painter.restore()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        current = self.currentItem()
        item = self.topLevelItem(index.row()) if not index.parent().isValid() else None
        is_current = (current is not None and
                      self.indexOfTopLevelItem(current) == index.row())
        active_selected = (item is not None and item.isSelected() and
                           self.property('remoteInactive') is not True)
        if is_current or active_selected:
            rect = QRectF(option.rect.adjusted(5, 3, -5, -3))
            painter.setPen(QPen(self.inactive_current_border, 1.15))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 6.5, 6.5)
        painter.setPen(QPen(self.separator_color, self.separator_width))
        y = option.rect.bottom()
        inset = self.separator_inset
        if self.viewport().width() > 2 * inset:
            painter.drawLine(QPointF(inset, y),
                             QPointF(self.viewport().width() - inset - 1, y))
        painter.restore()


class _BreadcrumbSurface(QFrame):
    """Click the blank part of the address bar to reveal the full path."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setObjectName('addressBreadcrumbSurface')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner.begin_edit()
            event.accept()
            return
        super().mousePressEvent(event)


class DirectoryAddressBar(QStackedWidget):
    """Explorer-like clickable ancestors ↔ selected editable absolute path."""
    def __init__(self, navigate, parent=None, navigate_logical=None):
        super().__init__(parent)
        self.setObjectName('directoryAddressBar')
        self.navigate = navigate
        self.navigate_logical = navigate_logical
        self._logical_mode = False
        self.current_path = ''
        self._segments = []
        self._scheduled = False
        self.surface = _BreadcrumbSurface(self)
        self.crumb_layout = QHBoxLayout(self.surface)
        self.crumb_layout.setContentsMargins(64, 1, 4, 1)
        self.crumb_layout.setSpacing(1)
        self.addWidget(self.surface)
        self.editor = QLineEdit(self)
        self.editor.setObjectName('directoryAddressEdit')
        self.editor.setToolTip('Enterでフォルダーへ移動・Escでキャンセル')
        self.editor.returnPressed.connect(self._submit)
        self.editor.installEventFilter(self)
        self.addWidget(self.editor)
        self.setMinimumWidth(75)
        self.setCurrentWidget(self.surface)
        self._overlay_dropdown = None
        self._overlay_favorite = None
        self._overlay_apply = None
        self.editor.textChanged.connect(self._update_apply_visibility)

    def attach_history_dropdown(self, button):
        """Attach a search-style history chevron to the breadcrumb's own frame.

        It remains in place for both breadcrumb and editable-path views.
        """
        self._overlay_dropdown = button
        button.setParent(self)
        button.setFixedSize(24, 26)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(QSize(14, 14))
        self.editor.setTextMargins(64, 0, 0, 0)
        self._position_dropdown()
        button.show()
        button.raise_()
        self._build_crumbs()

    def attach_favorite_save(self, button):
        """Place register/registered heart inside the same address frame."""
        self._overlay_favorite = button
        button.setParent(self)
        button.setFixedSize(27, 26)
        self._position_dropdown()
        button.show()
        self._build_crumbs()

    def attach_path_apply(self, button):
        """Show a confirmation arrow left of the heart for a pending path."""
        self._overlay_apply = button
        button.setParent(self)
        button.setFixedSize(25, 26)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._position_dropdown()
        self._update_apply_visibility()

    def _update_apply_visibility(self, _text=None):
        """Never show the arrow for the folder that is already on screen."""
        from directory_address import pending_directory_change
        candidate = self.editor.text()
        pending = (self.currentWidget() is self.editor and
                   pending_directory_change(candidate, self.current_path))
        if self._overlay_apply is not None:
            self._overlay_apply.setVisible(pending)
            self._overlay_apply.setToolTip(
                f'このフォルダーを表示: {candidate}' if pending else 'このフォルダーを表示')
        # Left-aligned controls must not cover editable paths or breadcrumbs.
        left_margin = 91 if pending else 64
        self.editor.setTextMargins(left_margin, 0, 0, 0)
        self.crumb_layout.setContentsMargins(left_margin, 1, 4, 1)

    def _position_dropdown(self):
        combo = self._overlay_dropdown
        favorite = self._overlay_favorite
        apply = self._overlay_apply
        # All navigation actions start at the LEFT of the breadcrumb bar.
        x = 7
        for button in (combo, favorite, apply):
            if button is None:
                continue
            button.move(x, max(0, (self.height() - button.height()) // 2))
            button.raise_()
            x += button.width() + 3

    def sizeHint(self):
        # A long path must never expand the whole splitter beyond its width.
        return QSize(185, 31)

    def minimumSizeHint(self):
        return QSize(75, 31)

    def set_directory(self, path, label=''):
        self._logical_mode = False
        self.current_path = normalized_directory(path) or ''
        self._segments = breadcrumb_segments(self.current_path)
        self._fallback_label = label or 'フォルダーを選択'
        if self.currentWidget() is self.editor:
            self.show_breadcrumbs()
        self._build_crumbs()
        self._update_apply_visibility()
        self.setToolTip(self.current_path or self._fallback_label)

    def set_logical_directory(self, segments, *, physical_path=None):
        """A single breadcrumb surface for JSON, mounted, and direct roots.

        Targets are ('virtual', page_id, item_id) or ('physical', path).
        The real location is preserved in the tooltip and edit field.
        """
        self._logical_mode = True
        self.current_path = normalized_directory(physical_path) or ''
        self._segments = list(segments)
        self._fallback_label = 'フォルダーを選択'
        if self.currentWidget() is self.editor:
            self.show_breadcrumbs()
        self._build_crumbs()
        self._update_apply_visibility()
        self.setToolTip(('実パス: ' + self.current_path) if self.current_path
                        else 'Launch: ' + ' › '.join(label for label, _ in segments))

    def _go_to_crumb(self, target):
        if isinstance(target, tuple) and len(target) > 0:
            if self.navigate_logical is not None:
                return self.navigate_logical(target)
            return False
        return self.navigate(target)

    def begin_edit(self):
        # Search is a Location, not a pathname. Clicking the search crumb
        # refocuses the actual global query instead of opening a blank path.
        if (self._logical_mode and len(self._segments) == 1 and
                isinstance(self._segments[0][1], tuple) and
                self._segments[0][1][0] == 'search'):
            self._go_to_crumb(self._segments[0][1])
            return
        self.editor.setText(self.current_path)
        self.setCurrentWidget(self.editor)
        self._position_dropdown()
        self._update_apply_visibility()
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)
        # Mouse event completion otherwise can reset QLineEdit's selection.
        QTimer.singleShot(0, self.editor.selectAll)

    def show_breadcrumbs(self):
        self.setCurrentWidget(self.surface)
        self._build_crumbs()
        self._position_dropdown()
        self._update_apply_visibility()

    def _submit(self):
        target = normalized_directory(self.editor.text())
        if target and self.navigate(target):
            self.show_breadcrumbs()
        else:
            self.editor.selectAll()
            self.editor.setToolTip('存在する絶対フォルダーパスを入力してください')

    def eventFilter(self, obj, event):
        if obj is self.editor:
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self.show_breadcrumbs()
                event.accept()
                return True
            if event.type() == QEvent.Type.FocusOut:
                QTimer.singleShot(0, self.show_breadcrumbs)
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_dropdown()
        if not self._scheduled:
            self._scheduled = True
            QTimer.singleShot(0, self._rebuild_after_resize)

    def _rebuild_after_resize(self):
        self._scheduled = False
        self._build_crumbs()

    def _show_hidden(self, button, entries):
        menu = QMenu(button)
        for label, directory in entries:
            action = menu.addAction(label)
            action.setToolTip(str(directory[1]) if isinstance(directory, tuple)
                              and len(directory) > 1 else str(directory))
            action.triggered.connect(lambda checked=False, p=directory: self._go_to_crumb(p))
        install_terminal_menu(menu)
        menu.exec(button.mapToGlobal(QPoint(0, button.height())))

    def _build_crumbs(self):
        while self.crumb_layout.count():
            cell = self.crumb_layout.takeAt(0)
            if cell.widget():
                cell.widget().deleteLater()
        if not self._segments:
            placeholder = QLabel(getattr(self, '_fallback_label', 'フォルダーを選択'), self.surface)
            placeholder.setObjectName('addressPlaceholder')
            placeholder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.crumb_layout.addWidget(placeholder)
            self.crumb_layout.addStretch()
            return
        fm = self.fontMetrics()
        def measure(label):
            return fm.horizontalAdvance(label) + (12 if label != ' › ' else 6)
        # Reserve the left edge for ▼ / heart / optional path confirmation.
        segments = compact_segments(self._segments, self.width() - 18 - 64, measure)
        for index, (label, path) in enumerate(segments):
            if index:
                sep = QLabel('›', self.surface)
                sep.setObjectName('addressSeparator')
                sep.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                self.crumb_layout.addWidget(sep)
            if path is None:
                # Explorer-style overflow menu: omitted ancestors remain
                # clickable instead of turning into unreachable text.
                segment = QToolButton(self.surface)
                segment.setObjectName('addressCrumb')
                segment.setText('…')
                segment.setToolTip('省略された上位フォルダーを表示')
                segment.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                visible = {p for _, p in segments if p is not None}
                hidden = [(text, p) for text, p in self._segments if p not in visible]
                segment.clicked.connect(
                    lambda checked=False, btn=segment, entries=hidden:
                    self._show_hidden(btn, entries))
            else:
                segment = QToolButton(self.surface)
                segment.setObjectName('addressCrumb')
                segment.setText(label)
                segment.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                segment.setToolTip(
                    ('実パス: ' + str(path[1]) if path[0] == 'physical' else
                     'Launch JSON: ' + label +
                     ('\n実パス: ' + self.current_path
                      if self.current_path and (label, path) == self._segments[-1] else ''))
                    if isinstance(path, tuple) else str(path))
                current_real = (self._logical_mode and bool(self.current_path)
                                and (label, path) == self._segments[-1])
                if (not self._logical_mode and path == self.current_path) or current_real:
                    # Current folder is already open: clicking it edits the path.
                    # This guarantees an editable hit target even when no blank
                    # header space survives in a narrow middle panel.
                    segment.clicked.connect(self.begin_edit)
                else:
                    segment.clicked.connect(lambda checked=False, p=path: self._go_to_crumb(p))
            self.crumb_layout.addWidget(segment)
        self.crumb_layout.addStretch()



class ExpandedPanel(QFrame):
    def __init__(self, label, kind):
        super().__init__()
        self.setObjectName('expandedPanel')
        self.kind = kind
        self.setProperty('panelKind', kind)
        self._theme = 'light'
        self.details_columns = False
        self._file_type_cache = {}
        self._file_icon_provider = QFileIconProvider()
        self.row_height = 37
        self.setMinimumWidth(190)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(0)
        self.header = QWidget()
        self.header.setObjectName('expandedHeader')
        self._top_right_outline = (_WorkspaceTopRightOutline(self.header)
                                   if kind == 'bookmark' else None)
        header = QHBoxLayout(self.header)
        header.setContentsMargins(12, 6, 10, 6)
        header.setSpacing(8)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(28, 28)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self.icon_label)
        self.label = QLabel(label)
        self.label.setObjectName('expandedTitle')
        header.addWidget(self.label, 1)
        self.back = QPushButton('')
        self.back.setObjectName('expandedBack')
        self.back.setFixedSize(30, 29)
        self.back.setIconSize(QSize(19, 19))
        self.back.setToolTip('一つ上の階層へ戻る')
        self.back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back.setIcon(browser_navigation_icon('back', self._theme))
        header.addWidget(self.back)
        self.back.hide()
        self.layout_box.addWidget(self.header)
        self.tree = _SeparatedFileTree(self)
        self.tree.setObjectName('expandedTree')
        # A real trailing column anchors every navigation chevron to the right.
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, 40)
        self.tree.setItemDelegateForColumn(1, _NavigationChevronDelegate(self.tree))
        if kind == 'folder':
            self.tree.setItemDelegateForColumn(0, _InlineRenameDelegate(self.tree))
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setSortingEnabled(False)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.verticalScrollBar().setSingleStep(35)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setMouseTracking(True)
        # Explorer Details view uses 16px Shell icons. 19px cropped the
        # outlines of narrow .txt/.md glyphs in Files Exp and Files List.
        self.tree.setIconSize(QSize(16, 16))
        self.layout_box.addWidget(self.tree, 1)

    def style_bookmark_heading(self, item):
        """Draw a true section label, not a selectable fake bookmark."""
        theme = self._theme
        item.setFirstColumnSpanned(True)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        font = QFont(self.tree.font())
        font.setBold(True)
        item.setFont(0, font)
        item.setForeground(0, QBrush(QColor(
            '#466e5d' if theme == 'light' else '#beded0')))
        backdrop = QBrush(QColor('#eaf4ee' if theme == 'light' else '#31483e'))
        item.setBackground(0, backdrop)
        item.setBackground(1, backdrop)
        item.setSizeHint(0, QSize(0, max(25, self.row_height - 5)))
        item.setSizeHint(1, QSize(0, max(25, self.row_height - 5)))

    def file_type_label(self, row):
        """Match the Windows Explorer-style type column and type sorting."""
        virtual = row.get('_launch_virtual_node')
        if virtual is not None:
            if virtual.get('runtime_catalog') == 'browser_bookmarks':
                return 'ブックマークフォルダー' if virtual['kind'] != 'file' else 'ブックマーク'
            return '仮想フォルダー' if virtual['kind'] != 'file' else 'Launch メニュー'
        if row.get('item_kind') in ('category', 'directory'):
            return 'ファイル フォルダー'
        fallback = row.get('_middle_type', 'ファイル')
        path = (row.get('_browse_file') or row.get('_file')
                or row.get('_indexed_file') or '')
        extension = Path(str(path or row.get('title', ''))).suffix.lower()
        if extension not in self._file_type_cache:
            try:
                self._file_type_cache[extension] = (self._file_icon_provider.type(
                    QFileInfo(str(path))) if path else fallback) or fallback
            except (OSError, ValueError, RuntimeError):
                self._file_type_cache[extension] = fallback
        return self._file_type_cache[extension]

    def fill(self, rows, icon_resolver):
        prior = self.tree.currentItem()
        prior_row = prior.data(0, Qt.ItemDataRole.UserRole) if prior else None
        current_id = (prior_row or {}).get('item_id')
        self.tree.clear()
        for row in rows:
            if self.kind == 'bookmark' and row.get('_bookmark_group_header'):
                heading = QTreeWidgetItem([row.get('title', ''), ''])
                # No UserRole action data: click, Enter, hover, drag and
                # context menu must never execute a section label.
                heading.setData(0, Qt.ItemDataRole.UserRole + 1, True)
                heading.setToolTip(0, row.get('title', ''))
                self.style_bookmark_heading(heading)
                self.tree.addTopLevelItem(heading)
                continue
            is_folder = row.get('item_kind') in ('category', 'directory')
            if self.details_columns:
                # Windows registered descriptions for the file extension, with
                # cheap caching. Actual file properties stay independently
                # available in all sort modes.
                if getattr(self, 'virtual_details_columns', False):
                    # JSON and global search both use the same Files List
                    # control; only the VIEW's details projection differs.
                    search_row = bool(row.get('_main_search_result'))
                    detail = (row.get('_search_description', '') if search_row
                              else virtual_description(row))
                    kind_label = (row.get('_search_item_type', '') if search_row
                                  else virtual_item_kind(row))
                    item = QTreeWidgetItem([row.get('title', ''), detail,
                                            kind_label, '', ''])
                    item.setToolTip(1, detail)
                    item.setToolTip(2, kind_label)
                    item.setTextAlignment(1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    item.setTextAlignment(2, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                else:
                    type_text = self.file_type_label(row)
                    item = QTreeWidgetItem([row.get('title', ''),
                                            row.get('_middle_date', ''),
                                            row.get('_middle_size', ''), type_text, ''])
                    item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    item.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                for col in (1, 2, 3):
                    item.setForeground(col, QBrush(QColor(
                        '#81928a' if self._theme == 'light' else '#a1afa8')))
                item.setData(4, Qt.ItemDataRole.UserRole, is_folder)
                for col in range(5):
                    item.setSizeHint(col, QSize(0, self.row_height))
            else:
                item = QTreeWidgetItem([row.get('title', ''), ''])
                item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setData(1, Qt.ItemDataRole.UserRole, is_folder)
                for col in (0, 1):
                    item.setSizeHint(col, QSize(0, self.row_height))
            item.setData(0, Qt.ItemDataRole.UserRole, row)
            if self.kind == 'folder' and not row.get('_main_search_result'):
                # Search rows have no single editable parent directory.
                origin, path = resolve_context_target(row, ())
                if origin == 'file' and path:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if self.kind == 'folder' and row.get('_search_selection_owner'):
                # Keep the existing Mail choice-entry behavior. Checking a
                # result enters the legacy recipient picker, which owns F12.
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Unchecked)
            if (self.kind == 'bookmark'
                    and row.get('item_kind') not in ('category', 'directory')):
                item.setIcon(0, link_icon(self._theme))
            else:
                item.setIcon(0, icon_resolver(row))
            item.setToolTip(0, row.get('description') or row.get('title', ''))
            self.tree.addTopLevelItem(item)
            if current_id == row.get('item_id'):
                self.tree.setCurrentItem(item)
        if self.tree.topLevelItemCount() and self.tree.currentItem() is None:
            first = next((self.tree.topLevelItem(i)
                          for i in range(self.tree.topLevelItemCount())
                          if self.tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)), None)
            if first is not None:
                self.tree.setCurrentItem(first)


class _NonGrabbingHistoryMenu(QMenu):
    """A QMenu with actions but WITHOUT the normal Qt.Popup mouse grab.

    The Windows Mouse Pointer Rod clicks through SendInput from the remote pad.
    A regular QToolButton InstantPopup captures the mouse, which redirects the
    synthetic click away from the history row and steals the pad's wheel input.
    A Tool-style QMenu follows the already working Page cascade pattern.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Tool |
                            Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.setToolTipsVisible(True)


class _MiddleSortButton(QToolButton):
    """Small local keyboard handler for the Files-column sort control.

    Deliberately do NOT install the main Launcher's eventFilter on this child.
    That large filter covers many unrelated widgets/events and can cause a
    nested PySide QWidget::eventFilter failure in the sort-button lifecycle.
    QWidget processes Tab/BackTab in event() before keyPressEvent(), so we
    intercept just those specific keys here and reuse the existing tab ring.
    """

    def __init__(self, launcher, parent=None):
        super().__init__(parent)
        self._sort_launcher = launcher

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                if self._sort_launcher.expanded_focus_key(self, event):
                    return True
            if (key in (Qt.Key.Key_Return, Qt.Key.Key_Enter,
                        Qt.Key.Key_Space, Qt.Key.Key_Right)
                    and event.modifiers() == Qt.KeyboardModifier.NoModifier):
                # Same native QToolButton/QMenu as a mouse press, not a copied
                # popup. Remote uses its own popup anchor beside the wheel.
                self.showMenu()
                event.accept()
                return True
        return super().event(event)


class ExpandedLauncherView(QWidget):
    """Work Page: root toolbar + Files + active directory + bookmarks.

    Single-clicking a Files directory browses in the middle column; repeated
    clicks in the middle browse deeper.  Back goes up one directory. Other
    folder/bookmark categories use the existing cascade widget and logic.
    """
    def __init__(self, launcher):
        super().__init__(launcher)
        self.launcher = launcher
        self.options = None
        self.root_rows = []
        self.root_buttons = []
        self._wheel_root_id = None
        self._wheel_root_delta = 0
        self._wheel_back_delta = 0
        self._wheel_files_delta = 0
        self._files_first_wan_enabled = True
        self._files_edge_follow_active = False
        self._files_scroll_hover_scheduled = False
        self._files_follow_pending = None
        self._files_follow_scheduled = False
        self._files_warp_global = None
        self._wheel_root_follow_pending = None
        self._wheel_root_follow_scheduled = False
        self._wheel_bookmark_delta = 0
        self._bookmark_edge_follow_active = False
        self._bookmark_scroll_hover_scheduled = False
        self._bookmark_hover_item = None
        self._wheel_middle_delta = 0
        self._middle_parity_angle_remainder = 0
        self._middle_parity_pixel_remainder = 0
        self._middle_follow_pending = None
        self._middle_follow_scheduled = False
        self._middle_warp_global = None
        self._middle_back_hold = EdgeWheelHold()
        # Public UI: disable ALL wheel-edge jumps between areas, both with
        # pointer auto-move ON and OFF.  Keep in-area wheels, pointer-origin
        # selection, manual/keyboard navigation and shuriken intact.
        # This also disables the post-jump wheel-input lock (empty swings).
        self.wheel_zone_navigation = WheelZoneNavigation(enabled=False)
        self._favorite_popup_wheel_delta = 0
        self._favorite_popup_warp_generation = 0
        self._favorite_path_wheel_delta = 0
        self._middle_back_warp_pending = None
        self._middle_vdi_anchor_pos = None
        self._bookmark_follow_pending = None
        self._bookmark_follow_scheduled = False
        self._bookmark_warp_global = None
        self.files_root = None
        self.bookmarks_root = None
        # Files and Browser are long-lived workspaces, not URL-driven previews.
        self._workspace_mode = 'files'
        self._browser_splitter_sizes = None
        # Persist only the user's explicit Browser hide/show choice; Files mode
        # hiding Bookmarks is independent and must not overwrite this setting.
        stored_bookmarks = launcher.settings.value('browser_bookmarks_visible', True)
        self._browser_bookmarks_visible = str(stored_bookmarks).strip().lower() not in (
            '0', 'false', 'no', 'off')
        self.files_mode_tab = None
        self.browser_mode_tab = None
        self._toolbar_wheel_current = None
        self._toolbar_wheel_remainder = 0
        # Normal Bookmarks has its OWN tab destination; Remote's compact
        # Browser popup keeps its existing independent selector.
        self.bookmark_new_tab = True
        self._browser_empty_page = None
        self._browser_empty_bookmark_button = None
        self.path = []
        self.directory_history = DirectoryNavigationHistory(limit=100)
        # Startup chooses a single authored logical destination. Do not let
        # the legacy physical "PC" preview become the initial history entry.
        self._initial_files_location_committed = False
        self._restoring_directory_history = False
        self._refreshing = False
        # Watch exactly the physical directory currently visible in Files List.
        # Signals are coalesced and consume the same F5 re-enumeration path.
        self._file_list_directory_watcher = QFileSystemWatcher(self)
        self._file_list_directory_watcher.directoryChanged.connect(
            self._queue_file_list_auto_refresh)
        self._file_list_watched_directory = ''
        self._file_list_refresh_pending_path = ''
        self._file_list_refresh_timer = QTimer(self)
        self._file_list_refresh_timer.setSingleShot(True)
        self._file_list_refresh_timer.setInterval(1000)
        self._file_list_refresh_timer.timeout.connect(self._flush_file_list_auto_refresh)
        # Breadcrumb labels represent physical ancestors, not just List's
        # current directory. Watch their parents to notice Explorer renames.
        self._breadcrumb_directory_watcher = QFileSystemWatcher(self)
        self._breadcrumb_directory_watcher.directoryChanged.connect(
            self._queue_breadcrumb_auto_refresh)
        self._breadcrumb_watched_directories = set()
        self._breadcrumb_pending_directories = set()
        self._breadcrumb_directory_identities = {}
        self._breadcrumb_refresh_timer = QTimer(self)
        self._breadcrumb_refresh_timer.setSingleShot(True)
        self._breadcrumb_refresh_timer.setInterval(1000)
        self._breadcrumb_refresh_timer.timeout.connect(self._flush_breadcrumb_auto_refresh)
        # Column-2 fallback selection: remember per directory, not per tree
        # item (QTreeWidgetItem instances are recreated on folder refresh).
        self._middle_current_memory = None
        self._middle_selection_repair_queued = False
        self._middle_selection_repair_running = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        # The Files / Browser tabs are attached to the workspace surface,
        # like a browser tab: no gap between the selector and the content.
        outer.setSpacing(0)
        self.toolbar_scroller = QScrollArea(self)
        self.toolbar_scroller.setObjectName('expandedRootScroller')
        self.toolbar_scroller.setWidgetResizable(True)
        # Full-sized workspace tabs (~1.2x the inner Web URL tabs) share a
        # seamless lower edge with the Files / Browser content below.
        self.toolbar_scroller.setFixedHeight(44)
        self.toolbar_scroller.setFrameShape(QFrame.Shape.NoFrame)
        self.toolbar_scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.toolbar_scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.toolbar_scroller.horizontalScrollBar().rangeChanged.connect(
            self.update_root_toolbar_height)
        self.root_widget = _WorkspaceTabStrip()
        self.root_widget.setObjectName('expandedRootBar')
        self.root_layout = QHBoxLayout(self.root_widget)
        # Bottom=0 lets the active tab touch the page without a white band.
        self.root_layout.setContentsMargins(6, 3, 4, 0)
        self.root_layout.setSpacing(5)
        self.toolbar_scroller.setWidget(self.root_widget)
        # Catch wheel gestures on buttons AND on the whitespace in the strip.
        # This has no effect on the Page tab bar or the file-list scrollbars.
        for source in (self.root_widget, self.toolbar_scroller.viewport(),
                       self.toolbar_scroller):
            source.installEventFilter(self)
        outer.addWidget(self.toolbar_scroller)
        # Files/Browser workspace selector is obsolete: Files always stays on
        # the left, and the full Browser lives in the optional third column.
        # Remove its entire 44px strip (not merely its two tab buttons).
        self.toolbar_scroller.hide()
        # Shared Explorer header sits ACROSS Files and directory; only the
        # content below is divided. The bookmark panel stays independent.
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setObjectName('expandedSplitter')
        # Keep the original Files widgets alive when the left side becomes WebView.
        # A stacked page preserves folder path, current item and splitter sizes.
        self.files_content_stack = QStackedWidget(self.splitter)
        self.files_group = QFrame(self.files_content_stack)
        self.files_content_stack.addWidget(self.files_group)
        self.web_view = None
        self._web_selection_timer = QTimer(self)
        self._web_selection_timer.setSingleShot(True)
        self._web_selection_timer.setInterval(650)  # v40 default; config may override
        configured_delay = getattr(launcher, 'webview_settings', {}).get('bookmark_preview_delay_ms')
        if configured_delay is not None:
            self._web_selection_timer.setInterval(configured_delay)
        # Selection is never navigation: only click / Right / Enter opens a URL.
        # Timer kept for compatibility with older call sites; not connected.
        self.files_group.setObjectName('expandedFilesGroup')
        group_layout = QVBoxLayout(self.files_group)
        group_layout.setContentsMargins(0, 0, 0, 0)
        group_layout.setSpacing(0)
        self.shared_header = QWidget(self.files_group)
        self.shared_header.setObjectName('expandedCombinedHeader')
        self._files_top_right_outline = _WorkspaceTopRightOutline(self.shared_header)
        shared_layout = QHBoxLayout(self.shared_header)
        shared_layout.setContentsMargins(12, 6, 10, 6)
        shared_layout.setSpacing(8)
        self.shared_icon = QLabel(self.shared_header)
        self.shared_icon.setFixedSize(28, 28)
        shared_layout.addWidget(self.shared_icon)
        self.shared_title = QLabel('Files', self.shared_header)
        self.shared_title.setObjectName('expandedCombinedTitle')
        shared_layout.addWidget(self.shared_title)
        self._install_launch_header_drag('window', self.shared_header,
                                         self.shared_icon, self.shared_title)
        self.density_button = QToolButton(self.shared_header)
        self.density_button.setObjectName('expandedDensityToggle')
        self.density_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.density_button.setFixedSize(30, 29)
        self.density_button.setIconSize(QSize(19, 19))
        self.density_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.density_button.clicked.connect(self.toggle_row_density)
        # History replaces the density button at the original left-hand slot.
        # Single clicks are deferred to avoid confirming a keyword during a
        # double-click; exactly the same protocol as the Remote history key.
        self.files_history_button = _FilesHistoryButton(self.shared_header)
        self.files_history_button.setObjectName('expandedFilesHistoryButton')
        self.files_history_button.setFixedSize(30, 29)
        self.files_history_button.setIconSize(QSize(22, 22))
        self.files_history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.files_history_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.files_history_button.setToolTip(
            '検索履歴：1回目で開く／2回目で確定／ダブルクリックで検索結果を実行')
        self._files_history_click_timer = QTimer(self.files_history_button)
        self._files_history_click_timer.setSingleShot(True)
        self._files_history_click_timer.timeout.connect(launcher.files_history_button_clicked)
        self.files_history_button.clicked.connect(
            lambda checked=False: self._files_history_click_timer.start(
                QApplication.instance().doubleClickInterval()))
        self.files_history_button.double_clicked.connect(
            lambda: (self._files_history_click_timer.stop(),
                     launcher.remote_search_result_double_click()))
        shared_layout.addWidget(self.files_history_button)
        # Files header magnifier removed by request; do not remove the search
        # engine, the Files List filter, or the history keyboard routes.
        self.files_history_button.hide()
        self.address_bar = DirectoryAddressBar(
            lambda path: self.go_to_directory(path),
            self.shared_header, navigate_logical=self.navigate_logical_crumb)
        shared_layout.addWidget(self.address_bar, 1)
        # Move the existing three-lines/density action to the breadcrumb's
        # right end. Its QAction/callback and row-density setting are unchanged.
        shared_layout.addWidget(self.density_button)
        # Ad-hoc work-directory favorites stay outside the authored Launch JSON.
        from os import environ
        self.folder_favorites = FolderFavorites(
            Path(environ.get('LOCALAPPDATA', str(Path.home()))) / 'FRBLaunch' / 'folder_favorites.json')
        self.favorite_save = QToolButton(self.address_bar)
        self.favorite_save.setObjectName('expandedFavoriteSave')
        self.favorite_save.setText('💛')
        self.favorite_save.setToolTip('今表示しているフォルダーをお気に入りに登録')
        self.favorite_save.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.favorite_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favorite_save.clicked.connect(self.register_directory_favorite)
        self.favorite_dropdown = QToolButton(self.address_bar)
        self.favorite_dropdown.setObjectName('expandedFavoriteDropdown')
        self.favorite_dropdown.setText('')
        self.favorite_dropdown.setIcon(combo_chevron_icon(self.launcher.color_theme, offset_x=2, offset_y=1))
        self.favorite_dropdown.setToolTip('作業フォルダーのお気に入り一覧')
        # The Tab ring can focus this button; Ctrl+G opens its popup directly.
        self.favorite_dropdown.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.favorite_dropdown.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favorite_dropdown.installEventFilter(self)
        self.favorite_dropdown.clicked.connect(self.toggle_directory_favorites)
        self.address_bar.attach_history_dropdown(self.favorite_dropdown)
        self.address_bar.attach_favorite_save(self.favorite_save)
        self.directory_apply = QToolButton(self.address_bar)
        self.directory_apply.setObjectName('expandedDirectoryApply')
        self.directory_apply.setText('➡️')
        self.directory_apply.setToolTip('選択したパスのフォルダーを表示')
        self.directory_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.directory_apply.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Exactly the same navigation/validation contract as pressing Enter.
        self.directory_apply.clicked.connect(self.address_bar._submit)
        self.address_bar.attach_path_apply(self.directory_apply)
        # Top-level, Launcher-owned tool window: independently stacked
        # ABOVE the Obsidian desktop overlay but non-grabbing (Ctrl+G, Remote
        # and the editable breadcrumb keep their existing focus behavior).
        self.favorite_popup = QFrame(
            self.launcher, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.favorite_popup.setAttribute(
            Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.favorite_popup.setObjectName('expandedFavoritesPopup')
        favorite_layout = QVBoxLayout(self.favorite_popup)
        favorite_layout.setContentsMargins(5, 5, 5, 5)
        favorite_layout.setSpacing(0)
        self.favorite_choices = ReorderablePopupTree(self.favorite_popup)
        self.favorite_choices.setObjectName('expandedFavoritesChoices')
        self.favorite_choices.setColumnCount(2)
        self.favorite_choices.setHeaderHidden(True)
        self.favorite_choices.setRootIsDecorated(False)
        self.favorite_choices.setIndentation(0)
        self.favorite_choices.setSortingEnabled(False)
        self.favorite_choices.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.favorite_choices.header().setStretchLastSection(False)
        self.favorite_choices.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.favorite_choices.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.favorite_choices.setColumnWidth(1, 34)
        self.favorite_choices.setIconSize(QSize(19, 19))
        self.favorite_choices.itemClicked.connect(self.directory_favorite_clicked)
        self.favorite_choices.orderChanged.connect(self.directory_favorites_reordered)
        self.favorite_choices.installEventFilter(self)
        self.favorite_choices.viewport().installEventFilter(self)
        favorite_layout.addWidget(self.favorite_choices)
        self.favorite_popup.hide()
        QApplication.instance().installEventFilter(self)
        self.left = ExpandedPanel('Files', 'folder')
        self.middle = ExpandedPanel('フォルダー', 'folder')
        self.middle.tree.setAcceptDrops(True)
        self.middle.tree.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.middle.tree.launch_registration_resolver = self._middle_launch_drop_target
        self.middle.tree.launch_registration_handler = launcher.handle_launch_drop
        self.middle.tree.launch_move_source_resolver = self._middle_launch_move_source
        self.middle.tree.launch_move_drop_resolver = self._middle_launch_move_target
        self.middle.tree.launch_move_drop_handler = launcher.launch_json_move_drop
        self.middle.tree.launch_move_sender_valid = launcher.launch_json_move_sender_valid
        # Local, immediate filter; separate from global search and its file index.
        # Preserve the 3-column navigation and right-side chevrons unchanged.
        self._middle_query_directory = None
        # Launch JSON projection is a *virtual* current directory. Its files
        # are shown in the same List widget, never passed to OS path actions.
        self._virtual_directory_node = None
        self._filesystem_entry_origin = None
        self._direct_entry_root = None
        self._registered_root_origin = None
        self._virtual_sort_custom = False
        self.middle.virtual_details_columns = False
        self._middle_header_virtual = False
        self._physical_middle_header_state = None
        self._middle_header_layout_directory = None
        self._middle_header_layout_key = None
        self._middle_header_baseline = None
        self._middle_header_last_saved_layout = None
        self._middle_header_mouse_down = False  # not Qt auto-resize
        # Each visited filesystem directory owns an optional sort override.
        # The old global setting is intentionally ignored: uncustomized
        # directories always start with the Explorer-style standard sort.
        self._middle_sort_mode = DEFAULT_SORT
        self._middle_sort_directory = None
        self.middle_search_bar = QWidget(self.middle)
        self.middle_search_bar.setObjectName('expandedMiddleSearchBar')
        middle_search_layout = QHBoxLayout(self.middle_search_bar)
        middle_search_layout.setContentsMargins(0, 0, 5, 0)
        middle_search_layout.setSpacing(4)
        self.files_list_title_box = QFrame(self.middle_search_bar)
        self.files_list_title_box.setObjectName('filesListTitleBox')
        self.files_list_title_box.setProperty('operatingActive', False)
        files_list_title_layout = QHBoxLayout(self.files_list_title_box)
        files_list_title_layout.setContentsMargins(8, 0, 5, 0)
        self.files_list_title_label = QLabel('Files List', self.files_list_title_box)
        self.files_list_title_label.setObjectName('filesListTitle')
        self._install_launch_header_drag('window', self.files_list_title_box,
                                         self.files_list_title_label)
        # Title/right-click and blank-area/right-click share ONE List entry.
        # Do not route these events to the filesystem when a JSON Page is open.
        for header in (self.files_list_title_box, self.files_list_title_label):
            header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            header.customContextMenuRequested.connect(
                lambda point, widget=header: self.show_list_background_context(
                    widget.mapToGlobal(point)))
        files_list_title_layout.addWidget(self.files_list_title_label)
        middle_search_layout.addWidget(self.files_list_title_box, 0)
        # This is a *local Files List* keyword history, not Launcher-global
        # search history. Keep the same small, left-side breadcrumb button UI.
        history_path = (Path(launcher.settings.fileName()).parent
                        / 'files_list_search_history.json')
        self.files_list_search_history = FilesListSearchHistory(history_path)
        self.middle_search_history_button = QToolButton(self.middle_search_bar)
        self.middle_search_history_button.setObjectName('expandedMiddleSearchHistoryButton')
        self.middle_search_history_button.setFixedSize(30, 29)
        self.middle_search_history_button.setIconSize(QSize(22, 22))
        # Ctrl+H opens this existing non-grabbing menu directly.
        self.middle_search_history_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.middle_search_history_button.installEventFilter(self)
        self.middle_search_history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.middle_search_history_button.setToolTip(
            'Files List検索履歴：現在のキーワードを登録／登録済みキーワードを呼び出し')
        # Do NOT use QToolButton.setMenu(...)/InstantPopup here.  That creates
        # a native Qt.Popup grab, preventing Windows-rod click/wheel input from
        # reaching the Remote whenever this one particular history is open.
        # Instead open a non-grabbing QMenu explicitly, just like Page menus.
        self.middle_search_history_menu = _NonGrabbingHistoryMenu(
            self.middle_search_history_button)
        self.middle_search_history_menu.setObjectName('filesListSearchHistoryMenu')
        # Initialize menu state before activating its event filter.
        self._middle_search_history_keyword_actions = []
        self.middle_search_history_menu.installEventFilter(self)
        install_terminal_menu(self.middle_search_history_menu)
        self.middle_search_history_button.clicked.connect(
            self.toggle_middle_search_history_menu)
        middle_search_layout.addWidget(self.middle_search_history_button, 0)
        self.middle_search = QLineEdit(self.middle_search_bar)
        self.middle_search.setObjectName('expandedMiddleSearch')
        self.middle_search.setMinimumHeight(29)
        self.middle_search.setPlaceholderText('このフォルダーを検索 (AND / OR)')
        self.middle_search.setClearButtonEnabled(True)
        self.middle_search.setToolTip('このフォルダー内の名前を絞り込み。メイン検索と同じAND/OR構文。')
        middle_search_layout.addWidget(self.middle_search, 1)
        # Files List uses the proven Windows Shell file D&D by default.
        # The hidden [General] files_list_explorer_drag=false ini escape hatch
        # restores the original Qt URL drag; no UI toggle or state write.
        from files_list_drag_settings import files_list_shell_drag_enabled
        self.middle.tree.native_shell_drag_mode = files_list_shell_drag_enabled(
            self.launcher.settings)
        self.middle.layout_box.insertWidget(0, self.middle_search_bar)
        self.middle_search.textChanged.connect(self.apply_middle_filter)
        # Explorer-style real columns, with a stretchable blank last column.
        # Preserve a fixed separate Back operation lane to the far right.
        tree = self.middle.tree
        self.middle.details_columns = True
        tree.setProperty('detailsColumns', True)
        tree.setColumnCount(5)
        tree.setHeaderLabels(['名前', '更新日', 'サイズ', '種類', ''])
        tree.setHeaderHidden(False)
        tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # Rename is restricted to the filename (column 0). Qt item flags are
        # row-wide: protect *every* metadata column with a non-editing delegate.
        tree.setItemDelegateForColumn(0, _InlineRenameDelegate(tree))
        for metadata_column in (1, 2, 3):
            tree.setItemDelegateForColumn(metadata_column, _ReadOnlyMetadataDelegate(tree))
        tree.setItemDelegateForColumn(4, _NavigationChevronDelegate(tree, right_inset=15))
        tree.setHeader(ExplorerSortHeader(Qt.Orientation.Horizontal, tree))
        tree.setHeaderHidden(False)
        header = tree.header()
        header.setObjectName('expandedMiddleColumnsHeader')
        # The metadata heading is secondary to file names. At roughly 80%
        # of the former ~35px height it stays readable without dominating.
        header.setFixedHeight(28)
        header.setSectionsClickable(True)
        header.setSectionsMovable(True)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(34)
        header.setStretchLastSection(False)
        for col, width in enumerate((300, 156, 98, 150, 55)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            tree.setColumnWidth(col, width)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._middle_header_restoring = True
        try:
            saved = launcher.settings.value('expanded_middle_header_state_v50')
            if saved is not None:
                header.restoreState(saved)
        finally:
            self._middle_header_restoring = False
        # The blank end column absorbs space, not the data columns.
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        # Keep the preexisting global v50 layout as a compatibility baseline.
        # Individual physical folders persist ONLY departures from it.
        self._middle_header_baseline = capture_header_layout(header)
        self._middle_header_last_saved_layout = self._middle_header_baseline
        # sectionResized is ALSO emitted when layouts/window widths change.
        # Only an actual pointer gesture on the header is a saved preference.
        self._middle_header_widget = header
        header.installEventFilter(self)
        header.viewport().installEventFilter(self)  # mouse often hits header's viewport
        header.sectionResized.connect(
            lambda logical, old, new: self._save_middle_header_state('resize', logical))
        header.sectionMoved.connect(
            lambda logical, old, new: self._save_middle_header_state('move', logical))
        header.sectionClicked.connect(self._middle_header_clicked)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._launch_sort_header_context)
        header.setSortIndicatorShown(True)
        self._update_middle_header_sort()
        # Separate a real 24px Back lane OUTSIDE the QTreeWidget viewport.
        # Qt's current-row rectangle therefore cannot extend into the lane,
        # and neither click nor inline rename can land on a hidden row cell.
        self.middle_tree_container = QWidget(self.middle)
        self.middle_tree_container.setObjectName('expandedMiddleTreeContainer')
        middle_tree_layout = QHBoxLayout(self.middle_tree_container)
        middle_tree_layout.setContentsMargins(0, 0, 0, 0)
        middle_tree_layout.setSpacing(0)
        self.middle.layout_box.removeWidget(self.middle.tree)
        self.middle.tree.setParent(self.middle_tree_container)
        middle_tree_layout.addWidget(self.middle.tree, 1)
        self.middle_back_lane = _BackLaneWidget(self, self.middle_tree_container)
        self.middle_back_lane.setObjectName('expandedBackLane')
        self.middle_back_lane.setFixedWidth(MIDDLE_BACK_LANE_WIDTH)
        self.middle_back_lane.setToolTip('クリック：行選択を解除／ダブルクリック：親へ戻る／ぐりぐり：Files List操作／右クリック：フォルダー操作')
        self.middle_back_lane.installEventFilter(self)
        middle_tree_layout.insertWidget(0, self.middle_back_lane)
        self.middle.tree.verticalScrollBar().valueChanged.connect(
            lambda *_: self.middle_back_lane.update())
        self.middle.tree.model().rowsInserted.connect(lambda *args: self.middle_back_lane.update())
        self.middle.tree.model().rowsRemoved.connect(lambda *args: self.middle_back_lane.update())
        self.middle.layout_box.addWidget(self.middle_tree_container, 1)
        # Explorer-like empty view: draw in the blank list viewport without
        # intercepting blank-space right-click, Paste, or wheel navigation.
        self.middle_empty_label = QLabel('このフォルダーは空です。', self.middle.tree.viewport())
        self.middle_empty_label.setObjectName('filesListEmptyLabel')
        self.middle_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.middle_empty_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.middle_empty_label.hide()
        self.middle_parent_return_hint = QLabel('～とんとん親帰り／カレントフォルダー操作 エリア～', self.middle.tree.viewport())
        self.middle_parent_return_hint.setObjectName('filesListParentReturnHint')
        self.middle_parent_return_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.middle_parent_return_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.middle_parent_return_hint.hide()
        self.middle.tree.viewport().installEventFilter(self)
        self.middle.tree.verticalScrollBar().valueChanged.connect(
            lambda *_: self._position_middle_parent_return_hint())
        # Only the directory-content column is multi-select. Qt supplies
        # Ctrl+click, Shift+click, Ctrl+A, and Shift+Up/Down natively.
        self.middle.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # The current item can temporarily disappear during refresh/rename.
        # Heal after Qt settles, plus a lightweight polling fallback for an
        # occasional focus/selection-loss event that emits no usable signal.
        self.middle.tree.currentItemChanged.connect(self._remember_middle_current)
        self.middle.tree.currentItemChanged.connect(
            lambda *_: self._queue_middle_selection_repair())
        self.middle.tree.itemSelectionChanged.connect(self._queue_middle_selection_repair)
        # Coalesce Ctrl/Shift clicks and the intermediate selections produced
        # by a folder refresh into one status-bar update after Qt settles.
        self._files_selection_status_queued = False
        self.middle.tree.itemSelectionChanged.connect(self._queue_files_selection_status)
        self.middle.tree.currentItemChanged.connect(self._queue_files_selection_status)
        self.middle.tree.blank_clicked = lambda: self._sync_remote_area_after_mouse_press('directory')
        self.middle.tree.model().modelReset.connect(self._queue_middle_selection_repair)
        self._middle_selection_watchdog = QTimer(self)
        self._middle_selection_watchdog.setInterval(400)
        self._middle_selection_watchdog.timeout.connect(self.ensure_middle_current_selection)
        self._middle_selection_watchdog.start()
        # WAN: only this pane measures actual native scroll movement before
        # using wheel steps to move the current row and the mouse cursor.
        self.middle.tree.adaptive_wheel_callback = self.wheel_middle_at_edge
        self.middle.tree.shuriken_stop_on_action = self.launcher.stop_auto_shuriken_on_list_click
        # List-only experiment (settings in list_wheel_parity.py):
        # A) Fast Remote cadence + scrollbar-first/edge-follow hybrid (default)
        # B) Fast Remote current-only (previous successful version)
        # C) Qt native scrollbar-first WAN (original fallback)
        if LIST_WHEEL_MATCH_REMOTE:
            if LIST_WHEEL_HYBRID_ENABLED:
                self.middle.tree.remote_parity_wheel_callback = self.wheel_middle_fast_hybrid
            else:
                self.middle.tree.remote_parity_wheel_callback = self.wheel_middle_like_remote_button
        # The header Back button is an explicit, non-scrolling Wheel Tab zone.
        # Never synthesize its click; a sustained UP gesture goes to Files last.
        self.middle.back.installEventFilter(self)
        # WAN for Files first column: native scrolling first, then select and
        # follow at the relevant edge (also when all rows fit on screen).
        # The older wheel_files_first_column remains as a safe rollback path.
        self.left.tree.adaptive_wheel_callback = self.wheel_files_at_edge
        self.left.tree.installEventFilter(self)
        self.left.tree.viewport().installEventFilter(self)
        self.left.header.hide()
        self.middle.header.hide()
        # Reuse the old Back button/signal, but position it in the shared header.
        self.middle.header.layout().removeWidget(self.middle.back)
        self.middle.back.setParent(self.shared_header)
        # The parent-directory button belongs immediately LEFT of the path.
        shared_layout.insertWidget(shared_layout.indexOf(self.address_bar), self.middle.back)
        self.middle.back.show()
        # Browser-style Reload lives immediately RIGHT of Up.  Refreshing is
        # not navigation: the current Files location and Exp disclosures stay.
        self.files_refresh_button = QToolButton(self.shared_header)
        self.files_refresh_button.setObjectName('expandedFilesRefresh')
        self.files_refresh_button.setFixedSize(30, 29)
        self.files_refresh_button.setIconSize(QSize(19, 19))
        self.files_refresh_button.setIcon(browser_navigation_icon(
            'reload', theme_family(self.launcher.color_theme)))
        self.files_refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.files_refresh_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.files_refresh_button.setToolTip(
            '最新の表示に更新（F5）\nFiles Expの展開状態・Files Listの位置は維持')
        self.files_refresh_button.clicked.connect(self.refresh_files_view)
        shared_layout.insertWidget(shared_layout.indexOf(self.address_bar),
                                   self.files_refresh_button)
        # Unlike mouse-only Back, Wheel Tab must visibly LAND with keyboard
        # focus on this button. The other pane Back buttons stay unchanged.
        self.middle.back.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        group_layout.addWidget(self.shared_header)
        self.files_splitter = QSplitter(Qt.Orientation.Horizontal, self.files_group)
        self.files_splitter.setObjectName('expandedFilesSplitter')
        # Keep the existing TWO-child splitter contract intact. Column 1.5
        # is a width-reserved child of the first-column host, but the Remote
        # window is never reparented to it (search results can float below).
        self.files_first_host = QWidget(self.files_splitter)
        self.files_first_host.setObjectName('expandedFilesFirstHost')
        first_host_row = QHBoxLayout(self.files_first_host)
        first_host_row.setContentsMargins(0, 0, 0, 0)
        first_host_row.setSpacing(0)
        first_host_row.addWidget(self.left, 1)
        self.remote_15_lane = QFrame(self.files_first_host)
        self.remote_15_lane.setObjectName('remote15PlacementLane')
        self.remote_15_lane.setFixedWidth(196)
        self.remote_15_lane.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.remote_15_lane.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.remote_15_lane.installEventFilter(self)
        first_host_row.addWidget(self.remote_15_lane, 0)
        self.remote_15_lane.hide()
        self.files_splitter.addWidget(self.files_first_host)
        self.files_splitter.addWidget(self.middle)
        # An optional third column is inserted into this very splitter only
        # after a bookmark URL is double-clicked. The initial Files layout
        # and all persisted two-column width settings remain unchanged.
        self.browser_preview = None
        self._browser_preview_base_sizes = None
        self.studio_preview = None
        self._studio_preview_base_sizes = None
        # Session-only, editor-scoped origins. Opening a file must NEVER
        # navigate Files List; only an explicit third-column folder click may.
        from third_column_folder_history import ThirdColumnFolderHistory
        self._third_column_folder_history = ThirdColumnFolderHistory()
        self._third_column_folder_menu = None
        self._preview_layout_restoring = False
        self._preview_maximized = False
        self._preview_normal_columns = None
        # Requested third-pane widths belong to the app, not to temporary
        # Qt allocations. The split handle is the only write authority.
        self._third_preview_owner = 'studio'
        self._third_drag_handles = set()
        self._third_handle_dragging = False
        self._third_width_committing = False
        self._third_width_restore_epoch = 0
        self.middle.tree.bookmark_preview_double_click = self.preview_bookmark_from_list
        # Files Exp replaces only the old first-column CONTENT. The splitter,
        # old authored root tree and all of its data/selection logic survive.
        from remote_files_explorer import RemoteFilesExplorer
        self.embedded_files_exp = RemoteFilesExplorer(
            None, launcher.color_theme, launcher=launcher, embedded=True)
        self.left.layout_box.addWidget(self.embedded_files_exp, 1)
        # The visible Exp title is owned by RemoteFilesExplorer, not the
        # hidden legacy first-column header. Do not filter its HOME button.
        exp_header = self.embedded_files_exp.exp_header
        self._install_launch_header_drag('window', exp_header,
            *[child for child in exp_header.findChildren(QLabel)
              if child.objectName() == 'filesExpTitle'])
        # The two headers form a matching pair. Their widths follow the
        # *actual* Files Exp column (never the combined Exp+Remote host).
        self.left.installEventFilter(self)
        self.files_splitter.splitterMoved.connect(
            lambda *_: self._align_files_list_title_width())
        self.files_splitter.splitterMoved.connect(
            lambda *_: self.queue_rail_wheel_position())
        self.files_splitter.installEventFilter(self)
        # Only the actual drag handle may update the user's fixed Exp width.
        self._exp_handle_dragging = False
        self._files_exp_drag_handle = self.files_splitter.handle(1)
        self._files_exp_drag_handle.installEventFilter(self)
        # setSizes() and preview show/hide do NOT emit splitterMoved. Keep
        # the round WheelPad pinned to the real Exp/List handle as Qt settles
        # after native third-column docking/undocking.
        self.files_splitter.splitterMoved.connect(
            lambda *_: QTimer.singleShot(50, self.queue_rail_wheel_position))
        # The wheel is attached to the Exp/List divider, never the third pane.
        # Layout may also settle after a maximize or external HWND resize.
        self.files_splitter.splitterMoved.connect(
            lambda *_: QTimer.singleShot(120, self.queue_rail_wheel_position))
        # FRB ぐりぐりボタン：Remoteの実物WheelPadを再利用する。
        # 親はこのFiles画面。別Windowで座標を同期する方式は使わない。
        from launch_remote import RoundRailWheelPad
        from PySide6.QtGui import QRegion
        self.rail_wheel = RoundRailWheelPad(self)
        self.rail_wheel.setObjectName('railWheelPad')
        self.rail_wheel.setFixedSize(60, 60)
        self.rail_wheel.setMask(QRegion(self.rail_wheel.rect(), QRegion.RegionType.Ellipse))
        self.rail_wheel.command.connect(self.rail_wheel_command)
        self.rail_wheel.side_changed.connect(self.rail_wheel_select_side)
        # 2回目のリリース完了後、Qtがボタン状態を更新した次のtickで移動。
        self.rail_wheel.double_click_released.connect(
            lambda: QTimer.singleShot(0, self._warp_rail_pointer_to_list))
        self.rail_wheel.hide()
        QTimer.singleShot(0, self._align_files_list_title_width)
        # Match the Files Exp title's bottom border to the adjacent folder
        # search row's bottom border, regardless of font metrics or DPI.
        self.middle_search_bar.installEventFilter(self)
        self._align_embedded_exp_header()
        self._align_files_list_title_width()
        self.embedded_files_exp.folder_selected.connect(
            launcher.navigate_files_exp_folder)
        self.embedded_files_exp.pc_selected.connect(
            launcher.navigate_files_exp_pc)
        self.embedded_files_exp.folder_context_requested.connect(
            launcher.show_files_exp_folder_menu)
        self.embedded_files_exp.authored_root_context_requested.connect(
            launcher.show_files_exp_authored_root_menu)
        self.embedded_files_exp.folder_renamed.connect(
            launcher.on_files_exp_folder_renamed)
        self.embedded_files_exp.virtual_item_activated.connect(
            launcher.activate_virtual_launch_item)
        self.embedded_files_exp.virtual_folder_selected.connect(
            launcher.navigate_virtual_launch_folder)
        self.embedded_files_exp.virtual_context_requested.connect(
            launcher.show_virtual_launch_context)
        self.embedded_files_exp.root_context_requested.connect(
            launcher.show_launch_root_registration_menu)
        self.embedded_files_exp.registration_drop_requested.connect(
            launcher.handle_launch_drop)
        self.embedded_files_exp.hide()
        self._embedded_files_exp_roots_ready = False
        self.files_splitter.setChildrenCollapsible(False)
        group_layout.addWidget(self.files_splitter, 1)
        self.right = ExpandedPanel('ブックマーク', 'bookmark')
        self.bookmark_close_button = QToolButton(self.right.header)
        self.bookmark_close_button.setObjectName('expandedBookmarkClose')
        self.bookmark_close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bookmark_close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bookmark_close_button.setFixedSize(25, 25)
        self.bookmark_close_button.setIconSize(QSize(17, 17))
        self.bookmark_close_button.setToolTip('ブックマークを閉じる')
        self.bookmark_close_button.clicked.connect(self.hide_browser_bookmarks)
        # Header normally has an invisible Back button at its end.
        self.right.header.layout().insertWidget(2, self.bookmark_close_button)
        # Match Remote > Browser's two explicit URL destinations.  Put the
        # choices BELOW the bookmark heading so the narrow pane retains its
        # title and close icon; do not add items to the bookmark tree itself.
        self.bookmark_tab_target_bar = QWidget(self.right)
        self.bookmark_tab_target_bar.setObjectName('expandedBookmarkTabTargetBar')
        target_row = QHBoxLayout(self.bookmark_tab_target_bar)
        target_row.setContentsMargins(9, 5, 9, 5)
        target_row.setSpacing(4)
        self.bookmark_new_tab_button = QPushButton('新規タブ', self.bookmark_tab_target_bar)
        self.bookmark_current_tab_button = QPushButton('カレントタブ', self.bookmark_tab_target_bar)
        for button in (self.bookmark_new_tab_button, self.bookmark_current_tab_button):
            button.setObjectName('expandedBookmarkTabChoice')
            button.setCheckable(True)
            button.setFixedHeight(28)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bookmark_new_tab_button.clicked.connect(
            lambda _checked=False: self.select_bookmark_tab(True))
        self.bookmark_current_tab_button.clicked.connect(
            lambda _checked=False: self.select_bookmark_tab(False))
        target_row.addWidget(self.bookmark_new_tab_button, 1)
        target_row.addWidget(self.bookmark_current_tab_button, 1)
        self.right.layout_box.insertWidget(1, self.bookmark_tab_target_bar)
        # External browsers own their tab rules: a misleading selector must
        # not appear when Launch is configured to open URLs externally.
        self.bookmark_tab_target_bar.setVisible(
            self.launcher.webview_settings.get('mode') == 'embedded')
        self.select_bookmark_tab(True)  # Same initial target as Remote Browser.
        # Bookmarks first level is also a wheel-driven selector.  Only the
        # tree/viewport are hooked: scrollbar dragging and deeper tool
        # columns continue to use their original native behavior.
        self.right.tree.installEventFilter(self)
        self.right.tree.viewport().installEventFilter(self)
        # WAN is opt-in per Bookmarks: use native scrolling first, then cursor
        # follow only when the wheel cannot move the scrollbar any farther.
        self.right.tree.adaptive_wheel_callback = (
            self.wheel_bookmarks_at_edge
            if getattr(self.launcher, 'bookmark_wan_enabled', True) else None)
        self._bookmark_hover_timer = QTimer(self)
        self._bookmark_hover_timer.setSingleShot(True)
        self._bookmark_hover_timer.timeout.connect(self.open_bookmark_hover)
        self.right.tree.itemEntered.connect(self.hover_bookmark_first_level)
        # Browser: Bookmarks first, then the retained WebView (left to right).
        # Files hides Bookmarks and fills the whole splitter without rebuilding.
        self.splitter.addWidget(self.right)
        self.splitter.addWidget(self.files_content_stack)
        self.root_widget.set_corner_end_provider(
            lambda: (None if self._workspace_mode == 'browser' else
                     self.root_widget.mapFromGlobal(
                         self.files_content_stack.mapToGlobal(
                             QPoint(self.files_content_stack.width(), 0))).x()))
        # A SINGLE rule spans the whole Browser workspace, including
        # Bookmarks. The bookmarks frame has no competing upper border.
        self.root_widget.set_underline_end_provider(lambda: None)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([350, 660])
        self._browser_splitter_sizes = [350, 660]
        self.files_splitter.setSizes([310, 350])
        # Compatible with the legacy saved 3-column sizes.
        saved = str(launcher.settings.value('expanded_splitter_sizes', '') or '')
        try:
            values = [int(value) for value in saved.split('|')]
            if len(values) == 3 and all(value >= 100 for value in values):
                # Legacy v49-v60 persisted Web width then Bookmarks width.
                self._browser_splitter_sizes = [values[2], values[0] + values[1]]
                self.splitter.setSizes(self._browser_splitter_sizes)
                self.files_splitter.setSizes(values[:2])
        except ValueError:
            pass
        # Files and Browser can now have independent splitter widths.
        saved_files = str(launcher.settings.value('workspace_files_splitter_sizes', '') or '')
        try:
            file_widths = [int(value) for value in saved_files.split('|')]
            if len(file_widths) == 2 and all(value >= 100 for value in file_widths):
                self.files_splitter.setSizes(file_widths)
        except ValueError:
            pass
        # The user's Exp width is an absolute number of pixels (not a ratio).
        # Import an old embedded splitter first width only as an initial value;
        # window maximization must never rewrite it.
        from files_layout_widths import desired_exp_width
        legacy_widths = str(launcher.settings.value(
            'workspace_files_exp_embedded_splitter_sizes', '') or '').split('|')
        fallback_width = desired_exp_width(
            legacy_widths[0] if legacy_widths else None, 275)
        self._exp_desired_width_px = desired_exp_width(
            launcher.settings.value('workspace_files_exp_desired_width_px', None),
            fallback_width)
        self._exp_width_applying = False
        self._exp_width_restore_scheduled = False
        self.splitter.splitterMoved.connect(self.save_splitter_sizes)
        self.splitter.splitterMoved.connect(lambda *_: self.root_widget.refresh_underline())
        self.files_splitter.splitterMoved.connect(self._on_files_splitter_user_moved)
        self.files_splitter.splitterMoved.connect(self.save_splitter_sizes)
        QTimer.singleShot(0, self._queue_exp_width_restore)
        outer.addWidget(self.splitter, 1)
        self.row_density = str(launcher.settings.value('expanded_row_density', 'normal') or 'normal')
        if self.row_density not in ('normal', 'compact'):
            self.row_density = 'normal'
        # Only the middle panel enables Explorer-like edit-on-selected-click.
        # Double-click/Right-arrow navigation remain unchanged.
        self.middle.tree.setEditTriggers(QAbstractItemView.EditTrigger.SelectedClicked)
        self.middle.tree.itemChanged.connect(self.finish_inline_rename)
        self.middle.tree.itemChanged.connect(self._main_search_choice_changed)
        self._inline_rename_active = False
        self.middle.back.clicked.connect(self.go_up)
        self.left.tree.itemClicked.connect(self.choose_files)
        self.middle.tree.itemClicked.connect(self.choose_middle)
        # When Remote is visible it owns the logical active-column highlight.
        # Real mouse presses in Launch must update that logical column too;
        # native Qt focus alone is not enough. Defer until the click finishes
        # selecting/navigating, otherwise focus_panel() selects a stale row.
        self.left.tree.itemPressed.connect(
            lambda *_: self._sync_remote_area_after_mouse_press('files'))
        self.middle.tree.itemPressed.connect(
            lambda *_: self._sync_remote_area_after_mouse_press('directory'))
        self.right.tree.itemClicked.connect(self.choose_bookmark)
        # A wheel or keyboard selection must not navigate the current Web tab.
        # Explicit click / Right / Enter is handled independently below.
        for panel in (self.left, self.middle, self.right):
            panel.tree.itemActivated.connect(lambda item, col, pane=panel: self.activate_row(pane, item))
            panel.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            panel.tree.customContextMenuRequested.connect(lambda point, pane=panel:
                self.context_menu(pane, point))
        self.apply_theme('light')
        self.show_files_view()  # No Bookmarks column in the Files workspace.
        # Startup has ONE active Files column. Keep the middle current row as
        # a remembered outline until the user explicitly selects it.
        self.left.tree.setProperty('remoteInactive', False)
        self.middle.tree.setProperty('remoteInactive', True)
        self.middle.tree.style().unpolish(self.middle.tree)
        self.middle.tree.style().polish(self.middle.tree)
        # Embedded Files starts on its actionable List, just like Remote's
        # initial Files List button; the old first-column mode keeps its root.
        self.set_files_operating_area(
            'directory' if launcher.files_exp_embedded_mode else 'files')

    def _install_launch_header_drag(self, mode, *surfaces):
        """Register noninteractive column caption surfaces as drag handles."""
        handler = self.launcher._passive_header_drag
        for surface in surfaces:
            if surface is None:
                continue
            surface.setProperty('frbHeaderDoubleClick', mode)
            surface.installEventFilter(handler)

    def select_bookmark_tab(self, new_tab):
        """Select the destination for direct and nested bookmark clicks.

        This is a view-only choice, not a change to Launch's JSON data.
        Do not steal keyboard/Remote focus from the bookmark tree.
        """
        self.bookmark_new_tab = bool(new_tab)
        for button, label, selected in (
                (self.bookmark_new_tab_button, '新規タブ', self.bookmark_new_tab),
                (self.bookmark_current_tab_button, 'カレントタブ', not self.bookmark_new_tab)):
            button.setChecked(selected)
            button.setText(('✓ ' if selected else '') + label)
            button.setToolTip(('選択中：' if selected else '切り替える：') + label)

    def update_root_toolbar_height(self, minimum=0, maximum=0):
        """Keep buttons visible when narrow widths require a scrollbar.

        The common case is a 44px strip for the attached workspace tabs;
        when crowded, reserve another 14px for the native scrollbar.
        No navigation, focus or wheel rules are changed by the density tweak.
        """
        required = 58 if maximum > minimum else 44
        if self.toolbar_scroller.height() != required:
            self.toolbar_scroller.setFixedHeight(required)

    def _install_third_width_handle(self, panel):
        """Watch only the live preview divider; do not touch Exp's handle."""
        splitter = getattr(self, 'files_splitter', None)
        if splitter is None or not hasattr(splitter, 'handle'):
            return
        index = splitter.indexOf(panel)
        if index < 2:
            return
        handle = splitter.handle(index)
        if handle is not None and handle not in self._third_drag_handles:
            handle.installEventFilter(self)
            self._third_drag_handles.add(handle)

    def _active_third_owner(self, panel):
        if panel is getattr(self, 'browser_preview', None):
            return 'browser'
        return getattr(self, '_third_preview_owner', 'studio')

    def _save_active_preview_width(self):
        """Only a USER'S pane-divider drag may replace the desired widths."""
        if (not getattr(self, '_third_width_committing', False)
                or getattr(self, '_preview_layout_restoring', False)
                or getattr(self, '_preview_maximized', False)):
            return
        panel = self._visible_third_column()
        if panel is None:
            return
        sizes = self.files_splitter.sizes()
        index = self.files_splitter.indexOf(panel)
        if not (2 <= index < len(sizes) and sizes[1] >= 170
                and sizes[index] >= 170):
            return
        from third_column_width_preferences import save_user_widths
        save_user_widths(self.launcher.settings, self._active_third_owner(panel),
                         sizes[1], sizes[index])

    def _requested_list_width_for_preview(self, owner, minimum_list_width,
                                          saved_columns=None):
        """Read List intent, never infer it from a shrunken live viewport."""
        from third_column_width_preferences import preferred_list_width
        tree = getattr(getattr(self, 'middle', None), 'tree', None)
        header = tree.header() if tree is not None else None
        name = (int(header.sectionSize(0)) if header is not None
                else int(minimum_list_width))
        lane = getattr(self, 'middle_back_lane', None)
        lane_width = (int(lane.width()) if lane is not None else 24)
        default = max(int(minimum_list_width), name + lane_width + 8)
        # Old Studio geometry can seed the List preference on the first run;
        # current Qt sizes are NEVER used once a persisted preference exists.
        from preview_splitter_layout import saved_preview_columns
        legacy = saved_preview_columns(saved_columns)
        if legacy is not None:
            default = max(int(minimum_list_width), int(legacy[1]))
        return preferred_list_width(self.launcher.settings, owner, default)

    def _queue_preview_owner_restore(self, panel, owner, *, saved_columns=None):
        """Reapply after docking and after Qt's following layout pass."""
        self._third_width_restore_epoch += 1
        epoch = self._third_width_restore_epoch
        from third_column_width_preferences import preferred_third_width
        current = self.files_splitter.sizes()
        default = max(350, min(690, sum(current) // 2))
        desired = preferred_third_width(self.launcher.settings, owner, default)
        def apply():
            if epoch != self._third_width_restore_epoch:
                return
            if panel is None or panel.isHidden() or self._preview_maximized:
                self._preview_layout_restoring = False
                return
            self._restore_visible_preview_width(panel, desired, 170, saved_columns)
        self._preview_layout_restoring = True
        QTimer.singleShot(0, apply)
        QTimer.singleShot(80, apply)
        QTimer.singleShot(240, apply)

    def _preferred_preview_width(self, default_width, base_sizes, min_list_width):
        """Restore Studio pane width; never consult NativeShell bounds."""
        from preview_splitter_layout import restored_preview_width
        setting = self.launcher.settings.value('workspace_files_studio_preview_width', None)
        if setting is None or str(setting).strip() == '':
            setting = self.launcher.settings.value('workspace_files_preview_width', None)
        return restored_preview_width(setting, default_width, base_sizes, min_list_width)

    def _restore_visible_preview_width(self, panel, desired_width, minimum_list_width,
                                       saved_columns=None):
        """Restore Exp, then List, then this app's third desired width.

        We never persist the constrained ACTUAL width. A wider window can
        recover the full third width without changing state.ini.
        """
        try:
            if (panel is None or panel.isHidden()
                    or getattr(self, '_preview_maximized', False)):
                return
            index = self.files_splitter.indexOf(panel)
            sizes = self.files_splitter.sizes()
            if index < 2 or index >= len(sizes) or sum(sizes) < 200:
                return
            from third_column_width_preferences import prioritized_preview_sizes
            owner = self._active_third_owner(panel)
            exp_min = (386 if getattr(self.launcher, 'remote_15_mode', False)
                       else 0 if getattr(self.launcher, 'files_root_hidden_mode', False)
                       and not getattr(self.launcher, 'files_exp_embedded_mode', False)
                       else 190)
            exp = (self._exp_desired_width_px if
                   getattr(self.launcher, 'files_exp_embedded_mode', False)
                   and not getattr(self.launcher, 'remote_15_mode', False)
                   else max(exp_min, sizes[0]))
            wanted_list = self._requested_list_width_for_preview(
                owner, minimum_list_width, saved_columns)
            target = prioritized_preview_sizes(
                sum(sizes), len(sizes), index, exp_desired=exp,
                list_desired=wanted_list, third_desired=desired_width,
                first_min=exp_min, list_min=minimum_list_width)
            if target != sizes:
                self._exp_width_applying = True
                try:
                    self.files_splitter.setSizes(target)
                finally:
                    self._exp_width_applying = False
            self._queue_third_column_reflow()
        finally:
            self._preview_layout_restoring = False

    def _record_exp_handle_width(self):
        if (getattr(self, '_exp_width_applying', False)
                or getattr(self, '_preview_layout_restoring', False)
                or self._workspace_mode != 'files'
                or not getattr(self.launcher, 'files_exp_embedded_mode', False)
                or getattr(self.launcher, 'remote_15_mode', False)):
            return
        sizes = self.files_splitter.sizes()
        if not sizes or sizes[0] < 100:
            return
        new_width = int(sizes[0])
        if new_width != self._exp_desired_width_px:
            self._exp_desired_width_px = new_width
            self.launcher.settings.setValue('workspace_files_exp_desired_width_px',
                                            new_width)
            self.launcher.settings.sync()
        if self._preview_maximized:
            QTimer.singleShot(0, self._apply_third_column_maximized)

    def _on_files_splitter_user_moved(self, _position, index):
        """A splitter resize signal alone is not evidence of mouse intent."""
        if index != 1:
            if not self._preview_maximized:
                self._queue_exp_width_restore()
            return
        if not getattr(self, '_exp_handle_dragging', False):
            self._queue_exp_width_restore()
            return
        self._record_exp_handle_width()

    def _queue_exp_width_restore(self):
        """Defer until Qt has allocated layout sizes after a window resize."""
        if getattr(self, '_exp_width_restore_scheduled', False):
            return
        self._exp_width_restore_scheduled = True
        QTimer.singleShot(0, self._restore_exp_width_after_layout)

    def _restore_exp_width_after_layout(self):
        self._exp_width_restore_scheduled = False
        if (getattr(self, '_exp_width_applying', False)
                or not getattr(self.launcher, 'files_exp_embedded_mode', False)
                or getattr(self.launcher, 'remote_15_mode', False)
                or self._workspace_mode != 'files'
                or not self.files_splitter.isVisible()):
            return
        if self._preview_maximized:
            self._apply_third_column_maximized()
            return
        from files_layout_widths import resize_with_fixed_exp
        sizes = self.files_splitter.sizes()
        third = self._visible_third_column()
        index = (self.files_splitter.indexOf(third)
                 if third is not None else None)
        chosen = resize_with_fixed_exp(
            sizes, self._exp_desired_width_px,
            third_index=index if index is not None and index >= 2 else None)
        if chosen == sizes:
            return
        self._exp_width_applying = True
        try:
            self.files_splitter.setSizes(chosen)
        finally:
            self._exp_width_applying = False
        self._queue_third_column_reflow()

    def save_splitter_sizes(self, *_):
        if getattr(self, '_preview_maximized', False):
            return  # temporary Launch-local maximization is never persisted
        # Store the optional third pane independently from original 2-column
        # Files/Remote/Browser splitter state.
        preview = getattr(self, 'browser_preview', None)
        studio = getattr(self, 'studio_preview', None)
        if preview is not None and not preview.isHidden():
            self._save_active_preview_width()
            return
        if studio is not None and not studio.isHidden():
            self._save_active_preview_width()
            return
        # Experimental 1.5-column widths must not poison older 2-column data.
        if getattr(self.launcher, 'remote_15_mode', False):
            widths = self.files_splitter.sizes()[:2]
            if (self._workspace_mode == 'files' and len(widths) == 2
                    and widths[0] >= 196 and widths[1] >= 100):
                self.launcher.settings.setValue(
                    'workspace_files_remote_15_splitter_sizes',
                    '|'.join(map(str, widths)))
            return
        # Embedded and original Files layouts have independent user widths.
        if getattr(self.launcher, 'files_exp_embedded_mode', False):
            widths = self.files_splitter.sizes()[:2]
            if (self._workspace_mode == 'files' and len(widths) == 2
                    and all(value >= 100 for value in widths)):
                self.launcher.settings.setValue(
                    'workspace_files_exp_embedded_splitter_sizes',
                    '|'.join(map(str, widths)))
            return
        # Never overwrite the original two-column widths with a hidden-pane [0, n].
        if getattr(self.launcher, 'files_root_hidden_mode', False):
            return
        if (self._workspace_mode == 'browser' and self._browser_bookmarks_visible
                and self.right.isVisible()):
            widths = self.splitter.sizes()
            if len(widths) == 2 and all(width > 0 for width in widths):
                self._browser_splitter_sizes = widths
        # When hidden, the Bookmarks splitter segment has width zero. Never
        # persist this temporary Files layout as Browser's preferred widths.
        file_widths = self.files_splitter.sizes()[:2]
        self.launcher.settings.setValue('workspace_files_splitter_sizes',
                                        '|'.join(map(str, file_widths)))
        if (self._workspace_mode == 'files' or not self._browser_bookmarks_visible
                or not self.right.isVisible()):
            return
        # Preserve legacy 3-width format for old builds: Files x2, Bookmarks.
        widths = file_widths + self.splitter.sizes()[:1]
        self.launcher.settings.setValue('expanded_splitter_sizes',
                                        '|'.join(map(str, widths)))

    def toggle_row_density(self):
        self.row_density = 'compact' if self.row_density == 'normal' else 'normal'
        self.launcher.settings.setValue('expanded_row_density', self.row_density)
        self.launcher.settings.sync()
        self.apply_theme(self.launcher.color_theme)

    def rail_wheel_select_side(self, target):
        """丸の左/右にポインターがあるだけでExp/List操作対象を選択。"""
        if (getattr(self.launcher, 'remote_display_mode', 'off') != 'wheel'
                or self._workspace_mode != 'files'
                or target not in ('files_exp', 'directory')):
            return
        if getattr(self.launcher, '_files_operating_target', None) != target:
            self.launcher.set_files_operating_target(target)

    def rail_wheel_command(self, command):
        """丸ボタンからも既存Remoteの意味操作を呼ぶ（キーボード偽装なし）。"""
        if (getattr(self.launcher, 'remote_display_mode', 'off') != 'wheel'
                or self._workspace_mode != 'files'):
            return
        # 半円内のポインター位置によって直前に選択された操作対象を使う。
        target = getattr(self.launcher, '_files_operating_target', 'directory')
        if command in ('UP', 'DOWN', 'CLICK', 'DOUBLE_CLICK'):
            self.launcher._remote_area = target
        if command == 'DOUBLE_CLICK' and target == 'files_exp':
            # ダブルクリックの最初のCLICKで予約されたExpアクションを止める。
            # 自動移動OFFでは右列へ移ってもマウスが左半円に残るため、
            # Exp半円のダブルクリックそのものを無効にする。
            pending_click = getattr(self.launcher, '_remote_exp_click_timer', None)
            if pending_click is not None:
                pending_click.stop()
            if not getattr(self.launcher, 'pointer_warp_enabled', True):
                return
        self.launcher.remote_command(command)
        # Exp→List成功時のポインター移動はRoundRailWheelPadの2回目
        # mouseReleaseEventまで待つ。押下中のカーソル移動は禁止。

    def _warp_rail_pointer_to_list(self):
        """丸ボタン内だけを移動。リモコンWindowや行の上には飛ばさない。"""
        pad = getattr(self, 'rail_wheel', None)
        if (pad is None or not pad.isVisible() or self._workspace_mode != 'files'
                or getattr(self.launcher, 'remote_display_mode', 'off') != 'wheel'
                or not getattr(self.launcher, 'pointer_warp_enabled', True)
                or getattr(self.launcher, '_files_operating_target', None) != 'directory'
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        from PySide6.QtGui import QCursor
        current = pad.mapFromGlobal(QCursor.pos())
        # 手動で既に移動した場合には追いかけない（予期せぬワープを防ぐ）。
        if not pad.rect().contains(current) or current.x() >= pad.width() / 2:
            return
        destination = pad.mapToGlobal(QPoint(pad.width() * 3 // 4,
                                             pad.height() // 2))
        QCursor.setPos(destination)
        # QtからのMouseMoveより先に次の操作が届いてもListが操作対象。
        self.rail_wheel_select_side('directory')

    def queue_rail_wheel_position(self):
        if getattr(self, '_rail_position_pending', False):
            return
        self._rail_position_pending = True
        QTimer.singleShot(0, self._position_rail_wheel)

    def update_rail_wheel_visibility(self):
        pad = getattr(self, 'rail_wheel', None)
        if pad is None:
            return
        active = (getattr(self.launcher, 'remote_display_mode', 'off') == 'wheel'
                  and self._workspace_mode == 'files'
                  and self.isVisible()
                  and self.files_splitter.isVisible())
        if not active:
            pad.hide()
            return
        pad.show()
        self.queue_rail_wheel_position()

    def _position_rail_wheel(self):
        self._rail_position_pending = False
        pad = getattr(self, 'rail_wheel', None)
        if pad is None:
            return
        if (getattr(self.launcher, 'remote_display_mode', 'off') != 'wheel'
                or self._workspace_mode != 'files'
                or not self.isVisible() or not self.files_splitter.isVisible()):
            pad.hide()
            return
        # 子Widgetは親Windowの移動に自動追従。分割バーの中央がX基準。
        handle = self.files_splitter.handle(1)
        if handle is None or not handle.isVisible():
            pad.hide()
            return
        center = handle.mapTo(self, QPoint(handle.width() // 2,
                                           handle.height() // 2))
        # 円を左へ6px寄せ、拡大してもListの先頭アイコンを覆わない。
        x = max(0, min(self.width() - pad.width(), center.x() - pad.width() // 2 - 6))
        y = max(0, min(self.height() - pad.height(), center.y() - pad.height() // 2))
        pad.move(x, y)
        pad.show()
        pad.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'rail_wheel'):
            self.queue_rail_wheel_position()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, 'rail_wheel'):
            QTimer.singleShot(0, self.update_rail_wheel_visibility)
        # Revisit a change noticed while Launch was hidden/minimized.
        if getattr(self, '_file_list_refresh_pending_path', ''):
            self._file_list_refresh_timer.start()
        if getattr(self, '_breadcrumb_pending_directories', None):
            self._breadcrumb_refresh_timer.start()

    def apply_theme(self, theme):
        self.embedded_files_exp.apply_theme(theme)
        self.remote_15_lane.setStyleSheet(
            'QFrame#remote15PlacementLane { background: transparent; border: 0; }')
        pad = getattr(self, 'rail_wheel', None)
        if pad is not None:
            is_light = theme_family(theme) == 'light'
            fill = '#e7f4ee' if is_light else '#24493d'
            border = '#519d78' if is_light else '#8ccab1'
            ink = '#155c3f' if is_light else '#e3f7eb'
            pad.set_circle_theme(fill, border, ink)
        if self.web_view is not None:
            self.web_view.apply_theme(theme)
        if self.browser_preview is not None:
            self.browser_preview.apply_theme(theme)
        if self.studio_preview is not None:
            self.studio_preview.apply_theme(theme)
        colors = theme_palette(theme)
        light = theme_family(theme) == 'light'
        bg, border, hdr, text, hover, active, stripe = (
            colors[key] for key in ('panel', 'panel_border', 'panel_header',
                                   'text', 'hover', 'selection', 'stripe'))
        # Warm operating surface is independent of GREEN current-row status.
        # The same warm operating surface used by the floating Slash list.
        # Dark brown #463a32 is unchanged; light adds a slight brown nuance.
        operating_bg = colors['files_list_active_bg']
        operating_title = '#FFF9EF' if light else '#624936'
        # The grid header is one shade lighter than the Files List title,
        # whether its column is active or remembered.
        list_grid_header = '#FCFEFD' if light else '#425a50'
        operating_grid_header = '#FFFCF6' if light else '#6b5141'
        operating_outline = '#d9b991' if light else '#ad8258'
        root_border = colors['root_button_border']
        # The workspace strip is deliberately a shade lighter than the tabs.
        # Keep the active Files/Browser tab's existing {hdr} fill unchanged:
        # only the wide background BEHIND those tabs is softened.
        workspace_strip_bg = colors['workspace_strip']
        # Both active workspaces use exactly the same mint surface color.
        # Inactive tabs recede: a softer border and slightly muted caption.
        # Neutral gray makes the inactive label unobtrusive on either theme;
        # stripe is subtler than the active tab's panel border.
        # The scroll area's viewport is a separate Qt widget; a transparent
        # strip can otherwise expose a white default at its left/right edges.
        root_viewport = self.toolbar_scroller.viewport()
        root_viewport.setAutoFillBackground(True)
        root_palette = root_viewport.palette()
        root_palette.setColor(QPalette.ColorRole.Window, QColor(workspace_strip_bg))
        root_viewport.setPalette(root_palette)
        self.root_widget.set_underline_color(border)
        self._files_top_right_outline.set_outline_color(border)
        self._files_top_right_outline.hide()
        if self.right._top_right_outline is not None:
            self.right._top_right_outline.set_outline_color(border)
            # Bookmark edges are deliberately SQUARE. The old painter drew
            # a curved stroke over the stylesheet, even with radius:0.
            self.right._top_right_outline.hide()
        tight = self.row_density == 'compact'
        height, pad = (23, 1) if tight else (29, 3)
        self.density_button.setText('')
        self.density_button.setIcon(density_lines_icon(theme_family(theme)))
        self.files_refresh_button.setIcon(browser_navigation_icon(
            'reload', theme_family(theme)))
        self.files_history_button.setIcon(_files_history_icon(theme))
        self.middle_search_history_button.setIcon(_files_list_keyword_history_icon(theme))
        self.bookmark_close_button.setIcon(browser_navigation_icon(
            'close', theme_family(theme)))
        if self._browser_empty_bookmark_button is not None:
            self._browser_empty_bookmark_button.setIcon(browser_navigation_icon(
                'bookmark_outline', theme_family(theme)))
        self.density_button.setToolTip('行間隔：コンパクト（クリックで切替）' if not tight
                                       else '行間隔：標準（クリックで切替）')
        for pane in (self.left, self.middle, self.right):
            pane.tree.details_theme = theme_family(theme)
            pane.tree.separator_color = QColor(colors['row_separator'])
            pane.tree.inactive_current_border = QColor(colors['focus_outline'])
            for bar in (pane.tree.verticalScrollBar(), pane.tree.horizontalScrollBar()):
                bar.setStyleSheet(scrollbar_for_theme(theme, bg))
            pane.tree.viewport().update()
        if getattr(self, 'middle_back_lane', None) is not None:
            self.middle_back_lane.line_color = QColor(colors['row_separator'])
            self.middle_back_lane.update()
        for bar in (self.favorite_choices.verticalScrollBar(),
                    self.favorite_choices.horizontalScrollBar()):
            bar.setStyleSheet(scrollbar_for_theme(theme, colors['history_bg']))
        self.setStyleSheet(f'''
            /* Soften ONLY the workspace strip/scroll surface. The two tab
               buttons below still use their original {hdr}/{stripe} colors. */
            QWidget#expandedRootBar {{background:{colors["workspace_strip"]};border:0;}}
            QWidget#expandedWorkspaceDragHandle {{background:transparent;border:0;}}
            QScrollArea#expandedRootScroller {{background:{colors["workspace_strip"]};border:0;}}
            QPushButton#expandedRootButton {{ background:{hdr};color:{text};border:1px solid {root_border};
                border-radius:9px;padding:4px 10px;text-align:left;font-size:12px; }}
            QPushButton#expandedRootButton:hover {{background:{hover};}}
            QPushButton#expandedPageButton {{background:{hdr};color:{text};
                border:1px solid {root_border};border-radius:8px;
                padding:3px 11px;font-size:12px;}}
            QPushButton#expandedPageButton:hover {{background:{hover};}}
            QPushButton#expandedRootButton:checked {{background:{active};border:1px solid #81bca4;font-weight:600;}}
            QPushButton#expandedRootButton:focus {{border:2px solid #56a88c;background:{active};}}
            /* Workspace tabs join the mint header beneath them.  The strip
               paints the lower line only outside the active tab's footprint.
               Keep both corners gently rounded; the two bottom corners are
               square to avoid a visible notch at the joined surface. */
            QPushButton#expandedWorkspaceTab {{background:{stripe};color:#84998d;
                border:1px solid {stripe};border-top-left-radius:12px;
                border-top-right-radius:12px;border-bottom-left-radius:0px;
                border-bottom-right-radius:0px;padding:0 18px;font-size:13px;font-weight:400;}}
            /* The inactive Files tab is a separate, rounded button; the
               selected tab remains square at its joined lower corners. */
            QPushButton#expandedWorkspaceTab[workspace="files"]:!checked {{
                border-bottom-left-radius:10px;}}
            QPushButton#expandedWorkspaceTab:hover:!checked {{background:{hover};color:{text};
                border-color:{border};}}
            /* The active tab's complete outline is drawn above the buttons
               by _WorkspaceSeamOverlay, never by an independent QSS border. */
            QPushButton#expandedWorkspaceTab:checked {{background:{hdr};color:{text};
                border:0;border-top-left-radius:12px;
                border-top-right-radius:12px;border-bottom-left-radius:0px;
                border-bottom-right-radius:0px;border-bottom:0;font-weight:400;}}
            QPushButton#expandedWorkspaceTab[workspace="browser"]:checked {{background:{hdr};
                color:{text};border:0;border-bottom:0;font-weight:400;}}
            /* The Files bottom corners are square, with one continuous
               1px border belonging to each of the two folder panes. */
            QFrame#expandedFilesGroup {{background:{hdr};border:0;
                border-radius:0;}}
            QWidget#expandedCombinedHeader {{background:{hdr};border:0;border-bottom:1px solid {border};
                border-top-left-radius:11px;border-top-right-radius:11px;}}
            QLabel#expandedCombinedTitle {{background:transparent;border:0;color:{text};font-size:15px;font-weight:600;}}
            /* Files header controls share the WebView navigation 30x29 style. */
            QToolButton#expandedDensityToggle {{background:{bg};border:1px solid {border};
                border-radius:7px;color:{text};padding:0;}}
            QToolButton#expandedDensityToggle:hover {{background:{hover};}}
            QToolButton#expandedFilesHistoryButton {{background:{bg};border:1px solid {border};
                border-radius:7px;color:{text};padding:0;}}
            QToolButton#expandedFilesHistoryButton:hover {{background:{hover};}}
            QFrame#expandedPanel {{ background:{bg}; border:1px solid {border};border-radius:12px; }}
            /* Shared Files header already draws the separator below itself.
               Suppress the folder panes' top border to avoid a double rule
               above both the left list and the middle search row. */
            QFrame#expandedPanel[panelKind="folder"] {{background:{bg};
                border:1px solid {border};border-top:0;border-radius:0;}}
            /* A square bookmark frame also fills its top-left corner:
               no white wedge from either the panel or header radius. */
            QFrame#expandedPanel[panelKind="bookmark"] {{background:{hdr};
                border:1px solid {border};border-top:0;border-radius:0;}}
            QWidget#expandedHeader {{background:{hdr};border:0;
                border-bottom:1px solid {border};border-radius:0;}}
            QLabel#expandedTitle {{background:transparent;border:0;color:{text};font-size:15px;font-weight:600;}}
            QToolButton#expandedBookmarkClose {{background:transparent;border:0;
                border-radius:7px;margin:0;padding:0;}}
            QToolButton#expandedBookmarkClose:hover {{background:{hover};}}
            QWidget#expandedBookmarkTabTargetBar {{background:{hdr};border:0;
                border-bottom:1px solid {border};}}
            QPushButton#expandedBookmarkTabChoice {{
                background:{'#f8fcfa' if light else '#263a35'};
                border:1px solid {'#b6cfc1' if light else '#537468'};
                color:{'#3d6253' if light else '#b7cec3'};
                border-radius:6px;padding:1px 2px;font-size:12px;}}
            QPushButton#expandedBookmarkTabChoice:checked {{
                background:{'#d6e7f8' if light else '#345d7a'};
                border:1px solid {'#548fc8' if light else '#83bce4'};
                color:{'#173e60' if light else '#f1f8ff'};font-weight:bold;}}
            QPushButton#expandedBookmarkTabChoice:hover {{
                border-color:{'#548fc8' if light else '#83bce4'};}}
            QToolButton#expandedExternalShowBookmarks {{background:{bg};color:{text};
                border:1px solid {border};border-radius:7px;padding:0;}}
            QToolButton#expandedExternalShowBookmarks:hover {{background:{hover};}}
            QPushButton#expandedBack {{background:{bg};border:1px solid {border};
                color:{text};border-radius:7px;padding:0;}}
            QPushButton#expandedBack:hover {{background:{hover};border-radius:7px;}}
            QPushButton#expandedBack:pressed {{background:{hover};border-radius:7px;}}
            QToolButton#expandedFilesRefresh {{background:{bg};border:1px solid {border};
                border-radius:7px;padding:0;}}
            QToolButton#expandedFilesRefresh:hover {{background:{hover};}}
            QToolButton#expandedFilesRefresh:pressed {{background:{hover};}}
            QWidget#expandedMiddleSearchBar {{background:{bg};border:0;border-bottom:1px solid {border};}}
            QFrame#filesListTitleBox {{background:{'#f8fcf9' if light else '#395247'};
                border:1px solid transparent;border-bottom:1px solid {border};border-radius:0px;}}
            QFrame#filesListTitleBox[keyboardFocusActive="true"] {{
                background:{operating_title};border:1px solid {operating_outline};
                border-radius:3px;}}
            QLabel#filesListTitle {{color:{text};font-size:12px;font-weight:bold;
                background:transparent;border:0;}}
            QToolButton#expandedMiddleSearchHistoryButton {{background:{bg};color:{text};
                border:1px solid {border};border-radius:7px;padding:0;}}
            QToolButton#expandedMiddleSearchHistoryButton:hover {{background:{hover};}}
            QToolButton#expandedTextDragMode {{background:{bg};color:{text};
                border:1px solid {border};border-radius:7px;padding:0 3px;font-size:11px;}}
            QToolButton#expandedTextDragMode:hover {{background:{hover};}}
            QToolButton#expandedTextDragMode:checked {{
                background:{'#d9ebe0' if light else '#556b59'};
                border:1px solid {'#529b7d' if light else '#9bd3b2'};
                color:{text};font-weight:bold;}}
            QMenu#filesListSearchHistoryMenu {{background:{colors['history_bg']};
                color:{colors['history_text']};border:1px solid {colors['history_border']};
                padding:4px;}}
            QMenu#filesListSearchHistoryMenu::item {{padding:5px 12px;}}
            QMenu#filesListSearchHistoryMenu::item:selected {{background:{colors['history_selected']};
                color:{colors['history_selected_text']};}}
            QLineEdit#expandedMiddleSearch {{background:{bg};color:{text};border:1px solid {border};
                border-radius:7px;padding:3px 7px;font-size:12px;selection-background-color:#78bba0;}}
            QLineEdit#expandedMiddleSearch[keyboardFocusActive="true"] {{
                background:{operating_bg};border:1px solid {operating_outline};}}
            QLineEdit#expandedMiddleSearch:focus {{border:1px solid #55a38c;}}
            QHeaderView#expandedMiddleColumnsHeader::section {{
                color:{colors['muted_text']};background:{list_grid_header};border:0;
                border-right:1px solid {border};border-bottom:1px solid {border};
                padding:1px 8px;font-size:12px;font-weight:400;}}
            QHeaderView#expandedMiddleColumnsHeader[keyboardFocusActive="true"]::section {{
                background:{operating_grid_header};}}
            QHeaderView#expandedMiddleColumnsHeader::section:hover {{background:{list_grid_header};}}
            QHeaderView#expandedMiddleColumnsHeader[keyboardFocusActive="true"]::section:hover {{
                background:{operating_grid_header};}}
            QTreeWidget#expandedTree[detailsColumns="true"] {{font-size:12px;}}
            QWidget#expandedMiddleTreeContainer {{background:{bg};border:0;}}
            QWidget#expandedMiddleTreeContainer[keyboardFocusActive="true"] {{background:{operating_bg};}}
            QWidget#expandedBackLane {{background:{bg};border:0;}}
            QWidget#expandedBackLane[keyboardFocusActive="true"] {{background:{operating_bg};}}
            QTreeWidget#expandedTree {{background:{bg};color:{text};border:0;outline:0;}}
            QTreeWidget#expandedTree[keyboardFocusActive="true"] {{
                background:{operating_bg};}}
            QTreeWidget#expandedTree::item {{min-height:{height}px;padding:{pad}px 7px;border:0;}}
            QTreeWidget#expandedTree::item:hover {{background:{hover};}}
            QTreeWidget#expandedTree::item:selected {{background:{active};color:{text};}}
            QTreeWidget#expandedTree::item:selected:!active {{background:{active};color:{text};}}
            /* Selection is always the same color with or without Remote.
               The logical current column is tracked separately from the fill. */
            QTreeWidget#expandedTree[remoteInactive="true"]::item:selected {{background:transparent;color:{text};}}
            QTreeWidget#expandedTree[remoteInactive="true"]::item:selected:!active {{background:transparent;color:{text};}}
        ''')
        self.address_bar.setStyleSheet(f'''
            /* Align the Files breadcrumb pill with the Browser address bar. */
            QFrame#addressBreadcrumbSurface {{border:1px solid {colors['search_border']};
                border-radius:12px;background:{colors['search_bg']};}}
            QFrame#addressBreadcrumbSurface[keyboardFocusActive="true"] {{
                background:{operating_bg};border-color:{operating_outline};}}
            QToolButton#addressCrumb {{border:0;background:transparent;color:{text};padding:2px 3px;}}
            QToolButton#addressCrumb:hover {{background:{active};border-radius:4px;}}
            QLabel#addressSeparator {{border:0;color:{text};background:transparent;padding:0 2px;}}
            QLabel#addressPlaceholder {{border:0;color:{colors['muted_text']};background:transparent;}}
            QLineEdit#directoryAddressEdit {{background:{colors['search_bg']};color:{colors['muted_text']};
                border:1px solid {colors['search_border']};border-radius:12px;padding:4px 10px;
                selection-background-color:#138c8d;selection-color:white;font-size:12px;}}
            QLineEdit#directoryAddressEdit[keyboardFocusActive="true"] {{
                background:{operating_bg};border-color:{operating_outline};}}
            QLineEdit#directoryAddressEdit:focus {{border:1px solid {colors['search_focus']};}}
        ''')
        self.favorite_popup.setStyleSheet(history_popup_qss(
            theme, frame_name='expandedFavoritesPopup',
            tree_name='expandedFavoritesChoices', height=30, padding=5))
        self.favorite_save.setStyleSheet(f'''
            QToolButton#expandedFavoriteSave {{color:{text};background:transparent;border:0;
                border-radius:6px;padding:0;font-size:14px;}}
            QToolButton#expandedFavoriteSave:hover {{background:{hover};}}
        ''')
        self.favorite_dropdown.setStyleSheet(f'''
            QToolButton#expandedFavoriteDropdown {{color:{text};background:transparent;border:0;
                border-radius:5px;padding:0;}}
            QToolButton#expandedFavoriteDropdown:hover {{background:{hover};}}
        ''')
        self.directory_apply.setStyleSheet(f'''
            QToolButton#expandedDirectoryApply {{color:{text};background:{active};border:1px solid {border};
                border-radius:6px;padding:0;font-size:15px;font-weight:600;}}
            QToolButton#expandedDirectoryApply:hover {{background:{hover};border-color:#55a38c;}}
        ''')
        # Recolor non-primary column text when the theme changes.
        self.middle._theme = theme_family(theme)
        for idx in range(self.middle.tree.topLevelItemCount()):
            row = self.middle.tree.topLevelItem(idx)
            for col in (1, 2, 3):
                row.setForeground(col, QBrush(QColor(
                    '#81928a' if light else '#a1afa8')))
        self.middle_empty_label.setStyleSheet(
            f'QLabel#filesListEmptyLabel {{ background:transparent;'
            f' color:{"#8e918d" if light else "#abb0aa"};font-size:12px; }}')
        self.middle_parent_return_hint.setStyleSheet(
            f'QLabel#filesListParentReturnHint {{ background:transparent;'
            f' color:{"#adb4af" if light else "#87928b"};font-size:12px; }}')
        self.favorite_dropdown.setIcon(combo_chevron_icon(theme_family(theme), offset_x=2, offset_y=1))
        self.address_bar._position_dropdown()
        self.shared_icon.setPixmap(header_icon('folder', theme_family(theme)).pixmap(28, 28))
        if self.bookmarks_root is not None:
            for index, root in enumerate(self.root_rows):
                if root.get('item_id') == self.bookmarks_root.get('item_id'):
                    self.root_buttons[index].setIcon(header_icon('bookmark', theme_family(theme)))
        for pane in (self.left, self.middle, self.right):
            pane.back.setIcon(browser_navigation_icon('back', theme_family(theme)))
            pane.tree.verticalScrollBar().setSingleStep(26 if tight else 35)
            pane.row_height = 27 if tight else 37
            pane._theme = theme
            pane.tree._drive_name_theme = theme_family(theme)
            for row_index in range(pane.tree.topLevelItemCount()):
                item = pane.tree.topLevelItem(row_index)
                if pane.kind == 'bookmark' and item.data(0, Qt.ItemDataRole.UserRole + 1):
                    pane.style_bookmark_heading(item)
                else:
                    for column in range(5 if pane is self.middle else 2):
                        item.setSizeHint(column, QSize(0, pane.row_height))
            if pane.kind == 'bookmark':
                for i in range(pane.tree.topLevelItemCount()):
                    item = pane.tree.topLevelItem(i)
                    row = item.data(0, Qt.ItemDataRole.UserRole)
                    if row and row.get('item_kind') not in ('category', 'directory'):
                        item.setIcon(0, link_icon(theme_family(theme)))
            # Ribbon appears visually larger than Files' green folder at 28px.
            pane.icon_label.setPixmap(header_icon(pane.kind, theme_family(theme)).pixmap(
                24 if pane.kind == 'bookmark' else 28,
                24 if pane.kind == 'bookmark' else 28))

    def browser_rows(self, parent):
        """Resolve dynamic 'This PC' drives only in the expanded Files pane."""
        if parent.get('_system_drives_root'):
            return drive_rows()
        rows = self.launcher.displayed_children(parent)
        if self.files_root and parent.get('item_id') == self.files_root.get('item_id'):
            return [pc_preview_row(row) for row in rows]
        return rows

    def refresh(self, roots, left, right, options):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self.options = options
            for old_button in getattr(self, 'root_buttons', ()):
                old_button.deleteLater()
            self.root_buttons = []
            self.workspace_page_buttons = []
            self._toolbar_wheel_current = None
            self._toolbar_wheel_remainder = 0
            # Cancel a pending warp targeting a button about to be replaced.
            self._wheel_root_follow_pending = None
            # Do not alter Launch DataJSON: the two permanent panel roots are
            # simply not duplicated as buttons in this expanded-view toolbar.
            visible_roots = toolbar_roots(roots, left, right)
            self.root_rows, self.files_root, self.bookmarks_root = visible_roots, left, right
            if self._wheel_root_id not in {row.get('item_id') for row in visible_roots}:
                self._wheel_root_id = None
            self._wheel_root_delta = 0
            self._wheel_bookmark_delta = 0
            self.cancel_bookmark_pointer_follow()
            self.cancel_bookmark_hover()
            while self.root_layout.count():
                item = self.root_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            # Workspaces on the LEFT; user-authored second-layer shortcuts on
            # the RIGHT. These are not Page tabs and do not alter Launch JSON.
            self.files_mode_tab = QPushButton('Files', self.root_widget)
            self.browser_mode_tab = QPushButton('Browser', self.root_widget)
            for button in (self.files_mode_tab, self.browser_mode_tab):
                button.setObjectName('expandedWorkspaceTab')
                button.setProperty('workspace', 'files' if button is self.files_mode_tab else 'browser')
                button.setCheckable(True)
                button.setFixedHeight(38)
                button.setMinimumWidth(84)
                button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # Keyboard/Remote target
                button.installEventFilter(self.launcher)
                button.installEventFilter(self)
                self.root_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignBottom)
            self.files_mode_tab.setToolTip('ファイル・フォルダーを表示（状態は保持）')
            self.browser_mode_tab.setToolTip('Webタブとブックマークを表示（状態は保持）')
            self.files_mode_tab.clicked.connect(lambda _checked=False: self.switch_workspace('files'))
            self.browser_mode_tab.clicked.connect(lambda _checked=False: self.switch_workspace('browser'))
            self._update_workspace_tabs()
            self.toolbar_scroller.hide()
            # Retired Page shortcuts are never generated here. Page data and
            # the existing Page menus elsewhere remain independent.
            # Use a real mouse-receiving widget for the wide blank band.
            # QLayout.addStretch() has no QWidget hit target: clicks used to
            # fall through to the root's 'select first shortcut' handler.
            # The decorative spacer is the only extra drag target; the
            # workspace tabs and every authored shortcut remain clickable.
            self.workspace_drag_handle = QWidget(self.root_widget)
            self.workspace_drag_handle.setObjectName('expandedWorkspaceDragHandle')
            self.workspace_drag_handle.setCursor(Qt.CursorShape.ArrowCursor)
            self.workspace_drag_handle.setToolTip('ここをドラッグしてFRB Launchを移動')
            self.workspace_drag_handle.setMinimumWidth(1)
            self.workspace_drag_handle.installEventFilter(
                self.launcher._passive_header_drag)
            self.root_layout.addWidget(self.workspace_drag_handle, 1)
            for index, row in enumerate(visible_roots):
                button = QPushButton(row.get('title', ''), self.root_widget)
                button.setObjectName('expandedRootButton')
                # Right-side shortcuts retain their compact height while the
                # Files / Browser workspace tabs grow to 38px.
                button.setMaximumHeight(30)
                button.setCheckable(True)
                button.setChecked(row.get('item_id') == self._wheel_root_id)
                button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                button.installEventFilter(self.launcher)
                button.installEventFilter(self)
                button.setIcon(header_icon('bookmark', self.launcher.color_theme)
                               if row.get('item_id') == right['item_id'] else self.launcher.row_icon(row))
                # The short ZIP label clips when the focus outline grows from
                # 1px to 2px and the checked button switches to a bold font.
                # Reserve a few extra pixels for ZIP only; other roots keep
                # their original natural widths.
                if row.get('title') == 'ZIP':
                    button.setMinimumWidth(button.sizeHint().width() + 10)
                hint = f'Ctrl+Shift+F{index+1}' if index < 12 else ''
                button.setToolTip((' / '.join(v for v in (row.get('description', ''), hint) if v)))
                button.clicked.connect(lambda checked=False, r=row, b=button: self.root_action(r, b))
                # Root shortcuts remain in memory/search/keyboard routes, but
                # their old second-layer button strip is no longer displayed.
                button.hide()
                self.root_buttons.append(button)
            # The green Files header is a UI label, not the editable title of
            # the System/Files JSON category. Studio renames must not leak here.
            self.left.label.setText('Files')
            self.shared_title.setText('Files')
            self.right.label.setText(right['title'])
            files_rows = self.browser_rows(left)
            self.left.fill(files_rows, self.launcher.row_icon)
            self.right.fill(expanded_bookmark_rows(right, self.launcher.children), self.launcher.row_icon)
            self.refresh_horizontal_bookmarks()
            # The first Files destination is the same authored logical root
            # that HOME selects in Files Exp (normally "My Work"). The legacy
            # first Files row is PC, which must NOT become an unrelated initial
            # List location or create a spurious PC -> My Work history step.
            if (not self._initial_files_location_committed
                    and not self.path and self._virtual_directory_node is None
                    and getattr(self.launcher, 'files_exp_embedded_mode', False)):
                pages = getattr(self.launcher, 'pages', ())
                authored = getattr(self.launcher, 'authored_items', ())
                runtime = (getattr(self.launcher, 'data', None) or {}).get('items', ())
                first_page = next((p for p in pages if p.get('enabled', True)
                                   and p.get('page_id') == 'work'), None)
                if first_page is None:
                    first_page = next((p for p in pages if p.get('enabled', True)
                                       and p.get('page_id') != 'system'), None)
                if first_page is not None:
                    initial_virtual = virtual_lookup_node(
                        pages, authored, first_page['page_id'], '', runtime)
                    if initial_virtual is not None:
                        self._virtual_directory_node = initial_virtual
                        self._initial_files_location_committed = True
            # Classic/legacy Files mode retains its existing initial folder.
            if not self.path and self._virtual_directory_node is None:
                initial = next((row for row in files_rows
                                if row.get('item_kind') in ('category', 'directory')), None)
                if initial:
                    self.path = [initial]
                    self._initial_files_location_committed = True
                    for index in range(self.left.tree.topLevelItemCount()):
                        item = self.left.tree.topLevelItem(index)
                        if item.data(0, Qt.ItemDataRole.UserRole).get('item_id') == initial.get('item_id'):
                            self.left.tree.setCurrentItem(item)
                            break
            # Data may have been reloaded; re-resolve every directory in the path.
            updated = []
            for old in self.path:
                if old.get('_address_synthetic'):
                    import os
                    actual = row_directory(old)
                    if not actual or not os.path.isdir(actual):
                        break
                    updated.append(directory_row(actual))
                    continue
                parent = updated[-1] if updated else left
                matching = next((r for r in self.browser_rows(parent)
                                 if r.get('item_id') == old.get('item_id')), None)
                if matching is None:
                    break
                updated.append(matching)
            self.path = updated
            self.refresh_middle()
            if getattr(self.launcher, 'files_exp_embedded_mode', False):
                self.reload_embedded_files_exp_roots(preserve_state=True)
        finally:
            self._refreshing = False

    def _save_middle_header_state(self, action='resize', logical=None):
        """Save only a deliberate column-resize/reorder gesture, not Qt geometry.

        The *stored* Name section width is independent of List viewport
        contraction caused by third-column maximize or window resizing.
        """
        if (self._middle_header_restoring or not self._middle_header_mouse_down):
            return
        if action == 'resize' and logical == 4:
            return  # stretch spacer's auto-resize never becomes a preference
        key = self._middle_header_layout_key
        if key and self._middle_header_baseline is not None:
            if self._middle_header_virtual:
                from folder_header_preferences import (capture_virtual_header_layout,
                                                       save_virtual_header_layout)
                layout = capture_virtual_header_layout(self.middle.tree.header())
                write = lambda: save_virtual_header_layout(self.launcher.settings,
                                                            key, layout)
            else:
                layout = capture_header_layout(self.middle.tree.header())
                write = lambda: save_header_layout(self.launcher.settings, key,
                                                   layout, self._middle_header_baseline)
            if layout != self._middle_header_last_saved_layout:
                write()
                self._middle_header_last_saved_layout = layout
                self.launcher.settings.sync()
        if action == 'resize' and logical == 0 and self._preview_maximized:
            # The List's maximized viewport derives from the same Name width.
            QTimer.singleShot(0, self._apply_third_column_maximized)

    def _finish_middle_header_user_gesture(self):
        """Capture the final value even when Qt emits resize on mouse release."""
        if self._middle_header_restoring:
            return
        self._middle_header_mouse_down = True
        try:
            self._save_middle_header_state('finish')
        finally:
            self._middle_header_mouse_down = False
        if self._preview_maximized:
            self._apply_third_column_maximized()

    def _restore_middle_header_for_directory(self, directory):
        """One filesystem ID lookup on navigation; no scan or timer polling."""
        if directory == self._middle_header_layout_directory:
            return
        key = header_layout_key(directory) if directory else None
        self._middle_header_layout_directory = directory
        self._middle_header_layout_key = key  # Resizes use this cached ID.
        baseline = self._middle_header_baseline
        if baseline is None:
            return
        chosen = load_header_layout(self.launcher.settings, key, baseline)
        self._middle_header_restoring = True
        try:
            apply_header_layout(self.middle.tree.header(), chosen)
            self._middle_header_last_saved_layout = capture_header_layout(
                self.middle.tree.header())
        finally:
            self._middle_header_restoring = False

    def _restore_middle_header_for_virtual(self, node):
        """Apply one JSON folder's own widths/order, keyed by its stable ID.

        Unlike physical folders, JSON categories have no filesystem inode.
        Do not let one virtual folder inherit the previous virtual folder's
        changed width when no specific preference exists for this identity.
        """
        from folder_header_preferences import (
            virtual_header_layout_key, load_virtual_header_layout,
            apply_virtual_header_layout, capture_virtual_header_layout)
        key = virtual_header_layout_key(node)
        location = ('virtual', str(node.get('page_id')), str(node.get('node_id')))
        if location == self._middle_header_layout_directory:
            return
        self._middle_header_layout_directory = location
        self._middle_header_layout_key = key
        chosen = load_virtual_header_layout(self.launcher.settings, key)
        self._middle_header_restoring = True
        try:
            apply_virtual_header_layout(self.middle.tree.header(), chosen)
            self._middle_header_last_saved_layout = capture_virtual_header_layout(
                self.middle.tree.header())
        finally:
            self._middle_header_restoring = False

    def _set_middle_columns_for_source(self, virtual):
        """Swap List headers/visible columns without touching saved Files layout.

        The physical header state, including user order/widths, is restored on
        return. A virtual-only resize must never overwrite the Files setting.
        """
        virtual = bool(virtual)
        self.middle.virtual_details_columns = virtual
        if virtual == self._middle_header_virtual:
            return
        tree = self.middle.tree
        header = tree.header()
        self._middle_header_restoring = True
        try:
            if virtual:
                self._physical_middle_header_state = header.saveState()
                tree.setHeaderLabels(list(LAUNCH_HEADERS))
                tree.setColumnHidden(3, True)
                # JSON explanations need space; keep a separate kind column.
                tree.setColumnWidth(1, 350)
                tree.setColumnWidth(2, 145)
            else:
                tree.setColumnHidden(3, False)
                tree.setHeaderLabels(list(FILES_HEADERS))
                saved = self._physical_middle_header_state
                if saved is not None:
                    header.restoreState(saved)
                header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
                self._physical_middle_header_state = None
            self._middle_header_virtual = virtual
            # Force the next folder's own desired layout to be restored after
            # the physical/virtual header labels and hidden columns change.
            self._middle_header_layout_directory = None
        finally:
            self._middle_header_restoring = False

    def _update_middle_header_sort(self):
        mode = self._middle_sort_mode
        column = (1 if mode.startswith(('date', 'description'))
                  else 2 if mode.startswith(('size', 'item_kind'))
                  else 3 if mode.startswith('type') else 0)
        set_list_sort(self.middle.tree.header(), column, mode.endswith('desc'))

    def _middle_header_clicked(self, logical_column):
        if getattr(self, '_main_search_active', False):
            if logical_column in (0, 1):
                self.launcher.sort_search_column(logical_column)
            return  # Use the same search result ordering as the classic List.
        if getattr(self, '_virtual_directory_node', None) is not None:
            from launch_item_sort import scope
            self.launcher.toggle_launch_sort(scope(self._virtual_directory_node), logical_column)
            return
        mode = sort_mode_for_header(logical_column, self._middle_sort_mode)
        if mode is not None:
            self.set_middle_sort(mode)

    def _launch_sort_header_context(self, point):
        if getattr(self, '_main_search_active', False):
            return
        from launch_item_sort import scope
        key = scope(getattr(self, '_virtual_directory_node', None))
        header = self.middle.tree.header()
        self.launcher.show_launch_sort_context(key, header.mapToGlobal(point), column='list')

    def _update_launch_sort_header(self):
        mode = self.launcher.launch_sort_mode(self._virtual_directory_node)
        header = self.middle.tree.header()
        column = 1 if (mode or '').startswith('description') else 2 if (mode or '').startswith('item_kind') else 0
        set_list_sort(header, column, (mode or '').endswith('desc'), visible=bool(mode))
        header.setToolTip('ソート中：右クリックで順序保存・解除' if mode else
                          '列見出しをクリックしてソート（登録順は変更しません）')

    def _refresh_sorted_launch_list(self):
        # Restore stable IDs, never titles (duplicate titles are legal).
        if getattr(self, '_main_search_active', False):
            return
        tree = self.middle.tree
        def identity(item):
            row = self.row_data(item) if item else None
            return ((row or {}).get('_launch_virtual_node') or {}).get('node_id')
        current = identity(tree.currentItem())
        selected = {identity(item) for item in tree.selectedItems()}
        scroll = tree.verticalScrollBar().value()
        horizontal = tree.horizontalScrollBar().value()
        self._fill_middle_from_current()
        tree.clearSelection()
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if identity(item) == current:
                tree.setCurrentItem(item)
            if identity(item) in selected:
                item.setSelected(True)
        tree.verticalScrollBar().setValue(scroll)
        tree.horizontalScrollBar().setValue(horizontal)

    def set_middle_sort(self, mode):
        if getattr(self, '_virtual_directory_node', None) is not None:
            return
        if mode not in SORT_LABELS:
            return
        self._middle_sort_mode = mode
        directory = self.current_directory()
        if directory:
            save_directory_sort(self.launcher.settings, directory, mode, SORT_LABELS)
            self._middle_sort_directory = directory
        self._update_middle_header_sort()
        self._fill_middle_from_current()

    def _dismiss_middle_search_history_on_outside_click(self, obj, event):
        """Restore outside-click dismissal for the non-grabbing Files List menu.

        Unlike a native Qt.Popup, the Tool-style history menu does not dismiss
        itself when another widget receives a mouse press.  This view already
        filters QApplication events, so observe the press without consuming it:
        the clicked file, button, or other control must still work normally.
        """
        menu = getattr(self, 'middle_search_history_menu', None)
        if menu is None or not menu.isVisible():
            return
        kind = event.type()
        if kind == QEvent.Type.ApplicationDeactivate:
            # Includes clicks on the desktop / a different application, which
            # are not delivered as widget mouse presses to this Qt process.
            menu.hide()
            return
        if kind != QEvent.Type.MouseButtonPress:
            return
        point = event.globalPosition().toPoint()
        button = self.middle_search_history_button
        if (button.isVisible() and
                button.rect().contains(button.mapFromGlobal(point))):
            # The clock button owns its existing click-to-toggle behavior.
            return
        if menu.frameGeometry().contains(point):
            return  # Let QMenu deliver this press to its QAction.
        for submenu in menu.findChildren(QMenu):
            if submenu.isVisible() and submenu.frameGeometry().contains(point):
                return  # Do not close while selecting a '履歴から削除' item.
        menu.hide()

    def focus_middle_search_history(self):
        """Focus the Files List keyword-history button (Tab/legacy behavior)."""
        if not self.isVisible() or self._workspace_mode != 'files':
            return False
        button = getattr(self, 'middle_search_history_button', None)
        # The global event filter can receive keys during QWidget.__init__.
        if button is None or getattr(self, 'middle_search_history_menu', None) is None:
            return False
        button.setFocus(Qt.FocusReason.ShortcutFocusReason)
        return True

    def show_middle_search_history(self):
        """Ctrl+H: open Files List search history and keep arrow selection.

        Do not toggle an already-open popup: pressing Ctrl+H again must not
        dismiss it or reset the currently highlighted saved keyword.
        """
        if not self.focus_middle_search_history():
            return False
        menu = self.middle_search_history_menu
        if not menu.isVisible():
            if self.favorite_popup.isVisible():
                self.hide_favorite_popup()
            self.toggle_middle_search_history_menu()
            if menu.isVisible():
                # Header commands (register/remove) are not selectable by the
                # keyword arrow-key cursor. First Down selects a saved word.
                menu.setActiveAction(None)
        return menu.isVisible()

    def show_directory_favorites(self):
        """Ctrl+G: open breadcrumb folder history with the tree key-ready."""
        if not self.isVisible() or self._workspace_mode != 'files':
            return False
        dropdown = getattr(self, 'favorite_dropdown', None)
        popup = getattr(self, 'favorite_popup', None)
        choices = getattr(self, 'favorite_choices', None)
        if dropdown is None or popup is None or choices is None:
            return False
        if not popup.isVisible():
            menu = getattr(self, 'middle_search_history_menu', None)
            if menu is not None and menu.isVisible():
                menu.hide()
            dropdown.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.toggle_directory_favorites()
        if popup.isVisible():
            # This is a WA_ShowWithoutActivating Qt.Tool, not an active popup.
            # Keep REAL keyboard focus on the Launcher-owned dropdown; the
            # application event filter forwards arrow/confirm keys to choices.
            # setFocus(choices) here can leave Windows with no key receiver.
            dropdown.setFocus(Qt.FocusReason.ShortcutFocusReason)
        return popup.isVisible()

    def handle_directory_favorites_key(self, obj, event):
        """Navigate the non-activating Ctrl+G history from the REAL key owner.

        The favorite tree belongs to a separate WA_ShowWithoutActivating Tool
        window. On Windows it may be visible without owning keyboard focus:
        Launcher/Remote (usually the breadcrumb dropdown) still receives the
        physical keys. Always route those keys to the visible history first,
        regardless of which of those owned widgets currently holds focus.
        """
        popup = getattr(self, 'favorite_popup', None)
        if (event.type() != QEvent.Type.KeyPress or popup is None
                or not popup.isVisible() or not self.isVisible()
                or getattr(self, '_workspace_mode', None) != 'files'
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.activeModalWidget() is not None
                or not self._launch_owns_keyboard_source(obj)):
            return False
        key = event.key()
        choices = self.favorite_choices
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            move_tree_selection(choices, -1 if key == Qt.Key.Key_Up else 1)
        elif key == Qt.Key.Key_Escape:
            self.hide_favorite_popup()
            self.focus_panel(self.middle)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Right):
            row = choices.currentItem()
            if row is not None:
                self.directory_favorite_clicked(row, 0)
        elif key == Qt.Key.Key_Delete:
            row = choices.currentItem()
            if row is not None:
                self.directory_favorite_clicked(row, 1)
        else:
            return False
        event.accept()
        return True

    def handle_middle_search_history_key(self, obj, event):
        """Keyboard adapter for the existing non-grabbing Files List menu.

        QMenu remains a Tool window, so the Windows pointer rod continues to
        click and wheel normally.  The button OR the menu may receive focus
        after popup() depending on the Windows window manager; both use the
        same explicit action cursor.  Only saved keywords enter this cursor:
        register/remove commands still work using the original mouse menu.
        """
        # This handler is reached by the *application-wide* event filter,
        # including while __init__ is still creating the history button.
        # Never read menu/actions until the complete control is available.
        if (event.type() != QEvent.Type.KeyPress or
                event.modifiers() != Qt.KeyboardModifier.NoModifier):
            return False
        button = getattr(self, 'middle_search_history_button', None)
        menu = getattr(self, 'middle_search_history_menu', None)
        editor = getattr(self, 'middle_search', None)
        if button is None or menu is None or obj not in (button, menu, editor):
            return False
        key = event.key()
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            if not menu.isVisible():
                if key == Qt.Key.Key_Down and obj in (button, editor):
                    self.toggle_middle_search_history_menu()
                    # Opening is NOT the first selection step, matching
                    # the main search's Down/Down behavior.
                    if menu.isVisible():
                        menu.setActiveAction(None)
                    event.accept()
                    return True
                return False
            actions = self._middle_search_history_keyword_actions
            if actions:
                current = menu.activeAction()
                if current not in actions:
                    action = actions[0 if key == Qt.Key.Key_Down else -1]
                else:
                    index = actions.index(current)
                    action = actions[(index + (1 if key == Qt.Key.Key_Down else -1)) % len(actions)]
                menu.setActiveAction(action)
            event.accept()
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not menu.isVisible():
                if obj is button:
                    self.toggle_middle_search_history_menu()
                    if menu.isVisible():
                        menu.setActiveAction(None)
                    event.accept()
                    return True
                return False
            action = menu.activeAction()
            if action in self._middle_search_history_keyword_actions:
                finish_selection(menu, action.trigger)
            # Enter with no keyword highlighted must not accidentally execute
            # the separate "register current keyword" menu command.
            event.accept()
            return True
        if key == Qt.Key.Key_Escape:
            if menu.isVisible():
                menu.hide()
                (editor if obj is editor else button).setFocus(
                    Qt.FocusReason.ShortcutFocusReason)
                event.accept()
                return True
            return False
        return False

    def toggle_middle_search_history_menu(self):
        """Toggle Files List keyword history without Qt's global popup grab.

        A real button press and an OS click from the Windows rod enter through
        the same signal.  The menu is positioned next to its original button;
        the original keyword and removal QAction handlers remain unchanged.
        """
        menu = self.middle_search_history_menu
        if menu.isVisible():
            menu.hide()
            return
        self.populate_middle_search_history_menu()
        button = self.middle_search_history_button
        size = menu.sizeHint()
        point = button.mapToGlobal(QPoint(0, button.height()))
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        if screen is not None:
            bounds = screen.availableGeometry()
            point.setX(max(bounds.left(), min(point.x(),
                          bounds.right() - size.width() + 1)))
            if point.y() + size.height() > bounds.bottom() + 1:
                point.setY(button.mapToGlobal(QPoint(0, -size.height())).y())
            point.setY(max(bounds.top(), min(point.y(),
                          bounds.bottom() - size.height() + 1)))
        menu.popup(point)

    def populate_middle_search_history_menu(self):
        """Refresh the left-side button's popup each time it is opened."""
        menu = self.middle_search_history_menu
        menu.clear()
        # Keep QAction identities: duplicate keyword titles / special menu
        # commands must never be mistaken for a selectable history row.
        self._middle_search_history_keyword_actions = []
        current = self.middle_search.text().strip()
        register = menu.addAction('＋  現在のキーワードを履歴に登録')
        register.setEnabled(bool(current))
        register.triggered.connect(self.register_middle_search_history)
        menu.addSeparator()
        if not self.files_list_search_history.keywords:
            placeholder = menu.addAction('（登録された検索履歴はありません）')
            placeholder.setEnabled(False)
        else:
            for keyword in self.files_list_search_history.keywords:
                action = menu.addAction(keyword)
                self._middle_search_history_keyword_actions.append(action)
                action.setToolTip(keyword)
                action.triggered.connect(
                    lambda checked=False, value=keyword: self.select_middle_search_history(value))
            menu.addSeparator()
            # The submenu must also avoid a native Qt.Popup grab.  Otherwise
            # the rod would stop working again on the 'remove history' branch.
            forget = _NonGrabbingHistoryMenu(menu)
            forget.setTitle('履歴から削除')
            menu.addMenu(forget)
            for keyword in self.files_list_search_history.keywords:
                action = forget.addAction(keyword)
                action.triggered.connect(
                    lambda checked=False, value=keyword: self.remove_middle_search_history(value))

    def register_middle_search_history(self, *_):
        try:
            self.files_list_search_history.remember(self.middle_search.text())
        except OSError as exc:
            self.middle_search_history_button.setToolTip('検索履歴を保存できません: ' + str(exc))

    def select_middle_search_history(self, keyword):
        # Existing textChanged -> apply_middle_filter keeps AND/OR semantics.
        self.middle_search.setText(keyword)
        self.middle_search.setFocus(Qt.FocusReason.MouseFocusReason)

    def remove_middle_search_history(self, keyword):
        try:
            self.files_list_search_history.remove(keyword)
        except OSError as exc:
            self.middle_search_history_button.setToolTip('検索履歴を削除できません: ' + str(exc))

    def apply_middle_filter(self, *_):
        # Keep the local search separate from Launcher-global search.
        self._fill_middle_from_current()

    def _position_middle_empty_label(self):
        label = getattr(self, 'middle_empty_label', None)
        if label is None:
            return
        viewport = self.middle.tree.viewport()
        # Explorer-like guidance in the second visible row, not screen centre.
        height = 28
        label.setGeometry(0, min(28, max(0, viewport.height() - height)),
                          viewport.width(), height)

    def _position_middle_parent_return_hint(self):
        label = getattr(self, 'middle_parent_return_hint', None)
        if label is None:
            return
        viewport = self.middle.tree.viewport()
        count = self.middle.tree.topLevelItemCount()
        if viewport.width() <= 0 or viewport.height() <= 0:
            label.hide()
            return
        if count > 0:
            last = self.middle.tree.topLevelItem(count - 1)
            rect = self.middle.tree.visualItemRect(last)
            content_bottom = max(0, rect.bottom() + 1)
        else:
            content_bottom = 0
        blank_top = min(viewport.height(), content_bottom + 10)
        blank_height = viewport.height() - blank_top
        hint_height = 24
        if blank_height < hint_height + 8:
            label.hide()
            return
        y = blank_top + max(0, (blank_height - hint_height) // 2)
        label.setGeometry(0, y, viewport.width(), hint_height)
        label.show()
        label.raise_()

    def _update_middle_empty_label(self):
        label = getattr(self, 'middle_empty_label', None)
        if label is None:
            return
        directory = self.current_directory()
        is_search = getattr(self, '_main_search_active', False)
        empty = ((is_search or bool(directory) and os.path.isdir(directory)
                  or getattr(self, '_virtual_directory_node', None) is not None)
                 and self.middle.tree.topLevelItemCount() == 0)
        if empty:
            label.setText('一致する検索結果がありません。' if is_search else
                          '一致する項目はありません。' if self.middle_search.text().strip()
                          else 'このフォルダーは空です。')
            self._position_middle_empty_label()
            label.show()
            label.raise_()
        else:
            label.hide()
        self._position_middle_parent_return_hint()

    def _remember_main_search_cursor(self):
        """Cursor/scroll update the search stop, never add a new stop."""
        if not getattr(self, '_main_search_active', False):
            return
        tree = self.middle.tree
        item = tree.currentItem()
        row = self.row_data(item) or {}
        self.directory_history.record_search(
            self._main_search_query,
            current_item_id=row.get('item_id') or row.get('choice_id'),
            scroll=tree.verticalScrollBar().value())

    def _restore_main_search_cursor(self, entry):
        if not getattr(self, '_main_search_active', False):
            return
        tree = self.middle.tree
        target = entry.get('current_item_id')
        if target:
            for index in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(index)
                row = self.row_data(item) or {}
                if (row.get('item_id') or row.get('choice_id')) == target:
                    tree.setCurrentItem(item)
                    break
        tree.verticalScrollBar().setValue(max(0, int(entry.get('scroll') or 0)))

    def show_global_search_results(self, pairs, query):
        """Show global search inside the *existing* Files List, not another grid.

        The underlying physical/JSON folder remains unchanged. Breadcrumb is
        a Search Location; only an explicit folder open commits navigation.
        """
        query = str(query).strip()
        if not query:
            return self.leave_global_search_results()
        previous = getattr(self, '_main_search_query', '')
        self._main_search_active = True
        self._main_search_query = query
        self._main_search_pairs = list(pairs)
        self._search_data_ref = self.launcher.data
        if previous != query:
            blocked = self.middle_search.blockSignals(True)
            try:
                self.middle_search.clear()
            finally:
                self.middle_search.blockSignals(blocked)
        self.middle_search.setPlaceholderText('検索結果を絞り込む (AND / OR)')
        self._set_middle_columns_for_source(True)
        self.middle.search_details_columns = True
        self.middle.tree.setHeaderLabels(['タイトル', '説明・場所', '項目の種類', '', ''])
        column = getattr(self.launcher, 'result_sort_column', -1)
        set_list_sort(self.middle.tree.header(), column,
                      getattr(self.launcher, 'result_sort_desc', False),
                      visible=column in (0, 1))
        self.middle.label.setText('検索結果')
        self.middle.back.setEnabled(False)
        self.address_bar.set_logical_directory(search_breadcrumb(query))
        self.favorite_save.setEnabled(False)  # No common parent to bookmark.
        self._sync_breadcrumb_directory_watch()
        self._fill_main_search_rows()
        if not self._restoring_directory_history:
            self._remember_main_search_cursor()
        self.launcher._nav_update_buttons()
        return True

    def _fill_main_search_rows(self):
        """Reuse ExpandedPanel.fill, its selection and the regular action menu."""
        from search_matching import matches_search_text
        rows = search_list_rows(getattr(self, '_main_search_pairs', ()))
        expression = self.middle_search.text().strip()
        if expression:
            rows = [row for row in rows if matches_search_text(
                ' '.join((str(row.get('title', '')),
                          str(row.get('_search_description', '')))), expression)]
        # Projection: display provenance is not authority. Only JSON rows
        # with a page/item identity get a virtual action reference; paths are
        # preserved for actual filesystem entries from SQLite search.
        for row in rows:
            if row.get('_search_selection_owner'):
                continue
            if row.get('_indexed_file') or row.get('_browse_file') or row.get('_file'):
                continue
            page_id, item_id = row.get('page_id'), row.get('item_id')
            if not page_id or not item_id:
                continue
            catalog = ('browser_bookmarks' if row.get('_browser_bookmark') else
                       'installed_apps' if row.get('_installed_app') else None)
            row['_launch_virtual_node'] = {
                'source': 'runtime' if catalog else 'launch_json',
                'node_id': f'item:{page_id}:{item_id}',
                'page_id': page_id, 'item_id': item_id,
                'kind': ('category' if row.get('item_kind') in
                         ('directory', 'category') else 'file'),
                'runtime_catalog': catalog, 'row': dict(row),
            }
        tree = self.middle.tree
        before = tree.blockSignals(True)
        try:
            self.middle.fill(rows, self.launcher.row_icon)
        finally:
            tree.blockSignals(before)
        self._queue_middle_selection_repair()
        self._update_middle_empty_label()
        update_count = getattr(self.launcher, 'update_files_item_count', None)
        if callable(update_count):
            update_count(tree.topLevelItemCount())

    def leave_global_search_results(self):
        """Leave search presentation only; keep the last real folder intact."""
        if not getattr(self, '_main_search_active', False):
            return False
        self._main_search_active = False
        self._main_search_query = ''
        self._main_search_pairs = []
        self.middle.search_details_columns = False
        self.middle.tree.setHeaderLabels(list(LAUNCH_HEADERS))
        self.middle_search.setPlaceholderText('このフォルダーを検索 (AND / OR)')
        # refresh_middle will restore physical/JSON columns and breadcrumb.
        return True

    def search_folder_navigation_options(self, directory, panel=None):
        """Resolve a search result's Exp ancestry without altering Exp/crumbs.

        Search is a Location, NOT a directory/root. Reuse actual authored Exp
        roots and virtual JSON mounts as the operation context. Until an
        explicit navigation commits, nothing about Files Exp or breadcrumb
        should change. This is also used by the search -> Keyboard EX path.
        """
        from search_exp_origin import search_exp_origin_from_panel
        if panel is None:
            getter = getattr(self.launcher, '_current_remote_files_exp', None)
            panel = getter() if callable(getter) else None
            if panel is None or not getattr(panel, 'model', None) or not panel.model.rowCount():
                panel = getattr(self, 'embedded_files_exp', None)
        return search_exp_origin_from_panel(
            directory, panel, self.launcher.expander().expand,
            Qt.ItemDataRole.UserRole + 1)

    def open_main_search_folder(self, row):
        """Search row -> real folder Location; never manufacture a parent.

        Resolve the destination BEFORE clearing search so an invalid result
        cannot destroy the search/list state. Both normal and search views
        share show_virtual_launch_directory/go_to_directory afterwards.
        """
        if not isinstance(row, dict) or not row.get('_main_search_result'):
            return False
        if row.get('item_kind') not in ('directory', 'category'):
            return False
        node = None
        path = row.get('_file') if row.get('item_kind') == 'directory' else None
        if not path and row.get('page_id') and row.get('item_id'):
            node = virtual_lookup_node(self.launcher.pages,
                self.launcher.authored_items, row['page_id'], row['item_id'],
                (self.launcher.data or {}).get('items', ()))
            if node is None:
                return False
        if not node and not (path and os.path.isdir(str(path))):
            return False
        self._remember_main_search_cursor()
        self._suspend_folder_location_record = True
        try:
            self.launcher.search.clear()  # Restore ordinary Files List mode.
        finally:
            self._suspend_folder_location_record = False
        if node is not None:
            return self.show_virtual_launch_directory(node)
        resolve_origin = getattr(self, 'search_folder_navigation_options', None)
        origin = (resolve_origin(str(path)) if callable(resolve_origin)
                  else {'absolute_location': True})
        return self.go_to_directory(str(path), **origin)

    def _main_search_choice_changed(self, item, column):
        """Checking a Mail result enters the unchanged classic F12 picker."""
        if column != 0 or not getattr(self, '_main_search_active', False):
            return
        row = self.row_data(item) or {}
        if (row.get('_search_selection_owner') and
                item.checkState(0) == Qt.CheckState.Checked):
            QTimer.singleShot(0, lambda r=row: self.launcher.activate(r))

    def _fill_middle_from_current(self):
        if getattr(self, '_main_search_active', False):
            self._fill_main_search_rows()
            return
        virtual = getattr(self, '_virtual_directory_node', None)
        self._set_middle_columns_for_source(virtual is not None)
        if virtual is not None:
            # Both Exp and List project the same complete sibling order.
            projected = dict(virtual, children=self.launcher.launch_sort_children(virtual))
            rows = virtual_list_rows(projected)
            source_order = {row['_launch_virtual_node']['node_id']: i
                            for i, row in enumerate(rows)}
            self._update_launch_sort_header()
            rows = filter_sort_folder_rows(
                rows, self.middle_search.text(), self._middle_sort_mode)
            rows.sort(key=lambda r: source_order[
                r['_launch_virtual_node']['node_id']])
            self.middle.fill(rows, self.launcher.row_icon)
            self._queue_middle_selection_repair()
            self._update_middle_empty_label()
            update_count = getattr(self.launcher, 'update_files_item_count', None)
            if callable(update_count):
                update_count(self.middle.tree.topLevelItemCount())
            return
        current = self.path[-1] if self.path else None
        if current is None:
            self.middle.tree.clear()
            self._update_middle_empty_label()
            update_count = getattr(self.launcher, 'update_files_item_count', None)
            if callable(update_count):
                update_count(0)
            return
        # Re-rendering while editing can destroy the QLineEdit and discard an
        # unfinished filesystem rename. Never do that.
        if self.middle.tree.state() == QAbstractItemView.State.EditingState:
            return
        try:
            rows = self.browser_rows(current)
        except (OSError, ValueError, PermissionError) as exc:
            rows = []
            self.middle.label.setToolTip(str(exc))
        rows = filter_sort_folder_rows(
            rows, self.middle_search.text(), self._middle_sort_mode,
            type_label=self.middle.file_type_label)
        tree = self.middle.tree
        # Sorting/filtering re-creates Qt items. Preserve all still-visible
        # selected paths (not just the current item), including Ctrl+click.
        selected_keys = {row_key(self.row_data(item))
                         for item in tree.selectedItems()
                         if row_key(self.row_data(item))}
        self.middle.fill(rows, self.launcher.row_icon)
        if selected_keys:
            restored = []
            for index in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(index)
                if row_key(self.row_data(item)) in selected_keys:
                    restored.append(item)
            if restored:
                tree.clearSelection()
                for item in restored:
                    item.setSelected(True)
        self._queue_middle_selection_repair()
        self._update_middle_empty_label()
        update_count = getattr(self.launcher, 'update_files_item_count', None)
        if callable(update_count):
            update_count(tree.topLevelItemCount())

    def _virtual_breadcrumb_segments(self, node):
        """The visible Launch path is made of clickable JSON identities."""
        labels = tuple(node.get('breadcrumbs') or (node['title'],))
        lineage = tuple(node.get('lineage') or (node['node_id'],))
        page_id = str(node['page_id'])
        result = []
        for title, node_id in zip(labels, lineage):
            item_id = (node_id[len('item:' + page_id + ':'):]
                       if node_id.startswith('item:' + page_id + ':') else '')
            result.append((title, ('virtual', page_id, item_id)))
        return result

    def _registered_root_from_row(self, row):
        """An authored Files shortcut is a *logical* root, not drive ancestry.

        Unlike an OS path inferred from the selected file, its title belongs to
        the user's Launch configuration. Identity and label must survive List
        traversal, Back and Up even if the filesystem is nested many levels.
        """
        if not isinstance(row, dict) or row.get('item_kind') != 'directory':
            return None
        raw = row.get('launch_browse_target')
        if not isinstance(raw, str) or not raw.strip():
            return None
        root = self.launcher.expander().expand(raw)
        if not root:
            return None
        return {'root_path': root,
                'title': str(row.get('title') or root),
                'root_id': str(row.get('item_id') or root)}

    def _physical_breadcrumb_segments(self, path):
        """Physical descendants attach below their Launch mounting point."""
        import ntpath
        from directory_entry_origin import within_entry
        origin = getattr(self, '_filesystem_entry_origin', None)
        if origin and within_entry(path, origin['entry_path']):
            result = self._virtual_breadcrumb_segments(origin['node'])
            root = origin['entry_path']
        else:
            registered = getattr(self, '_registered_root_origin', None)
            if registered and within_entry(path, registered['root_path']):
                root = registered['root_path']
                result = [(registered['title'], ('physical', root))]
            else:
                root = getattr(self, '_direct_entry_root', None)
                if not root or not within_entry(path, root):
                    return None
                result = [(ntpath.basename(root.rstrip('\\')) or root,
                           ('physical', root))]
        relative = ntpath.relpath(path, root)
        current = root
        if relative != '.':
            for name in relative.split('\\'):
                current = ntpath.join(current, name)
                result.append((name, ('physical', current)))
        return result

    def navigate_logical_crumb(self, target):
        """One navigation contract for JSON crumbs and mounted descendants."""
        if not isinstance(target, tuple) or not target:
            return False
        if target[0] == 'search':
            self.launcher.focus_search(select=False)
            return True  # A search Location has no parent directory.
        if target[0] == 'physical' and len(target) == 2:
            return self.go_to_directory(target[1])
        if target[0] == 'virtual' and len(target) == 3:
            node = virtual_lookup_node(self.launcher.pages,
                self.launcher.authored_items, target[1], target[2],
                (self.launcher.data or {}).get('items', ()))
            return self.show_virtual_launch_directory(node) if node else False
        return False

    def _record_directory_location(self):
        if (self._restoring_directory_history or
                getattr(self, '_suspend_folder_location_record', False) or
                (getattr(self, '_main_search_active', False) and
                 self.launcher.search.text().strip())):
            return
        root = self.left.tree.currentItem()
        row = self.row_data(root) if root is not None else None
        self.directory_history.record(
            self.current_directory(), self.path,
            # A JSON Page is not a child of the last selected legacy Files
            # root. Do not remember an unrelated PC/My Work row as its parent.
            row.get('item_id') if row and self._virtual_directory_node is None else None,
            virtual_node=getattr(self, '_virtual_directory_node', None),
            entry_origin=getattr(self, '_filesystem_entry_origin', None),
            direct_root=getattr(self, '_direct_entry_root', None),
            registered_root=getattr(self, '_registered_root_origin', None))

    def _sync_file_list_directory_watch(self):
        """Follow the physical List folder; never watch virtual JSON folders."""
        watcher = self._file_list_directory_watcher
        folder = (self.current_directory()
                  if self._workspace_mode == 'files'
                  and getattr(self, '_virtual_directory_node', None) is None else None)
        target = (os.path.normcase(os.path.abspath(os.fspath(folder)))
                  if folder and os.path.isdir(folder) else '')
        old = self._file_list_watched_directory
        if old != target:
            self._file_list_refresh_timer.stop()
            self._file_list_refresh_pending_path = ''
            if old:
                watcher.removePath(old)
            self._file_list_watched_directory = target
        # Windows may discard a watch when its folder is moved/deleted.
        if target and target not in watcher.directories():
            watcher.addPath(target)

    def _sync_breadcrumb_directory_watch(self):
        """Watch only the physical ancestor labels currently on the Files bar.

        No polling, no JSON virtual-folder watching, no implicit navigation.
        """
        bar = getattr(self, 'address_bar', None)
        segments = (getattr(bar, '_segments', ()) if bar is not None else ())
        desired = set(breadcrumb_parent_watches(segments)) if (
            self._workspace_mode == 'files' and
            getattr(self, '_virtual_directory_node', None) is None) else set()
        watcher = self._breadcrumb_directory_watcher
        existing = set(watcher.directories())
        for path in existing - desired:
            watcher.removePath(path)
        for path in desired - existing:
            watcher.addPath(path)
        self._breadcrumb_watched_directories = desired
        self._breadcrumb_pending_directories.intersection_update(desired)
        # Keep known file IDs until the pending notification was processed:
        # after an Explorer rename the old crumb no longer exists on disk.
        known = self._breadcrumb_directory_identities
        tracked = set(physical_crumb_paths(segments))
        for path in list(known):
            if path not in tracked:
                del known[path]
        for path in tracked:
            identity = stat_directory_identity(path)
            if identity is not None:
                known[path] = identity

    def _queue_breadcrumb_auto_refresh(self, directory):
        directory = normalized_watch_path(directory)
        if directory not in self._breadcrumb_watched_directories:
            return
        self._breadcrumb_pending_directories.add(directory)
        self._breadcrumb_refresh_timer.start()

    def _flush_breadcrumb_auto_refresh(self):
        pending = self._breadcrumb_pending_directories
        if not pending:
            return
        if self._workspace_mode != 'files' or self._virtual_directory_node is not None:
            pending.clear()
            return
        if not self.isVisible():
            return  # Re-check when the Files workspace is shown again.
        tree = self.middle.tree
        if (tree.state() in (QAbstractItemView.State.EditingState,
                             QAbstractItemView.State.DraggingState)
                or getattr(self, '_inline_rename_active', False)
                or getattr(self.launcher, '_filesystem_dialog_depth', 0) > 0
                or self._refreshing):
            self._breadcrumb_refresh_timer.start()
            return
        pending.clear()
        directory = self.current_directory()
        if directory and not os.path.isdir(directory):
            # Rebase *only* a same-parent rename of a known physical crumb.
            # A registered/JSON root is an authored link: it must not be
            # silently rewritten by the auto-refresh feature.
            moved = relocated_crumb_directory(
                directory, self.address_bar._segments,
                self._breadcrumb_directory_identities)
            if moved:
                old_path, new_path = moved
                anchors = (getattr(self, '_direct_entry_root', None),
                           (getattr(self, '_registered_root_origin', None) or {}).get('root_path'),
                           (getattr(self, '_filesystem_entry_origin', None) or {}).get('entry_path'))
                if all(normalized_watch_path(a) != old_path for a in anchors if a):
                    self._follow_visible_crumb_rename(new_path)
                    return
        # Files List and breadcrumb still show their previous path if an
        # authored root was removed/moved; never navigate to a guess.
        if directory and os.path.isdir(directory):
            segments = self._physical_breadcrumb_segments(directory)
            if segments is not None:
                self.address_bar.set_logical_directory(
                    segments, physical_path=directory)
            else:
                self.address_bar.set_directory(directory)
        self._sync_breadcrumb_directory_watch()  # Re-arm discarded OS watches.

    def _follow_visible_crumb_rename(self, new_path):
        """Follow a verified same-parent rename without a history entry.

        Keep the selected file *name* and list scroll if the same physical
        folder has merely acquired a new absolute path in Explorer.
        """
        tree = self.middle.tree
        chosen = tree.currentItem()
        row = self.row_data(chosen) if chosen is not None else None
        current_name = row.get('title') if row else None
        selected_names = {self.row_data(i).get('title') for i in tree.selectedItems()
                          if self.row_data(i)}
        scroll = tree.verticalScrollBar().value()
        previous = self._restoring_directory_history
        self._restoring_directory_history = True
        try:
            if not self.go_to_directory(new_path, preserve_remote_popup=True):
                return False
            recovered = None
            for pos in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(pos)
                item_data = self.row_data(item) or {}
                if item_data.get('title') == current_name:
                    recovered = item
                if item_data.get('title') in selected_names:
                    item.setSelected(True)
            if recovered is not None:
                tree.setCurrentItem(recovered)
            tree.verticalScrollBar().setValue(scroll)
            return True
        finally:
            self._restoring_directory_history = previous
            self._sync_breadcrumb_directory_watch()

    def _queue_file_list_auto_refresh(self, directory):
        """Coalesce Explorer renames/copies into one non-navigating refresh."""
        normalized = os.path.normcase(os.path.abspath(os.fspath(directory)))
        if normalized != self._file_list_watched_directory:
            return  # Late notification for the folder we just left.
        self._file_list_refresh_pending_path = normalized
        self._file_list_refresh_timer.start()

    def _flush_file_list_auto_refresh(self):
        pending = self._file_list_refresh_pending_path
        if not pending or pending != self._file_list_watched_directory:
            return
        current = self.current_directory()
        if (self._workspace_mode != 'files'
                or getattr(self, '_virtual_directory_node', None) is not None
                or not current or os.path.normcase(os.path.abspath(current)) != pending):
            self._file_list_refresh_pending_path = ''
            return
        if not self.isVisible():
            # The next visible refresh/navigation will load the latest contents.
            return
        tree = self.middle.tree
        if (tree.state() in (QAbstractItemView.State.EditingState,
                             QAbstractItemView.State.DraggingState)
                or getattr(self.launcher, '_filesystem_dialog_depth', 0) > 0
                or getattr(self, '_refreshing', False)):
            self._file_list_refresh_timer.start()  # Never replace an inline editor.
            return
        self._file_list_refresh_pending_path = ''
        previous = getattr(self, '_in_place_files_refresh', False)
        self._in_place_files_refresh = True
        try:
            self.refresh_current_directory()  # F5 logic: preserve selection/scroll.
        finally:
            self._in_place_files_refresh = previous
            self._sync_file_list_directory_watch()

    def refresh_middle(self, *, presentation_only=False):
        """Redraw List; Search -> Folder view reset is NOT Exp navigation.

        presentation_only preserves the Exp selection and navigation history:
        clicking an Exp row must not lose its live QModelIndex to a stale
        breadcrumb realignment while search presentation is removed.
        """
        if (getattr(self, '_main_search_active', False) and
                self.launcher.search.text().strip()):
            self.show_global_search_results(
                getattr(self, '_main_search_pairs', ()),
                self.launcher.search.text().strip())
            return
        self._sync_file_list_directory_watch()
        self._middle_back_hold.reset()
        self._middle_back_warp_pending = None
        virtual = getattr(self, '_virtual_directory_node', None)
        self._set_middle_columns_for_source(virtual is not None)
        if virtual is not None:
            # This is a *display* breadcrumb, not an editable OS pathname.
            self.middle.label.setText(virtual['title'])
            self.address_bar.set_logical_directory(
                self._virtual_breadcrumb_segments(virtual))
            self._restore_middle_header_for_virtual(virtual)
            self.middle.back.setEnabled(True)
            location = virtual['node_id']
            if location != self._middle_query_directory:
                self._middle_query_directory = location
                blocked = self.middle_search.blockSignals(True)
                try:
                    self.middle_search.clear()
                finally:
                    self.middle_search.blockSignals(blocked)
                self._middle_sort_mode = DEFAULT_SORT
                self._middle_sort_directory = location
                self._update_middle_header_sort()
            self._sync_breadcrumb_directory_watch()
            self._fill_middle_from_current()
            self.update_directory_favorite_button()
            if not presentation_only:
                self._record_directory_location()
            self.launcher._nav_update_buttons()
            return
        header_getter = getattr(self.middle.tree, 'header', None)
        if callable(header_getter):
            header_getter().setSortIndicatorShown(True)
            header_getter().setToolTip('')
        current = self.path[-1] if self.path else None
        self.middle.label.setText(current['title'] if current else 'フォルダーを選択')
        physical = row_directory(current, self.launcher.expander().expand)
        logical_crumbs = (self._physical_breadcrumb_segments(physical)
                          if physical else None)
        if logical_crumbs is not None:
            self.address_bar.set_logical_directory(
                logical_crumbs, physical_path=physical)
        else:
            self.address_bar.set_directory(physical,
                current['title'] if current else '')
        self._sync_breadcrumb_directory_watch()
        self.middle.back.setEnabled(bool(self.path))
        # Search is scoped to ONE displayed directory. A folder transition
        # must not unexpectedly leave the new folder blank due to old filters.
        folder = self.current_directory()
        self._restore_middle_header_for_directory(folder)
        if folder != self._middle_sort_directory:
            self._middle_sort_directory = folder
            self._middle_sort_mode = load_directory_sort(
                self.launcher.settings, folder, SORT_LABELS)
        self._update_middle_header_sort()
        if folder != self._middle_query_directory:
            self._middle_query_directory = folder
            previous = self.middle_search.blockSignals(True)
            try:
                self.middle_search.clear()
            finally:
                self.middle_search.blockSignals(previous)
        if current:
            self._fill_middle_from_current()
        else:
            self.middle.tree.clear()
            self._update_middle_empty_label()
        self.update_directory_favorite_button()
        # Record only completed folder transitions, regardless of origin:
        # Files first column, folder contents, breadcrumbs, favorites, Up.
        # The history model deduplicates F5/re-render of the same destination.
        if not presentation_only:
            self._record_directory_location()
        self.launcher._nav_update_buttons()
        changed = getattr(self.launcher, 'on_files_directory_changed', None)
        if (not presentation_only and callable(changed)
                and not getattr(self, '_in_place_files_refresh', False)):
            changed(self.current_directory())

    def _restore_directory_history(self, entry):
        if entry is None:
            return False
        self._restoring_directory_history = True
        try:
            if entry.get('kind') == 'search':
                # A search is a destination in time, never a pseudo-folder.
                self.launcher.search.setText(entry['query'])
                self.launcher.render()
                self._restore_main_search_cursor(entry)
                self.focus_panel(self.middle)
                return True
            editor = getattr(self.launcher, 'search', None)
            if editor is not None and editor.text().strip():
                editor.clear()  # Restore folder VIEW first.
            self.path = list(entry['rows'])
            self._virtual_directory_node = entry.get('virtual_node')
            self._filesystem_entry_origin = entry.get('entry_origin')
            self._direct_entry_root = entry.get('direct_root')
            self._registered_root_origin = entry.get('registered_root')
            if entry['root_id'] is not None:
                for index in range(self.left.tree.topLevelItemCount()):
                    candidate = self.left.tree.topLevelItem(index)
                    row = self.row_data(candidate)
                    if row and row.get('item_id') == entry['root_id']:
                        self.left.tree.setCurrentItem(candidate)
                        break
            self.refresh_middle()
            # Every history entry restores its own logical Exp identity.
            # Merely restoring the old first-column row is insufficient:
            # e.g. PC List + My Work Exp is an inconsistent pair.
            self.align_files_exp_with_location(
                expand=getattr(self.launcher, 'exp_auto_expand', False))
            self.focus_panel(self.middle)
        finally:
            self._restoring_directory_history = False
            self.launcher._nav_update_buttons()
        return True

    def history_back(self):
        if getattr(self, '_main_search_active', False):
            self._remember_main_search_cursor()
        return self._restore_directory_history(self.directory_history.back())

    def history_forward(self):
        if getattr(self, '_main_search_active', False):
            self._remember_main_search_cursor()
        return self._restore_directory_history(self.directory_history.forward())

    def update_directory_favorite_button(self):
        target = self.current_directory()
        import ntpath
        registered = bool(target and any(ntpath.normcase(p) == ntpath.normcase(target)
                        for p in self.folder_favorites.paths))
        self.favorite_save.setText('🩶' if registered else '💛')
        self.favorite_save.setToolTip('お気に入り登録済み' if registered else '今のフォルダーをお気に入りに登録')
        self.favorite_save.setEnabled(bool(target))
        # Keep the breadcrumb in the keyboard Tab ring even with 0 saved
        # folders. Down then safely does nothing until history is registered.
        self.favorite_dropdown.setEnabled(True)
        self.favorite_dropdown.setToolTip(
            f'お気に入りフォルダーを選択（{len(self.folder_favorites.paths)}件）')

    def register_directory_favorite(self):
        target = self.current_directory()
        if not target:
            return
        try:
            self.folder_favorites.add(target)
        except OSError:
            self.launcher.error('お気に入りの保存に失敗しました')
            return
        self.update_directory_favorite_button()
        if self.favorite_popup.isVisible():
            self.populate_directory_favorites(target)

    def populate_directory_favorites(self, selected=None):
        self.favorite_choices.blockSignals(True)
        self.favorite_choices.clear()
        for path in self.folder_favorites.paths:
            row = QTreeWidgetItem([path, '×'])
            row.setIcon(0, self.launcher.file_icons.icon(QFileIconProvider.IconType.Folder))
            row.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
            row.setToolTip(0, path + '  — クリックでLaunch内のフォルダーへ移動／ドラッグで並び替え')
            row.setToolTip(1, 'お気に入りを削除（実フォルダーは削除されません）')
            self.favorite_choices.addTopLevelItem(row)
            if path == selected:
                self.favorite_choices.setCurrentItem(row)
        if self.favorite_choices.topLevelItemCount() and self.favorite_choices.currentItem() is None:
            self.favorite_choices.setCurrentItem(self.favorite_choices.topLevelItem(0))
        self.favorite_choices.blockSignals(False)
        if self.favorite_popup.isVisible():
            self.position_directory_favorites()

    def position_directory_favorites(self):
        # 1.5-column mode: both history overlays begin at Files List's left
        # edge, keeping the separate Remote fully reachable beneath them.
        anchor = self.address_bar.mapTo(self.launcher, QPoint(0, self.address_bar.height() + 4))
        width = min(self.address_bar.width(), max(1, self.launcher.width() - 12))
        x = anchor.x()
        if (getattr(self.launcher, 'remote_15_mode', False)
                and self._workspace_mode == 'files'):
            title = getattr(self, 'files_list_title_box', None)
            if title is not None and title.isVisible():
                x = title.mapTo(self.launcher, QPoint(0, 0)).x()
        width = min(width, max(1, self.launcher.width() - x - 12))
        x = max(6, min(x, self.launcher.width() - width - 6))
        y = anchor.y()
        footer_top = self.launcher.footer.mapTo(self.launcher, QPoint(0, 0)).y()
        available = popup_available_height(self.launcher.height(), y, footer_top)
        rows = (self.favorite_choices.topLevelItem(i)
                for i in range(self.favorite_choices.topLevelItemCount()))
        # 30px CSS row + padding; frame margins and a little space below the
        # final row. Only scroll when the popup reaches the launcher footer.
        height = popup_tree_height(self.favorite_choices, rows,
                                   minimum_row_height=34, chrome_height=16,
                                   available_height=available)
        # QFrame is now a native window; convert the old Launcher-relative
        # anchor to desktop coordinates without changing the visual location.
        origin = self.launcher.mapToGlobal(QPoint(x, y))
        self.favorite_popup.setGeometry(origin.x(), origin.y(), width, height)

    def wheel_directory_favorite_history(self, obj, event):
        """Browse favorite popup rows, or preview a path inside the address edit.

        Browsing must NEVER change folders. Click a popup item or press Enter
        in the address editor to navigate; Escape abandons a preview.
        """
        if (event.modifiers() != Qt.KeyboardModifier.NoModifier or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return False
        choices = self.favorite_choices
        bar = self.address_bar
        in_address = (obj is bar or obj is bar.editor or obj is bar.surface or
                      (isinstance(obj, QWidget) and
                       bar.isAncestorOf(obj) and obj not in (
                           self.favorite_save, self.favorite_dropdown,
                           self.directory_apply)))
        in_popup = (self.favorite_popup.isVisible() and
                    (obj in (choices, choices.viewport()) or in_address))
        if not in_popup and not in_address:
            return False
        if in_popup:
            pending, steps = wheel_steps(self._favorite_popup_wheel_delta,
                                         event.angleDelta().y(), event.pixelDelta().y())
            self._favorite_popup_wheel_delta = pending
            if not steps:
                return True
            count = choices.topLevelItemCount()
            if not count:
                return True
            index = history_target_index(choices.indexOfTopLevelItem(choices.currentItem()),
                                         count, steps)
            target = choices.topLevelItem(index)
            choices.setCurrentItem(target)
            choices.scrollToItem(target, QAbstractItemView.ScrollHint.EnsureVisible)
            origin = QCursor.pos()
            self._favorite_popup_warp_generation += 1
            generation = self._favorite_popup_warp_generation
            QTimer.singleShot(0, lambda: (
                warp_to_history_row(choices, target, origin, QCursor)
                if (getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True) and
                    generation == self._favorite_popup_warp_generation) else None))
            return True
        if self.favorite_popup.isVisible():
            # An open list owns its own wheel; clicking its choices navigates.
            return False
        paths = self.folder_favorites.paths
        if not paths:
            return False
        pending, steps = wheel_steps(self._favorite_path_wheel_delta,
                                     event.angleDelta().y(), event.pixelDelta().y())
        self._favorite_path_wheel_delta = pending
        if not steps:
            return True
        # Preview one favorite path per notch without activating it.
        return self.preview_directory_favorite_steps(steps)

    def preview_directory_favorite_steps(self, steps):
        """Preview saved paths without navigation; used by native and Remote wheels."""
        paths = self.folder_favorites.paths
        if not paths or not steps:
            return False
        bar = self.address_bar
        current = bar.editor.text() if bar.currentWidget() is bar.editor else bar.current_path
        import ntpath
        found = next((i for i, path in enumerate(paths)
                      if ntpath.normcase(path) == ntpath.normcase(current)), None)
        index = (found + steps) % len(paths) if found is not None else (
            0 if steps > 0 else len(paths) - 1)
        bar.editor.setText(paths[index])
        bar.setCurrentWidget(bar.editor)
        bar._position_dropdown()
        bar._update_apply_visibility()
        bar.editor.setCursorPosition(len(paths[index]))
        bar.editor.setFocus(Qt.FocusReason.MouseFocusReason)
        return True

    def refresh_guest_popup_priority(self):
        """Update native popup/guest Z-order immediately after visibility changes.

        The regular 160ms guest poll is the fallback for moves/resizes. No
        SetWindowRgn masking: history popups have independent native HWNDs.
        """
        preview = getattr(self, 'studio_preview', None)
        if preview is not None:
            preview._sync_obsidian_ime_overlay()

    def toggle_directory_favorites(self):
        if self.favorite_popup.isVisible():
            self.hide_favorite_popup()
            return
        if not self.folder_favorites.paths:
            return
        if self.launcher.history_popup.isVisible():
            self.launcher.hide_history_popup()
        self.populate_directory_favorites()
        self.position_directory_favorites()
        self.favorite_popup.show()
        self.favorite_popup.raise_()
        self.refresh_guest_popup_priority()
        # A non-activating native Tool cannot promise its child gets Windows
        # key focus. Keep focus on the owning Launcher window instead.
        self.favorite_dropdown.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def hide_favorite_popup(self):
        close_menu_tree(self.favorite_popup)
        self.refresh_guest_popup_priority()
        self._favorite_popup_wheel_delta = 0
        self._favorite_popup_warp_generation += 1

    def directory_favorite_clicked(self, item, column):
        path = item.text(0)
        if column == 1:
            try:
                self.folder_favorites.remove(path)
            except OSError:
                self.launcher.error('お気に入りの削除に失敗しました')
                return
            self.populate_directory_favorites()
            self.update_directory_favorite_button()
            if not self.folder_favorites.paths:
                self.hide_favorite_popup()
            return
        self.hide_favorite_popup()
        with processing_display().display():
            if not self.go_to_directory(path):
                self.launcher.error('フォルダーが見つかりません: ' + path)

    def directory_favorites_reordered(self, paths):
        try:
            if not self.folder_favorites.reorder(paths):
                self.populate_directory_favorites()
        except OSError:
            self.launcher.error('お気に入りの並び替えを保存できませんでした')
            self.populate_directory_favorites()

    def current_directory(self):
        if getattr(self, '_virtual_directory_node', None) is not None:
            return None  # A Launch JSON menu has no physical filesystem path.
        return row_directory(self.path[-1], self.launcher.expander().expand) if self.path else None

    def show_virtual_launch_directory(self, node):
        """Read-only virtual folder: Exp is navigation, List is its contents."""
        if (not isinstance(node, dict) or node.get('source') != 'launch_json'
                or node.get('kind') == 'file'):
            return False
        if node.get('kind') == 'linked_directory':
            raw = (node.get('row') or {}).get('launch_browse_target', '')
            target = self.launcher.expander().expand(raw)
            return self.go_to_directory(
                target, source_virtual=node, preserve_remote_popup=(
                    getattr(self.launcher, '_files_operating_target', '') == 'files_exp'))
        # The System Page is internal to Studio. Files Exp promotes its Browser
        # category to a Page-level 「ブックマーク」 root without changing JSON IDs.
        options = getattr(self.launcher, 'expanded_options', {}) or {}
        node = virtual_exp_presentation(
            node, system_page_id=options.get('page_id', 'system'),
            bookmarks_item_id=options.get('bookmarks_item_id',
                                          '__browser_bookmarks_root'))
        if (getattr(self, '_virtual_directory_node', None) is None or
                self._virtual_directory_node.get('node_id') != node['node_id']):
            self._virtual_sort_custom = False
        self._virtual_directory_node = node
        self._filesystem_entry_origin = None
        self._direct_entry_root = None
        self._registered_root_origin = None
        self.path = []
        self.refresh_middle()
        # Keep the Exp row selected even when navigating a virtual subfolder
        # via the List (without stealing the user's logical List focus).
        if getattr(self.launcher, 'exp_auto_expand', False):
            for panel in (getattr(self, 'embedded_files_exp', None),
                          getattr(getattr(self.launcher, 'remote_window', None),
                                  'files_exp_panel', None)):
                if panel is not None and panel.isVisible():
                    panel.remote_select_virtual_node(node)
        return True

    def restore_json_folder_origin(self):
        """Left/Up at a physical entry boundary returns to its JSON folder.

        There is no generic browser history here. A JSON folder is an origin
        only if it was the active folder when this physical directory was
        entered. Descending within that real directory retains the origin.
        """
        origin = getattr(self, '_filesystem_entry_origin', None)
        if not origin or self._virtual_directory_node is not None:
            return False
        from directory_entry_origin import at_entry_boundary
        if not at_entry_boundary(self.current_directory(), origin['entry_path']):
            return False
        parent = virtual_lookup_node(
            self.launcher.pages, self.launcher.authored_items,
            origin['node']['page_id'], origin['node'].get('parent_item_id') or '',
            (self.launcher.data or {}).get('items', ()))
        return self.show_virtual_launch_directory(parent) if parent else False

    def _clear_virtual_directory(self):
        self._virtual_directory_node = None

    def _parent_virtual_directory(self):
        current = getattr(self, '_virtual_directory_node', None)
        if current is None:
            return None
        return virtual_lookup_node(self.launcher.pages, self.launcher.authored_items,
                                   current['page_id'],
                                   current.get('parent_item_id') or '',
                                   (self.launcher.data or {}).get('items', ()))

    def middle_selected_paths(self):
        if getattr(self, '_virtual_directory_node', None) is not None:
            return []  # Launch JSON objects are NEVER filesystem deletion targets.
        rows = [self.row_data(item) for item in self.middle.tree.selectedItems()]
        return physical_paths(rows, self.launcher.authored_items)


    def rename_selected_middle_item(self):
        """F2: invoke the same in-place filename editor as context Rename.

        The shortcut is scoped to the middle file list (not the search box,
        Page tabs or other columns). Never guess a target on multi-selection.
        """
        tree = self.middle.tree
        focused = QApplication.focusWidget()
        if (not self.isVisible() or focused is None or
                not (focused is tree or tree.isAncestorOf(focused)) or
                tree.state() == QAbstractItemView.State.EditingState or
                getattr(tree, 'deliberate_blank_selection', False) or
                len(tree.selectedItems()) != 1):
            return False
        item = tree.currentItem()
        return bool(item is not None and self.begin_inline_rename(item))

    def refresh_files_view(self):
        """Reload visible Exp branches and List without navigating elsewhere.

        The toolbar button and F5 share this action.  Exp refreshes only open
        physical folders; no reset_to_roots(), re-navigation or JSON rewrite.
        """
        if not self.isVisible() or self._workspace_mode != 'files':
            return False
        # A pending inline Rename must not be destroyed by re-rendering List.
        if self.middle.tree.state() == QAbstractItemView.State.EditingState:
            return False
        # refresh_middle() ordinarily synchronizes Exp to a navigation event.
        # This command does NOT navigate; keep Exp's exact disclosure state.
        previous = getattr(self, '_in_place_files_refresh', False)
        self._in_place_files_refresh = True
        try:
            explorer = getattr(self, 'embedded_files_exp', None)
            if explorer is not None:
                explorer.refresh_open_directories()
            if getattr(self, '_virtual_directory_node', None) is not None:
                # A virtual Launch page has no physical directory to enumerate.
                # Re-render its in-memory items without moving the list cursor.
                tree = self.middle.tree
                current = tree.currentItem()
                old_row = self.row_data(current) if current else None
                old_title = old_row.get('title') if old_row else None
                selected = {self.row_data(item).get('title')
                            for item in tree.selectedItems() if self.row_data(item)}
                scroll = tree.verticalScrollBar().value()
                horizontal = tree.horizontalScrollBar().value()
                self.refresh_middle()
                tree.clearSelection()
                for index in range(tree.topLevelItemCount()):
                    item = tree.topLevelItem(index)
                    row = self.row_data(item)
                    if not row:
                        continue
                    if row.get('title') == old_title:
                        tree.setCurrentItem(item)
                    if row.get('title') in selected:
                        item.setSelected(True)
                tree.verticalScrollBar().setValue(scroll)
                tree.horizontalScrollBar().setValue(horizontal)
                return True
            return self.refresh_current_directory()

        finally:
            self._in_place_files_refresh = previous

    def refresh_current_directory(self):
        """F5: re-read filesystem entries while preserving selection/scroll.

        Qt rebuilds the QTreeWidgetItems on refresh. Restore matching paths
        by displayed name so keyboard navigation doesn't jump to another row.
        This is a manual refresh; it does not modify the file index catalog.
        """
        directory = self.current_directory()
        tree = self.middle.tree
        if (not self.isVisible() or not directory or not Path(directory).is_dir() or
                tree.state() == QAbstractItemView.State.EditingState):
            return False
        selected_names = {self.row_data(item).get('title') for item in tree.selectedItems()
                          if self.row_data(item)}
        current = tree.currentItem()
        current_row = self.row_data(current) if current else None
        current_name = current_row.get('title') if current_row else None
        previous_index = (tree.indexOfTopLevelItem(current) if current is not None
                          else -1)
        scroll = tree.verticalScrollBar().value()
        horizontal_bar = (tree.horizontalScrollBar()
                          if hasattr(tree, 'horizontalScrollBar') else None)
        horizontal = horizontal_bar.value() if horizontal_bar is not None else None
        self.refresh_middle()
        tree.clearSelection()
        restored_current = None
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            row = self.row_data(item)
            name = row.get('title') if row else None
            if name == current_name:
                restored_current = item
        if restored_current is None and previous_index >= 0 and tree.topLevelItemCount():
            # Explorer may have renamed the current file: preserve a nearby
            # logical row rather than losing the keyboard current entirely.
            restored_current = tree.topLevelItem(min(previous_index,
                                                    tree.topLevelItemCount() - 1))
        if restored_current is not None:
            tree.setCurrentItem(restored_current)
        # setCurrentItem may reset the selection: put the multi-select set
        # back after restoring the current row, not before it.
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            row = self.row_data(item)
            if row and row.get('title') in selected_names:
                item.setSelected(True)
        tree.verticalScrollBar().setValue(scroll)
        if horizontal is not None:
            tree.horizontalScrollBar().setValue(horizontal)
        return True

    def begin_context_inline_rename(self, item):
        """Keep a Qt.Tool launch window visible while the context menu closes."""
        launcher = self.launcher
        launcher._filesystem_dialog_depth = getattr(launcher, '_filesystem_dialog_depth', 0) + 1
        def open_editor():
            try:
                self.begin_inline_rename(item)
            finally:
                QTimer.singleShot(650, launcher._finish_batch_delete_guard)
        QTimer.singleShot(0, open_editor)

    def begin_inline_rename(self, item):
        """Edit filename in the middle grid; never rename authored commands."""
        tree = self.middle.tree
        if not item or tree.indexOfTopLevelItem(item) < 0:
            return False
        row = self.row_data(item)
        origin, path = resolve_context_target(row, self.launcher.authored_items)
        if origin not in ('file', 'folder') or not path or not Path(path).exists():
            return False
        # Temporarily enable directory editing; normal folder clicks still
        # enter the folder. The context menu invokes this method explicitly.
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        tree.setCurrentItem(item)
        self._inline_rename_active = True
        tree.editItem(item, 0)
        # QLineEdit should select only the stem, leaving the extension intact.
        editor = tree.findChild(QLineEdit)
        if editor is not None:
            if origin == 'file':
                length = len(Path(path).stem)
                editor.setSelection(0, length)
            else:
                # A canceled folder edit must not turn future folder clicks
                # into SelectedClicked editing. They still browse by click.
                def reset_folder_edit_flag():
                    try:
                        if tree.indexOfTopLevelItem(item) >= 0:
                            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    except RuntimeError:
                        pass  # The refreshed row was already released by Qt.
                editor.editingFinished.connect(
                    lambda: QTimer.singleShot(0, reset_folder_edit_flag))
        return True

    def commit_remote_inline_rename(self):
        """Commit an active file OR folder rename from the non-focusing Remote pad.

        Qt normally commits the editor on Enter or focus loss.  The Remote
        deliberately steals neither, so forward the same delegate commit and
        close signals used by the inline editor's Enter handler.  Do not route
        that same click to normal file activation.
        """
        tree = self.middle.tree
        if tree.state() != QAbstractItemView.State.EditingState:
            return False
        editor = tree.findChild(QLineEdit, 'inlineRenameEditor')
        delegate = tree.itemDelegateForColumn(0)
        # EditingState is authoritative: even if the editor is disappearing,
        # swallow the click rather than accidentally opening the file/folder.
        if editor is None or not isinstance(delegate, _InlineRenameDelegate):
            return True
        current_item = tree.currentItem()
        current_row = self.row_data(current_item) if current_item is not None else None
        folder_edit = bool(current_row and current_row.get('item_kind') == 'directory')
        tree._rename_enter_epoch = getattr(tree, '_rename_enter_epoch', 0) + 1
        epoch = tree._rename_enter_epoch
        tree._rename_enter_guard = True

        def release_guard():
            if getattr(tree, '_rename_enter_epoch', None) == epoch:
                tree._rename_enter_guard = False

        try:
            delegate.commitData.emit(editor)
            delegate.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)
        finally:
            # Folder rows are browse-on-click outside rename mode.  Programmatic
            # closeEditor may bypass QLineEdit.editingFinished, which normally
            # removes this temporary editable flag.
            if folder_edit and current_item is not None:
                try:
                    if tree.indexOfTopLevelItem(current_item) >= 0:
                        current_item.setFlags(current_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                except RuntimeError:
                    pass  # A pending refresh already disposed of this item.
            QTimer.singleShot(120, release_guard)
        return True

    def _dismiss_middle_rename_on_outside_click(self, obj, event):
        """Commit Files List rename on a click outside its editing row.

        The kana companion temporarily suppresses native FocusOut so Windows
        IME can compose text. This must *not* trap the rename editor when the
        user clicks the blank 1.5-column lane, another List row or a different
        Launch control. A click in the editing row itself keeps editing.
        Kana/Remote Tool windows are intentionally excluded.
        """
        if (event.type() != QEvent.Type.MouseButtonPress or
                event.button() not in (Qt.MouseButton.LeftButton,
                                       Qt.MouseButton.RightButton)):
            return
        panel = getattr(self, 'middle', None)
        if panel is None:
            return
        tree = panel.tree
        if tree.state() != QAbstractItemView.State.EditingState:
            return
        editor = tree.findChild(QLineEdit, 'inlineRenameEditor')
        if editor is None or not isinstance(obj, QWidget):
            return
        # Kana and Remote are separate Tool windows. Their controls (including
        # Send) must never terminate the editor just by taking focus.
        if obj.window() is not self.launcher:
            return
        if obj is editor or editor.isAncestorOf(obj):
            return
        if (obj is tree.viewport() and
                tree.itemAt(event.position().toPoint()) is tree.currentItem()):
            return
        # The outside click should only dismiss this edit. Temporarily block
        # SelectedClicked to prevent the SAME click from starting a fresh edit
        # when it lands on an already-selected other file row.
        previous_triggers = tree.editTriggers()
        tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        if not self.commit_remote_inline_rename():
            tree.setEditTriggers(previous_triggers)
            return
        companion = getattr(self.launcher, '_remote_kana_companion', None)
        if companion is not None:
            companion.forget_closed_inline_editor(editor)
        # Re-arm after the mouse release, not between press and release.
        # Qt may invoke SelectedClicked while handling mouseReleaseEvent.
        self._middle_rename_restore_triggers = previous_triggers
        self._middle_rename_wait_release = True

    def _restore_middle_rename_triggers_on_release(self, event):
        if not getattr(self, '_middle_rename_wait_release', False):
            return
        if event.type() != QEvent.Type.MouseButtonRelease:
            return
        self._middle_rename_wait_release = False
        triggers = self._middle_rename_restore_triggers
        self._middle_rename_restore_triggers = None
        # Run after Qt processes release to avoid a second SelectedClicked edit.
        def restore():
            panel = getattr(self, 'middle', None)
            if panel is not None and triggers is not None:
                panel.tree.setEditTriggers(triggers)
        QTimer.singleShot(0, restore)

    def finish_inline_rename(self, item, column):
        """Commit a real filesystem rename, rejecting invalid/colliding names."""
        if column != 0:
            return
        row = self.row_data(item)
        if not row:
            return
        origin, path = resolve_context_target(row, self.launcher.authored_items)
        if origin not in ('file', 'folder') or not path:
            return
        old_path = Path(path)
        new_name = item.text(0)
        # itemChanged also fires when Qt updates row icons, flags, size hints,
        # and other display metadata.  Those notifications are NOT renames.
        # In particular PC drive rows display "Volume (F:)" while their
        # physical path is "F:\\", so comparing only old_path.name would
        # falsely try to rename the drive to a string containing ':'.
        if (row.get('_system_drive') or
                new_name == row.get('title', old_path.name) or
                new_name == old_path.name):
            return
        try:
            # The default extension selection avoids changing .txt by accident.
            if (origin == 'file' and Path(new_name).suffix.casefold() != old_path.suffix.casefold()):
                from PySide6.QtWidgets import QMessageBox
                self.launcher._filesystem_dialog_depth = getattr(
                    self.launcher, '_filesystem_dialog_depth', 0) + 1
                try:
                    answer = self.launcher.ask_remote_confirmation(
                        '拡張子の変更',
                        '拡張子が変わります。名前を変更しますか？')
                finally:
                    self.launcher._filesystem_dialog_depth -= 1
                if answer != QMessageBox.StandardButton.Yes:
                    raise ValueError('拡張子の変更を取り消しました')
            renamed_path = rename_file_or_folder(old_path, new_name)
            if origin == 'folder':
                panel = getattr(getattr(self.launcher, 'remote_window', None), 'files_exp_panel', None)
                if panel is not None:
                    panel.reflect_external_folder_rename(str(old_path), str(renamed_path))
                self.launcher.notify_folder_mutation(old_path.parent)
            self.launcher.footer.setText(f'名前を変更しました: {old_path.name} → {new_name}')
            # Renaming rebuilds the row; keep the newly created folder current.
            def refresh_and_reselect(p=renamed_path):
                self.refresh_middle()
                self.select_created_middle_item(p)
            QTimer.singleShot(0, refresh_and_reselect)
        except (OSError, ValueError) as exc:
            tree = self.middle.tree
            tree.blockSignals(True)
            try:
                item.setText(0, old_path.name)
            finally:
                tree.blockSignals(False)
            if str(exc) != '拡張子の変更を取り消しました':
                self.launcher.error('名前を変更できませんでした: ' + str(exc))

    def go_to_directory(self, path, *, preserve_remote_popup=False,
                        source_virtual=None, direct_anchor=False,
                        registered_root=None, mount_origin=None,
                        absolute_location=False):
        """Breadcrumb/edit/favorite navigation stays inside FRB Launch.

        A folder *clicked inside an open Remote context submenu* must update
        Files without transferring Qt focus away from that menu.  All normal
        callers retain the original Files focus behavior.
        """
        import os
        target = normalized_directory(path)
        if not target or not os.path.isdir(target):
            return False
        from directory_entry_origin import next_entry_origin
        # Only an EXPLICIT linked JSON node is allowed to establish a mount.
        # The currently displayed virtual folder is NOT the parent of an
        # unrelated physical root clicked elsewhere in Files Exp.
        from directory_entry_origin import within_entry
        # Right traverses without committing intermediate virtual folders.
        # If Enter lands directly in a child of a JSON linked-directory,
        # keep the *linked root* as the breadcrumb's logical mount boundary.
        mount_node = (mount_origin.get('node') if isinstance(mount_origin, dict)
                      else None)
        mount_root = (mount_origin.get('entry_path') if isinstance(mount_origin, dict)
                      else None)
        if (isinstance(mount_node, dict)
                and mount_node.get('source') == 'launch_json'
                and mount_node.get('kind') == 'linked_directory'
                and mount_root and within_entry(target, mount_root)):
            self._filesystem_entry_origin = next_entry_origin(None, mount_node, mount_root)
            self._direct_entry_root = None
            self._registered_root_origin = None
        elif source_virtual is not None and not direct_anchor:
            self._filesystem_entry_origin = next_entry_origin(None, source_virtual, target)
            self._direct_entry_root = None
            self._registered_root_origin = None
        elif absolute_location:
            # Search origin with no authored/Exp ancestry: represent the real
            # path without inheriting a stale JSON mount or adding an Exp root.
            self._filesystem_entry_origin = None
            self._direct_entry_root = None
            self._registered_root_origin = None
        elif direct_anchor:
            self._filesystem_entry_origin = None
            self._direct_entry_root = target
            self._registered_root_origin = None
        elif registered_root is not None and within_entry(
                target, registered_root.get('root_path')):
            self._filesystem_entry_origin = None
            self._direct_entry_root = None
            self._registered_root_origin = dict(registered_root)
        else:
            self._filesystem_entry_origin = next_entry_origin(
                getattr(self, '_filesystem_entry_origin', None), None, target)
            direct_root = getattr(self, '_direct_entry_root', None)
            self._direct_entry_root = (direct_root if direct_root
                and within_entry(target, direct_root) else None)
            root = getattr(self, '_registered_root_origin', None)
            self._registered_root_origin = (root if root
                and within_entry(target, root['root_path']) else None)
        self._virtual_directory_node = None
        self.path = [directory_row(target)]
        self.refresh_middle()
        if not preserve_remote_popup:
            self.focus_panel(self.middle)
        # A direct breadcrumb/address navigation changes the real keyboard
        # target to Files column 2. Remote navigation only changes the logical
        # target so its popup does not close due to an unrelated setFocus().
        remote = getattr(self.launcher, 'remote_window', None)
        if remote is not None and remote.isVisible():
            if preserve_remote_popup:
                # Explicit Exp row/disclosure navigation is not a RIGHT-arrow
                # handoff. In every Remote placement, retain the human's
                # current logical operating column (Exp or List).
                self.launcher.set_files_operating_target(
                    getattr(self.launcher, '_files_operating_target', 'directory'))
            else:
                self.launcher.remote_focus_area('directory')
        return True

    def select_middle_file(self, filename):
        """Select/scroll the exact file opened from a main-search result.

        Match full Windows paths (case-insensitive), not just filenames:
        similarly named results in other directories must never be selected.
        Selection is UI-only and leaves the folder navigation history alone.
        """
        import ntpath
        def normalized(value):
            return ntpath.normcase(ntpath.normpath(str(value).replace('/', '\\')))

        target = normalized(filename)
        tree = self.middle.tree
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            row = self.row_data(item)
            origin, path = resolve_context_target(row, self.launcher.authored_items)
            if origin != 'file' or not path or normalized(path) != target:
                continue
            tree.clearSelection()
            tree.setCurrentItem(item)
            item.setSelected(True)
            tree.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
            self.focus_panel(self.middle)
            return True
        return False

    def middle_back_lane_at(self, point):
        """Legacy viewport helper: the Back lane now lives OUTSIDE the tree."""
        return False

    def middle_blank_back_at(self, point):
        """Only below/between items: real rows remain standard click targets."""
        viewport = self.middle.tree.viewport()
        return (viewport.rect().contains(point) and
                self.middle.tree.itemAt(point) is None)

    def _zone_wheel_source(self, obj):
        """Only freeze wheels in the three-layer navigation zones."""
        if obj in (self.root_widget, self.toolbar_scroller,
                   self.toolbar_scroller.viewport()) or obj in self.root_buttons:
            return True
        if (getattr(self, 'middle', None) is not None and
                obj is self.middle.back):
            return True
        for pane in (getattr(self, 'left', None), getattr(self, 'middle', None),
                     getattr(self, 'right', None)):
            if pane is not None and obj in (pane.tree, pane.tree.viewport()):
                return True
        return False

    def close_transients_for_zone_jump(self):
        """Dismiss temporary overlays before a Wheel Tab leaves its region.

        Keep the displayed directory, rows, breadcrumb, current Page, and
        selection intact.  Only opened cascades and popups are transient.
        This central entry point covers both forward and reverse routes.
        """
        self.cancel_bookmark_hover()
        self.cancel_bookmark_pointer_follow()
        if self.favorite_popup.isVisible():
            self.hide_favorite_popup()
        if self.launcher.history_popup.isVisible():
            self.launcher.hide_history_popup()
        self.launcher.close_cascade_for_main_interaction()
        context_menu = getattr(self.launcher, '_launch_context_menu', None)
        if context_menu is not None and context_menu.isVisible():
            context_menu.close()

    def zone_jump(self, target, position='first'):
        """Move focus and cursor to a zone endpoint; never activate an item.

        Reverse enters at the LAST row/button and forward at the FIRST.
        'current' preserves the selected Page tab on return from layer two.
        Back is a separate focusable header button.
        """
        source = QCursor.pos()
        last = position == 'last'
        # Reject an unavailable destination *before* dismissing the opener.
        if target == 'roots':
            # The authored root button strip was retired. The Page selectors
            # at the left of the workspace bar are the new reachable zone.
            target = 'pages'
        if target == 'back' and (not self.isVisible() or not self.middle.back.isEnabled()):
            return
        if target == 'pages' and not self.launcher.tabs.count():
            return
        self.close_transients_for_zone_jump()
        if target == 'pages':
            buttons = getattr(self, 'workspace_page_buttons', ())
            if buttons and self.isVisible():
                # Hidden header tabs are not a keyboard landing zone anymore.
                (buttons[-1] if last else buttons[0]).setFocus(
                    Qt.FocusReason.TabFocusReason)
            elif self.isVisible():
                # No hidden Page tabs as keyboard destinations in public mode.
                (self.browser_mode_tab if last else self.files_mode_tab).setFocus(
                    Qt.FocusReason.TabFocusReason)
        elif target == 'roots':
            if not self.isVisible() or not self.root_buttons:
                return
            index = len(self.root_buttons) - 1 if last else 0
            self._wheel_root_id = self.root_rows[index].get('item_id')
            for i, button in enumerate(self.root_buttons):
                button.setChecked(i == index)
            self.focus_root(index=index)
        elif target == 'back':
            if not self.isVisible() or not self.middle.back.isEnabled():
                return
            self.middle.back.setFocus(Qt.FocusReason.TabFocusReason)
        else:
            pane = {'files': self.left, 'directory': self.middle,
                    'bookmarks': self.right}.get(target)
            if pane is None or not self.isVisible():
                return
            tree = pane.tree
            if target == 'bookmarks':
                candidates = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                              if self.row_data(tree.topLevelItem(i)) is not None]
                if candidates:
                    tree.setCurrentItem(candidates[-1] if last else candidates[0])
            elif last and tree.topLevelItemCount():
                tree.setCurrentItem(tree.topLevelItem(tree.topLevelItemCount() - 1))
            self.focus_panel(pane)
        QTimer.singleShot(0, lambda dest=target, src=source, end=position:
                          self._finish_zone_jump(dest, src, end))

    def _finish_zone_jump(self, target, source, position='first'):
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            return  # Citrix: focus moved, but the client's cursor must stay put.
        if (QApplication.mouseButtons() != Qt.MouseButton.NoButton or
                QCursor.pos() != source or not self.launcher.isVisible()):
            return
        last = position == 'last'
        if target == 'pages':
            tabs = self.launcher.tabs
            if not tabs.count() or not tabs.isVisible():
                return
            index = tabs.currentIndex() if position == 'current' else (tabs.count() - 1 if last else 0)
            if index < 0:
                return
            destination = tabs.mapToGlobal(tabs.tabRect(index).center())
        elif target == 'roots':
            if not self.isVisible() or not self.root_buttons:
                return
            button = self.root_buttons[-1 if last else 0]
            destination = button.mapToGlobal(button.rect().center())
        elif target == 'back':
            button = self.middle.back
            if not button.isVisible() or not button.isEnabled():
                return
            destination = button.mapToGlobal(button.rect().center())
        else:
            pane = {'files': self.left, 'directory': self.middle,
                    'bookmarks': self.right}.get(target)
            if pane is None or not pane.tree.isVisible():
                return
            tree = pane.tree
            item = tree.currentItem()
            if item is None:
                return
            tree.scrollToItem(item)
            rect = tree.visualItemRect(item)
            if rect.isEmpty():
                return
            viewport = tree.viewport()
            destination = viewport.mapToGlobal(QPoint(
                max(4, min(rect.center().x(), viewport.width() - 12)),
                rect.center().y()))
        if destination != source:
            if target == 'files':
                self._files_warp_global = (destination.x(), destination.y())
            elif target == 'directory':
                self._middle_warp_global = (destination.x(), destination.y())
            elif target == 'bookmarks':
                self._bookmark_warp_global = (destination.x(), destination.y())
            QCursor.setPos(destination)

    def wheel_back_button(self, event):
        """On the Back header, an extra sustained UP wheel enters Files last.

        Back CLICK remains the only way to navigate up a directory.
        """
        if (not self.isVisible() or
                event.modifiers() != Qt.KeyboardModifier.NoModifier or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            self._wheel_back_delta = 0
            self.wheel_zone_navigation.reset('back-up')
            return False
        angle = event.angleDelta().y()
        pixels = event.pixelDelta().y()
        self._wheel_back_delta, movement = wheel_steps(self._wheel_back_delta, angle, pixels)
        if movement:
            if self.wheel_zone_navigation.feed('back-up', movement < 0, abs(movement)):
                self.zone_jump('files', position='last')
        return bool(angle or pixels)

    def add_lane_new_submenu(self, menu, *, target_directory=None):
        """Populate a real Explorer-style New submenu on a supplied menu.

        Used by both the independent right Back lane and the existing blank
        area Paste context menu, so their creation options stay identical.
        """
        from context_menu_icons import context_action_icon
        from context_menu_presentation import style_context_menu
        submenu = menu.addMenu('新規作成')
        submenu.setToolTipsVisible(True)
        submenu.setObjectName('expandedNewFileSubmenu')
        submenu.setIcon(context_action_icon('new_category'))
        builtin = (
            ('txt', 'テキスト ドキュメント', '.txt'),
            ('md', 'Markdown 文書', '.md'),
        )
        # Explorer provides Shortcut as a native wizard, not a blank .lnk.
        # Show it for familiarity, but do not create an unusable fake link.
        folder_action = submenu.addAction('フォルダー')
        folder_action.setIcon(self.launcher.file_icons.icon(QFileIconProvider.IconType.Folder))
        folder_action.triggered.connect(lambda checked=False: QTimer.singleShot(
            0, lambda p=target_directory: processing_display().run(
                lambda: self.create_from_lane('folder', target_directory=p))))
        shortcut = submenu.addAction('ショートカット')
        shortcut.setIcon(self.launcher.file_icons.icon(QFileInfo('sample.lnk')))
        shortcut.setToolTip('Windowsのショートカット作成ウィザードは未対応です')
        shortcut.setEnabled(False)
        submenu.addSeparator()
        for kind, title, suffix in builtin:
            action = submenu.addAction(title)
            action.setIcon(self.launcher.file_icons.icon(QFileInfo('sample' + suffix)))
            action.triggered.connect(lambda checked=False, k=kind: QTimer.singleShot(
                0, lambda p=target_directory: processing_display().run(
                    lambda: self.create_from_lane(k, target_directory=p))))
        # Same creation/rename route for built-in and installed templates.
        root = template_root(os.environ.get('FRB_LAUNCH_HOME', Path(__file__).resolve().parents[1]))
        submenu.addSeparator()
        def add_template_action(parent, title, path):
            action = parent.addAction(title)
            action.setIcon(self.launcher.file_icons.icon(QFileInfo('sample.json')))
            action.setEnabled(path.is_file())
            action.triggered.connect(lambda checked=False, t=path: QTimer.singleShot(
                0, lambda p=target_directory: processing_display().run(
                    lambda: self.create_from_lane('template', target_directory=p, template=t))))
        add_template_action(submenu, 'Forger 文書', root / DEFAULT_TEMPLATE)
        templates = submenu.addMenu('Forger テンプレート')
        templates.setIcon(context_action_icon('new_category'))
        def populate(parent, entries):
            for title, path, children in entries:
                if children is None:
                    add_template_action(parent, title, path)
                else:
                    child = parent.addMenu(title)
                    child.setIcon(self.launcher.file_icons.icon(QFileIconProvider.IconType.Folder))
                    populate(child, children)
                    style_context_menu(child, self.launcher.color_theme)
        try:
            entries = template_entries(root)
        except OSError:
            entries = []
        populate(templates, entries)
        if not entries:
            templates.addAction('テンプレートなし').setEnabled(False)
        style_context_menu(templates, self.launcher.color_theme)
        extras = [entry for entry in discover_shellnew() if entry[0] not in ('.txt', '.md')]
        if extras:
            submenu.addSeparator()
            for extension, label, creation_kind in extras:
                action = submenu.addAction(f'{label} ({extension})')
                action.setIcon(self.launcher.file_icons.icon(QFileInfo('sample' + extension)))
                action.setToolTip(f'Windows登録: ShellNew ({creation_kind})。この形式の作成は未対応です')
                action.setEnabled(False)
        style_context_menu(submenu, self.launcher.color_theme)
        return submenu

    def show_list_background_context(self, global_pos):
        """One right-click entry for List blank, tonton lane and title.

        JSON Page/category: operate on current authored node, never treat it
        as a real filesystem path. Physical directory: preserve its original
        Paste/New actions. Neither context available: navigation stays usable.
        """
        if (self._workspace_mode != 'files' or
                getattr(self, '_main_search_active', False)):
            return False  # Search Location has no current folder for Paste.
        current = getattr(self, '_virtual_directory_node', None)
        if isinstance(current, dict):
            from launch_virtual_tree import virtual_item_identity
            identity = virtual_item_identity(current)
            if identity is not None:
                self.launcher.show_virtual_launch_context(
                    identity, global_pos, list_context=True)
                return True
        if self.current_directory():
            return bool(self.launcher.show_expanded_background_paste_menu(global_pos))
        return bool(self.launcher.show_files_column_navigation_menu(
            'list', global_pos))

    def show_lane_new_menu(self, global_pos):
        """The right lane and lower blank area MUST offer the same menu.

        Launcher owns the common Paste + New + folder-actions menu, so neither
        location can accidentally omit Paste or diverge in icons/separators.
        """
        return self.show_list_background_context(global_pos)

    def show_lane_context_menu(self, global_pos):
        """Compatibility alias for the same shared context menu."""
        return self.show_lane_new_menu(global_pos)

    def _clear_lane_new_menu(self):
        self._lane_new_menu = None

    def select_created_middle_item(self, created_path):
        """Select the actual new item instead of a stale first-row fallback."""
        tree = self.middle.tree
        wanted = os.path.normcase(os.path.normpath(str(created_path)))
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            row = self.row_data(item)
            if row is None:
                continue
            origin, path = resolve_context_target(row, self.launcher.authored_items)
            if not path or os.path.normcase(os.path.normpath(str(path))) != wanted:
                continue
            key = row_key(row)
            if key:
                self._middle_current_memory = (self.current_directory(), key)
            tree.clearSelection()
            tree.setCurrentItem(item)
            item.setSelected(True)
            tree.scrollToItem(item)
            return item
        return None

    def create_from_lane(self, kind, *, target_directory=None, template=None):
        """Explorer behavior: create FIRST, then edit its filename in the grid.

        Escape cancels the rename, NOT the creation.  The freshly created
        folder/file stays on disk (just like Windows Explorer).  Selecting
        another row simply commits/closes the built-in inline editor.
        """
        current = str(target_directory) if target_directory is not None else self.current_directory()
        if not current or not Path(current).is_dir():
            self.launcher.error('作成先フォルダーが見つかりません')
            return
        defaults = {
            'folder': ('新しいフォルダー', ''),
            'txt': ('新しいテキスト ドキュメント', '.txt'),
            'md': ('新しいMarkdown文書', '.md'),
        }
        if kind != 'template' and kind not in defaults:
            self.launcher.error('未対応の新規作成形式です')
            return
        try:
            if kind == 'template':
                root = template_root(os.environ.get('FRB_LAUNCH_HOME', Path(__file__).resolve().parents[1]))
                template = checked_template(root, template)
                base, suffix = template_label(template), '.json'
            else:
                base, suffix = defaults[kind]
            # No dialog: create a collision-free real filesystem object.
            name = suggest_name(current, base, suffix)
            created = (create_new_item(current, name, kind, template=template)
                       if kind == 'template' else create_new_item(current, name, kind))
            if kind == 'folder':
                self.launcher.notify_folder_mutation(current)
        except (OSError, ValueError) as exc:
            self.launcher.error('新規作成できませんでした: ' + str(exc))
            return
        # A right-click target may differ from the middle grid's current folder.
        # Do not highlight an unrelated file in that case.
        if self.current_directory() != current:
            self.launcher.footer.setText(f'新規作成しました: {created}（操作対象フォルダー）')
            return
        self.refresh_middle()
        item = self.select_created_middle_item(created)
        if item is not None:
                # Editing is queued until the QMenu is fully dismissed, to
                # avoid Qt.Tool focus loss closing the editor immediately.
                self.begin_context_inline_rename(item)
                self.launcher.footer.setText(f'新規作成しました: {created.name}')
                return
        # Do not leave the user thinking a successful creation was lost.
        self.launcher.error('作成しましたが、一覧で選択できませんでした: ' + created.name)

    def handle_middle_back_double_click(self, obj, event):
        """Double-click blank lower area or invisible right lane = existing Back."""
        if (getattr(self, 'middle', None) is None or not self.isVisible() or
                event.type() not in (QEvent.Type.MouseButtonPress,
                                     QEvent.Type.MouseButtonRelease,
                                     QEvent.Type.MouseButtonDblClick) or
                event.button() != Qt.MouseButton.LeftButton or
                event.modifiers() != Qt.KeyboardModifier.NoModifier):
            return False
        lane = obj is getattr(self, 'middle_back_lane', None)
        in_tree = obj is self.middle.tree.viewport()
        if not (lane or in_tree):
            return False
        if event.type() == QEvent.Type.MouseButtonDblClick:
            if lane or (in_tree and self.middle_blank_back_at(event.position().toPoint())):
                self.go_up()
                event.accept()
                return True
        if lane:
            # The tonton lane is not a file cell.  Single click makes the
            # *current directory* the operation target, while retaining the
            # previous row as an unfilled/passive green outline.  A separate
            # double click still navigates to the parent directory above.
            if event.type() == QEvent.Type.MouseButtonPress:
                clear_row = getattr(self, 'clear_middle_row_for_folder_operation', None)
                if callable(clear_row):
                    clear_row()
            # This is an independent QWidget, not an editable item cell.
            event.accept()
            return True
        return False

    def clear_middle_row_for_folder_operation(self, *, focus_reason=None):
        """Choose the current folder, via tonton click OR keyboard Insert.

        Match _SeparatedFileTree's blank-click contract: keep the remembered
        currentItem as a passive outline, but clear *all* selected child rows.
        Set the deliberate flag BEFORE clearSelection so async selection repair
        cannot resurrect the previous file. Neither route navigates folders.
        """
        tree = self.middle.tree
        tree.deliberate_blank_selection = True
        tree.clearSelection()
        tree.setFocus(focus_reason if focus_reason is not None
                      else Qt.FocusReason.MouseFocusReason)
        if callable(tree.blank_clicked):
            tree.blank_clicked()
        else:
            self._sync_remote_area_after_mouse_press('directory')
        tree.viewport().update()
        self._queue_files_selection_status()

    def restore_middle_first_row_after_folder_operation(self):
        """Finish Insert/tonton blank selection on an explicit Exp -> List handoff.

        The passive currentItem outline is a memory, not a selected file.
        Only a deliberate blank-selection state is reset; ordinary row and
        multi-selection must survive column switching unchanged.
        """
        tree = self.middle.tree
        if not getattr(tree, 'deliberate_blank_selection', False):
            return False
        tree.deliberate_blank_selection = False
        tree._frb_shift_anchor = None
        first = next((item for i in range(tree.topLevelItemCount())
                      if (item := tree.topLevelItem(i)) is not None
                      and self.row_data(item) is not None), None)
        if first is None:
            tree.viewport().update()
            return False
        tree.clearSelection()
        tree.setCurrentItem(first)
        first.setSelected(True)  # Native green fill requires isSelected().
        tree.scrollToItem(first)
        tree.viewport().update()
        self._queue_files_selection_status()
        return True

    def set_files_keyboard_focus_visual(self, area):
        """Warm only the Files area receiving keys, not the remembered target.

        Remote/rail operating target and selected row are independent state.
        Breadcrumb, folder-filter and main-search have their own warm surface;
        Exp and List retain their existing green row-selection semantics.
        """
        if getattr(self, '_workspace_mode', None) != 'files' or not self.isVisible():
            area = None
        if area not in ('exp', 'list', 'breadcrumb', 'folder_search', 'main_search'):
            area = None
        self._files_keyboard_visual_area = area
        exp = getattr(self, 'embedded_files_exp', None)
        launcher = getattr(self, 'launcher', None)
        standalone = getattr(getattr(launcher, 'remote_window', None),
                             'files_exp_panel', None)
        title = getattr(self, 'files_list_title_box', None)
        tree = getattr(getattr(self, 'middle', None), 'tree', None)
        header = tree.header() if tree is not None else None
        address = getattr(self, 'address_bar', None)
        groups = (
            (area == 'exp', (getattr(exp, 'exp_header', None),
                             getattr(exp, 'tree', None),
                             getattr(standalone, 'exp_header', None),
                             getattr(standalone, 'tree', None))),
            (area == 'list', (title, getattr(self, 'middle_tree_container', None),
                              getattr(self, 'middle_back_lane', None), tree, header)),
            (area == 'breadcrumb', (getattr(address, 'surface', None),
                                     getattr(address, 'editor', None))),
            (area == 'folder_search', (getattr(self, 'middle_search', None),)),
            (area == 'main_search', (getattr(launcher, 'search', None),)),
        )
        for active, widgets in groups:
            for widget in widgets:
                if widget is None or widget.property('keyboardFocusActive') == active:
                    continue
                widget.setProperty('keyboardFocusActive', active)
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()
                viewport = getattr(widget, 'viewport', None)
                if callable(viewport):
                    viewport().update()

    def set_files_operating_area(self, area):
        """Show the controller's true target on BOTH column titles and rows.

        Updating a logical target is presentation-only: it must never change
        the breadcrumb, folder, currentIndex, or multi-selection.
        """
        if area not in ('files_exp', 'directory', 'files'):
            return
        exp_active = area in ('files_exp', 'files')
        exp = getattr(self, 'embedded_files_exp', None)
        if exp is not None:
            exp.set_operating_active(exp_active)
        title = getattr(self, 'files_list_title_box', None)
        if title is not None and title.property('operatingActive') != (not exp_active):
            title.setProperty('operatingActive', not exp_active)
            title.style().unpolish(title)
            title.style().polish(title)
            title.update()
        # Warm operating surface covers the List's complete title, header,
        # back lane and viewport, not its green current/remembered row state.
        middle_tree = getattr(getattr(self, 'middle', None), 'tree', None)
        for widget in (getattr(self, 'middle_search_bar', None),
                       getattr(self, 'middle_tree_container', None),
                       getattr(self, 'middle_back_lane', None),
                       middle_tree.header() if hasattr(middle_tree, 'header') else None):
            if widget is not None and widget.property('operatingActive') != (not exp_active):
                widget.setProperty('operatingActive', not exp_active)
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()
        # The source of truth for the list row is the same logical target.
        # This does not select a new file or move native keyboard focus.
        middle = getattr(self, 'middle', None)
        if middle is not None:
            tree = middle.tree
            inactive = exp_active
            if tree.property('remoteInactive') != inactive:
                tree.setProperty('remoteInactive', inactive)
                tree.style().unpolish(tree)
                tree.style().polish(tree)
            tree.viewport().update()

    def _align_files_list_title_width(self):
        title = getattr(self, 'files_list_title_box', None)
        exp = getattr(self, 'embedded_files_exp', None)
        if title is None or exp is None:
            return
        # Exact peer width: do not tie this to the combined Exp + Remote host,
        # and do not silently shrink it when Launch is temporarily narrow.
        width = max(85, exp.width())
        if title.width() != width:
            title.setFixedWidth(width)

    def _align_embedded_exp_header(self):
        """Keep Exp title strip and Files search bar on one horizontal line."""
        search = getattr(self, 'middle_search_bar', None)
        exp = getattr(self, 'embedded_files_exp', None)
        header = getattr(exp, 'exp_header', None)
        if search is None or header is None:
            return
        height = max(28, search.sizeHint().height())
        if search.isVisible() and search.height() >= height:
            height = search.height()
        if header.height() != height or header.minimumHeight() != height:
            header.setFixedHeight(height)

    def _toolbar_wheel_buttons(self):
        """Left-to-right: Files, Browser, Page1..Page3; no hidden roots."""
        return [button for button in
                (self.files_mode_tab, self.browser_mode_tab,
                 *self.workspace_page_buttons)
                if button is not None and button.isVisible()]

    def wheel_workspace_page_buttons(self, obj, event):
        """Wheel selects one of five; a real click performs the action.

        Selection is separate from activation so wheel cannot unexpectedly
        launch a Page command or change the active Files/Browser workspace.
        """
        buttons = self._toolbar_wheel_buttons()
        if (obj not in buttons or
                event.modifiers() != Qt.KeyboardModifier.NoModifier):
            return False
        angle = event.angleDelta().y()
        pixel = event.pixelDelta().y()
        delta = angle if angle else pixel * 3
        if not delta:
            return False
        self._toolbar_wheel_remainder += delta
        steps = abs(self._toolbar_wheel_remainder) // 120
        if not steps:
            return True
        direction = -1 if self._toolbar_wheel_remainder > 0 else 1
        self._toolbar_wheel_remainder -= (1 if self._toolbar_wheel_remainder > 0
                                          else -1) * steps * 120
        current = self._toolbar_wheel_current
        index = buttons.index(current) if current in buttons else buttons.index(obj)
        target = max(0, min(len(buttons) - 1, index + direction * steps))
        selected = buttons[target]
        self._toolbar_wheel_current = selected
        selected.setFocus(Qt.FocusReason.OtherFocusReason)
        # Queue cursor-follow until the tab geometry settles. Do not simulate
        # a click or move the cursor if pointer warp has been disabled.
        if getattr(self.launcher, 'pointer_warp_enabled', True):
            QTimer.singleShot(0, lambda b=selected: self._follow_toolbar_wheel(b))
        return True

    def _follow_toolbar_wheel(self, button):
        if (button is not self._toolbar_wheel_current or
                not button.isVisible() or not self.isVisible() or
                not getattr(self.launcher, 'pointer_warp_enabled', True) or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        buttons = self._toolbar_wheel_buttons()
        if button not in buttons:
            return
        pointer = QCursor.pos()
        # Only warp if the pointer is still in the five-button toolbar.
        rect = self.root_widget.rect()
        if not rect.contains(self.root_widget.mapFromGlobal(pointer)):
            return
        destination = button.mapToGlobal(QPoint(button.width() // 2,
                                                button.height() // 2))
        if destination != pointer:
            QCursor.setPos(destination)

    def _files_keyboard_focus_area(self, obj):
        """One stable focus ring for the Files UI, independent of old Pages.

        Popups are included as aliases of their opener, so Tab keeps working
        after Down has opened a history menu. Inline rename editors are not
        mapped: they retain normal text editing and tab semantics.
        """
        if not isinstance(obj, QWidget):
            return None
        exp = getattr(self, 'embedded_files_exp', None)
        if exp is not None and obj in (exp.tree, exp.tree.viewport()):
            return 'exp'
        remote_exp = getattr(getattr(self.launcher, 'remote_window', None),
                             'files_exp_panel', None)
        if remote_exp is not None and obj in (remote_exp.tree, remote_exp.tree.viewport()):
            return 'exp'
        middle = getattr(self, 'middle', None)
        if middle is not None and obj in (middle.tree, middle.tree.viewport()):
            return 'list'
        if obj in (getattr(self, 'middle_search', None),
                   getattr(self, 'middle_search_history_button', None),
                   getattr(self, 'middle_search_history_menu', None)):
            return 'folder_search'
        if obj in (getattr(self, 'favorite_dropdown', None),
                   getattr(self, 'favorite_choices', None),
                   getattr(getattr(self, 'favorite_choices', None), 'viewport', lambda: None)(),
                   getattr(getattr(self, 'address_bar', None), 'editor', None)):
            return 'breadcrumb'
        launcher = self.launcher
        if obj in (getattr(launcher, 'search', None),
                   getattr(launcher, 'history_choices', None),
                   getattr(getattr(launcher, 'history_choices', None), 'viewport', lambda: None)(),
                   getattr(launcher, 'history_filter', None)):
            return 'main_search'
        if obj is getattr(self, 'browser_mode_tab', None):
            return 'browser'
        # Files is intentionally NOT a stop; a mouse-focused Files tab can
        # still Tab forward to Browser without joining the focus ring.
        if obj is getattr(self, 'files_mode_tab', None):
            return 'main_search'
        if obj in getattr(self, 'root_buttons', ()) or obj in getattr(
                self, 'workspace_page_buttons', ()):
            return 'browser'  # A legacy Page opener joins at Exp, not Pages.
        return None

    def _focus_files_keyboard_area(self, area):
        """Switch real Qt focus and List/Exp logical operating target."""
        launcher = self.launcher
        if area == 'exp':
            exp = getattr(self, 'embedded_files_exp', None)
            if exp is None or not exp.isVisible():
                exp = getattr(getattr(launcher, 'remote_window', None),
                              'files_exp_panel', None)
            if exp is not None and exp.isVisible():
                tree = exp.tree
                if not tree.currentIndex().isValid() and exp.model.rowCount():
                    exp.select_first_root_for_home()  # Skip optional separator.
                tree.setFocus(Qt.FocusReason.TabFocusReason)
                launcher.set_files_operating_target('files_exp')
            else:
                # Older split layouts still have a first-column controller.
                self.focus_panel(self.left)
        elif area == 'list':
            self.focus_panel(self.middle)
            launcher.set_files_operating_target('directory')
        elif area == 'folder_search':
            self.middle_search.setFocus(Qt.FocusReason.TabFocusReason)
        elif area == 'breadcrumb':
            self.favorite_dropdown.setFocus(Qt.FocusReason.TabFocusReason)
        elif area == 'main_search':
            launcher.search.setFocus(Qt.FocusReason.TabFocusReason)
        elif area == 'browser':
            if self.web_view_active():
                self.web_view.tabs.setFocus(Qt.FocusReason.TabFocusReason)
            else:
                self.focus_panel(self.middle)

    def keyboard_files_shortcuts(self, obj, event):
        """Files keyboard contract: Home, Ctrl+I and six-stop Tab ring.

        This is installed at the application level, so it also receives keys
        from the embedded Exp QTreeView, which is not a child of Launcher's
        classic event-filter source list. No synthetic key replay is needed.
        """
        if (event.type() != QEvent.Type.KeyPress or not self.isVisible()
                or not isinstance(obj, QWidget)
                or QApplication.activeModalWidget() is not None):
            return False
        launcher = self.launcher
        # An embedded Generic Editor owns its keyboard input, including Home,
        # Ctrl+I and Ctrl+S; never treat it as a Files navigation control.
        panel = getattr(self, 'studio_preview', None)
        for editor in (getattr(panel, '_generic_widget', None), getattr(panel, '_options_widget', None)):
            if editor is not None and (obj is editor or editor.isAncestorOf(obj)):
                return False
        exp = getattr(self, 'embedded_files_exp', None)
        owned = obj.window() in (launcher, getattr(launcher, 'remote_window', None))
        if exp is not None and obj in (exp.tree, exp.tree.viewport()):
            owned = True
        # Tool-style history QMenus have their own transient window; their
        # identity still belongs to this Files focus ring.
        if self._files_keyboard_focus_area(obj) is not None:
            owned = True
        if not owned:
            return False
        key, mods = event.key(), event.modifiers()
        # Backspace leaves only the *search-results List* for its original
        # folder. Do not steal Backspace from either search editor, a rename,
        # a regular Files folder, or a breadcrumb editor.
        if (getattr(self, '_workspace_mode', None) == 'files'
                and getattr(self, '_main_search_active', False)
                and key == Qt.Key.Key_Backspace
                and mods == Qt.KeyboardModifier.NoModifier
                and obj in (self.middle.tree, self.middle.tree.viewport())
                and self.middle.tree.state() != QAbstractItemView.State.EditingState):
            if launcher.clear_global_search_from_list():
                event.accept()
                return True
        # Insert -> current folder, exactly like a tonton-lane single click.
        # List only: do not hijack an inline Rename, an editor, or a modal.
        if (getattr(self, '_workspace_mode', None) == 'files'
                and key == getattr(Qt.Key, 'Key_Insert', None)
                and mods == Qt.KeyboardModifier.NoModifier
                and self._files_keyboard_focus_area(obj) == 'list'):
            tree = self.middle.tree
            if tree.state() == QAbstractItemView.State.EditingState:
                return False
            launcher.stop_auto_shuriken_on_list_click()
            tree._frb_shift_anchor = None
            self.clear_middle_row_for_folder_operation(
                focus_reason=Qt.FocusReason.ShortcutFocusReason)
            event.accept()
            return True
        # The / experiment belongs ONLY to the current Files Exp or List
        # tree; rename/search editors and ordinary global search keep '/'.
        if getattr(self, '_workspace_mode', None) == 'files':
            # The operating *current* may live in Exp/List even when focus
            # remains on the central ぐりぐり pad. Never swallow / typed in
            # search, breadcrumb, filter or inline-rename text editors.
            keyboard_area = self._files_keyboard_focus_area(obj)
            pad = getattr(launcher, '_active_remote_wheel_pad', lambda: None)()
            current = getattr(launcher, '_files_operating_target', None)
            pad_current = (obj is pad and current in ('files_exp', 'directory', 'files'))
            # Avoid importing the PySide6-backed / navigator for ordinary
            # Tab/Home/arrows. Only slash-shaped events can activate it.
            slash_text = event.text() if callable(getattr(event, 'text', None)) else ''
            slash_key = getattr(Qt.Key, 'Key_Slash', None)
            if ((keyboard_area in ('exp', 'list') or pad_current)
                    and (slash_text == '/' or key == slash_key)):
                from slash_exp_navigation import is_slash_shortcut
                if (is_slash_shortcut(key, slash_text, mods)
                        and launcher.show_slash_exp_navigation_menu()):
                    event.accept()
                    return True
        if mods == Qt.KeyboardModifier.ControlModifier and key == Qt.Key.Key_I:
            if not hasattr(launcher, 'theme_menu'):
                return False  # QApplication filters can see startup events.
            # Match the header gear button: show its existing settings menu,
            # not the separate 'オプション設定...' dialog inside that menu.
            launcher.open_theme_menu()
        elif mods == Qt.KeyboardModifier.NoModifier and key == Qt.Key.Key_Home:
            launcher.stop_auto_shuriken_on_list_click()
            launcher.navigate_home()
        elif (getattr(self, '_workspace_mode', None) == 'files'
              and key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
              and mods in (Qt.KeyboardModifier.NoModifier,
                           Qt.KeyboardModifier.ShiftModifier)):
            area = self._files_keyboard_focus_area(obj)
            if area is None:
                return False
            # Clockwise from the main search: breadcrumb -> folder search ->
            # Files List -> Files Exp -> (Browser, if present) -> main search.
            # Shift+Tab / Backtab traverse the same ring in reverse.
            order = ('main_search', 'breadcrumb', 'folder_search',
                     'list', 'exp') + (('browser',) if self.web_view_active() else ())
            delta = -1 if key == Qt.Key.Key_Backtab or mods == Qt.KeyboardModifier.ShiftModifier else 1
            target = order[(order.index(area) + delta) % len(order)]
            # Dismiss non-grabbing popup menus rather than leaving keyboard
            # focus stranded in a hidden window after changing areas.
            if getattr(self, 'middle_search_history_menu', None) is not None:
                self.middle_search_history_menu.hide()
            if getattr(self, 'favorite_popup', None) is not None and self.favorite_popup.isVisible():
                self.hide_favorite_popup()
            popup = getattr(launcher, 'history_popup', None)
            if popup is not None and popup.isVisible():
                launcher.hide_history_popup()
            if area == 'list':
                launcher.stop_auto_shuriken_on_list_click()
            self._focus_files_keyboard_area(target)
        elif (getattr(self, '_workspace_mode', None) == 'files'
              and obj is getattr(self, 'browser_mode_tab', None)
              and mods == Qt.KeyboardModifier.NoModifier
              and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            self.browser_mode_tab.click()  # The existing Browser button action.
        else:
            return False
        event.accept()
        return True

    def clear_middle_search_on_escape(self, obj, event):
        """Esc in the focused Files List search field acts like its clear (×).

        QLineEdit.clear() goes through the existing textChanged ->
        apply_middle_filter path. Do not intercept Esc in other controls,
        in Browser mode, or when this field is already empty.
        """
        editor = getattr(self, 'middle_search', None)
        if (editor is None or obj is not editor
                or event.type() != QEvent.Type.KeyPress
                or event.key() != Qt.Key.Key_Escape
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or not self.isVisible() or self._workspace_mode != 'files'
                or not editor.hasFocus() or not editor.text()):
            return False
        editor.clear()  # Same operation as the QLineEdit clear (×) button.
        event.accept()
        return True

    def _guard_rail_underlay_click(self, obj, event):
        """Prevent a circular wheel click from selecting the Exp row beneath.

        On Windows/Qt a masked/translucent child may pass its native double
        click to the underlying Exp viewport. Guard only the 60px ellipse;
        normal Exp/List clicks and normal wheel commands remain untouched.
        """
        if event.type() not in (QEvent.Type.MouseButtonPress,
                                QEvent.Type.MouseButtonRelease,
                                QEvent.Type.MouseButtonDblClick):
            return False
        if getattr(self, '_workspace_mode', None) != 'files':
            return False
        pad = getattr(self, 'rail_wheel', None)
        exp = getattr(self, 'embedded_files_exp', None)
        if pad is None or exp is None or not pad.isVisible():
            return False
        targets = (exp.tree, exp.tree.viewport(), self.middle.tree,
                   self.middle.tree.viewport())
        if obj not in targets:
            return False
        cursor = QCursor.pos()
        local = pad.mapFromGlobal(cursor)
        dx = local.x() - (pad.width() - 1) / 2.0
        dy = local.y() - (pad.height() - 1) / 2.0
        if (dx / (pad.width() / 2.0)) ** 2 + (dy / (pad.height() / 2.0)) ** 2 > 1.0:
            return False
        event.accept()
        pad.raise_()  # Keep the real ぐりぐり hit target above both viewports.
        return True

    def _launch_owns_keyboard_source(self, obj):
        """Match Launch/Remote AND their Tool/Popup children; not other apps."""
        if not isinstance(obj, QWidget):
            return False
        launcher = getattr(self, 'launcher', None)
        if launcher is None:
            return False
        remote = getattr(launcher, 'remote_window', None)
        widget = obj
        while widget is not None:
            if widget is self or widget is launcher or widget is remote:
                return True
            # Non-parented SlashExpMenu popups retain their Launcher owner.
            if getattr(widget, 'launcher', None) is launcher:
                return True
            try:
                widget = widget.parentWidget()
            except RuntimeError:
                # A native menu can be destroyed during parent traversal.
                return False
        return False

    def _finger_zero_is_text_entry(self, obj):
        """Leave text/number input and IME in control of the original keys."""
        focus = QApplication.focusWidget()
        for widget in (obj, focus):
            if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit,
                                   QAbstractSpinBox)):
                return True
            if isinstance(widget, QComboBox) and widget.isEditable():
                return True
            if getattr(widget, 'ime_composing', False):
                return True
        middle = getattr(self, 'middle', None)
        tree = getattr(middle, 'tree', None)
        if (tree is not None and obj in (tree, tree.viewport())
                and tree.state() == QAbstractItemView.State.EditingState):
            return True
        return False

    def _finger_zero_keyboard(self, obj, event):
        """Launch-local right-hand keys: 0=Enter, Ctrl+arrows=Tab/Esc/Home/End.

        All modal dialog fields use the same route; keypad 1 is NEVER
        intercepted (including in dialogs). Normal Tab/Shift+Tab keep working.
        Do not replay the original shortcut or emit a synthetic key release.
        """
        if event.type() not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return False
        if not self._launch_owns_keyboard_source(obj):
            return False
        action = finger_zero_action(event.key(), event.modifiers(),
                                    event.nativeVirtualKey())
        if action is None:
            if event.type() == QEvent.Type.KeyPress:
                self._finger_menu_context_pending = False
            return False
        if action == 'enter':
            # A WebEngine renderer must receive the original 0. Its menu components
            # own confirmation; native mapping is restricted to an active QMenu.
            focus = QApplication.focusWidget()
            popup = QApplication.activePopupWidget()
            if not any(isinstance(w,QMenu) for w in (obj,focus,popup)) or self._finger_zero_is_text_entry(obj):
                return False
        if (action == 'slash' or action == 'enter' or
                (action in ('tab', 'escape', 'home', 'end') and
                 not getattr(obj, 'ime_composing', False))):
            event.accept()
            if event.type() == QEvent.Type.KeyRelease or event.isAutoRepeat():
                return True
            if action == 'slash':
                self._finger_menu_context_pending = True
                self.launcher.toggle_slash_exp_shortcut()
            else:
                key = {'enter': Qt.Key.Key_Return,
                       'tab': Qt.Key.Key_Tab,
                       'escape': Qt.Key.Key_Escape,
                       'home': Qt.Key.Key_Home,
                       'end': Qt.Key.Key_End}[action]
                modifiers = Qt.KeyboardModifier.NoModifier
                QApplication.sendEvent(obj, QKeyEvent(QEvent.Type.KeyPress,
                                                      key, modifiers))
            return True
        # Text editors still type real keypad 0 and 1. Ctrl+arrows are
        # reserved for the Launch right-hand shortcuts.
        return False

    def _launch_action_menu_keyboard(self, obj, event):
        """Ctrl+Menu belongs to Launch, never to Windows or the / navigator.

        Windows can send KeyPress, a keyboard ContextMenu event, or both.
        Suppress the second delivery so one gesture opens only one menu.
        Do not steal shortcuts from unrelated applications or modal dialogs.
        """
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ContextMenu):
            return False
        if not self._launch_owns_keyboard_source(obj):
            return False
        # The global shortcut must not hijack a modal confirmation/editor.
        if QApplication.activeModalWidget() is not None:
            self._launch_action_context_pending = False
            return False
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            matched = is_ctrl_menu_key(event.key(), event.modifiers(),
                                       event.nativeVirtualKey())
            if matched:
                event.accept()
                if kind == QEvent.Type.KeyPress and not event.isAutoRepeat():
                    self._launch_action_context_pending = True
                    self.launcher.open_launch_action_menu(source=obj)
                return True
            if kind == QEvent.Type.KeyPress:
                self._launch_action_context_pending = False
        elif kind == QEvent.Type.ContextMenu:
            from PySide6.QtGui import QContextMenuEvent
            if event.reason() != QContextMenuEvent.Reason.Keyboard:
                return False
            pending = getattr(self, '_launch_action_context_pending', False)
            ctrl = bool(QApplication.keyboardModifiers() &
                        Qt.KeyboardModifier.ControlModifier)
            if pending or ctrl:
                self._launch_action_context_pending = False
                event.accept()
                if not pending:
                    self.launcher.open_launch_action_menu(source=obj)
                return True
        return False

    def eventFilter(self, obj, event):
        launch_action_menu_keyboard = getattr(self, '_launch_action_menu_keyboard', None)
        if callable(launch_action_menu_keyboard) and launch_action_menu_keyboard(obj, event):
            return True
        if self._finger_zero_keyboard(obj, event):
            return True
        # Windows may deliver the Menu key ONLY as QContextMenuEvent, or
        # deliver it after KeyPress. Support both without toggling / twice.
        # Real mouse context menus remain entirely native.
        if event.type() == QEvent.Type.ContextMenu:
            if self._launch_owns_keyboard_source(obj):
                from PySide6.QtGui import QContextMenuEvent
                if event.reason() == QContextMenuEvent.Reason.Keyboard:
                    if not getattr(self, '_finger_menu_context_pending', False):
                        self.launcher.toggle_slash_exp_shortcut()
                    self._finger_menu_context_pending = False
                    event.accept()
                    return True
        # Ctrl+G uses a non-activating native popup. Keys still arrive on
        # the Launcher-owned widget; route them before List/Exp arrow logic.
        if self.handle_directory_favorites_key(obj, event):
            return True
        # QHeaderView emits sectionResized for BOTH mouse drags and layout
        # changes. A mouse gesture is the only source of saved desired widths.
        header = getattr(self, '_middle_header_widget', None)
        exp_handle = getattr(self, '_files_exp_drag_handle', None)
        if obj in getattr(self, '_third_drag_handles', ()):
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                self._third_handle_dragging = True
            elif (event.type() == QEvent.Type.MouseButtonRelease
                  and event.button() == Qt.MouseButton.LeftButton):
                if self._third_handle_dragging:
                    self._third_width_committing = True
                    try:
                        self._save_active_preview_width()
                    finally:
                        self._third_width_committing = False
                self._third_handle_dragging = False
            elif event.type() == QEvent.Type.Hide:
                self._third_handle_dragging = False
        if obj is exp_handle:
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                self._exp_handle_dragging = True
            elif (event.type() == QEvent.Type.MouseButtonRelease
                  and event.button() == Qt.MouseButton.LeftButton):
                if getattr(self, '_exp_handle_dragging', False):
                    self._exp_handle_dragging = False
                    QTimer.singleShot(0, self._record_exp_handle_width)
        if header is not None and obj in (header, header.viewport()):
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                self._middle_header_mouse_down = True
            elif (event.type() == QEvent.Type.MouseButtonRelease
                  and event.button() == Qt.MouseButton.LeftButton):
                if self._middle_header_mouse_down:
                    self._middle_header_mouse_down = False
                    QTimer.singleShot(0, self._finish_middle_header_user_gesture)
            elif event.type() == QEvent.Type.Hide:
                self._middle_header_mouse_down = False
        if self._guard_rail_underlay_click(obj, event):
            return True
        if self.keyboard_files_shortcuts(obj, event):
            return True
        if self.clear_middle_search_on_escape(obj, event):
            return True
        if (event.type() == QEvent.Type.KeyPress and self.isVisible()
                and self._workspace_mode == 'files'
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                and event.key() == Qt.Key.Key_H
                and isinstance(obj, QWidget)
                and (obj.window() in (self.launcher, getattr(self.launcher, 'remote_window', None))
                     or self._files_keyboard_focus_area(obj) is not None)):
            self.show_middle_search_history()
            event.accept()
            return True
        # A global event can arrive between creating the history button and
        # assigning its QMenu in __init__. Do not enter the key adapter early.
        if (getattr(self, 'middle_search_history_button', None) is not None
                and getattr(self, 'middle_search_history_menu', None) is not None
                and self.handle_middle_search_history_key(obj, event)):
            return True
        if (event.type() == QEvent.Type.KeyPress and self.isVisible()
                and self._workspace_mode == 'files'
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                and event.key() == Qt.Key.Key_G
                and isinstance(obj, QWidget)
                and (obj.window() in (self.launcher, getattr(self.launcher, 'remote_window', None))
                     or self._files_keyboard_focus_area(obj) is not None)):
            self.show_directory_favorites()
            event.accept()
            return True
        if (obj is getattr(self, 'favorite_dropdown', None)
                and event.type() == QEvent.Type.KeyPress
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            if event.key() == Qt.Key.Key_Down:
                # Tab focuses the breadcrumb button; Down opens its history.
                # Ctrl+G now opens it directly and focuses the popup tree.
                if not self.favorite_popup.isVisible():
                    self.toggle_directory_favorites()
                else:
                    self.favorite_choices.setFocus(Qt.FocusReason.ShortcutFocusReason)
                event.accept()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.toggle_directory_favorites()
                event.accept()
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.hide_favorite_popup()
                event.accept()
                return True
        # The application-wide filter also receives clicks in the blank 1.5
        # lane, which Qt's inline editor does not see while kana holds focus.
        self._dismiss_middle_rename_on_outside_click(obj, event)
        self._restore_middle_rename_triggers_on_release(event)
        # Stop a wheel-armed shuriken BEFORE a normal Files List click or
        # right-click menu is dispatched. Never swallow the actual click.
        if (getattr(self, 'middle', None) is not None
                and obj is self.middle.tree.viewport()
                and event.type() == QEvent.Type.MouseButtonPress
                and event.button() in (Qt.MouseButton.LeftButton,
                                       Qt.MouseButton.RightButton)):
            self.launcher.stop_auto_shuriken_on_list_click()
        self._dismiss_middle_search_history_on_outside_click(obj, event)
        if (getattr(self, 'middle', None) is not None
                and obj is self.middle.tree.viewport()
                and event.type() == QEvent.Type.Resize):
            self._position_middle_empty_label()
            self._position_middle_parent_return_hint()
        if (obj is getattr(self, 'files_splitter', None) and
                event.type() in (QEvent.Type.Resize, QEvent.Type.Move,
                                 QEvent.Type.Show)):
            self.queue_rail_wheel_position()
            if event.type() == QEvent.Type.Resize:
                self._queue_exp_width_restore()
                panel = self._visible_third_column() if hasattr(self, 'browser_preview') else None
                if (panel is not None and not self._preview_maximized
                        and not getattr(self, '_third_handle_dragging', False)):
                    self._queue_preview_owner_restore(
                        panel, self._active_third_owner(panel))
            # Keep Exp/List at their minimum when the Launch window itself
            # is resized *during* Launch-local third-column maximization.
            if (event.type() == QEvent.Type.Resize and
                    getattr(self, '_preview_maximized', False) and
                    not getattr(self, '_maximized_resize_pending', False)):
                self._maximized_resize_pending = True
                QTimer.singleShot(0, self._after_maximized_splitter_resize)
        if (obj is getattr(self, 'remote_15_lane', None) and
                event.type() in (QEvent.Type.Resize, QEvent.Type.Move,
                                 QEvent.Type.Show)):
            # Defer to the settled splitter geometry (Qt can issue several
            # intermediate events while restoring widths).
            self.launcher.queue_remote_15_alignment()
        if (obj is getattr(self, 'middle_search_bar', None) and
                event.type() == QEvent.Type.Resize):
            self._align_embedded_exp_header()
            self._align_files_list_title_width()
        if (obj is getattr(self, 'left', None) and
                event.type() == QEvent.Type.Resize):
            self._align_files_list_title_width()
        if (self.isVisible() and self._workspace_mode == 'files'
                and event.type() == QEvent.Type.Wheel
                and obj in (self.middle.tree.viewport(),
                            self.middle.tree.verticalScrollBar())):
            self._sync_remote_area_after_mouse_press('directory')
        if (event.type() == QEvent.Type.Wheel and self.isVisible() and
                self.wheel_workspace_page_buttons(obj, event)):
            event.accept()
            return True
        if (event.type() == QEvent.Type.Wheel and self.isVisible() and
                self._zone_wheel_source(obj) and
                self.wheel_zone_navigation.wheel_is_locked()):
            event.accept()
            return True  # Ignore momentum across an inter-area warp.
        if (event.type() == QEvent.Type.Wheel and self.isVisible() and
                obj is getattr(getattr(self, 'middle', None), 'back', None) and
                self.wheel_back_button(event)):
            event.accept()
            return True
        if (event.type() == QEvent.Type.Wheel and self.isVisible() and
                self.wheel_directory_favorite_history(obj, event)):
            event.accept()
            return True
        if (obj is getattr(self, 'middle_back_lane', None) and
                event.type() == QEvent.Type.Wheel and
                self.wheel_middle_from_tonton_lane(event)):
            # The lane is a separate QWidget: Qt will not deliver its wheel
            # to the Files List tree without this explicit handoff.
            event.accept()
            return True
        if (obj is getattr(self, 'middle_back_lane', None) and
                event.type() == QEvent.Type.ContextMenu):
            self.show_lane_new_menu(event.globalPos())
            event.accept()
            return True
        if self.handle_middle_back_double_click(obj, event):
            return True
        if (getattr(self, 'left', None) is not None and
                obj is self.left.tree.viewport() and
                event.type() == QEvent.Type.MouseMove and
                self._files_warp_global is not None):
            position = event.globalPosition().toPoint()
            warp = self._files_warp_global
            self._files_warp_global = None
            if is_warp_generated_mouse_move((position.x(), position.y()), warp):
                event.accept()
                return True
        if (getattr(self, 'left', None) is not None and
                obj is self.left.tree.viewport() and
                event.type() == QEvent.Type.MouseMove):
            self._files_edge_follow_active = False
        if (getattr(self, 'middle', None) is not None and
                obj is self.middle.tree.viewport() and
                event.type() == QEvent.Type.MouseMove and
                self._middle_warp_global is not None):
            position = event.globalPosition().toPoint()
            warp = self._middle_warp_global
            self._middle_warp_global = None
            if is_warp_generated_mouse_move((position.x(), position.y()), warp):
                event.accept()
                return True
        if (getattr(self, 'right', None) is not None and
                obj is self.right.tree.viewport() and
                event.type() == QEvent.Type.MouseMove and
                self._bookmark_warp_global is not None):
            position = event.globalPosition().toPoint()
            warp = self._bookmark_warp_global
            # QCursor.setPos() can generate a synthetic Qt mouse-move event.
            # Do not mistake that for an intentional user hover operation.
            self._bookmark_warp_global = None
            if is_warp_generated_mouse_move((position.x(), position.y()), warp):
                event.accept()
                return True
        if (getattr(self, 'middle', None) is not None
                and obj is self.middle.tree.viewport()
                and event.type() == QEvent.Type.MouseMove
                and self._middle_vdi_anchor_pos is not None
                and not getattr(self.launcher, 'pointer_warp_enabled', True)):
            # A genuine mouse move chooses a new physical anchor. Ignore
            # synthetic/hover notifications at the unchanged screen position.
            position = event.globalPosition().toPoint()
            if position != self._middle_vdi_anchor_pos:
                self._middle_vdi_anchor_pos = None
        if (getattr(self, 'right', None) is not None
                and obj is self.right.tree.viewport()
                and event.type() == QEvent.Type.MouseMove):
            self._bookmark_edge_follow_active = False
        # Combo-like behavior: dismiss favorites on an unrelated click, but
        # don't consume the click or interfere with file/keyboard actions.
        if (hasattr(self, 'favorite_popup') and self.favorite_popup.isVisible()
                and event.type() == QEvent.Type.MouseButtonPress
                and isinstance(obj, QWidget) and obj.window() is self.launcher
                and obj is not self.favorite_dropdown
                and not self.favorite_dropdown.isAncestorOf(obj)
                and obj is not self.favorite_popup
                and not self.favorite_popup.isAncestorOf(obj)):
            self.hide_favorite_popup()
        if (event.type() == QEvent.Type.Wheel and self.isVisible()
                and obj in (self.left.tree, self.left.tree.viewport())
                and not self._files_first_wan_enabled):
            if self.wheel_files_first_column(event):
                event.accept()
                return True
        if (event.type() == QEvent.Type.Wheel and self.isVisible()
                and obj in (self.right.tree, self.right.tree.viewport())
                and not getattr(self.launcher, 'bookmark_wan_enabled', True)):
            if self.wheel_bookmarks_first_level(event):
                event.accept()
                return True
        if (self.isVisible() and any(b.isVisible() for b in self.root_buttons)
                and obj in (self.root_widget, self.toolbar_scroller.viewport(),
                            self.toolbar_scroller)
                and event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton):
            # The second-level toolbar is mostly empty when it has just a
            # few buttons. A click on that *blank* region focuses the first
            # button, not an arbitrary previous button or its cascade.
            # Actual button clicks are delivered to the QPushButtons above.
            self.launcher.close_cascade_for_main_interaction()
            self._wheel_root_id = self.root_rows[0].get('item_id')
            for index, button in enumerate(self.root_buttons):
                button.setChecked(index == 0)
            self.focus_root(index=0)
            event.accept()
            return True
        if (event.type() == QEvent.Type.Wheel and self.isVisible()
                and any(b.isVisible() for b in self.root_buttons)
                and (obj in self.root_buttons or
                     obj in (self.root_widget, self.toolbar_scroller,
                             self.toolbar_scroller.viewport()))):
            if self.wheel_first_level(event, obj):
                event.accept()
                return True
        return super().eventFilter(obj, event)

    def wheel_middle_from_tonton_lane(self, event):
        """Route plain wheel input on the 24px tonton lane to Files List.

        The physical pointer position chooses List as the operation target.
        Reuse the EXACT tree wheel path (fast hybrid / Remote parity / native
        WAN), without synthesizing a key, moving the pointer or changing the
        existing lane click/double-click/drag semantics.
        """
        if (not self.isVisible() or self._workspace_mode != 'files' or
                event.modifiers() != Qt.KeyboardModifier.NoModifier or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return False
        if not (event.angleDelta().y() or event.pixelDelta().y()):
            return False
        self._sync_remote_area_after_mouse_press('directory')
        self._middle_lane_wheel_active = True
        try:
            self.middle.tree.wheelEvent(event)
        finally:
            self._middle_lane_wheel_active = False
        return True

    def wheel_middle_fast_hybrid(self, event):
        """Files List: Remoteのノッチ応答 + スクロール優先 + 旧WANの端追従。

        スクロール中は正式な currentItem を変更しない。「相手が
        ポインターの下へ来る」状態を維持する。スクロールできなくなった
        入力だけ既存の wheel_middle_at_edge に渡し、従来どおり
        ホバー行を起点に追従する（フォルダーを勝手に開かない）。
        """
        shuriken_trace = globals().get('shuriken_trace', lambda *a, **kw: None)
        shuriken_bar_state = globals().get('shuriken_bar_state', lambda *a, **kw: {})
        if (not self.isVisible() or self._workspace_mode != 'files'
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or self.middle.tree.state() == QAbstractItemView.State.EditingState):
            shuriken_trace('list_wheel_skip', reason='view_modifier_button_or_edit',
                           view_visible=self.isVisible(), workspace=self._workspace_mode)
            return False
        tree = self.middle.tree
        if not tree.topLevelItemCount():
            shuriken_trace('list_wheel_skip', reason='empty_list')
            return False
        angle, pixels = event.angleDelta().y(), event.pixelDelta().y()
        if not angle and not pixels:
            shuriken_trace('list_wheel_skip', reason='zero_delta')
            return False
        (self._middle_parity_angle_remainder,
         self._middle_parity_pixel_remainder,
         steps) = consume_remote_like_wheel(
            self._middle_parity_angle_remainder,
            self._middle_parity_pixel_remainder, angle, pixels)
        shuriken_trace('list_wheel', angle=angle, pixels=pixels, steps=steps,
                       pointer_warp=getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', None),
                       **shuriken_bar_state(tree.verticalScrollBar(),
                                           row_count=tree.topLevelItemCount()))
        if not steps:
            return True  # 高精度ホイールの端数は保留（Qtへ二重送信しない）。

        # Shuriken owns its activation and flight input; the ordinary
        # scrollbar-first hybrid is untouched until a fast gesture arms it.
        auto_handler = getattr(getattr(self, 'launcher', None), 'shuriken_wheel_list_input', None)
        if callable(auto_handler) and auto_handler(steps, source='list'):
            shuriken_trace('list_wheel_owned_by_flight', steps=steps)
            return True

        bar = tree.verticalScrollBar()
        before = bar.value()
        per_notch = (LIST_WHEEL_SCROLL_PIXELS_PER_NOTCH
                     or max(1, bar.singleStep()))
        after, remaining = plan_hybrid_scroll(
            before, bar.minimum(), bar.maximum(), steps, per_notch)
        shuriken_trace('list_wheel_hybrid', steps=steps, from_pos=before,
                       target_pos=after, remaining=remaining, per_notch=per_notch)
        if after != before:
            bar.setValue(after)  # 1イベント1回のみ。currentItemを変えない。
            # 旧WANの「実際にスクロールした場合」の後処理をそのまま利用。
            self.wheel_middle_at_edge(event, before, bar.value())
        if remaining:
            # 旧WANの「スクロールできない端でだけ追従」を再利用する。
            # 同一イベントで端に到達しても、残ったノッチ分を引き継ぐ。
            # 既存処理の符号は +下 / -上、Remoteノッチは +上 / -下。
            at = bar.value()
            self.wheel_middle_at_edge(event, at, at, movement_override=-remaining)
        return True

    def wheel_middle_like_remote_button(self, event):
        """Experimental Files List wheel: follow Remote ぐりぐり current steps.

        This deliberately bypasses *native* List scrolling while the mode is
        enabled, to compare the two input paths at the same one-row-per-notch
        semantics. The original scroll-then-follow hybrid is the OFF fallback.
        Other panes, popup context menus, and the Remote wheel are untouched.
        """
        if (not self.isVisible() or self._workspace_mode != 'files'
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or self.middle.tree.state() == QAbstractItemView.State.EditingState):
            return False  # Preserve Qt's normal modifiers/editors.
        tree = self.middle.tree
        if not tree.topLevelItemCount():
            return False
        angle, pixels = event.angleDelta().y(), event.pixelDelta().y()
        if not angle and not pixels:
            return False
        (self._middle_parity_angle_remainder,
         self._middle_parity_pixel_remainder,
         steps) = consume_remote_like_wheel(
            self._middle_parity_angle_remainder,
            self._middle_parity_pixel_remainder, angle, pixels)
        if not steps:
            return True  # A high-resolution partial notch: do not native-scroll.

        # Same direct row-selection helper as Launcher.remote_command for List.
        # Do not go via remote_command: it may be owned by a popup/menu instead.
        self.ensure_middle_current_selection()
        item = None
        for _ in range(abs(steps)):
            item = move_tree_selection(tree, -1 if steps > 0 else 1)
        if item is None:
            return True
        # Direct mouse-wheel use, unlike Remote pad navigation, can follow the
        # selected row with the pointer. The existing coalesced follower guards
        # against stale targets, mouse buttons and pointer movement elsewhere.
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        if getattr(self.launcher, 'pointer_warp_enabled', True):
            self._middle_follow_pending = item
            if not self._middle_follow_scheduled:
                self._middle_follow_scheduled = True
                QTimer.singleShot(0, self.follow_middle_pointer)
        return True

    def wheel_middle_at_edge(self, event, scroll_before, scroll_after,
                             movement_override=None):
        """WAN fallback: native scroll first, cursor-follow at a real edge.

        No click, folder preview/expansion, activation, or file operations.
        Keep Ctrl/Shift wheel and active inline editors unchanged.
        """
        hold = getattr(self, '_middle_back_hold', None)
        if (not self.isVisible() or
                event.modifiers() != Qt.KeyboardModifier.NoModifier or
                QApplication.mouseButtons() != Qt.MouseButton.NoButton or
                self.middle.tree.state() == QAbstractItemView.State.EditingState):
            self._wheel_middle_delta = 0
            if hold is not None:
                hold.reset()
            return False
        tree = self.middle.tree
        if not tree.topLevelItemCount():
            self._wheel_middle_delta = 0
            if hold is not None:
                hold.reset()
            return False
        # Any real scroll is Target Flow: keep the OS cursor where it is.
        if scroll_before != scroll_after:
            self._middle_vdi_anchor_pos = None
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('directory-last')
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('directory-first')
            self._wheel_middle_delta = 0
            self._middle_follow_pending = None
            if hold is not None:
                hold.reset()
            return False
        angle = event.angleDelta().y()
        pixels = event.pixelDelta().y()
        if movement_override is None:
            pending, movement = wheel_steps(self._wheel_middle_delta, angle, pixels)
            self._wheel_middle_delta = pending
        else:
            # Fast hybrid already converted the physical wheel to Remote
            # notches. Do not count those notches again in the old WAN.
            self._wheel_middle_delta = 0
            movement = movement_override
        if not movement:
            return bool(angle or pixels)  # Incomplete high-res wheel step.
        scrollbar = tree.verticalScrollBar()
        if not can_follow_at_edge(scroll_before, scroll_after,
                                  scrollbar.minimum(), scrollbar.maximum(), movement):
            self._wheel_middle_delta = 0
            if hold is not None:
                hold.reset()
            return False
        viewport = tree.viewport()
        cursor_local = viewport.mapFromGlobal(QCursor.pos())
        lane_wheel = getattr(self, '_middle_lane_wheel_active', False)
        if not lane_wheel and not viewport.rect().contains(cursor_local):
            if hold is not None:
                hold.reset()
            return False
        # Normally the cursor's hovered item anchors the first edge step.
        # With pointer-warp OFF, however, Qt can scroll the viewport again
        # while selecting a row; a later wheel event sees the same physical
        # pointer over an *earlier* item. Restarting from that hover made a
        # down-wheel selection run UP 5-6 rows, over and over. Guard the
        # requested navigation direction even if a scroll/reset invalidates
        # the previous VDI anchor. This doesn't touch the fast scrollbar or
        # the autonomous shuriken animation at all.
        # The lane lies OUTSIDE the file cells. It has no hovered file row:
        # use the existing current row rather than looking through the lane
        # into an unrelated viewport cell.
        hovered = None if lane_wheel else tree.itemAt(cursor_local)
        cursor_global = QCursor.pos()
        pointer_off = not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True)
        selected = tree.currentItem()
        if pointer_off:
            current_index = (tree.indexOfTopLevelItem(selected)
                             if selected is not None else None)
            hover_index = (tree.indexOfTopLevelItem(hovered)
                           if hovered is not None else None)
            # Keep the 1-row precision once an edge-follow run has started.
            # If Qt resets the anchor while moving the scrollbar, fall back
            # to a directional guard rather than the older hovered row.
            if (getattr(self, '_middle_vdi_anchor_pos', None) == cursor_global
                    and current_index is not None and current_index >= 0):
                index = current_index
            else:
                index = monotonic_edge_anchor(current_index, hover_index, movement)
            if index is None:
                return True
        else:
            current = hovered if hovered is not None else selected
            if current is None:
                return True
            index = tree.indexOfTopLevelItem(current)
            if index < 0:
                return True
        target = root_wheel_target(index, movement, tree.topLevelItemCount())
        # Count only extra upward input AFTER the first row has become current.
        # The last wheel event used to *reach* row 0 is never counted.
        at_first = (index == 0 and movement < 0 and
                    tree.currentItem() is tree.topLevelItem(0) and
                    cursor_local.y() >= 0)
        legacy_hold_fired = False
        if hold is not None and hold.feed(at_first, abs(movement)):
            legacy_hold_fired = True
        navigator = getattr(self, 'wheel_zone_navigation', None)
        if (navigator is not None and
                navigator.feed('directory-first', at_first, abs(movement))):
            self.zone_jump('back')
            return True
        if navigator is None and legacy_hold_fired:
            self.schedule_middle_back_pointer(cursor_global=QCursor.pos())
            return True
        at_last = (index == tree.topLevelItemCount() - 1 and movement > 0
                   and tree.currentItem() is tree.topLevelItem(index))
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('directory-last', at_last, abs(movement))):
            self.zone_jump('bookmarks')
            return True
        if target is None or target == index:
            return True  # Stop at first/last file; no wrap and no warp.
        item = tree.topLevelItem(target)
        # A wheel step is navigation, not a filesystem operation.  Do not
        # invoke choose_middle(), activate_row(), or itemClicked handlers.
        # Wheel navigation should visibly mark the current row. Preserve an
        # existing Ctrl/Shift multi-selection rather than silently discarding
        # the user's file selection while browsing.
        preserve_multi = len(tree.selectedItems()) > 1
        if not preserve_multi:
            tree.clearSelection()
        tree.setCurrentItem(item)
        if not preserve_multi:
            item.setSelected(True)
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        if lane_wheel:
            # Keep the pointer parked on the thin rail, so the next wheel
            # event still operates Files List rather than a hovered file cell.
            self._middle_follow_pending = None
            return True
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            self._middle_vdi_anchor_pos = cursor_global
            return True
        self._middle_follow_pending = item
        if not self._middle_follow_scheduled:
            self._middle_follow_scheduled = True
            QTimer.singleShot(0, self.follow_middle_pointer)
        return True

    def follow_middle_pointer(self):
        """Move vertically onto the newly current visible file row."""
        self._middle_follow_scheduled = False
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            self._middle_follow_pending = None
            return
        item = self._middle_follow_pending
        self._middle_follow_pending = None
        tree = self.middle.tree
        if (item is None or not self.isVisible() or not tree.isVisible()
                or tree.currentItem() is not item
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        viewport = tree.viewport()
        position = QCursor.pos()
        local = viewport.mapFromGlobal(position)
        if not viewport.rect().contains(local):
            return  # User has already moved elsewhere.
        bounds = tree.visualItemRect(item)
        target = cursor_target((viewport.width(), viewport.height()),
                               (bounds.left(), bounds.top(), bounds.width(), bounds.height()),
                               local.x())
        if target is None:
            return
        destination = viewport.mapToGlobal(QPoint(*target))
        if destination == position:
            return
        self._middle_warp_global = (destination.x(), destination.y())
        QCursor.setPos(destination)

    def schedule_middle_back_pointer(self, cursor_global):
        # Warp to Back without clicking, only if the pointer has not moved.
        self._middle_back_warp_pending = cursor_global
        QTimer.singleShot(0, self.follow_middle_back_pointer)

    def follow_middle_back_pointer(self):
        original = self._middle_back_warp_pending
        self._middle_back_warp_pending = None
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            return
        if (original is None or not self.isVisible()
                or not self.middle.back.isVisible() or not self.middle.back.isEnabled()
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton
                or QCursor.pos() != original):
            return
        viewport = self.middle.tree.viewport()
        if not viewport.rect().contains(viewport.mapFromGlobal(original)):
            return
        button = self.middle.back
        destination = button.mapToGlobal(button.rect().center())
        if destination != original:
            QCursor.setPos(destination)  # Never synthesize a click or Back action.

    def sync_first_files_hover_from_cursor(self):
        """In Target Flow, preview the folder that came beneath the cursor."""
        self._files_scroll_hover_scheduled = False
        if not self.isVisible():
            return
        tree = self.left.tree
        viewport = tree.viewport()
        position = viewport.mapFromGlobal(QCursor.pos())
        if not viewport.rect().contains(position):
            return
        item = tree.itemAt(position)
        if item is not None and item is not tree.currentItem():
            tree.setCurrentItem(item)
            self.choose_files(item, 0)  # Preview, never launch or activate.

    def wheel_files_at_edge(self, event, scroll_before, scroll_after):
        """Files first column: Target Flow if scrollbar moves, else Follow.

        Folder preview is kept, but an actual command is never executed by
        the wheel. The middle pane, clicks and drag operations are unchanged.
        """
        if (not self.isVisible()
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            self._wheel_files_delta = 0
            return False
        tree = self.left.tree
        if not tree.topLevelItemCount():
            self._wheel_files_delta = 0
            return False
        if scroll_before != scroll_after:
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('files-last')
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('files-first')
            self._files_edge_follow_active = False
            self._wheel_files_delta = 0
            self._files_follow_pending = None
            if not self._files_scroll_hover_scheduled:
                self._files_scroll_hover_scheduled = True
                QTimer.singleShot(0, self.sync_first_files_hover_from_cursor)
            return False
        pending, movement = wheel_steps(
            self._wheel_files_delta, event.angleDelta().y(), event.pixelDelta().y())
        self._wheel_files_delta = pending
        if not movement:
            return bool(event.angleDelta().y() or event.pixelDelta().y())
        scrollbar = tree.verticalScrollBar()
        if not can_follow_at_edge(scroll_before, scroll_after,
                                  scrollbar.minimum(), scrollbar.maximum(), movement):
            self._wheel_files_delta = 0
            return False
        viewport = tree.viewport()
        position = viewport.mapFromGlobal(QCursor.pos())
        if not viewport.rect().contains(position):
            return False
        hovered = tree.itemAt(position)
        current = (tree.currentItem() if self._files_edge_follow_active
                   else hovered or tree.currentItem())
        index = tree.indexOfTopLevelItem(current) if current is not None else -1
        if index < 0:
            return True
        target = root_wheel_target(index, movement, tree.topLevelItemCount())
        at_first = (index == 0 and movement < 0 and
                    tree.currentItem() is tree.topLevelItem(0))
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('files-first', at_first, abs(movement))):
            self.zone_jump('roots', position='last')
            return True
        at_last = (index == tree.topLevelItemCount() - 1 and movement > 0
                   and tree.currentItem() is tree.topLevelItem(index))
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('files-last', at_last, abs(movement))):
            self.zone_jump('directory')
            return True
        if target is None or target == index:
            return True
        item = tree.topLevelItem(target)
        tree.setCurrentItem(item)
        tree.scrollToItem(item)
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        self._files_edge_follow_active = True
        self.choose_files(item, 0)  # Existing preview only.
        self._files_follow_pending = item
        if not self._files_follow_scheduled:
            self._files_follow_scheduled = True
            QTimer.singleShot(0, self.follow_first_files_pointer)
        return True

    def follow_first_files_pointer(self):
        """Keep the pointer on the previewed Files root at the scroll edge."""
        self._files_follow_scheduled = False
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            self._files_follow_pending = None
            return
        item = self._files_follow_pending
        self._files_follow_pending = None
        tree = self.left.tree
        if (item is None or not self.isVisible() or not tree.isVisible()
                or tree.currentItem() is not item
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        viewport = tree.viewport()
        position = QCursor.pos()
        local = viewport.mapFromGlobal(position)
        if not viewport.rect().contains(local):
            return
        bounds = tree.visualItemRect(item)
        target = cursor_target((viewport.width(), viewport.height()),
                               (bounds.left(), bounds.top(), bounds.width(), bounds.height()),
                               local.x())
        if target is None:
            return
        destination = viewport.mapToGlobal(QPoint(*target))
        if destination != position:
            self._files_warp_global = (destination.x(), destination.y())
            QCursor.setPos(destination)

    def wheel_files_first_column(self, event):
        """Browse first-column folders by wheel without scrolling other panes.

        Reuse choose_files(), the same preview as a click/Up/Down key.  This
        never calls execute()/activate(), even for an authored command row.
        """
        tree = self.left.tree
        count = tree.topLevelItemCount()
        if not count or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        angle = event.angleDelta().y()
        delta = angle if angle else event.pixelDelta().y() * 3
        if not delta:
            return False
        self._wheel_files_delta += delta
        steps = int(abs(self._wheel_files_delta) // 120)
        if not steps:
            return True  # Precision touchpad: wait for one complete step.
        direction = -1 if self._wheel_files_delta > 0 else 1
        self._wheel_files_delta -= (1 if self._wheel_files_delta > 0 else -1) * steps * 120
        current = tree.currentItem()
        index = tree.indexOfTopLevelItem(current) if current is not None else -1
        if index < 0:
            index = 0
        target = root_wheel_target(index, direction * steps, count)
        if target is None or target == index:
            return True  # Stop at the ends; never scroll the folder list.
        item = tree.topLevelItem(target)
        tree.setCurrentItem(item)
        tree.scrollToItem(item)  # Keep the current row visible in long lists.
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        row = self.row_data(item)
        if row and row.get('item_kind') in ('category', 'directory'):
            self.choose_files(item, 0)
        return True

    def set_bookmark_wan(self, enabled):
        """Swap Bookmarks between native-scroll WAN and the legacy Follow mode."""
        self._wheel_bookmark_delta = 0
        self._bookmark_edge_follow_active = False
        self.cancel_bookmark_pointer_follow()
        self.cancel_bookmark_hover()
        self.right.tree.adaptive_wheel_callback = (
            self.wheel_bookmarks_at_edge if enabled else None)

    def cancel_bookmark_hover(self):
        self._bookmark_hover_item = None
        self._bookmark_hover_timer.stop()

    def hover_bookmark_first_level(self, item, _column):
        """True mouse hover also previews folders, without executing links."""
        if (not getattr(self.launcher, 'bookmark_wan_enabled', True)
                or getattr(self.launcher, 'folder_open_mode', 'single') == 'double'
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        # A genuinely new hover target takes priority over an edge-follow
        # sequence (synthesized pointer moves are filtered upstream).
        self._bookmark_edge_follow_active = False
        self.request_bookmark_hover(item)

    def request_bookmark_hover(self, item):
        """Keep the current row at the cursor; debounce cascade expansion.

        Normal scroll moves the *content* beneath the pointer, so itemEntered
        is not always emitted. Both wheel and mouse hover call this function.
        """
        tree = self.right.tree
        if (item is None or tree.indexOfTopLevelItem(item) < 0
                or self.row_data(item) is None):
            self.cancel_bookmark_hover()
            self.launcher.close_cascade_for_main_interaction()
            return
        if tree.currentItem() is not item:
            tree.setCurrentItem(item)
        if self._bookmark_hover_item is item and self._bookmark_hover_timer.isActive():
            return
        self._bookmark_hover_item = item
        # Rapid wheel movement should not open a cascade for every row that
        # briefly passes under the stationary cursor.
        self._bookmark_hover_timer.start(230)

    def open_bookmark_hover(self):
        """Preview the settled hovered folder to the right; links stay inert."""
        item = self._bookmark_hover_item
        self._bookmark_hover_item = None
        if (item is None or not self.isVisible()
                or getattr(self.launcher, 'folder_open_mode', 'single') == 'double'
                or not getattr(self.launcher, 'bookmark_wan_enabled', True)):
            return
        tree = self.right.tree
        viewport = tree.viewport()
        pos = viewport.mapFromGlobal(QCursor.pos())
        if (not viewport.rect().contains(pos) or tree.itemAt(pos) is not item
                or tree.indexOfTopLevelItem(item) < 0):
            return
        row = self.row_data(item)
        if row and row.get('item_kind') in ('category', 'directory'):
            menu = getattr(self.launcher, 'menu', None)
            if (menu is None or not menu.isVisible()
                    or getattr(menu, 'return_focus_item', None) is not item):
                self.choose_bookmark(item, 0)  # Preview only, never execute.
        else:
            self.launcher.close_cascade_for_main_interaction()

    def sync_bookmark_hover_from_cursor(self):
        """Update hover after Qt has applied native scrollbar movement."""
        self._bookmark_scroll_hover_scheduled = False
        if (not self.isVisible()
                or not getattr(self.launcher, 'bookmark_wan_enabled', True)):
            return
        tree = self.right.tree
        viewport = tree.viewport()
        pos = viewport.mapFromGlobal(QCursor.pos())
        if viewport.rect().contains(pos):
            self.request_bookmark_hover(tree.itemAt(pos))

    def wheel_bookmarks_at_edge(self, event, scroll_before, scroll_after):
        """WAN: native Bookmarks scroll first; follow only at a real edge.

        Do not activate URLs or automatically expand directories per notch.
        Folder previews are ordinary (debounced) hover behavior instead.
        """
        if (not self.isVisible()
                or event.modifiers() != Qt.KeyboardModifier.NoModifier
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            self._wheel_bookmark_delta = 0
            return False
        tree = self.right.tree
        if not tree.topLevelItemCount():
            self._wheel_bookmark_delta = 0
            return False
        if scroll_before != scroll_after:
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('bookmarks-last')
            getattr(self, 'wheel_zone_navigation', None) and self.wheel_zone_navigation.reset('bookmarks-first')
            self._bookmark_edge_follow_active = False
            # Target Flow: content flows beneath a stationary pointer. Hover
            # after the native scroll, not at the pre-scroll item position.
            self._wheel_bookmark_delta = 0
            self.cancel_bookmark_pointer_follow()
            if not self._bookmark_scroll_hover_scheduled:
                self._bookmark_scroll_hover_scheduled = True
                QTimer.singleShot(0, self.sync_bookmark_hover_from_cursor)
            return False
        pending, movement = wheel_steps(
            self._wheel_bookmark_delta, event.angleDelta().y(), event.pixelDelta().y())
        self._wheel_bookmark_delta = pending
        if not movement:
            return bool(event.angleDelta().y() or event.pixelDelta().y())
        scrollbar = tree.verticalScrollBar()
        if not can_follow_at_edge(scroll_before, scroll_after,
                                  scrollbar.minimum(), scrollbar.maximum(), movement):
            self._wheel_bookmark_delta = 0
            return False
        viewport = tree.viewport()
        pos = viewport.mapFromGlobal(QCursor.pos())
        if not viewport.rect().contains(pos):
            return False
        hovered = tree.itemAt(pos)
        if hovered is not None and self.row_data(hovered) is None:
            hovered = None  # Section headings must never drive navigation.
        # After the first edge step, keep navigating the current row even
        # when Follow was switched OFF or a deferred pointer warp is pending.
        # Otherwise consecutive notches would repeatedly target one row.
        current = (tree.currentItem() if self._bookmark_edge_follow_active
                   else hovered or tree.currentItem())
        index = tree.indexOfTopLevelItem(current) if current is not None else -1
        if index < 0:
            return True
        indices = [i for i in range(tree.topLevelItemCount())
                   if self.row_data(tree.topLevelItem(i)) is not None]
        if not indices:
            return True
        position = indices.index(index) if index in indices else 0
        target = indices[root_wheel_target(position, movement, len(indices))]
        at_first = (index == indices[0] and movement < 0 and
                    tree.currentItem() is tree.topLevelItem(indices[0]))
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('bookmarks-first', at_first, abs(movement))):
            self.zone_jump('directory', position='last')
            return True
        at_last = (index == indices[-1] and movement > 0
                   and tree.currentItem() is tree.topLevelItem(index))
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('bookmarks-last', at_last, abs(movement))):
            self.zone_jump('pages')
            return True
        if target is None or target == index:
            return True
        item = tree.topLevelItem(target)
        tree.setCurrentItem(item)
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        self._bookmark_edge_follow_active = True
        self.request_bookmark_hover(item)
        if getattr(self.launcher, 'bookmark_pointer_follow', False):
            self.schedule_bookmark_pointer_follow(item)
        return True

    def wheel_bookmarks_first_level(self, event):
        """Wheel through top-level bookmarks; scrollbar drag stays available.

        This right-hand QTreeWidget contains *only* first-level rows.  Child
        categories open in separate existing cascade columns, whose native
        scrolling is unaffected.  One 120-unit notch moves one item; tiny
        precision touchpad deltas accumulate.  No URL or command is run.
        """
        tree = self.right.tree
        count = tree.topLevelItemCount()
        if not count:
            return False
        # Never let modifiers accidentally restore scroll inside this pane.
        # For bulk scrolling the user can drag the native scrollbar thumb.
        if event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return True
        angle = event.angleDelta().y()
        delta = angle if angle else event.pixelDelta().y() * 3
        if not delta:
            return True
        self._wheel_bookmark_delta += delta
        steps = int(abs(self._wheel_bookmark_delta) // 120)
        if not steps:
            return True
        direction = -1 if self._wheel_bookmark_delta > 0 else 1
        self._wheel_bookmark_delta -= (1 if self._wheel_bookmark_delta > 0 else -1) * steps * 120
        current = tree.currentItem()
        index = tree.indexOfTopLevelItem(current) if current is not None else -1
        indices = [i for i in range(count)
                   if self.row_data(tree.topLevelItem(i)) is not None]
        if not indices:
            return True
        if index not in indices:
            index = indices[0]
        target = indices[root_wheel_target(indices.index(index), direction * steps, len(indices))]
        # The older Bookmark Follow mode retains the same lower-edge Wheel Tab
        # destination, even if the user disables the Hybrid A/B experiment.
        at_last = index == indices[-1] and direction > 0 and target == index
        navigation = getattr(self, 'wheel_zone_navigation', None)
        at_first = index == indices[0] and direction < 0 and target == index
        if navigation is not None and navigation.feed('bookmarks-first', at_first, steps):
            self.zone_jump('directory', position='last')
            return True
        if navigation is not None and navigation.feed('bookmarks-last', at_last, steps):
            self.zone_jump('pages')
            return True
        if target is None or target == index:
            return True  # Stop at both ends; no scroll and no repeated popup.
        item = tree.topLevelItem(target)
        tree.setCurrentItem(item)
        tree.scrollToItem(item)  # Auto-follow beyond the visible rows.
        tree.setFocus(Qt.FocusReason.MouseFocusReason)
        row = self.row_data(item)
        if row and row.get('item_kind') in ('category', 'directory'):
            # Preview a folder using the original cascade; never execute it.
            self.choose_bookmark(item, 0)
            # The cascade is a non-grabbing Qt.Tool window. Keep the outline
            # and subsequent wheel navigation anchored to the bookmarks pane.
            tree.setFocus(Qt.FocusReason.MouseFocusReason)
        else:
            # Leaving a folder for a URL should dismiss its stale preview.
            self.launcher.close_cascade_for_main_interaction()
        if getattr(self.launcher, 'bookmark_pointer_follow', False):
            self.schedule_bookmark_pointer_follow(item)
        return True

    def cancel_bookmark_pointer_follow(self):
        """Cancel a pending warp (e.g. when the user switches modes)."""
        self._bookmark_follow_pending = None
        self._bookmark_warp_global = None

    def schedule_bookmark_pointer_follow(self, item):
        """Coalesce rapid wheel events so only the newest selection moves."""
        self._bookmark_follow_pending = item
        if not self._bookmark_follow_scheduled:
            self._bookmark_follow_scheduled = True
            QTimer.singleShot(0, self.follow_bookmark_pointer)

    def follow_bookmark_pointer(self):
        """Move the OS cursor onto selected row, but never click or activate."""
        self._bookmark_follow_scheduled = False
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            self._bookmark_follow_pending = None
            return
        item = self._bookmark_follow_pending
        self._bookmark_follow_pending = None
        tree = self.right.tree
        if (item is None or not getattr(self.launcher, 'bookmark_pointer_follow', False)
                or not self.isVisible() or not tree.isVisible()
                or tree.currentItem() is not item
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        viewport = tree.viewport()
        current_global = QCursor.pos()
        current_local = viewport.mapFromGlobal(current_global)
        # If the user moved off Bookmarks since the wheel event, do not jump.
        if not viewport.rect().contains(current_local):
            return
        bounds = tree.visualItemRect(item)
        target = cursor_target(
            (viewport.width(), viewport.height()),
            (bounds.left(), bounds.top(), bounds.width(), bounds.height()),
            current_local.x())
        if target is None:
            return
        destination = viewport.mapToGlobal(QPoint(*target))
        if destination == current_global:
            return
        self._bookmark_warp_global = (destination.x(), destination.y())
        QCursor.setPos(destination)

    def wheel_first_level(self, event, source):
        """Wheel = select/preview; never execute a command or mutate JSON.

        Each 120 angle units is one item. Accumulate smaller high-resolution
        trackpad movements rather than skipping buttons on tiny deltas.
        """
        if not self.root_buttons or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        angle = event.angleDelta().y()
        # Pixel-only precision touchpads need a separate, modest conversion.
        delta = angle if angle else event.pixelDelta().y() * 3
        if not delta:
            return False
        self._wheel_root_delta += delta
        steps = int(abs(self._wheel_root_delta) // 120)
        if steps == 0:
            return True
        direction = -1 if self._wheel_root_delta > 0 else 1
        self._wheel_root_delta -= (1 if self._wheel_root_delta > 0 else -1) * steps * 120
        index = next((i for i, row in enumerate(self.root_rows)
                      if row.get('item_id') == self._wheel_root_id), None)
        if index is None:
            focus = QApplication.focusWidget()
            if focus in self.root_buttons:
                index = self.root_buttons.index(focus)
            elif source in self.root_buttons:
                index = self.root_buttons.index(source)
            else:
                index = 0
        target = root_wheel_target(index, direction * steps, len(self.root_buttons))
        if target is None:
            return True
        # A sustained extra turn at either END of the root strip acts like a
        # deliberate Wheel Tab gesture; normal one-notch selection is unchanged.
        # The left exit returns to the CURRENT Page, not a hardcoded endpoint.
        at_left = target == index == 0 and direction < 0
        at_right = target == index == len(self.root_buttons) - 1 and direction > 0
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('roots-left', at_left, steps)):
            self.zone_jump('pages', position='current')
            return True
        if (getattr(self, 'wheel_zone_navigation', None) is not None and
                self.wheel_zone_navigation.feed('roots-right', at_right, steps)):
            self.zone_jump('files')
            return True
        if target == index:
            return True
        row, button = self.root_rows[target], self.root_buttons[target]
        self._wheel_root_id = row.get('item_id')
        for i, entry in enumerate(self.root_buttons):
            entry.setChecked(i == target)
        self.focus_root(index=target)
        self.schedule_root_pointer_follow(button)
        # Show a navigable folder's menu immediately, just as changing Page
        # switches its content. Pure commands stay SELECTED, never executed.
        if row.get('item_kind') in ('category', 'directory'):
            self.open_cascade(row, button)
        elif self.launcher.menu is not None and self.launcher.menu.isVisible():
            self.launcher.menu.close()
        return True

    def schedule_root_pointer_follow(self, button):
        """Follow a wheel-chosen root button; never synthesize a click."""
        self._wheel_root_follow_pending = button
        if not self._wheel_root_follow_scheduled:
            self._wheel_root_follow_scheduled = True
            QTimer.singleShot(0, self.follow_root_pointer)

    def follow_root_pointer(self):
        """Warp only while the user is still over the second-layer strip."""
        self._wheel_root_follow_scheduled = False
        if not getattr(getattr(self, 'launcher', None), 'pointer_warp_enabled', True):
            self._wheel_root_follow_pending = None
            return
        button = self._wheel_root_follow_pending
        self._wheel_root_follow_pending = None
        if (button not in self.root_buttons or not self.isVisible()
                or not button.isVisible()
                or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
            return
        viewport = self.toolbar_scroller.viewport()
        position = QCursor.pos()
        local = viewport.mapFromGlobal(position)
        if not viewport.rect().contains(local):
            return
        # focus_root() called ensureWidgetVisible(); wait for that layout to
        # settle, and land in the visible button rather than a spacer/gap.
        destination = button.mapToGlobal(QPoint(button.width() // 2,
                                                button.height() // 2))
        if not viewport.rect().contains(viewport.mapFromGlobal(destination)):
            return
        if destination != position:
            QCursor.setPos(destination)

    def _sync_remote_area_after_mouse_press(self, area):
        """A genuine Files pane click changes Remote's logical current column.

        Mouse-pressed signals run before QTreeWidget completes its own row
        selection. Update only the logical target immediately, without moving
        native focus, changing the breadcrumb, or selecting a different row.
        """
        # One source of truth. Never set QSS properties independently here:
        # old direct-mouse code could light Exp while the Remote still said List.
        setter = getattr(self.launcher, 'set_files_operating_target', None)
        if callable(setter) and self._workspace_mode == 'files':
            setter(area)
        else:  # Standalone/non-1.5 compatibility: preserve deferred Qt click.
            display = getattr(self, 'set_files_operating_area', None)
            if callable(display):
                display(area)
            remote = getattr(self.launcher, 'remote_window', None)
            if remote is None or not remote.isVisible():
                return

            def finish():
                if (not remote.isVisible() or not self.isVisible()
                        or self._workspace_mode != 'files'):
                    return
                if getattr(self.launcher, '_remote_area', None) != area:
                    self.launcher.remote_focus_area(area)

            QTimer.singleShot(0, finish)

    def _middle_selection_is_active(self):
        """Logical Remote column wins over stale native Qt focus."""
        if not self.isVisible() or not self.middle.tree.isVisible():
            return False
        remote = getattr(self.launcher, 'remote_window', None)
        if remote is not None and remote.isVisible():
            return getattr(self.launcher, '_remote_area', None) == 'directory'
        return self.middle.tree._column_is_focused()

    def _remember_middle_current(self, item, _previous):
        if item is not None and item is not _previous:
            self.middle.tree.deliberate_blank_selection = False
        row = self.row_data(item) if item is not None else None
        key = row_key(row)
        if key:
            self._middle_current_memory = (self.current_directory(), key)

    def _queue_files_selection_status(self, *_):
        if self._files_selection_status_queued:
            return
        self._files_selection_status_queued = True
        QTimer.singleShot(0, self._flush_files_selection_status)

    def _flush_files_selection_status(self):
        self._files_selection_status_queued = False
        if getattr(self.launcher, 'expanded_view', None) is self:
            self.launcher.update_files_item_count()

    def _queue_middle_selection_repair(self, *_):
        if self._middle_selection_repair_queued:
            return
        self._middle_selection_repair_queued = True
        QTimer.singleShot(0, self._run_queued_middle_selection_repair)

    def _run_queued_middle_selection_repair(self):
        self._middle_selection_repair_queued = False
        self.ensure_middle_current_selection()

    def ensure_middle_current_selection(self):
        """Guarantee a visible/operable column-2 row whenever one exists.

        This guard does not touch other panes, navigate folders, open files,
        or interrupt inline renaming. Empty directories remain empty.
        """
        tree = self.middle.tree
        if (self._middle_selection_repair_running or
                getattr(tree, 'deliberate_blank_selection', False) or
                not self._middle_selection_is_active() or
                tree.state() == QAbstractItemView.State.EditingState):
            return None
        self._middle_selection_repair_running = True
        try:
            directory = self.current_directory()
            remembered = (self._middle_current_memory[1]
                          if self._middle_current_memory is not None
                          and self._middle_current_memory[0] == directory else None)
            item, _changed = repair_middle_selection(tree, self.row_data, remembered)
            if item is not None:
                key = row_key(self.row_data(item))
                if key:
                    self._middle_current_memory = (directory, key)
            return item
        finally:
            self._middle_selection_repair_running = False

    def focus_panel(self, panel):
        """Move keyboard focus and visible selection together."""
        tree = panel.tree
        if panel is self.middle:
            # Called on real keyboard/Remote transitions. Recover a missing
            # current item before the old first-row fallback runs.
            self._queue_middle_selection_repair()
        if (not (panel is self.middle and tree.deliberate_blank_selection)
                and tree.currentItem() is None and tree.topLevelItemCount()):
            first = next((tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                          if self.row_data(tree.topLevelItem(i)) is not None), None)
            if first is not None:
                tree.setCurrentItem(first)
        tree.setFocus(Qt.FocusReason.TabFocusReason)
        if tree.currentItem() is not None:
            tree.scrollToItem(tree.currentItem())

    def focus_root(self, item_id=None, index=None):
        if not self.root_buttons:
            return
        if not any(b.isVisible() for b in self.root_buttons):
            targets = getattr(self, 'workspace_page_buttons', [])
            if targets:
                targets[0].setFocus(Qt.FocusReason.TabFocusReason)
            return
        if item_id is not None:
            index = next((i for i, row in enumerate(self.root_rows)
                          if row.get('item_id') == item_id), None)
        if index is None or not 0 <= index < len(self.root_buttons):
            index = 0
        button = self.root_buttons[index]
        self.toolbar_scroller.ensureWidgetVisible(button)
        button.setFocus(Qt.FocusReason.TabFocusReason)

    def navigate_left_from_middle(self):
        """Move the current highlight left through *hierarchy*, not history.

        First Left selects the top row of the displayed second column. Once
        there, each Left ascends a directory and highlights the directory
        just left in its parent's listing, until the displayed directory
        matches a first-column shortcut. Then focus that shortcut. This is
        independent of how the directory was opened: if there is no matching
        first-column shortcut, continue to the filesystem root, then focus the
        first row of the first column. Never get stuck in the second column.
        """
        if getattr(self, '_virtual_directory_node', None) is not None:
            # The first List row (or an empty List) is the virtual Exp boundary.
            tree = self.middle.tree
            first = next((tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                          if self.row_data(tree.topLevelItem(i)) is not None), None)
            if first is not None and tree.currentItem() is not first:
                tree.setCurrentItem(first)
                return 'directory'
            if self.launcher.remote_list_left_to_exp():
                return 'files_exp'
            return 'directory'
        middle_tree = self.middle.tree
        first_middle = next((middle_tree.topLevelItem(i)
                             for i in range(middle_tree.topLevelItemCount())
                             if self.row_data(middle_tree.topLevelItem(i)) is not None), None)
        if first_middle is not None and middle_tree.currentItem() is not first_middle:
            middle_tree.setCurrentItem(first_middle)
            self.focus_panel(self.middle)
            return 'directory'

        # Left is an operating-column handoff, not a filesystem-parent climb.
        # Mounted JSON/physical locations and typed roots are both anchored
        # in Files Exp; leave their breadcrumb and List exactly where they are.
        if (getattr(self, '_filesystem_entry_origin', None) is not None or
                getattr(self, '_direct_entry_root', None) is not None or
                getattr(self, '_registered_root_origin', None) is not None):
            if self.launcher.remote_list_left_to_exp():
                return 'files_exp'
            return 'directory'

        if getattr(self.launcher, 'files_root_hidden_mode', False):
            # Single-column Files: the first usable row is the LEFT boundary.
            # Never ascend or return to the hidden Files root panel.
            self.focus_panel(self.middle)
            return 'directory'

        first_tree = self.left.tree
        first_items = [first_tree.topLevelItem(i)
                       for i in range(first_tree.topLevelItemCount())]
        first_rows = [self.row_data(item) for item in first_items]
        current = self.path[-1] if self.path else None
        expand = self.launcher.expander().expand
        found = matching_first_row(current, first_rows, expand)
        if found is not None:
            first_tree.setCurrentItem(first_items[found])
            # Only change focus; changing the Files preview here would replace
            # the displayed folder before the user selects a different row.
            self.focus_panel(self.left)
            return 'files'

        # Preserve the *directory being left*, not an old navigation origin.
        # After showing its parent, highlight that directory in the listing.
        child_to_reselect = self.path[-1] if self.path else None
        if len(self.path) > 1:
            # Walk the existing hierarchy (not the visit-history stack).
            self.path.pop()
        else:
            # The route is derived ONLY from the currently displayed path.
            # Direct address, favorite, search, and first-column navigation
            # must all climb in exactly the same way, regardless of whether
            # a matching Files shortcut is somewhere above the current path.
            import ntpath
            current_path = self.current_directory()
            parent = ntpath.dirname(ntpath.normpath(current_path)) if current_path else None
            if parent and ntpath.normcase(parent) != ntpath.normcase(
                    current_path):
                self.path = [directory_row(parent)]
            else:
                # Drive/UNC root (or a virtual row without a parent): there is
                # nowhere else to ascend. Always provide an escape to column 1.
                first = next((item for item, row in zip(first_items, first_rows)
                              if row is not None), None)
                if first is not None:
                    first_tree.setCurrentItem(first)
                self.focus_panel(self.left)
                return 'files'

        # Delay refreshing while a QTreeWidget key event is in flight. Rebuilt
        # QTreeWidgetItems must not be deleted synchronously by their own event.
        def finish():
            self.refresh_middle()
            tree = self.middle.tree
            items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
            rows = [self.row_data(item) for item in items]
            index = matching_first_row(child_to_reselect, rows, expand)
            selected = items[index] if index is not None else next(
                (item for item, row in zip(items, rows) if row is not None), None)
            if selected is not None:
                tree.setCurrentItem(selected)
            self.focus_panel(self.middle)
        QTimer.singleShot(0, finish)
        return 'directory'

    def navigate_middle(self, row):
        """Descend without destroying a Qt row during the current key event."""
        if row.get('_main_search_result'):
            QTimer.singleShot(0, lambda r=row: self.open_main_search_folder(r))
            return
        virtual = row.get('_launch_virtual_node')
        if virtual is not None:
            if virtual['kind'] != 'file':
                QTimer.singleShot(0, lambda n=virtual: self.show_virtual_launch_directory(n))
            return
        if row.get('item_kind') not in ('category', 'directory'):
            return
        if self.path and self.path[-1].get('item_id') == row.get('item_id'):
            self.focus_panel(self.middle)
            return
        self.path.append(row)
        def finish():
            self.refresh_middle()
            self.focus_panel(self.middle)
        QTimer.singleShot(0, finish)

    def go_up(self, *, keep_middle_focus=False):
        """Navigate to the actual parent folder, even from direct/favorite paths.

        A breadcrumb or favorite can set self.path to a *single* row. History
        popping in that case wrongly did nothing; Back means parent directory.
        """
        if getattr(self, '_main_search_active', False):
            return self.history_back()  # Search has no hierarchical parent.
        if getattr(self, '_virtual_directory_node', None) is not None:
            if self._virtual_directory_node.get('kind') == 'page':
                self.launcher.remote_focus_area('files_exp')
                return
            parent = self._parent_virtual_directory()
            if parent is not None:
                self.show_virtual_launch_directory(parent)
            return
        import ntpath
        import os
        current = self.current_directory()
        if current and self.restore_json_folder_origin():
            self.focus_panel(self.middle if (
                keep_middle_focus or getattr(self.launcher, 'files_root_hidden_mode', False)
            ) else self.left)
            return
        from directory_entry_origin import at_entry_boundary
        registered = getattr(self, '_registered_root_origin', None)
        if current and registered and at_entry_boundary(current, registered['root_path']):
            # Registered Files shortcuts are logical roots: their OS parents
            # (e.g. F:\\) are intentionally outside Launch's displayed tree.
            self.launcher.remote_focus_area('files_exp')
            return
        if current and at_entry_boundary(current, getattr(self, '_direct_entry_root', None)):
            # Typed path is the logical root; never climb into its OS ancestors.
            self.launcher.remote_focus_area('files_exp')
            return
        if current:
            normalized = ntpath.normpath(current)
            parent = ntpath.dirname(normalized)
            if (parent and ntpath.normcase(parent) != ntpath.normcase(normalized)
                    and os.path.isdir(parent)):
                self.path = [directory_row(parent)]
                def finish():
                    self.refresh_middle()
                    self.focus_panel(self.middle if (
                        keep_middle_focus or getattr(self.launcher, 'files_root_hidden_mode', False)
                    ) else self.left)
                QTimer.singleShot(0, finish)
                return
        # PC / drive roots have no real ancestor in the file list.
        self.focus_panel(self.middle if getattr(self.launcher, 'files_root_hidden_mode', False)
                         else self.left)

    def enter_row(self, pane, item):
        """Enter runs a filesystem directory; Right instead browses it."""
        if (pane is self.middle and
                (getattr(pane.tree, '_rename_enter_guard', False) or
                 (hasattr(pane.tree, 'state') and
                  pane.tree.state() == QAbstractItemView.State.EditingState))):
            return
        row = self.row_data(item)
        if not row:
            return
        if pane is self.middle and row.get('_main_search_result'):
            if row.get('item_kind') in ('category', 'directory'):
                QTimer.singleShot(0, lambda r=row: self.open_main_search_folder(r))
                return
            if row.get('_search_selection_owner') or row.get('item_kind') == 'selection':
                self.launcher.activate(row)
                return
        # A keyboard Enter and a mouse double-click must use the SAME
        # third-column resolver, including managed JSON, Obsidian Markdown,
        # physical files, and authored/browser bookmark URLs.  The resolver
        # returns True when it handled the row, even for an external-editor
        # fallback, so no second launcher.activate() may follow.
        preview = getattr(self, 'preview_bookmark_from_list', None)
        if (pane is self.middle and
                row.get('item_kind') not in ('category', 'directory') and
                callable(preview) and preview(row)):
            return
        virtual = row.get('_launch_virtual_node')
        if virtual is not None:
            if virtual['kind'] == 'file':
                self.launcher.activate_virtual_launch_item(virtual.get('row'))
            else:
                # Keep the Qt item alive until its Enter/double-click event ends.
                QTimer.singleShot(0, lambda n=virtual: self.show_virtual_launch_directory(n))
            return
        if row.get('item_kind') == 'directory':
            if pane is self.middle:
                # Enter on a List folder descends INSIDE the same List column.
                # navigate_middle schedules refresh after the key event and
                # restores List focus; do not open Windows Explorer here.
                self.navigate_middle(row)
            else:
                self.launcher.execute(row)  # Other columns retain old behavior.
        elif row.get('item_kind') == 'category':
            if pane is self.left:
                self.choose_files(item, 0)
                self.focus_panel(self.middle)
            elif pane is self.middle:
                self.navigate_middle(row)
            else:
                self.open_cascade(row, pane.tree, item)
        else:
            self.launcher.activate(row)

    def root_action(self, row, button):
        if row.get('item_id') == self.files_root.get('item_id'):
            self.left.tree.setFocus()
        elif row.get('item_id') == self.bookmarks_root.get('item_id'):
            self.right.tree.setFocus()
        elif row.get('item_kind') in ('category', 'directory'):
            # Shortcuts still work via keyboard after removing their visible
            # second-layer buttons; anchor the menu to the visible workspace.
            anchor = button if button.isVisible() else self.files_mode_tab
            self.open_cascade(row, anchor)
        else:
            self.launcher.execute(row)

    def row_data(self, item):
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None

    def choose_files(self, item, _col):
        row = self.row_data(item)
        if not row:
            return
        self._virtual_directory_node = None
        self._filesystem_entry_origin = None  # An unrelated Files root was selected.
        self._direct_entry_root = None
        self._registered_root_origin = self._registered_root_from_row(row)
        if row.get('item_kind') in ('category', 'directory'):
            self.path = [row]
            self.refresh_middle()
        else:
            self.path = []
            self.middle.label.setText(row.get('title', ''))
            self.address_bar.set_directory(None, row.get('title', ''))
            self.middle.tree.clear()
            changed = getattr(self.launcher, 'on_files_directory_changed', None)
            if callable(changed):
                changed(None)

    def choose_middle(self, item, _col, *, force=False):
        # Extended-selection clicks must not descend into a folder: doing so
        # clears the selection while Ctrl/Shift is adding files and folders.
        modifiers = QApplication.keyboardModifiers()
        if modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return
        row = self.row_data(item)
        if (row and row.get('_main_search_result') and
                row.get('item_kind') in ('category', 'directory')):
            if force or getattr(self.launcher, 'folder_open_mode', 'single') != 'double':
                QTimer.singleShot(0, lambda r=row: self.open_main_search_folder(r))
            return
        virtual = (row or {}).get('_launch_virtual_node')
        if virtual is not None:
            if (virtual['kind'] != 'file' and
                    (force or getattr(self.launcher, 'folder_open_mode', 'single') != 'double')):
                QTimer.singleShot(0, lambda n=virtual: self.show_virtual_launch_directory(n))
            return
        if row and row.get('item_kind') in ('category', 'directory'):
            if not force and getattr(self.launcher, 'folder_open_mode', 'single') == 'double':
                return  # A single click selects; double-click or Enter opens.
            # Keep QTreeWidgetItem alive until Qt finishes clicked/activated
            # delivery (especially a double-click on a directory).
            if self.path and self.path[-1].get('item_id') == row.get('item_id'):
                return
            self.path.append(row)
            QTimer.singleShot(0, self.refresh_middle)

    def is_bookmark_row(self, row):
        """Only Browser bookmark descendants enter the embedded WebView.

        Keep other URL actions (Quick, custom shell shortcuts, etc.) on their
        original external browser route, even in Three-layer mode.
        """
        if not isinstance(row, dict) or not self.bookmarks_root:
            return False
        bookmark_id = self.bookmarks_root.get('item_id')
        parent_id = row.get('parent_item_id')
        if row.get('item_id') == bookmark_id:
            return True
        lookup = {entry.get('item_id'): entry for entry in
                  (self.launcher.data or {}).get('items', [])}
        seen = set()
        while parent_id and parent_id not in seen:
            if parent_id == bookmark_id:
                return True
            seen.add(parent_id)
            parent = lookup.get(parent_id)
            if not parent:
                break
            parent_id = parent.get('parent_item_id')
        return False

    def _update_workspace_tabs(self):
        for mode, button in (('files', self.files_mode_tab),
                             ('browser', self.browser_mode_tab)):
            if button is not None:
                button.setChecked(mode == self._workspace_mode)
        # The underline is a single seam with a gap under the selected tab.
        active = self.files_mode_tab if self._workspace_mode == 'files' else self.browser_mode_tab
        self.root_widget.set_selected_tab(active)

    def prewarm_browser(self):
        """Prepare the embedded Browser after Files is already on screen.

        Never switch workspace during warm-up: the user can keep working in
        Files, and the first Browser click only reveals an existing widget.
        """
        if self.launcher.webview_settings.get('mode') != 'embedded':
            return
        if self.web_view is not None:
            return
        if not self._ensure_web_view():
            return
        self.web_view.ensure_default_tab()

    def _ensure_web_view(self):
        """Create the full Browser in the third column; never use the old tab."""
        # Final construction boundary: external mode must never instantiate
        # the network Browser, even when a future caller forgets its own guard.
        if self.launcher.webview_settings.get('mode') != 'embedded':
            return False
        if self.web_view is not None and self.browser_preview is not None:
            return True
        try:
            from browser_preview_panel import BrowserPreviewPanel
            panel = BrowserPreviewPanel(
                self.files_splitter, settings=self.launcher.webview_settings,
                profile=None)
            panel.close_requested.connect(self.close_browser_preview)
            panel.maximize_requested.connect(self.toggle_third_column_maximize)
            self._install_launch_header_drag('third', panel.header,
                                             panel.title_label)
            self.browser_preview = panel
            self.files_splitter.addWidget(self.browser_preview)
            self._install_third_width_handle(self.browser_preview)
            panel.hide()
            self.web_view = panel.web_view
            self.web_view.tabs.tabBar().area_tab_requested.connect(
                self.launcher.web_keyboard_tab)
            self.web_view.surface_selected.connect(self.launcher.web_surface_selected)
            self.web_view.bookmarks_show_requested.connect(self.show_browser_bookmarks)
            self.web_view.set_bookmarks_visible(False)
            self.refresh_horizontal_bookmarks()
            self.web_view.bookmark_strip.hide()
            panel.apply_theme(self.launcher.color_theme)
        except (ImportError, RuntimeError) as exc:
            self.launcher.error('Browserを起動できません。PySide6 WebEngineを確認してください: ' + str(exc))
            return False
        return True

    @property
    def browser_bookmarks_visible(self):
        return self._browser_bookmarks_visible

    def refresh_horizontal_bookmarks(self):
        """Show authored Browser roots as a horizontal bar, in all Files modes."""
        web = getattr(self, 'web_view', None)
        root = getattr(self, 'bookmarks_root', None)
        if root is None:
            return
        from bookmark_menu import visible_bookmark_children
        rows = visible_bookmark_children(root, self.launcher.children)
        if web is not None:
            web.bookmark_strip.pointer_follow_enabled = (
                lambda: getattr(self.launcher, 'pointer_warp_enabled', True))
            web.bookmark_strip.update_bookmark_bar(
                rows, self.launcher.children, self.open_horizontal_bookmark)
            web.bookmark_strip.hide()  # The full Browser occupies the third column.
        external_bar = getattr(self, '_external_bookmark_strip', None)
        if external_bar is not None:
            external_bar.pointer_follow_enabled = (
                lambda: getattr(self.launcher, 'pointer_warp_enabled', True))
            external_bar.update_bookmark_bar(
                rows, self.launcher.children, self.open_horizontal_bookmark)

    def open_horizontal_bookmark(self, row):
        """Reuse existing Browser URL routing and tab-target policy."""
        from webview_routes import bookmark_web_url
        url = bookmark_web_url(row)
        if not url or not self.is_bookmark_row(row):
            return
        if self.show_web_url(url, new_tab=self.bookmark_new_tab):
            return
        actions = row.get('launch_actions') or []
        step = actions[0] if actions else {}
        self.launcher.open_target(
            url, step.get('launch_browser', ''),
            step.get('launch_browser_profile', ''))

    def show_browser_bookmarks(self):
        self.set_browser_bookmarks_visible(True)

    def hide_browser_bookmarks(self):
        self.set_browser_bookmarks_visible(False)

    def set_browser_bookmarks_visible(self, visible, *, persist=True):
        """Collapse Bookmarks to ZERO width without destroying its selection.

        The complete WebView gets the released width, and the last useful
        Bookmarks/Web splitter sizes survive both the collapse and HOME.
        """
        # Browser's navigation bar has replaced the left Bookmarks pane in
        # EVERY Files first-column mode. Keep the legacy model for menus.
        visible = False
        persist = False
        visible = bool(visible)
        if not visible and self._workspace_mode == 'browser' and self.right.isVisible():
            widths = self.splitter.sizes()
            if len(widths) == 2 and all(width > 0 for width in widths):
                self._browser_splitter_sizes = widths
        self._browser_bookmarks_visible = visible
        self.cancel_bookmark_hover()
        self.cancel_bookmark_pointer_follow()
        if self._workspace_mode == 'browser' and visible:
            self.right.show()
            widths = self._browser_splitter_sizes
            if widths is not None and len(widths) == 2 and all(w > 0 for w in widths):
                self.splitter.setSizes(widths)
        else:
            self.right.hide()
        if self.web_view is not None:
            self.web_view.set_bookmarks_visible(visible)
        if self._browser_empty_bookmark_button is not None:
            self._browser_empty_bookmark_button.setEnabled(False)
            self._browser_empty_bookmark_button.setVisible(False)
        # Never let a hidden row remain the Remote's logical target.
        if (not visible and self._workspace_mode == 'browser' and
                getattr(self.launcher, '_remote_area', None) == 'bookmarks' and
                getattr(self.launcher, 'remote_window', None) is not None):
            self.launcher.remote_focus_area(self.launcher._current_web_body_area())
        if persist:
            self.launcher.settings.setValue('browser_bookmarks_visible', visible)
            self.launcher.settings.sync()
        self.root_widget.refresh_underline()

    def _activate_browser_layout(self):
        """Show Browser + Bookmarks without discarding the Files column state."""
        self._workspace_mode = 'browser'
        self._sync_breadcrumb_directory_watch()  # Visible Files-only watches.
        self.update_rail_wheel_visibility()
        self.set_browser_bookmarks_visible(False, persist=False)
        visible = False  # A horizontal bookmark bar now owns navigation.
        if visible:
            self.right.show()
            widths = self._browser_splitter_sizes
            if widths is not None and len(widths) == 2 and all(w > 0 for w in widths):
                self.splitter.setSizes(widths)
            else:
                self.splitter.setSizes([350, 660])
        else:
            self.right.hide()
        if getattr(self, 'web_view', None) is not None:
            self.web_view.set_bookmarks_visible(visible)
        # Repaint after the Browser/Bookmarks splitter has been restored,
        # so the underline ends at the actual bookmark-pane boundary.
        self._update_workspace_tabs()
        self.refresh_horizontal_bookmarks()
        self.launcher.web_view_activated()
        if hasattr(self.launcher, 'workspace_changed'):
            self.launcher.workspace_changed('browser')
        update_count = getattr(self.launcher, 'update_files_item_count', None)
        if callable(update_count):
            update_count()

    def switch_workspace(self, mode):
        """Compatibility with Remote: no visible Files/Browser workspace tabs."""
        if mode == 'files':
            self.show_files_view()
            return True
        if mode != 'browser' or self.launcher.webview_settings.get('mode') != 'embedded':
            return False
        if not self._ensure_web_view():
            return False
        self.web_view.ensure_default_tab()
        return self._show_browser_third_column()

    def show_web_url(self, url, *, new_tab=None):
        """URL requests from any entry point go to the *full* third-column Browser."""
        if self.launcher.webview_settings.get('mode') != 'embedded':
            return False
        return self.show_browser_preview(url, new_tab=new_tab)

    def preview_bookmark_from_list(self, row):
        """Shared Files List leaf resolver for double-click AND Enter.

        Virtual URLs use the authoritative current Launch data. Physical
        files keep the same managed Studio JSON / Obsidian / external-editor
        routing, including the existing standalone fallback policy.
        """
        if self._workspace_mode != 'files' or not isinstance(row, dict):
            return False
        # Physical Files List documents choose their application BEFORE
        # deciding whether its window may be embedded. Never redirect .md to
        # Studio because it is outside an Obsidian vault.
        virtual = row.get('_launch_virtual_node')
        if virtual is None and any(row.get(field) for field in
                                   ('_browse_file', '_indexed_file', '_file')):
            from file_index import generic_editor_json, logos_document_json
            raw = row.get('_browse_file') or row.get('_indexed_file') or row.get('_file')
            if isinstance(raw, str) and raw.casefold().endswith('.md'):
                from third_column_host_options import markdown_editor
                if markdown_editor() == 'forger':
                    return self.show_generic_document_preview(raw)
            if isinstance(raw, str) and raw.casefold().endswith('.json'):
                if logos_document_json(raw):
                    self.launcher.open_logos_console(work=True, document_path=str(Path(raw).resolve()))
                    return True
                root = self.launcher.expander().values.get('studio_root', '')
                # Resolve against the same installed Studio as the Node host.
                root = self.launcher.generic_document_root(root)
                if generic_editor_json(raw, root):
                    return self.show_generic_document_preview(raw)
            from external_preview_route import external_preview_target
            from third_column_host_options import embedded_editor_enabled
            # Preserve the existing two-argument-free route for .md/.txt and
            # code files. For JSON alone, a second explicit check lets VS Code
            # handle non-managed JSON without stealing Studio-managed JSON.
            external = external_preview_target(row)
            if external is None:
                from vscode_guest_bridge import enabled as vscode_guest_enabled
                raw_path = row.get('_browse_file') or row.get('_indexed_file') or row.get('_file')
                if (vscode_guest_enabled() and isinstance(raw_path, str)
                        and raw_path.casefold().endswith('.json')):
                    studio_root = self.launcher.expander().values.get('studio_root', '')
                    external = external_preview_target(row, studio_root=studio_root)
            if external is not None:
                # Sakura uses the same optional third-column route as the
                # other editors, with its native-window safeguards intact.
                # A disabled guest setting retains normal standalone Open.
                from vscode_guest_bridge import enabled as vscode_guest_enabled
                from sakura_guest_bridge import enabled as sakura_guest_enabled
                enabled = (vscode_guest_enabled() if external.app == 'vscode' else
                           sakura_guest_enabled() if external.app == 'sakura' else
                           embedded_editor_enabled(
                               os.environ.get('FRB_LAUNCH_HOME', Path(__file__).resolve().parents[1]),
                               external.app))
                if external.app == 'sakura':
                    from sakura_window_trace import trace
                    trace('ROUTE_FROM_FILES_LIST', file=Path(external.path).name,
                          embed_enabled=enabled, workspace_mode=self._workspace_mode)
                from external_preview_route import dedicated_editor_available
                if enabled and dedicated_editor_available(external):
                    # Vault-outside Obsidian documents open normally: 1.14's
                    # standalone file handling does not promise a pop-out HWND.
                    from external_preview_route import find_vault_root
                    if external.app != 'obsidian' or find_vault_root(external.path) is not None:
                        if self.show_external_preview(external):
                            return True
                try:
                    from external_preview_route import launch_external_standalone
                    launch_external_standalone(external)
                    if getattr(self.launcher, 'dismiss_on_outside_click', True):
                        self.launcher.dismiss()  # Normal external-launch behavior.
                except (OSError, ValueError, RuntimeError) as exc:
                    self.launcher.error('外部エディターで開けません: ' + str(exc))
                return True  # Even on failure, never silently open .md in Studio.
            from studio_preview_route import studio_preview_target
            root = self.launcher.expander().values.get('studio_root', '')
            target = studio_preview_target(row, root)
            if (target is not None and target[0].casefold().endswith('.json')
                    and embedded_editor_enabled(os.environ.get('FRB_LAUNCH_HOME', Path(__file__).resolve().parents[1]), 'studio')):
                return self.show_studio_preview(target)
        if not isinstance(virtual, dict) or virtual.get('kind') != 'file':
            return False
        catalog = virtual.get('runtime_catalog')
        if catalog == 'browser_bookmarks':
            return bool(self.launcher.preview_virtual_bookmark(virtual.get('row')))
        if catalog:
            return False  # Installed apps and future runtime catalogs are not URLs.
        return bool(self.launcher.preview_authored_launch_url(virtual.get('row')))

    def _defer_studio_app_switch(self, callback):
        """Release a live Studio NativeShell before seating a different app.

        Only Studio needs the async pipe acknowledgement. Its refusal means
        the old pane stays untouched. External editors eject synchronously.
        """
        panel = getattr(self, 'studio_preview', None)
        if (panel is None or panel.isHidden()
                or getattr(panel, '_target', None) is None
                or getattr(panel, '_process', None) is None):
            return False
        return bool(panel.request_studio_autoswitch(callback))

    def show_browser_preview(self, url, *, new_tab=None):
        """Show URL in the third column, safely releasing Sakura if needed.

        A failed Sakura-to-Browser handoff is a HANDLED refusal: never pass a
        double click on to normal Launch activation (which launches Chrome).
        """
        from webview_settings import valid_http_url
        if (self._workspace_mode != 'files' or
                self.launcher.webview_settings.get('mode') != 'embedded' or
                not valid_http_url(url)):
            return False
        studio = getattr(self, 'studio_preview', None)
        sakura_owns_column = bool(
            studio is not None and not studio.isHidden()
            and getattr(studio, 'sakura_attached', lambda: False)())
        studio_session = (studio is not None and not studio.isHidden()
                          and getattr(studio, '_target', None) is not None
                          and getattr(studio, '_process', None) is not None)
        if studio_session:
            if not self._defer_studio_app_switch(
                    lambda: self.show_browser_preview(url, new_tab=new_tab)):
                self.launcher.info_notice('Studioの外出しが完了していないため、URL表示を保留しました。')
            return True  # Handled; never send a duplicate request to Chrome.
        if not self._show_browser_third_column(ensure_default_tab=False):
            if sakura_owns_column:
                self.launcher.info_notice(
                    'サクラエディタの安全な外出しを確認できませんでした。'
                    '編集中の画面を保持したため、URLは開いていません。')
                return True  # Refusal consumed: never launch Chrome.
            return False
        self.browser_preview.navigate(url, new_tab=new_tab)
        return True

    def _show_browser_third_column(self, *, ensure_default_tab=True):
        """Show Browser; retain Exp/List selection and all existing Web tabs.

        For a direct URL request, navigate first rather than adding a spare
        Google tab. Opening Browser without a URL instead creates the home tab.
        """
        # Reject before any Studio/editor release or splitter mutation.
        if (self._workspace_mode != 'files' or
                self.launcher.webview_settings.get('mode') != 'embedded'):
            return False
        studio = getattr(self, 'studio_preview', None)
        if studio is not None and not studio.isHidden():
            if (getattr(studio, '_external_pending', None) is not None
                    or getattr(studio, '_vscode_switch_pending', None) is not None
                    or getattr(studio, '_sakura_guest_switch', None) is not None):
                return False  # A new guest is still being identified.
            keep_maximized = self._preview_maximized
            keep_normal = self._preview_normal_columns
            if getattr(studio, '_target', None) is not None and getattr(studio, '_process', None) is not None:
                # Browser mode has no target URL here; defer the entire switch
                # until Studio has acknowledged its owner release.
                return self._defer_studio_app_switch(
                    lambda: self._show_browser_third_column(
                        ensure_default_tab=ensure_default_tab))
            if getattr(studio, 'sakura_attached', lambda: False)():
                # Preserve the existing Sakura GDI repaint workaround.
                if not studio.release_sakura_guest_for_browser():
                    return False
            elif getattr(studio, '_external_key', None) is not None:
                if not studio.auto_release_external_for_switch():
                    return False
            if not getattr(studio, 'release_generic_for_switch', lambda: True)():
                return False
            # A successful handoff is NOT Preview ×: it must never send
            # WM_CLOSE to previously parked/auto-ejected VS Code guests.
            self._hide_studio_preview_only()
            if not studio.isHidden():
                return False  # Editor was not safely released.
            if keep_maximized:
                self._preview_maximized = True
                self._preview_normal_columns = keep_normal
        if not self._ensure_web_view():
            return False
        if ensure_default_tab:
            self.web_view.ensure_default_tab()
        keep_list_focus = self.middle.tree.hasFocus()
        was_open = not self.browser_preview.isHidden()
        if not was_open:
            sizes = self.files_splitter.sizes()[:2]
            self._browser_preview_base_sizes = sizes[:]
            self.browser_preview.show()
            total = sum(sizes)
            # Saved browser intent must be reapplied AFTER WebEngine/Qt has
            # finished attaching its native content to the third splitter.
            # No initial setSizes() call may overwrite the desired width.
            self._queue_preview_owner_restore(self.browser_preview, 'browser')
            if self._preview_maximized:
                self._apply_third_column_maximized()
        if keep_list_focus:
            self.middle.tree.setFocus(Qt.FocusReason.OtherFocusReason)
        self._queue_third_column_reflow()
        return True

    def _visible_third_column(self):
        for panel in (self.browser_preview, self.studio_preview):
            if panel is not None and not panel.isHidden():
                return panel
        return None

    def _queue_third_column_reflow(self):
        """QSplitter.setSizes() emits no splitterMoved; re-anchor the wheel."""
        self.queue_rail_wheel_position()
        QTimer.singleShot(0, self.queue_rail_wheel_position)
        QTimer.singleShot(80, self.queue_rail_wheel_position)
        QTimer.singleShot(160, self.queue_rail_wheel_position)
        QTimer.singleShot(0, self._align_files_list_title_width)

    def _sync_preview_maximize_buttons(self):
        for panel in (self.browser_preview, self.studio_preview):
            if panel is not None and hasattr(panel, 'set_maximized'):
                panel.set_maximized(self._preview_maximized and not panel.isHidden())

    def _after_maximized_splitter_resize(self):
        self._maximized_resize_pending = False
        if self._preview_maximized:
            self._apply_third_column_maximized()

    def _apply_third_column_maximized(self):
        panel = self._visible_third_column()
        if panel is None:
            return
        from files_layout_widths import maximize_with_fixed_exp_and_name
        sizes = self.files_splitter.sizes()
        first_min = (386 if getattr(self.launcher, 'remote_15_mode', False)
                     else 190 if not getattr(self.launcher, 'files_root_hidden_mode', False)
                                   or getattr(self.launcher, 'files_exp_embedded_mode', False)
                     else 0)
        list_min = max(170, self.middle.minimumWidth())
        lane_widget = getattr(self, 'middle_back_lane', None)
        back_lane = lane_widget.width() if lane_widget is not None else 24
        header_source = getattr(getattr(self.middle, 'tree', None), 'header', None)
        # Headless legacy clients/test harnesses may have only minimumWidth().
        name_width = (header_source().sectionSize(0) if callable(header_source)
                      else max(0, list_min - back_lane - 8))
        desired_exp = (getattr(self, '_exp_desired_width_px', first_min)
                       if getattr(self.launcher, 'files_exp_embedded_mode', False)
                       and not getattr(self.launcher, 'remote_15_mode', False)
                       else first_min)
        widths = maximize_with_fixed_exp_and_name(
            sizes, self.files_splitter.indexOf(panel),
            exp_width=desired_exp, name_width=name_width,
            back_lane=back_lane, first_min=first_min,
            list_min=list_min)
        if sizes != widths:
            self._exp_width_applying = True
            try:
                self.files_splitter.setSizes(widths)
            finally:
                self._exp_width_applying = False
        self._sync_preview_maximize_buttons()
        self._queue_third_column_reflow()

    def toggle_third_column_maximize(self):
        """Launch-local maximize/restore; NEVER resize the Launch window."""
        panel = self._visible_third_column()
        if panel is None:
            return
        if not self._preview_maximized:
            sizes = self.files_splitter.sizes()
            index = self.files_splitter.indexOf(panel)
            self._preview_normal_columns = (sizes[0], sizes[1], sizes[index])
            self._preview_maximized = True
            self._apply_third_column_maximized()
            return
        from third_column_maximize import restore_sizes
        sizes = self.files_splitter.sizes()
        original = self._preview_normal_columns
        self._preview_maximized = False
        self._preview_normal_columns = None
        self.files_splitter.setSizes(
            restore_sizes(sizes, self.files_splitter.indexOf(panel), original))
        self._sync_preview_maximize_buttons()
        self._queue_third_column_reflow()
        if hasattr(self, '_queue_exp_width_restore'):
            self._queue_exp_width_restore()

    def _restore_third_column_before_hide(self):
        """× preserves the normal divider preference, not maximized sizes."""
        if self._preview_maximized:
            self.toggle_third_column_maximize()

    def close_browser_preview(self):
        """Close only the optional third pane, restoring the prior two widths."""
        panel = self.browser_preview
        if panel is None or panel.isHidden():
            return
        getattr(self, '_restore_third_column_before_hide', lambda: None)()
        getattr(self, '_save_active_preview_width', lambda: None)()
        panel.stop_preview()
        panel.hide()
        sizes = self._browser_preview_base_sizes
        self._browser_preview_base_sizes = None
        if sizes and len(sizes) == 2:
            number = (self.files_splitter.count() if hasattr(self.files_splitter, 'count')
                      else len(sizes))
            if number == 2:
                self.files_splitter.setSizes(sizes)
            else:
                self.files_splitter.setSizes(sizes + [0] * (number - 2))
        reflow = getattr(self, 'queue_rail_wheel_position', None)
        if callable(reflow):
            reflow()
            QTimer.singleShot(80, reflow)

    def _ensure_studio_preview(self, owner='studio'):
        """Create/show the third-column host shared by Studio and Options."""
        if self._workspace_mode != 'files' or os.name != 'nt':
            return False
        current = getattr(getattr(self, 'studio_preview', None), '_generic_widget', None)
        if current is not None and (current._close_pending or current._close_approved):
            return False
        if self.browser_preview is not None and not self.browser_preview.isHidden():
            keep_maximized = self._preview_maximized
            keep_normal = self._preview_normal_columns
            self.close_browser_preview()
            if keep_maximized:
                self._preview_maximized = True
                self._preview_normal_columns = keep_normal
        if self.studio_preview is None:
            from studio_preview_panel import StudioPreviewPanel
            self.studio_preview = StudioPreviewPanel(self.files_splitter)
            # The embedded editor uses Launch's shared dialog contract.
            self.studio_preview.launcher = self.launcher
            self.studio_preview.close_requested.connect(self.close_studio_preview)
            self.studio_preview.maximize_requested.connect(self.toggle_third_column_maximize)
            self.studio_preview.folder_requested.connect(self.show_third_column_file_folder)
            self._install_launch_header_drag('third', self.studio_preview.header,
                                             self.studio_preview.title_label)
            self.studio_preview.popout_requested.connect(self._hide_studio_preview_only)
            self.studio_preview.sakura_close_completed.connect(self._hide_studio_preview_only)
            self.files_splitter.addWidget(self.studio_preview)
            self._install_third_width_handle(self.studio_preview)
            self.studio_preview.hide()
            self.studio_preview.apply_theme(self.launcher.color_theme)
        if self.studio_preview.isHidden():
            self._preview_layout_restoring = True
            base_sizes = self.files_splitter.sizes()[:2]
            self._studio_preview_base_sizes = base_sizes[:]
            self.studio_preview.show()
            self._third_preview_owner = owner
            if self._preview_maximized:
                self._preview_layout_restoring = False
                self._apply_third_column_maximized()
            else:
                self._queue_preview_owner_restore(self.studio_preview, owner)
        elif owner != getattr(self, '_third_preview_owner', 'studio'):
            # One StudioPreviewPanel hosts several independent apps. Switching
            # apps must restore that app's width, not inherit the last app's.
            self._third_preview_owner = owner
            if not self._preview_maximized:
                self._queue_preview_owner_restore(self.studio_preview, owner)
        getattr(self, '_sync_preview_maximize_buttons', lambda: None)()
        self.queue_rail_wheel_position()
        QTimer.singleShot(80, self.queue_rail_wheel_position)
        return True

    def _remember_third_column_file(self, owner, path):
        """Only successful Launch file-open requests provide folder candidates.

        This is NOT an inspection of external editor tabs.  Preserve the
        independent Files List breadcrumb until the user clicks the icon.
        """
        history = self._third_column_folder_history
        if history.remember(owner, path):
            panel = getattr(self, 'studio_preview', None)
            if panel is not None:
                panel.folder_button.setVisible(True)
                panel.folder_button.setToolTip(
                    'Launch経由で開いたファイルの親フォルダーをFiles Listで開く'
                    '（候補が複数なら選択）')

    def _open_third_column_folder(self, folder):
        """Change Files List only on an explicit folder-button selection."""
        if not os.path.isdir(folder):
            self.launcher.footer.setText('親フォルダーが見つかりません: ' + str(folder))
            return False
        if not self.go_to_directory(folder):
            self.launcher.footer.setText('Files Listを開けません: ' + str(folder))
            return False
        self.launcher.footer.setText('Files Listを表示: ' + str(folder))
        return True

    def show_third_column_file_folder(self):
        """Single candidate opens immediately; multiple parents show a menu."""
        panel = getattr(self, 'studio_preview', None)
        if panel is None or panel.isHidden():
            return False
        folders = [folder for folder in self._third_column_folder_history.candidates()
                   if os.path.isdir(folder)]
        if not folders:
            self.launcher.footer.setText(
                'Launchから開いたファイルの親フォルダーが見つかりません')
            return False
        if len(folders) == 1:
            return self._open_third_column_folder(folders[0])
        # Own this popup until it closes. The target is always the physical
        # directory selected here, never Files List's prior/current row.
        menu = QMenu(panel.folder_button)
        menu.setToolTipsVisible(True)
        for folder in folders:
            action = menu.addAction('📁  ' + folder)
            action.setToolTip(folder)
            action.triggered.connect(
                lambda checked=False, path=folder: self._open_third_column_folder(path))
        self._third_column_folder_menu = menu
        install_terminal_menu(menu)
        menu.aboutToHide.connect(lambda m=menu: QTimer.singleShot(250, m.deleteLater))
        menu.popup(panel.folder_button.mapToGlobal(
            QPoint(0, panel.folder_button.height())))
        return True

    def show_studio_preview(self, target):
        """Dock the real C# Studio with its original WebView2 save bridge."""
        was_open = bool(self.studio_preview and not self.studio_preview.isHidden())
        if not self._ensure_studio_preview():
            return False
        keep_list_focus = self.middle.tree.hasFocus()
        if getattr(self.studio_preview, 'sakura_attached', lambda: False)():
            # Sakura's verified top-level overlay may leave quietly, while
            # its unsaved tabs/HWND remain available for the next TXT open.
            if not self.studio_preview.release_sakura_guest_for_browser():
                self.studio_preview._explain_sakura_switch_blocked()
                return False
        if not self.studio_preview.open_document(target):
            if not was_open:
                self.close_studio_preview()
            return False
        self._remember_third_column_file('studio', target[0])
        if keep_list_focus:
            self.middle.tree.setFocus(Qt.FocusReason.OtherFocusReason)
        self.queue_rail_wheel_position()
        QTimer.singleShot(80, self.queue_rail_wheel_position)
        return True

    def show_external_preview(self, target):
        """Offer supported editors (including Sakura) to their existing overlay host.

        Unlike Studio documents, external HWNDs must receive normal Windows
        keyboard focus when clicked. Forcing List.setFocus() after a
        double-click made typing go to List and could trigger auto-dismiss.
        """
        # Fail closed if a future caller bypasses preview_bookmark_from_list.
        # Do not create a pane or touch any existing Sakura window here.
        if target.app == 'sakura':
            from sakura_guest_bridge import enabled as sakura_guest_enabled
            if not sakura_guest_enabled():
                return False
        studio = getattr(self, 'studio_preview', None)
        if (studio is not None and not studio.isHidden()
                and getattr(studio, '_target', None) is not None
                and getattr(studio, '_process', None) is not None):
            return self._defer_studio_app_switch(
                lambda: self.show_external_preview(target))
        if (studio is not None and getattr(studio, '_studio_popout_pending', False)):
            return False
        was_open = bool(self.studio_preview and not self.studio_preview.isHidden())
        prepared = self._ensure_studio_preview(owner=target.app)
        if target.app == 'sakura':
            from sakura_window_trace import trace
            trace('PREVIEW_HOST_CHECK', prepared=prepared,
                  target=Path(target.path).name, workspace_mode=self._workspace_mode)
        if not prepared:
            return False
        if (target.app != 'sakura' and
                getattr(self.studio_preview, 'sakura_attached', lambda: False)()):
            # The same guarded Sakura handoff already used by Browser. The
            # documented file's HWND is parked rather than closed/destroyed.
            if not self.studio_preview.release_sakura_guest_for_browser():
                self.studio_preview._explain_sakura_switch_blocked()
                # This request was handled/refused. Do NOT fall back to an
                # unexpected standalone app in preview_bookmark_from_list.
                return True
        if not self.studio_preview.open_external(target):
            if not was_open:
                self.close_studio_preview()
            return False
        self._remember_third_column_file(target.app, target.path)
        self.queue_rail_wheel_position()
        QTimer.singleShot(80, self.queue_rail_wheel_position)
        return True

    def show_generic_document_preview(self, filename, *, existing_widget=None):
        """Files List and explicit desktop return share one seating route."""
        if existing_widget is not None:
            # A deferred Studio release must not resurrect a closed document.
            if (self.launcher.generic_document_session(filename) is not existing_widget
                    or existing_widget._close_pending or existing_widget._close_approved):
                return False
        # New/reselected files join the existing desktop workspace. Only the
        # explicit return button moves the entire workspace back into Launch.
        workspace = getattr(self.launcher, '_forger_workspace', None)
        if existing_widget is None and workspace is not None and workspace.is_desktop():
            try:
                self.launcher.open_generic_document(filename, dock=False)
            except Exception as exc:
                self.launcher.error('文書を開けません: ' + str(exc))
            return True
        studio = getattr(self, 'studio_preview', None)
        if (studio is not None and getattr(studio, '_target', None) is not None
                and getattr(studio, '_process', None) is not None):
            if not studio.request_studio_autoswitch(lambda: self.show_generic_document_preview(filename, existing_widget=existing_widget)):
                self.launcher.info_notice('Studioの外出しが完了していません。既存画面を保持します。')
            return True
        if studio is not None and (getattr(studio, '_studio_popout_pending', False)
                or getattr(studio, '_external_pending', None) is not None
                or getattr(studio, '_vscode_switch_pending', None) is not None
                or getattr(studio, '_sakura_guest_switch', None) is not None):
            return True
        was_open = bool(studio and not studio.isHidden())
        try:
            if not self._ensure_studio_preview(owner='generic_editor'):
                return True
            panel = self.studio_preview
            if panel.sakura_attached() and not panel.release_sakura_guest_for_browser():
                panel._explain_sakura_switch_blocked()
                return True
            if panel._external_key is not None and not panel.auto_release_external_for_switch():
                return True
            current = getattr(panel, '_generic_widget', None)
            if current is not None and (current._close_pending or current._close_approved):
                return True
            widget = existing_widget if existing_widget is not None else self.launcher.open_generic_document(filename, dock=True)
            if not panel.open_generic_document(widget):
                # Never send a Generic Editor file to NativeShell as fallback.
                if widget is not current and not widget.isVisible():
                    widget.show_desktop()
                return True
            self._remember_third_column_file('generic_editor', filename)
            self.queue_rail_wheel_position()
        except Exception as exc:
            if not was_open:
                self._hide_studio_preview_only()
            self.launcher.error('文書を第3列で開けません: ' + str(exc))
        return True

    def show_option_settings_preview(self, launch_home, state_dir, studio_root):
        """Use the real Options Editor/Node save server in the third column."""
        studio = getattr(self, 'studio_preview', None)
        if (studio is not None and not studio.isHidden()
                and getattr(studio, '_target', None) is not None
                and getattr(studio, '_process', None) is not None):
            return self._defer_studio_app_switch(
                lambda: self.show_option_settings_preview(launch_home, state_dir, studio_root))
        if (studio is not None and getattr(studio, '_studio_popout_pending', False)):
            return False
        was_open = bool(self.studio_preview and not self.studio_preview.isHidden())
        if not self._ensure_studio_preview(owner='options'):
            return False
        if getattr(self.studio_preview, 'sakura_attached', lambda: False)():
            if not self.studio_preview.release_sakura_guest_for_browser():
                self.studio_preview._explain_sakura_switch_blocked()
                return False
        try:
            if not self.studio_preview.open_options(launch_home, state_dir, studio_root):
                return False
        except Exception:
            if not was_open:
                self.close_studio_preview()
            raise
        # Options has no physical file origin; never advertise a stale jump.
        self._third_column_folder_history.clear_active()
        self.studio_preview.folder_button.hide()
        return True

    def close_studio_preview(self):
        """Hide only the column. Do NOT undock, quit, or discard the editor."""
        panel = self.studio_preview
        if panel is None or panel.isHidden():
            return
        generic = getattr(panel, '_generic_widget', None)
        if generic is not None:
            generic.close()  # async shared dirty-confirm; hide on destruction only
            return
        # Third-party editors: request normal close, never park invisibly.
        # For unsaved documents WM_CLOSE prompts in the editor on the desktop.
        # Studio NativeShell is the exception: preserve its in-place session.
        if not getattr(panel, 'close_external_editors', lambda: True)():
            return
        self._hide_studio_preview_only()

    def _hide_studio_preview_only(self):
        """Hide an already released/closed editor without closing other sessions.

        Called after Sakura's explicit pop-out or successful native WM_CLOSE.
        Any previously parked Obsidian/Studio sessions are left untouched.
        """
        panel = self.studio_preview
        if panel is None or panel.isHidden():
            return
        self._restore_third_column_before_hide()
        getattr(self, '_save_active_preview_width', lambda: None)()
        panel.hide()
        sizes = self._studio_preview_base_sizes
        self._studio_preview_base_sizes = None
        if sizes and len(sizes) == 2:
            self.files_splitter.setSizes(sizes + [0] * (self.files_splitter.count() - 2))
        self.queue_rail_wheel_position()
        QTimer.singleShot(80, self.queue_rail_wheel_position)

    def release_studio_preview(self):
        """Launch exit requires explicit consent to release docked Sakura."""
        panel = self.studio_preview
        if panel is None:
            return True
        if getattr(panel, 'sakura_attached', lambda: False)():
            from PySide6.QtWidgets import QMessageBox
            # Route this approval through Launch's shared dialog/Remote guard.
            reply = self.launcher.ask_remote_confirmation(
                'Launchの終了',
                'サクラエディタが第3列に収容されています。\n'
                '「外に出す」ことを承認してLaunchを終了しますか？\n'
                'サクラエディタのタブと編集内容は保持されます。',
                yes_text='外に出して終了', no_text='キャンセル')
            if reply != QMessageBox.StandardButton.Yes:
                return False
            if (not panel.pop_out_sakura_guest() if getattr(
                    panel._attached, 'is_ime_overlay', False) else
                    not panel.pop_out_sakura()):
                return False
        self._save_active_preview_width()
        self.launcher.settings.sync()
        if not panel.close_launch_owned_studio():
            return False
        self.studio_preview.undock()
        return True

    def show_files_view(self):
        """Return to Files without destroying or navigating Browser's tabs."""
        self._web_selection_timer.stop()
        if self._workspace_mode == 'browser' and self.right.isVisible():
            sizes = self.splitter.sizes()
            if len(sizes) == 2 and all(sizes):
                self._browser_splitter_sizes = sizes
        if self.web_view is not None:
            self.web_view.set_remote_area(None)
            hide_url_favorites = getattr(self.web_view, 'hide_url_favorites', None)
            if callable(hide_url_favorites):
                hide_url_favorites()
        self._workspace_mode = 'files'
        self._sync_breadcrumb_directory_watch()
        self._sync_file_list_directory_watch()
        if self._file_list_refresh_pending_path:
            self._file_list_refresh_timer.start()
        self.files_content_stack.setCurrentWidget(self.files_group)
        self.update_rail_wheel_visibility()
        if getattr(self.launcher, 'files_exp_embedded_mode', False):
            self.left.show()
            self.embedded_files_exp.show()
        elif getattr(self.launcher, 'files_root_hidden_mode', False):
            self.left.hide()
            self.files_first_host.setVisible(
                bool(getattr(self.launcher, 'remote_15_mode', False)))
        self.right.hide()  # Bookmarks belong to Browser, never Files.
        self.apply_remote_15_lane_mode()
        self._update_workspace_tabs()
        # During ExpandedLauncherView.__init__, Launcher.expanded_view has not
        # yet been assigned; a callback here would touch an uninitialized UI.
        if (getattr(getattr(self, 'launcher', None), 'expanded_view', None) is self
                and hasattr(self.launcher, 'workspace_changed')):
            self.launcher.workspace_changed('files')
            update_count = getattr(self.launcher, 'update_files_item_count', None)
            if callable(update_count):
                update_count()

    def align_files_exp_with_location(self, explicit_panel=None, *, expand=True):
        """Select the breadcrumb's Exp node or its deepest visible ancestor.

        Expose this to startup and history restoration. A selected Exp row is
        never a second authority for Files List content. Physical aliases,
        JSON mounts, directly typed roots and PC remain distinct locations.
        expand=False never opens ancestors or scrolls to hidden descendants.
        Selection helpers suppress callbacks, so alignment never navigates.
        """
        if explicit_panel is not None:
            panels = (explicit_panel,)
        else:
            panels = (getattr(self, 'embedded_files_exp', None),
                      getattr(getattr(self.launcher, 'remote_window', None),
                              'files_exp_panel', None))
        virtual = getattr(self, '_virtual_directory_node', None)
        origin = getattr(self, '_filesystem_entry_origin', None)
        direct = getattr(self, '_direct_entry_root', None)
        registered = getattr(self, '_registered_root_origin', None)
        directory = self.current_directory()
        current = self.path[-1] if self.path else None
        aligned = False
        for panel in panels:
            if panel is None:
                continue
            # An explicit panel may be populated during construction, before
            # QWidget.isVisible() becomes true. Invisible *other* panels are
            # left alone until activated/reloaded.
            if explicit_panel is None and not panel.isVisible():
                continue
            # A folder visit is never a request to add an Exp root. Remove
            # legacy session-only direct roots left by older address actions.
            if direct is None:
                panel.clear_direct_roots()
            if virtual is not None:
                matched = panel.remote_select_virtual_node(virtual, expand=expand)
            elif origin is not None and directory:
                matched = panel.remote_select_mounted_directory(
                    origin['node'], origin['entry_path'], directory, expand=expand)
            elif direct is not None and directory:
                if expand:
                    panel.ensure_direct_root(direct)
                matched = panel.sync_current_directory(
                    directory, prefer_direct=True, expand=expand)
            elif registered is not None and directory:
                matched = panel.sync_current_directory(
                    directory, preferred_root_id=registered['root_id'], expand=expand)
            elif current is not None and current.get('_system_drives_root'):
                matched = panel.remote_select_pc_root()
            elif directory:
                matched = panel.sync_current_directory(directory, expand=expand)
            else:
                matched = False
            aligned = bool(matched) or aligned
        return aligned

    def reload_embedded_files_exp_roots(self, *, preserve_state=False, align_location=True):
        """Rebase the inline tree on authored roots, not the current folder.

        Exp selection and branch expansion are separate from the breadcrumb;
        rebuilding a changed data model cannot silently navigate Files.
        """
        panel = self.embedded_files_exp
        if preserve_state and self._embedded_files_exp_roots_ready:
            panel._tree_state_timer.stop()
            panel._save_tree_state()
        rows = [self.row_data(self.left.tree.topLevelItem(i))
                for i in range(self.left.tree.topLevelItemCount())]
        rows = [row for row in rows if isinstance(row, dict)]
        if not rows:
            return False
        panel.set_roots(rows, self.launcher.expander().expand)
        self._embedded_files_exp_roots_ready = True
        panel.restore_previous_tree_state()
        # Expanded/collapsed branches may be restored, but the highlighted
        # Exp node MUST correspond to the currently displayed List/breadcrumb.
        # This also works before the window first becomes visible.
        if align_location:
            self.align_files_exp_with_location(
                panel, expand=getattr(self.launcher, 'exp_auto_expand', False))
        return True

    def apply_remote_15_lane_mode(self):
        """Reserve 196px next to column 1 without embedding the Remote.

        The legacy splitter still has exactly two children, so all former
        saved sizes, hide/show and browser-state behavior remain compatible.
        """
        enabled = bool(getattr(self.launcher, 'remote_15_mode', False))
        old = bool(getattr(self, '_remote_15_lane_applied', False))
        if enabled == old:
            return
        self._remote_15_lane_applied = enabled
        sizes = self.files_splitter.sizes()
        if enabled:
            self._remote_15_previous_sizes = sizes[:]
            self.remote_15_lane.show()
            self.files_first_host.show()
            stored = str(self.launcher.settings.value(
                'workspace_files_remote_15_splitter_sizes', '') or '')
            try:
                widths = [int(v) for v in stored.split('|')]
                if len(widths) != 2 or widths[0] < 196 or widths[1] < 100:
                    raise ValueError('invalid saved 1.5-column widths')
            except (TypeError, ValueError):
                first = sizes[0] if len(sizes) == 2 else 275
                second = sizes[1] if len(sizes) == 2 else 700
                # Classic single-column: the first host was hidden and zero.
                first = max(0, first) + 196
                widths = [max(196, first), max(100, second - 196)]
            self.files_splitter.setSizes(widths)
        else:
            self.remote_15_lane.hide()
            self.files_first_host.setVisible(
                not self.launcher.files_root_hidden_mode
                or self.launcher.files_exp_embedded_mode)
            sizes = getattr(self, '_remote_15_previous_sizes', None)
            if sizes and len(sizes) == 2:
                self.files_splitter.setSizes(sizes)
        self.launcher.queue_remote_15_alignment()

    def apply_files_root_hidden_mode(self):
        """Three reversible modes: legacy tree, hidden, or embedded Files Exp.

        Keep two physical splitter columns: the legacy first-column widget
        stays alive, and only its *contents* are replaced by the Exp tree.
        """
        enabled = bool(getattr(self.launcher, 'files_root_hidden_mode', False))
        embedded = bool(getattr(self.launcher, 'files_exp_embedded_mode', False))
        previous = getattr(self, '_files_root_experiment_applied', False)
        previously_embedded = getattr(self, '_files_root_embedded_applied', False)
        if enabled and not previous:
            self._files_root_saved_sizes = self.files_splitter.sizes()
            self._files_root_saved_bookmarks = self._browser_bookmarks_visible
        self._files_root_experiment_applied = enabled
        self._files_root_embedded_applied = embedded
        self.left.tree.setVisible(not embedded)
        self.left.header.setVisible(not embedded)
        self.embedded_files_exp.setVisible(embedded and self._workspace_mode == 'files')
        self.left.setVisible(not enabled or embedded)
        host = getattr(self, 'files_first_host', None)
        if host is not None:
            host.setVisible(
                not enabled or embedded or getattr(self.launcher, 'remote_15_mode', False))
        if embedded and not self._embedded_files_exp_roots_ready:
            self.reload_embedded_files_exp_roots()
        if embedded and not previously_embedded:
            stored = str(self.launcher.settings.value(
                'workspace_files_exp_embedded_splitter_sizes', '') or '')
            try:
                widths = [int(part) for part in stored.split('|')]
                if len(widths) != 2 or min(widths) < 100:
                    raise ValueError('invalid embedded splitter widths')
            except (ValueError, TypeError):
                # This is an initial *ratio*, not a fixed window pixel size.
                widths = [275, 725]
            self.files_splitter.setSizes(widths)
            if hasattr(self, '_queue_exp_width_restore'):
                self._queue_exp_width_restore()
        if enabled:
            self.set_browser_bookmarks_visible(False, persist=False)
            self.middle.tree.setProperty('remoteInactive', False)
            if self._workspace_mode == 'files':
                self.launcher._remote_area = 'directory'
        elif previous:
            sizes = getattr(self, '_files_root_saved_sizes', None)
            if sizes is not None and len(sizes) == 2 and all(v > 0 for v in sizes):
                self.files_splitter.setSizes(sizes)
            self.set_browser_bookmarks_visible(
                getattr(self, '_files_root_saved_bookmarks', True), persist=False)
        self.middle.tree.style().unpolish(self.middle.tree)
        self.middle.tree.style().polish(self.middle.tree)
        self.middle.tree.viewport().update()

    def web_view_active(self):
        panel = getattr(self, 'browser_preview', None)
        return (self.web_view is not None and panel is not None
                and not panel.isHidden() and self._workspace_mode == 'files')

    def schedule_web_bookmark_preview(self, item, _previous):
        """Selection means *only selection*, including wheel and Up/Down."""
        self._web_selection_timer.stop()

    def preview_selected_bookmark(self):
        """Deliberately disabled: opening a URL requires click, Right, Enter."""
        return None

    def choose_bookmark(self, item, _col, *, force=False):
        row = self.row_data(item)
        from webview_routes import bookmark_web_url
        url = bookmark_web_url(row)
        if url and self.is_bookmark_row(row):
            self._web_selection_timer.stop()
            # Keep legacy current-tab call shape for existing integrations;
            # new-tab selection explicitly asks the WebView for another tab.
            opened = (self.show_web_url(url, new_tab=True)
                      if getattr(self, 'bookmark_new_tab', False)
                      else self.show_web_url(url, new_tab=False))
            if not opened:
                # Do not route through activate()/execute() again: that would
                # retry the failed WebEngine import and show the same error twice.
                step = row['launch_actions'][0]
                self.launcher.open_target(
                    url, step.get('launch_browser', ''),
                    step.get('launch_browser_profile', ''))
            return
        if row and row.get('item_kind') in ('category', 'directory'):
            # Bookmark folders always open on a click. In double mode, only
            # hover preview is disabled; Files' middle column remains double.
            self.open_cascade(row, self.right.tree, item)

    def activate_row(self, pane, item):
        # Enter committed inside the inline filename editor is NOT an open.
        if (pane is self.middle and
                (getattr(pane.tree, '_rename_enter_guard', False) or
                 (hasattr(pane.tree, 'state') and
                  pane.tree.state() == QAbstractItemView.State.EditingState))):
            return
        row = self.row_data(item)
        if not row:
            return
        if pane is self.middle and row.get('_main_search_result'):
            if row.get('item_kind') in ('category', 'directory'):
                QTimer.singleShot(0, lambda r=row: self.open_main_search_folder(r))
                return
            if row.get('_search_selection_owner') or row.get('item_kind') == 'selection':
                self.launcher.activate(row)
                return
        # A keyboard Enter and a mouse double-click must use the SAME
        # third-column resolver, including managed JSON, Obsidian Markdown,
        # physical files, and authored/browser bookmark URLs.  The resolver
        # returns True when it handled the row, even for an external-editor
        # fallback, so no second launcher.activate() may follow.
        preview = getattr(self, 'preview_bookmark_from_list', None)
        if (pane is self.middle and
                row.get('item_kind') not in ('category', 'directory') and
                callable(preview) and preview(row)):
            return
        virtual = row.get('_launch_virtual_node')
        if virtual is not None:
            if virtual['kind'] == 'file':
                self.launcher.activate_virtual_launch_item(virtual.get('row'))
            else:
                # Keep the Qt item alive until its Enter/double-click event ends.
                QTimer.singleShot(0, lambda n=virtual: self.show_virtual_launch_directory(n))
            return
        if row.get('item_kind') in ('category', 'directory'):
            if pane is self.left:
                self.choose_files(item, 0)
            elif pane is self.middle:
                self.choose_middle(item, 0, force=True)
            else:
                self.choose_bookmark(item, 0, force=True)
        else:
            if pane is self.right:
                self.choose_bookmark(item, 0, force=True)
            else:
                self.launcher.activate(row)

    def open_cascade(self, row, widget, item=None):
        """Use Launcher's existing menu content/actions; no new command logic."""
        self.launcher.open_expanded_cascade(row, widget, item)

    def _middle_launch_move_source(self, item):
        # Disabled during search: filtered row indices cannot define an
        # unambiguous sibling order. Never drag runtime/physical rows as JSON.
        if (self._workspace_mode != 'files' or
                not isinstance(self._virtual_directory_node, dict) or
                self.middle_search.text().strip() or
                self.launcher.launch_sort_mode(self._virtual_directory_node) or
                len(self.middle.tree.selectedItems()) > 1):
            return None
        node = (self.row_data(item) or {}).get('_launch_virtual_node') if item else None
        return self.launcher.launch_json_move_source(node)

    def _middle_launch_move_target(self, point, mime, sender):
        if (self._workspace_mode != 'files' or
                not isinstance(self._virtual_directory_node, dict) or
                self.middle_search.text().strip() or
                self.launcher.launch_sort_mode(self._virtual_directory_node) or
                not mime.hasFormat(MOVE_MIME) or
                not self.launcher.launch_json_move_sender_valid(sender)):
            return None
        current = self._virtual_directory_node
        # Current directory must itself be a real JSON Page/category, not a
        # projected physical directory or a dynamic bookmark/application.
        if not virtual_studio_target(current, self.launcher.pages,
                                     self.launcher.authored_items):
            return None
        item = self.middle.tree.itemAt(point)
        hovered = (self.row_data(item) or {}).get('_launch_virtual_node') if item else None
        if hovered is not None:
            if not virtual_studio_target(hovered, self.launcher.pages,
                                         self.launcher.authored_items):
                return None
            rect = self.middle.tree.visualItemRect(item)
            fraction = (point.y() - rect.top()) / max(1, rect.height())
        else:
            fraction = 0.5
        placement = drop_placement(current, hovered, fraction=fraction)
        if placement is None or self.launcher.launch_sort.mode((placement['group_id'], placement['parent_id'])):
            return None
        return placement if move_destination_allowed(
            decode_source(mime.data(MOVE_MIME)), placement, self.launcher.authored_items) else None

    def _middle_launch_drop_target(self, point, mime):
        """Only a visible authored category or blank space of that category."""
        if not mime_sources(mime) or self._workspace_mode != 'files':
            return False
        current = getattr(self, '_virtual_directory_node', None)
        if not isinstance(current, dict):
            return False
        item = self.middle.tree.itemAt(point)
        hovered = (self.row_data(item) or {}).get('_launch_virtual_node') if item else None
        if hovered is not None and (not isinstance(hovered, dict)
                                    or hovered.get('runtime_catalog')):
            return False
        # The mouse often lands on an existing file/link row rather than on
        # blank space.  Add to that leaf's current category, never to the leaf.
        virtual = (hovered if isinstance(hovered, dict) and
                   (hovered.get('row') or {}).get('item_kind') == 'category'
                   else current)
        if not isinstance(virtual, dict) or virtual.get('runtime_catalog'):
            return False
        if virtual.get('kind') == 'page' and not virtual.get('item_id'):
            # The List blank area of an authored Page accepts file/URL drops too.
            # Only the *Files Exp root* is folder-only (a different drop target).
            pass
        elif (virtual.get('row') or {}).get('item_kind') != 'category':
            return False
        return virtual_item_identity(virtual)

    def context_menu(self, pane, point, *, global_pos=None):
        item = pane.tree.itemAt(point)
        if (pane is self.middle and getattr(self, '_main_search_active', False)
                and item is None):
            return  # Search has no current folder to modify/paste into.
        if not item:
            position = (global_pos if global_pos is not None else
                        pane.tree.viewport().mapToGlobal(point))
            if pane is self.middle and self.current_directory():
                # A real folder's blank-space Paste must not target a selected
                # child. Authored Pages are identified separately below.
                if self._virtual_directory_node is None:
                    pane.tree.clearSelection()
            if pane is self.middle:
                # Blank List / authored Page / physical folder: same entry.
                self.show_list_background_context(position)
            elif pane is self.left:
                # Legacy Exp (embedded Exp is handled by its own QTreeView).
                self.launcher.show_files_column_navigation_menu('exp', position)
            return
        row = self.row_data(item)
        if row is None:  # Non-actionable bookmark section heading.
            return
        if (pane is self.middle and (row.get('_search_selection_owner') or
                                     row.get('item_kind') == 'selection')):
            return  # Mail/JSON selection has no context menu by agreement.
        if pane is self.middle and row.get('_launch_virtual_node') is not None:
            self.launcher.show_virtual_launch_context(
                row['_launch_virtual_node'],
                global_pos if global_pos is not None else pane.tree.viewport().mapToGlobal(point),
                list_context=True)
            if getattr(self, '_main_search_active', False):
                self.launcher._search_list_context_popup = getattr(
                    self.launcher, '_launch_context_menu', None)
            return
        if pane is self.middle:
            tree = pane.tree
            # A right-click on a selected row keeps the full extended selection.
            # A right-click elsewhere changes the target to that one row.
            if not item.isSelected():
                tree.clearSelection()
                tree.setCurrentItem(item)
                item.setSelected(True)
            selected_rows = [self.row_data(i) for i in tree.selectedItems()]
            targets = context_paths(row, selected_rows, self.launcher.authored_items)
            shown = self.launcher.show_launch_context_menu(
                (global_pos if global_pos is not None else tree.viewport().mapToGlobal(point)), row,
                context_parent=self.launcher, selected_paths=targets,
                list_context=True)
            if shown and getattr(self, '_main_search_active', False):
                self.launcher._search_list_context_popup = getattr(
                    self.launcher, '_launch_context_menu', None)
            if (shown and len(targets) == 1 and
                    not getattr(self, '_main_search_active', False)):
                menu = getattr(self.launcher, '_launch_context_menu', None)
                if menu is not None:
                    for action in menu.actions():
                        # Built-in context rename uses a modal text dialog.
                        # Replace ONLY this pane's Rename action with inline.
                        if '名前の変更' in action.text():
                            try:
                                action.triggered.disconnect()
                            except (TypeError, RuntimeError):
                                pass
                            action.triggered.connect(
                                lambda checked=False, i=item:
                                self.begin_context_inline_rename(i))
                            break
        else:
            pane.tree.setCurrentItem(item)
            self.launcher.show_launch_context_menu(
                (global_pos if global_pos is not None else pane.tree.viewport().mapToGlobal(point)), row,
                context_parent=self.launcher, exp_context=True)
