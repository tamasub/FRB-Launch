"""Launch-owned multi-document workspace; each Forger page remains single-document.

Qt owns tabs and the dock/desktop surface. Each session retains its own page,
profile, Node server, revision and JavaScript state. Never move a live WebEngine
view across native top-level windows; recreate only the views on that transition.
"""
from __future__ import annotations
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer, QSignalBlocker
from PySide6.QtGui import QKeySequence, QShortcut, QPalette, QColor
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QStackedLayout,
                               QTabBar, QToolButton, QLabel, QFileDialog, QMessageBox,
                               QSizePolicy)
from PySide6.QtWebEngineWidgets import QWebEngineView


def document_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def decode_close_state(payload):
    """Unknown is never clean; a busy document cannot be discarded."""
    try:
        state = json.loads(payload) if isinstance(payload, str) else payload
    except (ValueError, TypeError):
        state = None
    if not isinstance(state, dict):
        return 'unknown', {}
    if state.get('saving'):
        return 'busy', state
    if type(state.get('dirty')) is not bool:
        return 'unknown', state
    return ('dirty' if state['dirty'] else 'clean'), state


class _WorkspaceDesktop(QDialog):
    def __init__(self, workspace):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowTitleHint |
                         Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint |
                         Qt.WindowType.WindowCloseButtonHint)
        self.workspace = workspace
        self.setMinimumSize(510, 405)

    def closeEvent(self, event):
        event.ignore()
        self.workspace.close()

    def reject(self):
        self.workspace.close()


class _Surface:
    """Plain native chrome + direct-child browser views, never document data."""
    def __init__(self, owner, workspace, desktop=False):
        self.owner = owner
        self.workspace = workspace
        self.layout = QVBoxLayout(owner)
        self.layout.setContentsMargins(2, 2, 2, 2)
        self.layout.setSpacing(0)
        tabs_row = QHBoxLayout()
        tabs_row.setContentsMargins(8, 4, 8, 0)
        tabs_row.setSpacing(3)
        self.tabs = QTabBar(owner)
        self.tabs.setObjectName('forgerWorkspaceTabs')
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.tabs.setTabsClosable(False)  # explicit close widget reserves real right-side space
        self.tabs.setSelectionBehaviorOnRemove(QTabBar.SelectionBehavior.SelectPreviousTab)
        self.tabs.currentChanged.connect(lambda index: workspace.select(self.tabs.tabData(index)) if index >= 0 else None)
        tabs_row.addWidget(self.tabs, 1)
        self.add = QToolButton(owner)
        self.add.setText('＋')
        self.add.setToolTip('文書を開く')
        self.add.clicked.connect(workspace.choose_files)
        tabs_row.addWidget(self.add)
        self.layout.addLayout(tabs_row)
        # QStackedLayout directly in the top-level layout: QWebEngineView's
        # QWidget parent is owner, not a previously docked nested container.
        self.stack = QStackedLayout()
        self.layout.addLayout(self.stack, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        self.label = QLabel('', owner)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet('font-size:10px;padding:0 3px;')
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.label.setMaximumHeight(18)
        footer.addWidget(self.label, 1)
        self.return_button = QToolButton(owner)
        self.return_button.setText('FRB Launchへ戻す')
        self.return_button.setToolTip('全タブの編集状態を保持したままFRB Launchへ戻す')
        self.return_button.clicked.connect(workspace.request_redock)
        self.return_button.setVisible(desktop)
        footer.addWidget(self.return_button)
        self.layout.addLayout(footer)
        self.shortcuts = []
        for key, callback in [('Ctrl+S', workspace.request_save),
                              ('Ctrl+F', workspace.request_find),
                              ('Ctrl+Tab', lambda: workspace.step(1)),
                              ('Ctrl+Shift+Tab', lambda: workspace.step(-1))]:
            shortcut = QShortcut(QKeySequence(key), owner)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        self.views = {}

    def apply_theme(self, theme):
        dark = theme == 'dark'
        bg, fg, inactive, active, line = (('#202b29','#e6f0eb','#30453b','#416457','#4b6660') if dark else
                                          ('#edf5f0','#263e35','#e2eee6','#286d4b','#bfd4c6'))
        self.owner.setAutoFillBackground(True)
        palette = self.owner.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(bg))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(fg))
        self.owner.setPalette(palette)
        self.tabs.setStyleSheet(f'''QTabBar#forgerWorkspaceTabs::tab {{background:{inactive};color:{fg};border:1px solid {line};border-radius:5px;padding:5px 14px 5px 8px;margin-right:3px;min-width:60px;}}
QTabBar#forgerWorkspaceTabs::tab:selected {{background:{active};color:white;}}
QTabBar#forgerWorkspaceTabs::tab:hover:!selected {{border-color:{active};}}
QToolButton#forgerTabClose {{border:0;background:transparent;color:{fg};padding:0;font-size:15px;}}
QToolButton#forgerTabClose:hover {{background:#a0b6aa;border-radius:3px;}}''')

    def attach(self, key, session):
        session._release_view()  # initial unused native view; page stays owned by session
        view = QWebEngineView(self.owner)
        self.stack.addWidget(view)
        view.setPage(session._page)
        session.view = view
        self.views[key] = view

    def detach(self, key, session):
        view = self.views.pop(key, None)
        if view is not None:
            self.stack.removeWidget(view)
            session._release_view()
            # Recreate immediately on the destination before returning to the
            # event loop. The old page and process have not been destroyed.
            session.view = None

    def restore_view(self, key, session):
        view = QWebEngineView(self.owner)
        self.stack.addWidget(view)
        view.setPage(session._page)
        session.view = view
        self.views[key] = view

    def sync_tabs(self, sessions, active, dirty):
        tabs = self.tabs
        with QSignalBlocker(tabs):
            current_keys = [tabs.tabData(i) for i in range(tabs.count())]
            if current_keys != list(sessions):
                while tabs.count(): tabs.removeTab(0)
                for key, session in sessions.items():
                    i = tabs.addTab(session._document_path.name)
                    tabs.setTabData(i, key)
                    tabs.setTabToolTip(i, str(session._document_path))
                    # Native close-button subcontrols ignore tab padding on some Windows styles.
                    # Allocate a real 8px spacer inside the right-side tab widget instead.
                    holder = QWidget(tabs)
                    holder.setFixedSize(26, 18)
                    row = QHBoxLayout(holder)
                    row.setContentsMargins(0, 0, 8, 0)
                    row.setSpacing(0)
                    close = QToolButton(holder)
                    close.setObjectName('forgerTabClose')
                    close.setText('×')
                    close.setToolTip('この文書を閉じる')
                    close.setFixedSize(18, 18)
                    close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    close.clicked.connect(lambda checked=False, k=key: self.workspace.close_tab(k))
                    row.addWidget(close)
                    tabs.setTabButton(i, QTabBar.ButtonPosition.RightSide, holder)
            for i, (key, session) in enumerate(sessions.items()):
                text = session._document_path.name + (' ●' if dirty.get(key) else '')
                if tabs.tabText(i) != text: tabs.setTabText(i, text)
                tabs.setTabToolTip(i, str(session._document_path))
                button = tabs.tabButton(i, QTabBar.ButtonPosition.RightSide)
                if button:
                    close = button.findChild(QToolButton, 'forgerTabClose')
                    if close: close.setStyleSheet('color:white;' if key == active else '')
                if key == active: tabs.setCurrentIndex(i)
        if active in self.views:
            self.stack.setCurrentWidget(self.views[active])


class ForgerWorkspace(QWidget):
    active_document_changed = Signal(object)

    def __init__(self, *, theme, confirm, notice, redock, open_document, validate_document, session_closed, pick_files=None):
        super().__init__(None)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._theme = theme
        self._confirm = confirm
        self._notice = notice
        self._redock = redock
        self._open_document = open_document
        self._validate_document = validate_document
        self._session_closed = session_closed
        self._pick_files = pick_files
        self._status_override = None
        self.sessions = {}
        self.active_key = None
        self._dirty = {}
        self._polling = set()
        self._closing = False
        self._close_approved = False
        self._close_ticket = 0
        self._desktop_shell = None
        self._frb_desktop_geometry = None
        self._dock = _Surface(self, self)
        self._surface = self._dock
        self._dock.apply_theme(theme)
        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._poll_tabs)
        self._timer.start()
        self.resize(1100, 820)

    @property
    def _close_pending(self):
        return self._closing or any(s._close_pending for s in self.sessions.values())

    @property
    def _document_path(self):
        return self.sessions[self.active_key]._document_path if self.active_key in self.sessions else None

    @property
    def view(self):
        return self.sessions[self.active_key].view if self.active_key in self.sessions else None

    @property
    def label(self):
        return self._surface.label

    def is_desktop(self):
        return self._desktop_shell is not None

    def dialog_owner(self):
        return self._desktop_shell or self.window()

    def add_session(self, session):
        if self._close_pending or self._close_approved:
            raise RuntimeError('文書の終了確認中です。')
        key = document_key(session._document_path)
        if key in self.sessions:
            raise ValueError('同じ文書を二重に開くことはできません。')
        self.sessions[key] = session
        self._surface.attach(key, session)
        self.select(key)

    def select(self, key):
        if key not in self.sessions or self._close_pending or self._close_approved:
            self._sync()
            return False
        old = self.sessions.get(self.active_key)
        if old is not None and key != self.active_key and old._airgrid_windows:
            old._dismiss_airgrid()
        self.active_key = key
        self._status_override = None
        self._sync()
        self.active_document_changed.emit(self._document_path)
        if self.view is not None and self._surface.owner.isVisible():
            self.view.setFocus()
        return True

    def step(self, delta):
        keys = list(self.sessions)
        if self.active_key in keys:
            self.select(keys[(keys.index(self.active_key) + delta) % len(keys)])

    def _sync(self):
        self._surface.sync_tabs(self.sessions, self.active_key, self._dirty)
        active = self.sessions.get(self.active_key)
        if active is not None:
            message = active.label.text()
            if self._status_override is not None:
                deadline, override = self._status_override
                if time.monotonic() < deadline:
                    message = override
                else:
                    self._status_override = None
            self.label.setText(message)
            self.label.setToolTip(message)
            title = active._document_path.name + ' — FRB Forger'
            self.setWindowTitle(title)
            if self._desktop_shell is not None:
                self._desktop_shell.setWindowTitle(title)

    def _show_status(self, message):
        self._status_override = (time.monotonic() + 6, str(message))
        self.label.setText(str(message))
        self.label.setToolTip(str(message))

    def _poll_tabs(self):
        if self._close_pending or self._close_approved:
            return
        self._sync()
        for key, session in list(self.sessions.items()):
            if key in self._polling or not session._action_origin:
                continue
            self._polling.add(key)
            def receive(payload, key=key, session=session):
                self._polling.discard(key)
                if self.sessions.get(key) is not session or self._close_pending or self._close_approved:
                    return
                try:
                    state = json.loads(payload) if isinstance(payload, str) else None
                except (ValueError, TypeError):
                    return
                if isinstance(state, dict) and type(state.get('dirty')) is bool:
                    self._dirty[key] = state['dirty']
                    self._surface.sync_tabs(self.sessions, self.active_key, self._dirty)
            try:
                session._page.runJavaScript('window.frbEditorTabState ? window.frbEditorTabState() : null', receive)
            except RuntimeError:
                self._polling.discard(key)

    def request_save(self):
        if not self._close_pending and self.active_key in self.sessions:
            self.sessions[self.active_key].request_save()

    def request_find(self):
        if not self._close_pending and self.active_key in self.sessions:
            self.sessions[self.active_key]._page.runJavaScript(
                'window.frbEditorFind ? window.frbEditorFind() : false')

    def choose_files(self):
        if self._close_pending or self._close_approved:
            return
        path = self._document_path
        picker = self._pick_files or QFileDialog.getOpenFileNames
        selected, _ = picker(self.dialog_owner(), 'Forger文書を開く',
                             str(path.parent if path else Path.home()), 'Forger文書 (*.json *.md)')
        for filename in selected:
            try:
                if not self._validate_document(filename):
                    raise ValueError('Forger用JSONまたはMarkdownではありません。')
                self._open_document(filename, dock=not self.is_desktop())
            except Exception as exc:
                self._notice(QMessageBox.Icon.Warning, 'FRB Forger', f'{Path(filename).name}: {exc}', owner=self.dialog_owner())

    def request_redock(self):
        if self.is_desktop() and not self._close_pending and not self._close_approved:
            self._redock(self)

    def _move_views(self, destination):
        source = self._surface
        for key, session in self.sessions.items():
            if session._airgrid_windows:
                session._dismiss_airgrid()
            source.detach(key, session)
            destination.restore_view(key, session)
        self._surface = destination
        self._sync()

    def show_desktop(self, geometry=None, *, activate=True):
        if self._close_pending or self._close_approved:
            return
        if self._desktop_shell is None:
            self.hide()
            shell = _WorkspaceDesktop(self)
            surface = _Surface(shell, self, desktop=True)
            surface.apply_theme(self._theme)
            self._desktop_shell = shell
            self.destroyed.connect(shell.deleteLater)
            geometry = geometry if geometry is not None else self._frb_desktop_geometry
            if geometry is not None: shell.setGeometry(geometry)
            else: shell.resize(1100, 820)
            shell.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not activate)
            # Establish a fresh top-level surface before adding any web views.
            shell.show()
            self._move_views(surface)
            shell.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
            self._apply_caption_theme()
            QTimer.singleShot(250, self._trace_desktop_surface)
        elif activate:
            self._desktop_shell.showNormal()
        if activate:
            self.activate_desktop()

    def _trace_desktop_surface(self):
        active = self.sessions.get(self.active_key)
        shell = self._desktop_shell
        if active is None or shell is None or not active._forge_trace:
            return
        view = active.view
        outer, size = shell.size(), view.size()
        active._forge_trace('workspace.desktop.surface', tabs=len(self.sessions), width=size.width(), height=size.height(),
                            shell_width=outer.width(), shell_height=outer.height(), visible=view.isVisible(),
                            direct_parent=view.parentWidget() is shell)
        active._page.runJavaScript('JSON.stringify({width:innerWidth,height:innerHeight,dpr:devicePixelRatio})',
                                  lambda value: active._forge_trace('workspace.desktop.viewport', value=value))

    def _apply_caption_theme(self):
        active = self.sessions.get(self.active_key)
        if active is not None and self._desktop_shell is not None:
            active._apply_native_titlebar_theme(window=self._desktop_shell)

    def activate_desktop(self):
        if self._desktop_shell is not None:
            self._desktop_shell.raise_()
            self._desktop_shell.activateWindow()
            if self.view is not None: self.view.setFocus()

    def leave_desktop_shell(self):
        shell = self._desktop_shell
        if shell is None: return
        self._frb_desktop_geometry = shell.normalGeometry()
        shell.hide()
        # Do not create docked WebEngine surfaces until panel.setParent()
        # has installed the final native ancestry (rebind_editor_view).
        for key, session in self.sessions.items():
            self._surface.detach(key, session)
        self._desktop_shell = None
        self._surface = self._dock
        shell.deleteLater()

    def rebind_editor_view(self):
        # The panel has now established the final docked ancestry.
        for key, session in self.sessions.items():
            if key in self._dock.views:
                self._dock.detach(key, session)
            self._dock.restore_view(key, session)
        self._sync()
        self._dock.layout.activate()

    def set_theme(self, theme):
        self._theme = theme
        self._dock.apply_theme(theme)
        if self._surface is not self._dock:
            self._surface.apply_theme(theme)
        for session in self.sessions.values():
            session.set_theme(theme)
        self._apply_caption_theme()

    def close_tab(self, key):
        if key in self.sessions:
            self._begin_close([key])

    def closeEvent(self, event):
        if self._close_approved:
            event.accept()
            return
        event.ignore()
        self._begin_close(list(self.sessions))

    def _begin_close(self, keys):
        if self._close_pending or self._close_approved or not keys:
            return
        if any(self.sessions[k]._action_pending for k in keys):
            self._show_status('処理中です。完了後に閉じてください。')
            return
        self._closing = True
        self._close_ticket += 1
        ticket = self._close_ticket
        self._surface.owner.setEnabled(False)
        for key in keys:
            self.sessions[key]._close_pending = True
        results = {}
        def receive(key, payload):
            if not self._closing or ticket != self._close_ticket or key in results:
                return
            results[key] = decode_close_state(payload)
            if len(results) == len(keys):
                # Leave WebEngine callback before entering the shared dialog loop.
                QTimer.singleShot(0, lambda: self._finish_close(ticket, keys, results))
        QTimer.singleShot(5000, lambda: self._close_timeout(ticket, keys, results))
        for key in keys:
            session = self.sessions[key]
            try:
                session._page.runJavaScript('window.frbEditorCloseState ? JSON.stringify(window.frbEditorCloseState()) : null',
                                            lambda payload, key=key: receive(key, payload))
            except RuntimeError:
                receive(key, None)

    def _close_timeout(self, ticket, keys, results):
        if self._closing and ticket == self._close_ticket and len(results) != len(keys):
            self._cancel_close(keys)
            self._show_status('編集状態の取得がタイムアウトしました。もう一度お試しください。')

    def _cancel_close(self, keys):
        for key in keys:
            if key in self.sessions:
                self.sessions[key]._close_pending = False
        self._closing = False
        self._surface.owner.setEnabled(True)

    def _finish_close(self, ticket, keys, results):
        if not self._closing or ticket != self._close_ticket:
            return
        try:
            if any(results[k][0] == 'busy' or self.sessions[k]._action_pending for k in keys):
                self._show_status('保存・処理中の文書があります。完了後に閉じてください。')
                return
            risky = [k for k in keys if results[k][0] != 'clean']
            if risky:
                names = '\n'.join(self.sessions[k]._document_path.name + ('（状態不明）' if results[k][0] == 'unknown' else '') for k in risky)
                # Shared confirmation must be usable; only the workspace's
                # editing surfaces remain disabled while it is displayed.
                self._surface.owner.setEnabled(True)
                for view in self._surface.views.values(): view.setEnabled(False)
                self._surface.tabs.setEnabled(False)
                self._surface.add.setEnabled(False)
                answer = self._confirm('文書を閉じる', '未保存または編集状態不明の文書があります。\n' + names + '\n変更を破棄して閉じますか？', owner=self.dialog_owner(), warning=True)
                if answer != QMessageBox.StandardButton.Yes:
                    return
            # No document is closed before all states have been checked and
            # the single confirmation (if needed) has succeeded.
            old_keys = list(self.sessions)
            old_index = old_keys.index(self.active_key) if self.active_key in old_keys else 0
            for key in keys:
                session = self.sessions[key]
                if 'editorHeights' in results[key][1]:
                    session._store_editor_heights(results[key][1]['editorHeights'])
                session._close_approved = True
                if not session.close():
                    session._close_approved = False
                    raise RuntimeError('文書を閉じられませんでした: ' + session._document_path.name)
                self._surface.detach(key, session)
                self.sessions.pop(key)
                self._dirty.pop(key, None)
                self._polling.discard(key)
                self._session_closed(key)
            if self.active_key not in self.sessions:
                remaining = list(self.sessions)
                self.active_key = remaining[min(old_index, len(remaining)-1)] if remaining else None
        except Exception as exc:
            self._show_status('終了確認エラー: ' + str(exc))
        finally:
            self._cancel_close(keys)
            for view in self._surface.views.values(): view.setEnabled(True)
            self._surface.tabs.setEnabled(True)
            self._surface.add.setEnabled(True)
            if self.sessions:
                self._sync()
                self.active_document_changed.emit(self._document_path)
                if self.view is not None: self.view.setFocus()
            else:
                self._close_approved = True
                self._timer.stop()
                if self._desktop_shell is not None:
                    self._desktop_shell.hide()
                    self._desktop_shell.deleteLater()
                    self._desktop_shell = None
                self.close()
