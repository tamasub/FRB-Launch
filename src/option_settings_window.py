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
import hashlib
from urllib.parse import urlencode
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QUrl, QTimer, QStandardPaths, QRect, QEvent
from PySide6.QtGui import QShortcut, QKeySequence, QGuiApplication, QCursor, QDesktopServices, QPalette, QColor
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QToolButton, QDialogButtonBox, QMessageBox
from PySide6.QtWebEngineWidgets import QWebEngineView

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
    def __init__(self, launch_home, state_dir, studio_root=None, parent=None, theme="light", document_path=None, *, confirm_close=None, show_notice=None, redock_document=None, run_action=None, git_options=None, exp_roots=None, workspace=None):
        super().__init__(parent)
        self._workspace_owner = workspace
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
            self._forge_trace = runtime_trace(Path(state_dir) / 'forge.log')
            self._forge_trace('document.open', document=self._document_path.name,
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
        else:
            ensure_app_embedding_user_options(state_dir)
        # A dedicated off-the-record browser profile prevents the short-lived
        # localhost token from being persisted in normal Launch browser history.
        self._profile=QWebEngineProfile(self)
        self.view=QWebEngineView(self)
        self._page=_EditorPage(self._profile, self)
        self.view.setPage(self._page)
        if self._document_path:
            self._page.setBackgroundColor(QColor('#202b29' if self._theme == 'dark' else '#edf5f0'))
        self._configure_clipboard(self._page)
        self._airgrid_windows = []
        self._airgrid_dismiss_timer = QTimer(self)
        self._airgrid_dismiss_timer.setInterval(50)
        self._airgrid_dismiss_timer.timeout.connect(self._poll_airgrid_lifetime)
        self._airgrid_pointer = None
        self._airgrid_armed = False
        self._airgrid_outside_since = None
        self._airgrid_grace_until = 0.0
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
        self._process.setArguments(args)
        self._process.readyReadStandardOutput.connect(self._on_output)
        self._process.readyReadStandardError.connect(self._on_error)
        self._process.errorOccurred.connect(lambda e: self.label.setText('起動エラー: '+self._process.errorString()))
        self._process.start()

    @staticmethod
    def _valid_editor_heights(value):
        if not isinstance(value, dict):
            return {}
        return {k: v for k, v in value.items() if isinstance(k, str)
                and type(v) is int and 80 <= v <= 20000}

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
        new = QWebEngineView(self)
        self._editor_layout.insertWidget(0, new, 1)
        self.view = new
        new.setPage(self._page)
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
            new = QWebEngineView(shell)
            shell.body.addWidget(new, 1)
            self.view = new
            new.setPage(self._page)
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

    def _configure_clipboard(self, page):
        # The permission is scoped to this editor's exact loopback origin.
        def trusted(url):
            return bool(self._action_origin and url.scheme() == 'http' and url.host() == '127.0.0.1' and url.port() == QUrl(self._action_origin).port())
        if hasattr(page, 'permissionRequested'):
            def permission(p):
                if p.permissionType().name == 'ClipboardReadWrite' and trusted(p.origin()):
                    p.grant()
                else:
                    p.deny()
            page.permissionRequested.connect(permission)
        else:
            def feature(url, kind):
                if kind.name == 'ClipboardReadWrite':
                    page.setFeaturePermission(url, kind, QWebEnginePage.PermissionPolicy.PermissionGrantedByUser if trusted(url) else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser)
            page.featurePermissionRequested.connect(feature)

    def _open_airgrid_window(self, request):
        # Only user-initiated requests from the private editor. Blank popups
        # remain AirGrid; HTTP(S) destinations open in the system browser.
        # A separate QWebEngineView is a desktop window, not a clipped HTML panel.
        if not self._document_path or not self._action_origin or not request.isUserInitiated():
            return
        url = request.requestedUrl()
        # Markdown Ctrl-click opens a user-initiated HTTP(S) popup. Route it
        # to the system browser, not the embedded editor or AirGrid.
        if url.scheme() in ('http', 'https') and url.isValid() and url.host() and not url.userInfo():
            QDesktopServices.openUrl(url)
            return
        if url.toString() not in ('', 'about:blank'):
            return
        popup = QWebEngineView(self.dialog_owner())
        popup.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        popup.setWindowTitle('Keyboarder Ex AirGrid')
        page = QWebEnginePage(self._profile, popup)
        popup.setPage(page)
        self._configure_clipboard(page)
        is_root = not self._airgrid_windows
        self._airgrid_windows.append(popup)
        popup.destroyed.connect(lambda *_: self._forget_airgrid_window(popup))
        page.newWindowRequested.connect(self._open_airgrid_window)
        page.windowCloseRequested.connect(popup.close)
        page.titleChanged.connect(popup.setWindowTitle)
        root_position = None
        def place(rect):
            nonlocal root_position
            if not rect.isValid(): return
            if is_root and root_position is not None:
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
            w = min(max(220, rect.width()), area.width())
            h = min(max(100, rect.height()), area.height())
            x = max(area.left(), min(rect.x(), area.right() - w + 1))
            y = max(area.top(), min(rect.y(), area.bottom() - h + 1))
            popup.setGeometry(QRect(x,y,w,h))
            if is_root: root_position = popup.geometry().topLeft()
        page.geometryChangeRequested.connect(place)
        geometry = request.requestedGeometry()
        popup.resize(300, 200)
        if not geometry.isValid() and is_root:
            geometry = QRect(self.view.mapToGlobal(self.view.rect().center()), popup.size())
        if geometry.isValid(): place(geometry)
        request.openIn(page)
        popup.show()
        popup.raise_()
        popup.activateWindow()
        self._reset_airgrid_pointer()
        self._airgrid_dismiss_timer.start()

    def _reset_airgrid_pointer(self):
        # Opening a window may synthesize pointer and focus events. Do not
        # interpret those as a user's departure from the cascade.
        self._airgrid_pointer = QCursor.pos()
        self._airgrid_armed = False
        self._airgrid_outside_since = None
        self._airgrid_grace_until = time.monotonic() + 1.0

    def _airgrid_contains(self, pos):
        return any(w.isVisible() and w.frameGeometry().contains(pos)
                   for w in self._airgrid_windows)

    def eventFilter(self, watched, event):
        # Real keyboard interaction switches the transient session back to
        # keyboard mode. Do not use focusWindowChanged: Qt Tool windows and
        # docked editors may retain focus in a different native window.
        if getattr(self, '_airgrid_windows', None):
            kind = event.type()
            if kind in (QEvent.Type.KeyPress, QEvent.Type.InputMethod,
                        QEvent.Type.MouseButtonPress):
                window = watched
                while window is not None and window not in self._airgrid_windows:
                    window = window.parent()
                if kind in (QEvent.Type.KeyPress, QEvent.Type.InputMethod):
                    if window is not None:
                        self._reset_airgrid_pointer()
                elif not self._airgrid_contains(QCursor.pos()):
                    if time.monotonic() >= self._airgrid_grace_until:
                        self._dismiss_airgrid()
        return super().eventFilter(watched, event)

    def _poll_airgrid_lifetime(self):
        if not self._airgrid_windows:
            return
        now = time.monotonic()
        pos = QCursor.pos()
        moved = pos != self._airgrid_pointer
        self._airgrid_pointer = pos
        inside = self._airgrid_contains(pos)
        if inside:
            self._airgrid_outside_since = None
            if moved:
                self._airgrid_armed = True
        elif self._airgrid_armed and moved and self._airgrid_outside_since is None:
            self._airgrid_outside_since = now
        if (now >= self._airgrid_grace_until and self._airgrid_outside_since is not None
                and now - self._airgrid_outside_since >= 0.45):
            self._dismiss_airgrid()

    def _dismiss_airgrid(self):
        self._airgrid_dismiss_timer.stop()
        self._airgrid_outside_since = None
        # JS owns the cascade and overlay; native close is a fallback.
        windows = tuple(self._airgrid_windows)
        def close_remaining(_result=None):
            for popup in windows:
                if popup in self._airgrid_windows:
                    popup.close()
        self._page.runJavaScript(
            "window.dispatchEvent(new Event('frb-airgrid-dismiss'))", close_remaining)

    def _forget_airgrid_window(self, popup):
        if popup in self._airgrid_windows: self._airgrid_windows.remove(popup)
        if not self._airgrid_windows: self._airgrid_dismiss_timer.stop()

    def _trace_web_loaded(self, ok):
        if self._forge_trace:
            self._forge_trace('web.page.loaded', success=bool(ok))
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
                        self.label.setText(str(target))
                        if self._workspace_owner is not None:
                            self._workspace_owner._sync()
                            if self._workspace_owner._document_path == target:
                                self._workspace_owner.active_document_changed.emit(target)
                        else:
                            self.setWindowTitle(target.name + ' — FRB Forger')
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
            if self._forge_trace:
                self._forge_trace('web.server.ready')
            query = {'token': token, 'theme': self._theme}
            if callable(self._run_action):
                query['native'] = '1'
            if self._document_path:
                query['airgrid_native'] = '1'
                if getattr(self, '_workspace_owner', None) is not None:
                    query['workspace_tabs'] = '1'
                query['editor_heights'] = json.dumps(self._editor_heights, ensure_ascii=False)
            self.view.load(QUrl(self._action_origin + '?' + urlencode(query)))
            self.label.setText(str(self._document_path) if self._document_path else 'User設定は保存後に反映されます。Launchの再起動が必要な項目があります。')

    def _on_error(self):
        message=bytes(self._process.readAllStandardError()).decode('utf-8','replace').strip()
        if message:
            if self._forge_trace:
                self._forge_trace('web.server.stderr', length=len(message))
            self.label.setText('Generic Editor: '+message[:400])

    def reject(self):
        if self._document_path and not self._close_approved:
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
        super().closeEvent(event)
        if self._desktop_shell is not None:
            shell = self._desktop_shell
            self._desktop_shell = None
            self.view.setPage(None)
            shell.hide()
            shell.deleteLater()
