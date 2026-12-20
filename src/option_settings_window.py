"""FRB Studio Family Generic Editor host: navigation is Launch-owned.

The editor HTML/CSS/JS are ALL in the Studio family; no second Qt editor is
implemented here.  A private loopback Node process handles Composition/Save.
"""
from __future__ import annotations
import json
import sys
import os
import shutil
import time
from uuid import uuid4
import hashlib
import math
from urllib.parse import urlencode
from pathlib import Path

from PySide6.QtCore import QRectF, QProcess, QProcessEnvironment, Qt, QUrl, QTimer, QStandardPaths, QRect, QPoint, QEvent
from PySide6.QtGui import QShortcut, QKeySequence, QGuiApplication, QCursor, QDesktopServices, QPalette, QColor, QPainterPath, QRegion
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QToolButton, QDialogButtonBox, QMessageBox
from PySide6.QtWebEngineWidgets import QWebEngineView

from frb_webview import create_profile, create_view
from launch_option_runtime import find_node, find_studio_root
from third_column_host_options import ensure_app_embedding_user_options


class _EditorPage(QWebEnginePage):
    def __init__(self, profile, editor):
        super().__init__(profile, editor)
        self.editor = editor

    def javaScriptConfirm(self, security_origin, message):
        owner = self.editor
        title = 'FRB Forger' if owner._document_path else 'FRB Launch'
        return owner._confirm_close(title, message, owner=owner.dialog_owner(),
                                    yes_text='OK', no_text='Cancel') == QMessageBox.StandardButton.Yes

    def javaScriptAlert(self, security_origin, message):
        owner = self.editor
        title = 'FRB Forger' if owner._document_path else 'FRB Launch'
        owner._show_notice(QMessageBox.Icon.Information, title, message,
                           owner=owner.dialog_owner())


def _airgrid_resize_edge(x, y, width, height, zoom=1):
    """Match the eight CSS edge zones in Qt logical coordinates."""
    if not (0 <= x < width and 0 <= y < height):
        return ''
    corner, edge = 14 * zoom, 6 * zoom
    vertical = 'n' if y < corner else 's' if height-y <= corner else ''
    horizontal = 'w' if x < corner else 'e' if width-x <= corner else ''
    if vertical and horizontal:
        return vertical + horizontal
    return ('n' if y < edge else 's' if height-y <= edge else
            'w' if x < edge else 'e' if width-x <= edge else '')


def _airgrid_resize_rect(rect, dx, dy, edge, minimum, area):
    """Resize only the grabbed edges, in screen-local logical pixels."""
    x, y, w, h = rect
    ax, ay, aw, ah = area
    left, top, right, bottom = x, y, x+w, y+h
    # A previously moved window may already straddle a monitor boundary.
    # Don't move its ungrabbed edges or jump on the first resize event.
    ar, ab = max(ax+aw,right), max(ay+ah,bottom)
    ax, ay = min(ax,left), min(ay,top)
    mw = min(minimum[0], right-ax if 'w' in edge else ar-left)
    mh = min(minimum[1], bottom-ay if 'n' in edge else ab-top)
    if 'w' in edge: left = max(ax, min(left+dx, right-mw))
    if 'e' in edge: right = max(left+mw, min(right+dx, ar))
    if 'n' in edge: top = max(ay, min(top+dy, bottom-mh))
    if 's' in edge: bottom = max(top+mh, min(bottom+dy, ab))
    return left, top, right-left, bottom-top


class _AirGridPopup(QWebEngineView):
    """Clip the native frameless surface to the same radius as the web panel."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 12, 12)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))


class _ForgerDesktopShell(QDialog):
    """Independent desktop surface; no previously docked QWidget is adopted."""
    def __init__(self, editor):
        super().__init__(None, editor._desktop_flags)
        self.editor = editor
        self.setWindowTitle(editor.windowTitle())
        self.setMinimumSize(510, 405)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        self.setAutoFillBackground(True)
        self.setPalette(editor.palette())
        self.save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self.save_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut.setAutoRepeat(False)
        self.save_shortcut.activated.connect(editor.request_save)

    def closeEvent(self, event):
        # The editor owns asynchronous dirty confirmation and server lifetime.
        event.ignore()
        self.editor.close()

    def reject(self):
        self.editor.close()


class OptionSettingsWindow(QDialog):
    def __init__(self, launch_home, state_dir, studio_root=None, parent=None, theme="light", document_path=None, *, confirm_close=None, show_notice=None, redock_document=None, run_action=None, git_options=None, exp_roots=None, workspace=None, quick_dive_path=None, treasure_folder=None, startup_started=None):
        startup_started = time.monotonic() if startup_started is None else startup_started
        super().__init__(parent)
        self._startup_started = startup_started
        self._workspace_owner = workspace
        self._quick_dive_path = Path(quick_dive_path).resolve() if quick_dive_path else None
        self._treasure_folder = Path(treasure_folder).resolve() if treasure_folder else None
        if self._treasure_folder and (self._quick_dive_path or document_path):
            raise ValueError('宝箱探索は独立した読み取り専用モードです。')
        self._quick_dive_anchor = QCursor.pos() if self._quick_dive_path else None
        self._quick_dive_started = time.monotonic()
        self._quick_dive_polling = False
        self._quick_dive_ready = False
        self._quick_dive_fallback = False
        self._document_path = Path(document_path).resolve() if document_path else None
        self._layout_path = None
        self._editor_heights = {}
        if self._document_path:
            key = hashlib.sha256(os.path.normcase(str(self._document_path)).encode('utf-8')).hexdigest()
            self._layout_path = Path(state_dir) / 'UserConfig' / 'forger_layout' / (key + '.json')
            try:
                self._editor_heights = self._valid_editor_heights(json.loads(self._layout_path.read_text(encoding='utf-8')))
            except (OSError, ValueError):
                pass
        self._confirm_close = confirm_close
        self._show_notice = show_notice
        self._redock_document = redock_document
        self._run_action = run_action
        self._action_pending = False
        self._action_polling = False
        self._action_origin = None
        self._action_poll_state = None
        self._action_poll_started = None
        self._action_poll_warned = False
        self._action_claimed_sequence = None
        self._forge_trace = None
        if self._document_path:
            from log_manager import runtime_trace
            trace = runtime_trace(Path(state_dir) / 'forge.log')
            open_id = uuid4().hex
            self._forge_trace = lambda event, **fields: trace(event, open_id=open_id, **fields)
            self._startup_trace('document.open', document=self._document_path.name,
                                native_action=callable(run_action))
        if not callable(confirm_close) or not callable(show_notice):
            raise ValueError("Launch共通確認・通知処理が必要です。")
        self._close_approved = False
        self._close_pending = False
        self.setWindowTitle(self._document_path.name + ' — FRB Forger' if self._document_path else 'FRB Launch — オプション設定')
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        if self._document_path:
            # Explicit desktop chrome survives Widget -> Window reparenting.
            self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowTitleHint |
                                Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint |
                                Qt.WindowType.WindowCloseButtonHint)
        self._desktop_flags = self.windowFlags()
        self._frb_desktop_geometry = None
        self._desktop_shell = None
        self.setMinimumSize(510, 405)
        self.resize(660, 530)
        self._theme = 'dark' if str(theme).lower() == 'dark' else 'light'
        if self._document_path:
            self._apply_editor_surface_background()
        self._stdout = ''
        self._root = find_studio_root(launch_home, studio_root)
        if self._root is None:
            raise RuntimeError('FRB Studio FamilyのOption Settingsが見つかりません。Studioを配置してください。')
        self._node = find_node(launch_home, self._root)
        if self._node is None:
            raise RuntimeError('Node.js実行環境がありません。同梱runtime/node/node.exeを確認してください（開発版のみPATH利用可）。')
        if self._document_path:
            self.resize(1100, 820)
        elif self._treasure_folder:
            self.setWindowTitle('FRB Treasure Box')
            self.resize(1100, 740)
        elif not self._quick_dive_path:
            ensure_app_embedding_user_options(state_dir)
        # A dedicated off-the-record browser profile prevents the short-lived
        # localhost token from being persisted in normal Launch browser history.
        profile_started = time.monotonic()
        self._profile = create_profile(self)
        view_started = time.monotonic()
        self.view = create_view(self, profile=self._profile, page_factory=_EditorPage,
                                page_owner=self, clipboard_origin=lambda: self._action_origin)
        self._page = self.view.page()
        self._startup_trace('web.view.created',
                            profile_ms=round((view_started-profile_started)*1000, 3),
                            view_ms=round((time.monotonic()-view_started)*1000, 3))
        if self._document_path:
            self._page.setBackgroundColor(QColor('#202b29' if self._theme == 'dark' else '#edf5f0'))
        self._airgrid_windows = []
        self._airgrid_dismiss_timer = QTimer(self)
        self._airgrid_dismiss_timer.setInterval(20)
        self._airgrid_dismiss_timer.timeout.connect(self._poll_airgrid_lifetime)
        self._airgrid_buttons = 0
        self._airgrid_drag = None
        self._airgrid_closing = False
        app = QGuiApplication.instance()
        app.installEventFilter(self)
        self._page.newWindowRequested.connect(self._open_airgrid_window)

        if self._forge_trace:
            self._page.loadFinished.connect(self._trace_web_loaded)
        # Scoped to this editor, never a global Launch shortcut. Web keydown
        # and Qt shortcut both invoke the same guarded save command.
        self._save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self._save_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._save_shortcut.setAutoRepeat(False)
        self._save_shortcut.activated.connect(self.request_save)
        self.label=QLabel('Generic Editorを起動しています…')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(2,2,2,2)
        self._editor_layout = layout
        layout.addWidget(self.view,1)
        self.label.setStyleSheet('font-size:10px;padding:0 3px;')
        self.label.setMaximumHeight(18)
        footer = self._editor_footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(self.label, 1)
        self.return_button = QToolButton(self)
        self.return_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.return_button.setText('FRB Launchへ戻す')
        self.return_button.setToolTip('編集状態を保持したままFRB Launchへ戻す')
        self.return_button.clicked.connect(self.request_redock)
        self.return_button.hide()
        footer.addWidget(self.return_button)
        layout.addLayout(footer)
        self._process=QProcess(self)
        self._process.setProgram(str(self._node))
        args = [
            str(self._root/'tools'/'option_settings'/'server.mjs'),
            '--studio-root', str(self._root),
            '--system-root', str(Path(launch_home)/'config'),
            '--user-root', str(Path(state_dir)/'UserConfig')
        ]
        if self._document_path:
            args += ['--document', str(self._document_path)]
            downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            args += ['--downloads', downloads or str(Path.home() / 'Downloads')]
            if exp_roots is not None:
                args += ['--exp-roots', json.dumps(exp_roots, ensure_ascii=False)]
            if git_options is not None:
                from context_menu_actions import read_git_commit_options
                try:
                    config = read_git_commit_options(git_options)
                    choices = [{'value': '', 'label': '選択してください'}]
                    if config.get('enabled') and config.get('version') == 2:
                        choices.extend({'value': r['id'], 'label': f'{r["name"]} [{r["path"]}]'} for r in config['repositories'])
                except (OSError, ValueError):
                    choices = [{'value': '', 'label': 'Git設定を確認してください'}]
                args += ['--git-repositories', json.dumps(choices, ensure_ascii=True)]
            if callable(self._run_action):
                self._action_timer = QTimer(self)
                self._action_timer.setInterval(200)
                self._action_timer.timeout.connect(self._poll_action)
                self._action_timer.start()
                if self._forge_trace:
                    self._forge_trace('web.poll.timer.started', interval_ms=200)
            db = Path(state_dir) / 'file_index.db'
            python = shutil.which('python') if getattr(sys, 'frozen', False) else sys.executable
            if db.is_file() and python:
                args += ['--data-source-db', str(db)]
                env = QProcessEnvironment.systemEnvironment()
                env.insert('FRB_DATA_PYTHON', str(python))
                self._process.setProcessEnvironment(env)
        if self._quick_dive_path:
            args += ['--quick-dive', str(self._quick_dive_path)]
        elif self._treasure_folder:
            args += ['--treasure-folder', str(self._treasure_folder)]
        if self._quick_dive_path or self._treasure_folder:
            self._quick_timer = QTimer(self)
            self._quick_timer.setInterval(80)
            self._quick_timer.timeout.connect(self._poll_quick_dive)
            self._quick_timer.start()
        self._process.setArguments(args)
        self._process.readyReadStandardOutput.connect(self._on_output)
        self._process.readyReadStandardError.connect(self._on_error)
        self._process.errorOccurred.connect(lambda e: self.label.setText('起動エラー: '+self._process.errorString()))
        if self._forge_trace:
            self._process.started.connect(lambda: self._startup_trace('web.process.started'))
            self._process.errorOccurred.connect(lambda e: self._startup_trace('web.process.error'))
        self._startup_trace('web.process.start')
        self._process.start()

    @staticmethod
    def _valid_editor_heights(value):
        if not isinstance(value, dict):
            return {}
        result = {k: v for k, v in value.items() if isinstance(k, str)
                  and type(v) is int and 80 <= v <= 20000}
        if type(value.get('propertiesCollapsed')) is bool:
            result['propertiesCollapsed'] = value['propertiesCollapsed']
        return result

    def _store_editor_heights(self, value):
        if not self._layout_path or not isinstance(value, dict):
            return
        heights = self._valid_editor_heights(value)
        if heights == self._editor_heights:
            return
        try:
            self._layout_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._layout_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(heights, ensure_ascii=False), encoding='utf-8')
            tmp.replace(self._layout_path)
            self._editor_heights = heights
        except OSError as exc:
            if self._forge_trace:
                self._forge_trace('layout.save.error', error=str(exc))

    def _apply_editor_surface_background(self):
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        self.setAutoFillBackground(True)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor('#202b29' if self._theme == 'dark' else '#edf5f0'))
        self.setPalette(palette)

    def dialog_owner(self):
        if getattr(self, '_workspace_owner', None) is not None:
            return self._workspace_owner.dialog_owner()
        return self._desktop_shell or self.window()

    def _release_view(self):
        old = self.view
        old.hide()
        # Unbind before destruction, rather than letting two views compete for
        # the same page's native render delegate. The page is session-owned.
        old.setPage(None)
        if self._editor_layout.indexOf(old) >= 0:
            self._editor_layout.removeWidget(old)
        old.deleteLater()

    def rebind_editor_view(self):
        """Create a fresh dock surface; never reparent a live WebEngine view."""
        if not self._document_path:
            return
        self._release_view()
        self._apply_editor_surface_background()
        new = create_view(self, page=self._page,
                          attach=lambda view: self._editor_layout.insertWidget(0, view, 1))
        self.view = new
        new.show()
        self._editor_layout.invalidate()
        self._editor_layout.activate()
        self.update()

    def is_desktop(self):
        return self._desktop_shell is not None

    def leave_desktop_shell(self):
        shell = self._desktop_shell
        if shell is None:
            return
        self._frb_desktop_geometry = shell.normalGeometry()
        shell.hide()
        self._desktop_shell = None
        # The caller creates the dock surface and detaches the old page before
        # the deferred destruction of this shell runs. Only plain footer
        # controls migrate; no web surface or document host is reparented.
        self._editor_footer.addWidget(self.label, 1)
        self._editor_footer.addWidget(self.return_button)
        self.label.show()
        self.return_button.hide()
        shell.deleteLater()

    def show_desktop(self, geometry=None, *, activate=True):
        shell = self._desktop_shell
        if shell is None:
            self.hide()
            self._release_view()
            shell = _ForgerDesktopShell(self)
            self._desktop_shell = shell
            self.destroyed.connect(shell.deleteLater)
            if geometry is None:
                geometry = self._frb_desktop_geometry
            if geometry is not None:
                shell.setGeometry(geometry)
            else:
                shell.resize(1100, 820)
            shell.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not activate)
            # Establish the top-level HWND without any docked widgets in its
            # ancestry. The fresh view is a direct child of that window.
            shell.show()
            new = create_view(shell, page=self._page,
                              attach=lambda view: shell.body.addWidget(view, 1))
            self.view = new
            footer = QHBoxLayout()
            footer.setContentsMargins(2, 0, 2, 2)
            footer.addWidget(self.label, 1)
            footer.addWidget(self.return_button)
            shell.body.addLayout(footer)
            self.label.show()
            self.return_button.setVisible(callable(self._redock_document))
            new.show()
            shell.body.activate()
            QTimer.singleShot(250, self._trace_desktop_surface)
            self._apply_native_titlebar_theme()
            shell.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        elif activate:
            shell.showNormal()
        if activate:
            self.activate_desktop()

    def _trace_desktop_surface(self):
        shell = self._desktop_shell
        if shell is None or not self._forge_trace:
            return
        view = self.view
        size, outer = view.size(), shell.size()
        self._forge_trace('desktop.surface', width=size.width(), height=size.height(),
                          shell_width=outer.width(), shell_height=outer.height(),
                          visible=view.isVisible(), direct_parent=view.parentWidget() is shell)
        # Geometry only, no URL/token, text or document data.
        self._page.runJavaScript('JSON.stringify({width:innerWidth,height:innerHeight,dpr:devicePixelRatio})',
                                 lambda value: self._forge_trace('desktop.viewport', value=value))

    def activate_desktop(self):
        shell = self._desktop_shell
        if shell is not None:
            shell.raise_()
            shell.activateWindow()
            self.view.setFocus()

    def _open_airgrid_window(self, request):
        # Only user-initiated requests from the private editor. Blank popups
        # remain AirGrid; HTTP(S) destinations open in the system browser.
        # A separate QWebEngineView is a desktop window, not a clipped HTML panel.
        quick = getattr(self, '_quick_dive_path', None)
        if not (self._document_path or quick or getattr(self, '_treasure_folder', None)) or not self._action_origin or (not request.isUserInitiated() and not (quick and not self._airgrid_windows)):
            return
        url = request.requestedUrl()
        # Markdown Ctrl-click opens a user-initiated HTTP(S) popup. Route it
        # to the system browser, not the embedded editor or AirGrid.
        if url.scheme() in ('http', 'https') and url.isValid() and url.host() and not url.userInfo():
            QDesktopServices.openUrl(url)
            return
        if url.toString() not in ('', 'about:blank'):
            return
        def prepare_popup(view):
            view.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
            view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            view.setWindowTitle('Keyboarder Ex AirGrid')
        popup = create_view(self.parentWidget() if quick else self.dialog_owner(),
                            profile=self._profile, view_factory=_AirGridPopup,
                            attach=prepare_popup, clipboard_origin=lambda: self._action_origin)
        page = popup.page()
        is_root = not self._airgrid_windows
        popup._frb_user_moved = False
        popup._frb_user_resized = False
        popup._frb_resize_minimum = (320, 280)
        self._airgrid_windows.append(popup)
        popup.destroyed.connect(lambda *_: self._forget_airgrid_window(popup))
        page.newWindowRequested.connect(self._open_airgrid_window)
        page.windowCloseRequested.connect(popup.close)
        page.titleChanged.connect(popup.setWindowTitle)
        root_position = QPoint(self._quick_dive_anchor) if quick and is_root else None
        selected_anchor = None
        last_logged_geometry = None
        root_ready = not is_root or bool(quick)
        pending_geometry = None
        def place(rect):
            nonlocal root_position, pending_geometry, last_logged_geometry
            if not rect.isValid() or popup._frb_user_resized: return
            if not root_ready:
                pending_geometry = QRect(rect)
                return
            if getattr(popup, "_frb_user_moved", False):
                # The data load may still request a larger size. Keep the
                # user-selected position, but honor that size request.
                rect = QRect(popup.geometry().x(), popup.geometry().y(), rect.width(), rect.height())
                screen = QGuiApplication.screenAt(popup.geometry().center()) or self.screen()
            elif is_root and selected_anchor is not None:
                center, top, bottom = selected_anchor
                screen = QGuiApplication.screenAt(center) or self.screen()
                area = screen.availableGeometry()
                w = min(max(300, rect.width()), area.width())
                h = min(max(280, rect.height()), area.height())
                x = center.x() - w // 2
                y = bottom + 8
                if y + h > area.bottom() + 1 and top - 8 - h >= area.top():
                    y = top - 8 - h
                rect = QRect(x, y, w, h)
            elif is_root and root_position is not None:
                rect = QRect(rect)
                rect.moveTopLeft(root_position)
                screen = QGuiApplication.screenAt(root_position) or self.screen()
            elif is_root:
                view_rect = QRect(self.view.mapToGlobal(self.view.rect().topLeft()), self.view.size())
                near = view_rect.adjusted(-24,-24,24,24)
                # The embedded page can report screenX=0. Never launch the first
                # popup at a remote screen edge; use the actual Forger viewport.
                if not near.contains(rect.topLeft()):
                    cursor = QCursor.pos()
                    anchor = cursor if view_rect.contains(cursor) else view_rect.center()
                    rect = QRect(rect)
                    rect.moveTopLeft(anchor)
                screen = QGuiApplication.screenAt(rect.topLeft()) or self.screen()
            else:
                screen = QGuiApplication.screenAt(rect.center()) or self.screen()
            area = screen.availableGeometry()
            w = min(max(300, rect.width()), area.width())
            h = min(max(280, rect.height()), area.height())
            x = max(area.left(), min(rect.x(), area.right() - w + 1))
            y = max(area.top(), min(rect.y(), area.bottom() - h + 1))
            popup._frb_resize_minimum = (480, 440) if w >= 480 and h >= 440 else (320, 280)
            popup.setGeometry(QRect(x,y,w,h))
            if is_root:
                root_position = popup.geometry().topLeft()
                position = (x, y, w, h)
                if self._forge_trace and position != last_logged_geometry:
                    self._forge_trace('airgrid.root.place', x=x, y=y, width=w, height=h,
                                      anchored=selected_anchor is not None)
                    last_logged_geometry = position
        page.geometryChangeRequested.connect(place)
        geometry = request.requestedGeometry()
        popup.resize(320, 280)
        if not geometry.isValid() and is_root:
            geometry = QRect(self.view.mapToGlobal(self.view.rect().center()), popup.size())
        if geometry.isValid(): place(geometry)
        request.openIn(page)
        def show_popup():
            popup.show()
            popup.raise_()
            popup.activateWindow()
            self._reset_airgrid_pointer()
            self._airgrid_dismiss_timer.start()
        if is_root and not quick:
            # Use JSON text across the WebEngine callback boundary. A JS object
            # is not reliably returned as a Python dict on all Qt bindings.
            # Root position is relative to the live view, including dock offset.
            def finish_anchor(value, source):
                nonlocal root_ready, selected_anchor
                if popup not in self._airgrid_windows or root_ready:
                    return
                try:
                    value = json.loads(value) if isinstance(value, str) else value
                    if isinstance(value, dict):
                        coords = [float(value[k]) for k in ('x', 'top', 'bottom')]
                        if not all(math.isfinite(v) for v in coords) or coords[1] > coords[2]:
                            raise ValueError('invalid anchor')
                        view = self.view
                        zoom = view.zoomFactor()
                        x, top, bottom = (round(v * zoom) for v in coords)
                        center = view.mapToGlobal(QPoint(x, (top + bottom) // 2))
                        selected_anchor = (center, view.mapToGlobal(QPoint(x, top)).y(),
                                           view.mapToGlobal(QPoint(x, bottom)).y())
                        if self._forge_trace:
                            base = view.mapToGlobal(QPoint(0, 0))
                            self._forge_trace('airgrid.root.anchor', source=source, valid=True,
                                              local_x=coords[0], local_top=coords[1], local_bottom=coords[2],
                                              view_x=base.x(), view_y=base.y(), zoom=zoom,
                                              global_x=center.x(), global_top=selected_anchor[1],
                                              global_bottom=selected_anchor[2])
                except (KeyError, TypeError, ValueError, OverflowError):
                    selected_anchor = None
                if selected_anchor is None and source == 'opener':
                    # Independent fallback: the newly created popup has its own
                    # copy, so an opener callback failure cannot lose the anchor.
                    page.runJavaScript('window.frbAirGridRootAnchorJSON || "null"',
                                       lambda v: finish_anchor(v, 'popup'))
                    return
                if selected_anchor is None and self._forge_trace:
                    self._forge_trace('airgrid.root.anchor', source=source, valid=False)
                root_ready = True
                rect = pending_geometry if pending_geometry is not None else QRect(geometry)
                place(rect)
                show_popup()
                if selected_anchor is not None:
                    # Native show/resize may adjust the initial window geometry.
                    # Reapply using its actual size, never the menu pointer.
                    def reapply():
                        if popup in self._airgrid_windows:
                            place(popup.geometry())
                    QTimer.singleShot(0, reapply)
            self._page.runJavaScript(
                '(()=>{const a=JSON.stringify(window.frbAirGridRootAnchor||null);window.frbAirGridRootAnchor=null;return a;})()',
                lambda v: finish_anchor(v, 'opener'))
        else:
            show_popup()

    @staticmethod
    def _airgrid_mouse_buttons():
        # Qt delivers clicks within Launch. On Windows sample physical button
        # transitions as well, so a click in another application can dismiss.
        if sys.platform != 'win32':
            return 0
        import ctypes
        state = ctypes.windll.user32.GetAsyncKeyState
        return sum((1 << i) for i, vk in enumerate((1, 2, 4, 5, 6)) if state(vk) & 0x8000)

    def _reset_airgrid_pointer(self):
        self._airgrid_buttons = self._airgrid_mouse_buttons()

    def _airgrid_contains(self, pos):
        return (getattr(self, '_quick_dive_fallback', False) and self.isVisible() and self.frameGeometry().contains(pos)) or any(w.isVisible() and w.frameGeometry().contains(pos)
                   for w in self._airgrid_windows)

    def _update_airgrid_resize(self, pos):
        popup, start, origin, edge, area = self._airgrid_drag
        bounds = (area.x(), area.y(), area.width(), area.height())
        rect = (origin.x(), origin.y(), origin.width(), origin.height())
        geometry = _airgrid_resize_rect(rect, pos.x()-start.x(), pos.y()-start.y(),
                                        edge, popup._frb_resize_minimum, bounds)
        if popup.geometry() != QRect(*geometry):
            popup.setGeometry(QRect(*geometry))

    def _finish_airgrid_drag(self):
        drag, self._airgrid_drag = self._airgrid_drag, None
        if drag is not None and len(drag) == 5:
            # Release only a resize grab; the header's system move is unchanged.
            try:
                drag[0].releaseMouse()
            except RuntimeError:
                pass

    def eventFilter(self, watched, event):
        kind = event.type()
        # Launch's application-wide QShortcut resolves before DOM keydown.
        # Claim only the shortcut override in our WebViews (including the
        # Chromium focus child); leave the subsequent KeyPress to the DOM.
        # Native Exp/List and other windows keep their existing slash routing.
        if (kind == QEvent.Type.ShortcutOverride
                and (event.text() == '/' or (event.key() == Qt.Key.Key_Slash and not event.text()))
                and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)):
            surfaces = [getattr(self, 'view', None), *getattr(self, '_airgrid_windows', [])]
            current = watched
            while current is not None:
                if any(current is surface for surface in surfaces):
                    event.accept()
                    return True
                current = current.parent()
        if getattr(self, '_airgrid_windows', None):
            mouse_kinds = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
                           QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
            if kind in mouse_kinds:
                window = watched
                while window is not None and window not in self._airgrid_windows:
                    match = next((w for w in self._airgrid_windows if w.windowHandle() == window), None)
                    if match is not None:
                        window = match
                        break
                    window = window.parent()
                pos = event.globalPosition().toPoint()
                drag = self._airgrid_drag
                if drag is not None:
                    if kind == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                        if len(drag) == 5:
                            self._update_airgrid_resize(pos)
                        else:
                            popup, start, origin = drag
                            popup.move(origin + pos - start)
                        return True
                    if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                        if len(drag) == 5:
                            self._update_airgrid_resize(pos)
                        self._finish_airgrid_drag()
                        return True
                    if not event.buttons() & Qt.MouseButton.LeftButton:
                        self._finish_airgrid_drag()
                if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
                    self._reset_airgrid_pointer()
                    if window is None:
                        # Click target, not pointer hover or focus, decides lifetime.
                        self._dismiss_airgrid()
                    elif kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                        p = window.mapFromGlobal(pos)
                        zoom = window.zoomFactor()
                        edge = _airgrid_resize_edge(p.x(), p.y(), window.width(), window.height(), zoom)
                        if edge:
                            window._frb_user_resized = True
                            origin = QRect(window.geometry())
                            area = (QGuiApplication.screenAt(origin.center()) or self.screen()).availableGeometry()
                            self._airgrid_drag = (window, pos, origin, edge, QRect(area))
                            shape = (Qt.CursorShape.SizeFDiagCursor if edge in ('nw','se') else
                                     Qt.CursorShape.SizeBDiagCursor if edge in ('ne','sw') else
                                     Qt.CursorShape.SizeHorCursor if edge in ('e','w') else Qt.CursorShape.SizeVerCursor)
                            window.grabMouse(QCursor(shape))
                            return True
                        # The 28px DOM title bar begins at the 7px panel inset.
                        # Reserve the right-hand close + field/caption control strip.
                        # The DOM title bar handles clicks there, never native drag.
                        if 8*zoom <= p.y() < 36*zoom and 10*zoom <= p.x() < window.width()-117*zoom:
                            window._frb_user_moved = True
                            handle = window.windowHandle()
                            if handle is None or not handle.startSystemMove():
                                self._airgrid_drag = (window, pos, window.pos())
                            return True
        return super().eventFilter(watched, event)

    def _poll_airgrid_lifetime(self):
        if not self._airgrid_windows and not getattr(self, '_quick_dive_fallback', False):
            return
        buttons = self._airgrid_mouse_buttons()
        pressed = buttons & ~self._airgrid_buttons
        self._airgrid_buttons = buttons
        if self._airgrid_drag is not None:
            if sys.platform == 'win32':
                if len(self._airgrid_drag) == 5:
                    self._update_airgrid_resize(QCursor.pos())
                if not buttons & 1:
                    self._finish_airgrid_drag()
            return
        if pressed and not self._airgrid_contains(QCursor.pos()):
            self._dismiss_airgrid()

    def _dismiss_airgrid(self):
        self._airgrid_dismiss_timer.stop()
        if self._airgrid_closing:
            return
        self._airgrid_closing = True
        self._finish_airgrid_drag()
        # JS owns the cascade and overlay; native close is a fallback.
        windows = tuple(self._airgrid_windows)
        def close_remaining(_result=None):
            for popup in windows:
                if popup in self._airgrid_windows:
                    popup.close()
            self._airgrid_closing = False
        self._page.runJavaScript(
            "window.dispatchEvent(new Event('frb-airgrid-dismiss'))", close_remaining)

    def _forget_airgrid_window(self, popup):
        if popup in self._airgrid_windows: self._airgrid_windows.remove(popup)
        if self._airgrid_drag is not None and self._airgrid_drag[0] is popup:
            self._airgrid_drag = None
        if not self._airgrid_windows: self._airgrid_dismiss_timer.stop()

    def _startup_trace(self, event, **fields):
        if self._forge_trace:
            self._forge_trace(event, elapsed_ms=round((time.monotonic()-self._startup_started)*1000, 3), **fields)

    def _trace_web_loaded(self, ok):
        self._startup_trace('web.page.loaded', success=bool(ok))
        # New navigation creates a new JavaScript editor and sequence counter.
        self._action_claimed_sequence = None
        self._action_poll_state = None

    def _trace_poll_state(self, stage, **fields):
        # State transitions only. Polling every 200ms must not flood logs.
        key = (stage, tuple(sorted(fields.items())))
        if key == getattr(self, '_action_poll_state', None):
            return
        self._action_poll_state = key
        if self._forge_trace:
            self._forge_trace('web.action.state', stage=stage, **fields)

    def _poll_action(self):
        if self._action_pending or self._close_pending or self._close_approved or not self._action_origin:
            return
        if self._action_polling:
            started = self._action_poll_started
            if started is not None and time.monotonic() - started >= 5 and not self._action_poll_warned:
                self._action_poll_warned = True
                self._trace_poll_state('callback.timeout')
            return
        if self.view.url().toString().split('?', 1)[0] != self._action_origin:
            self._trace_poll_state('origin.wait')
            return
        self._action_polling = True
        self._action_poll_started = time.monotonic()
        self._action_poll_warned = False
        try:
            self.view.page().runJavaScript(
                'window.frbTakeAction ? window.frbTakeAction() : JSON.stringify({stage:"bridge.missing",sequence:0,request:null})',
                0, self._receive_action)
        except Exception as exc:
            self._action_polling = False
            self._trace_poll_state('callback.error', error_type=type(exc).__name__)

    def _receive_action(self, payload):
        self._action_polling = False
        if self._action_pending or self._close_pending or self._close_approved or self.view.url().toString().split('?', 1)[0] != self._action_origin:
            return
        try:
            if not isinstance(payload, str) or not payload:
                raise ValueError('Expected JSON string')
            envelope = json.loads(payload)
            if not isinstance(envelope, dict):
                raise ValueError('Expected JSON object')
            stage, sequence, request = envelope['stage'], envelope['sequence'], envelope['request']
            if stage not in ('idle', 'button.clicked', 'api.request', 'api.accepted', 'api.failed', 'finished', 'failed', 'bridge.missing') or type(sequence) is not int or sequence < 0:
                raise ValueError('Invalid bridge state')
            if request is not None and (not isinstance(request, dict) or stage != 'api.accepted'):
                raise ValueError('Invalid bridge request')
        except (ValueError, TypeError, KeyError):
            self._trace_poll_state('callback.invalid', payload_type=type(payload).__name__)
            return
        self._trace_poll_state(stage, sequence=sequence)
        if request is None or sequence == self._action_claimed_sequence:
            return
        self._action_claimed_sequence = sequence
        self._action_pending = True
        trace = getattr(self, '_forge_trace', None)
        if trace:
            trace('web.action.received', sequence=sequence)
        # Leave QWebEngine's callback before entering a native confirmation.
        QTimer.singleShot(0, lambda: self._dispatch_action(request))

    def _dispatch_action(self, request):
        trace = getattr(self, '_forge_trace', None)
        if trace:
            trace('web.action.dispatch')
        try:
            if self._close_pending or self._close_approved or self.view.url().toString().split('?', 1)[0] != self._action_origin:
                return
            try:
                result = self._run_action(self._document_path, request, self.dialog_owner())
            except Exception as exc:
                result = {'success': False, 'message': str(exc)}
                if trace:
                    trace('web.action.error', error_type=type(exc).__name__)
            if trace:
                trace('web.action.finish', success=bool(result.get('success')))
            self.view.page().runJavaScript('window.frbFinishAction && window.frbFinishAction(' + json.dumps(result, ensure_ascii=True) + ')')
        finally:
            self._action_pending = False

    def request_save(self):
        self.view.page().runJavaScript("window.frbEditorSave && window.frbEditorSave()")

    def request_redock(self):
        if (not self._document_path or not self.is_desktop()
                or self._close_pending or self._close_approved
                or not callable(self._redock_document)):
            return
        self._redock_document(self)

    def _apply_native_titlebar_theme(self, window=None):
        """Match the Windows DWM caption to Launch's light/dark theme.

        The WebEngine CSS cannot style a native QDialog title bar.
        On older Windows builds, unsupported DWM attributes fail harmlessly.
        """
        if sys.platform != 'win32':
            return
        try:
            import ctypes
            hwnd = ctypes.c_void_p(int((window or self._desktop_shell or self).winId()))
            set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
            dark = ctypes.c_int(1 if self._theme == 'dark' else 0)
            for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
                if set_attribute(hwnd, attribute, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                    break
            # Windows 11: match the Launch dark green titlebar instead of black.
            # COLORREF is 0x00BBGGRR; 0xFFFFFFFF restores OS defaults in light mode.
            caption = ctypes.c_uint32(0x00272b20 if self._theme == 'dark' else 0xFFFFFFFF)
            foreground = ctypes.c_uint32(0x00ebf0e6 if self._theme == 'dark' else 0xFFFFFFFF)
            set_attribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
            set_attribute(hwnd, 36, ctypes.byref(foreground), ctypes.sizeof(foreground))
        except (OSError, AttributeError, ValueError):
            # Native caption theming is cosmetic.  Never block option editing.
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self.return_button.setVisible(bool(self._document_path and self.is_desktop()
                                           and callable(self._redock_document)))
        if self.isWindow() and not self._document_path:
            self._apply_native_titlebar_theme()

    def set_theme(self, theme):
        self._theme = 'dark' if str(theme).lower() == 'dark' else 'light'
        if self._document_path:
            self._apply_editor_surface_background()
            self._page.setBackgroundColor(QColor('#202b29' if self._theme == 'dark' else '#edf5f0'))
            if self._desktop_shell is not None:
                self._desktop_shell.setPalette(self.palette())
        if self.is_desktop() or (self.isVisible() and self.isWindow()):
            self._apply_native_titlebar_theme()
        if self.view.url().isValid():
            self.view.page().runJavaScript(
                "document.documentElement.dataset.theme = " + json.dumps(self._theme))

    def _on_output(self):
        self._stdout+=bytes(self._process.readAllStandardOutput()).decode('utf-8','replace')
        while '\n' in self._stdout:
            line,self._stdout=self._stdout.split('\n',1)
            try:
                ready=json.loads(line)
                event=ready.get('trace') if isinstance(ready,dict) else None
                trace_fields={
                    'treasure.box.loaded': ('path',), 'treasure.box.error': ('path',),
                    'treasure.qiita.request': ('url','authenticated'),
                    'treasure.qiita.response': ('status','page'),
                    'treasure.qiita.complete': ('count',), 'treasure.qiita.error': ('kind',),
                }
                if event == 'document.import.saved' and self._document_path and self._document_path.suffix.casefold() in ('.md', '.json'):
                    target = self._document_path.with_suffix('.json' if self._document_path.suffix.casefold() == '.md' else '.md')
                    if ready.get('path') == str(target):
                        self._document_path = target
                        if self._layout_path:
                            key = hashlib.sha256(os.path.normcase(str(target)).encode('utf-8')).hexdigest()
                            self._layout_path = self._layout_path.parent / (key + '.json')
                            self._editor_heights = {}  # force presentation-state write for the new file
                        self.label.setText(str(target))
                        if self._workspace_owner is not None:
                            self._workspace_owner._sync()
                            if self._workspace_owner._document_path == target:
                                self._workspace_owner.active_document_changed.emit(target)
                        else:
                            self.setWindowTitle(target.name + ' — FRB Forger')
                    continue
                if event in ('web.startup.summary', 'web.startup.frame'):
                    # The token-protected Node endpoint validates numeric-only metrics.
                    # Receipt time is distinct from the browser's navigation-relative clock.
                    if self._forge_trace and isinstance(ready.get('metrics'), dict):
                        fields = {'metrics': ready['metrics']}
                        if isinstance(ready.get('slowest_js'), str):
                            fields['slowest_js'] = ready['slowest_js']
                        self._startup_trace(event, **fields)
                    continue
                if event in trace_fields:
                    if self._forge_trace:
                        self._forge_trace(event, **{k:ready[k] for k in trace_fields[event] if k in ready})
                    continue
                port,token=int(ready['port']),ready['token']
            except (ValueError,KeyError,TypeError):
                continue
            if not 1 <= port <= 65535 or not isinstance(token,str):
                continue
            self._action_origin = f'http://127.0.0.1:{port}/'
            self._startup_trace('web.server.ready')
            query = {'token': token, 'theme': self._theme}
            if callable(self._run_action):
                query['native'] = '1'
            if self._document_path:
                query['airgrid_native'] = '1'
                query['startup_trace'] = '1'
                if getattr(self, '_workspace_owner', None) is not None:
                    query['workspace_tabs'] = '1'
                query['editor_heights'] = json.dumps(self._editor_heights, ensure_ascii=False)
            if self._quick_dive_path:
                query.update(quick_dive='1', airgrid_native='1')
            elif self._treasure_folder:
                query.update(treasure_explore='1', airgrid_native='1')
            self._startup_trace('web.navigation.start')
            self.view.load(QUrl(self._action_origin + '?' + urlencode(query)))
            self.label.setText(str(self._document_path) if self._document_path else 'User設定は保存後に反映されます。Launchの再起動が必要な項目があります。')

    def _poll_quick_dive(self):
        if self._quick_dive_polling:
            return
        if not self._quick_dive_ready and not self._airgrid_windows and time.monotonic() - self._quick_dive_started > 45 and not self.isVisible():
            self._quick_timer.stop()
            self._show_notice(QMessageBox.Icon.Warning, 'FRB Treasure Box' if getattr(self, '_treasure_folder', None) else 'FRB ちょい掘り！', '探索画面を起動できませんでした。', owner=self.parentWidget())
            self.close()
            return
        if not self._action_origin:
            return
        self._quick_dive_polling = True
        self._page.runJavaScript('JSON.stringify(window.frbQuickDiveState || null)', self._quick_dive_result)

    def _quick_dive_result(self, value):
        self._quick_dive_polling = False
        if not self._quick_timer.isActive():
            return
        try:
            state = json.loads(value) if isinstance(value, str) else None
        except ValueError:
            return
        if not isinstance(state, dict):
            return
        if state.get('ready'):
            self._quick_dive_ready = True
        if state.get('done'):
            self._quick_timer.stop()
            if isinstance(state.get('text'), str):
                QGuiApplication.clipboard().setText(state['text'])
            elif state.get('error'):
                self._show_notice(QMessageBox.Icon.Warning, 'FRB Treasure Box' if getattr(self, '_treasure_folder', None) else 'FRB ちょい掘り！', str(state['error']), owner=self.parentWidget())
            self.close()
        elif getattr(self, '_treasure_folder', None) and state.get('ready') and not self.isVisible():
            self.label.hide()
            self.show()
            self.raise_()
            self.activateWindow()
        elif state.get('fallback') and not self.isVisible():
            self.setWindowTitle('FRB ちょい掘り！')
            self.label.hide()
            self._quick_dive_fallback = True
            self.show()
            self.raise_()
            self.activateWindow()
            self._reset_airgrid_pointer()
            self._airgrid_dismiss_timer.start()

    def _on_error(self):
        message=bytes(self._process.readAllStandardError()).decode('utf-8','replace').strip()
        if message:
            if self._forge_trace:
                self._forge_trace('web.server.stderr', length=len(message))
            self.label.setText('Generic Editor: '+message[:400])

    def reject(self):
        if getattr(self, '_treasure_folder', None) and not getattr(self, '_treasure_close_in_progress', False):
            self.close()  # native Escape must run the host cleanup too
        elif self._document_path and not self._close_approved:
            self.close()
        else:
            super().reject()

    def _confirm_document_close(self, state):
        # Keep the pending guard during the shared confirmation's local event
        # loop, so another close request cannot start a second approval.
        try:
            if isinstance(state, str):
                try:
                    state = json.loads(state)
                except (ValueError, TypeError):
                    state = None
            if isinstance(state, dict) and 'editorHeights' in state:
                self._store_editor_heights(state['editorHeights'])
            if not isinstance(state, dict) or type(state.get('dirty')) is not bool:
                title, message = '文書を閉じる', '編集状態を確認できません。閉じますか？'
            elif state.get('saving'):
                self.label.setText('保存中です。完了後に閉じてください。')
                return
            elif state.get('dirty'):
                title, message = '未保存の変更', '未保存の変更を破棄して閉じますか？'
            else:
                self._close_approved = True
                self.close()
                return
            answer = self._confirm_close(title, message, owner=self.dialog_owner(), warning=True)
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._close_approved = True
            self.close()
        except Exception as exc:
            self.label.setText('終了確認エラー: ' + str(exc))
        finally:
            self._close_pending = False

    def closeEvent(self,event):
        if getattr(self, '_quick_dive_path', None) or getattr(self, '_treasure_folder', None):
            self._quick_timer.stop()
            self._airgrid_dismiss_timer.stop()
        if getattr(self, '_action_pending', False):
            event.ignore(); return
        if self._document_path and not self._close_approved:
            event.ignore()
            if not self._close_pending:
                self._close_pending = True
                self._page.runJavaScript('window.frbEditorCloseState ? JSON.stringify(window.frbEditorCloseState()) : null', self._confirm_document_close)
            return
        for popup in list(self._airgrid_windows):
            popup.close()
        # Release the local server when its owning window closes.
        if self._process.state()!=QProcess.ProcessState.NotRunning:
            self._process.terminate()
            if not self._process.waitForFinished(1500):
                self._process.kill()
                self._process.waitForFinished(1000)
        # QDialog.closeEvent invokes the virtual reject().  For Treasure,
        # reject normally routes Escape through close() to release the host.
        # During closeEvent that would re-enter QWidget.close and leave the
        # dialog visible after its web content and server have disappeared.
        self._treasure_close_in_progress = True
        try:
            super().closeEvent(event)
        finally:
            self._treasure_close_in_progress = False
        if self._desktop_shell is not None:
            shell = self._desktop_shell
            self._desktop_shell = None
            self.view.setPage(None)
            shell.hide()
            shell.deleteLater()
