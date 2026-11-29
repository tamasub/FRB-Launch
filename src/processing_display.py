"""One owner of transient processing feedback, independent of command origin.

The operation chooses a display mode; the owner implements its presentation.
Persistent index state and external/Commander windows are not managed here.
"""
from contextlib import contextmanager
from threading import Lock
from time import monotonic

CURSOR = 'CURSOR'
MESSAGE = 'MESSAGE'
PROGRESS = 'PROGRESS'
# Short jobs still receive an observable processing notification. The worker
# is never delayed; only the modeless presentation has a minimum lifetime.
MODELESS_MIN_VISIBLE_MS = 500


def _finish_modeless_visibility(shown_at):
    from PySide6.QtCore import QEventLoop, QTimer
    remaining = MODELESS_MIN_VISIBLE_MS - int((monotonic() - shown_at) * 1000)
    if remaining > 0:
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(remaining)
        try:
            loop.exec()  # Continue accepting unrelated Launch input.
        finally:
            timer.stop()


def _run_qt_background(callback):
    """Run non-GUI work while the calling GUI thread continues dispatching events.

    The worker owns only the operation and its outcome. Qt widgets, the cursor,
    and completion handling remain on the caller's GUI thread.
    """
    from PySide6.QtCore import QCoreApplication, QEventLoop, QThread, Qt

    app = QCoreApplication.instance()
    if app is None or QThread.currentThread() != app.thread():
        raise RuntimeError('Background processing must be started on the GUI thread')

    class OperationWorker(QThread):
        def __init__(self):
            super().__init__()
            self.result = None
            self.error = None

        def run(self):
            try:
                self.result = callback()
            except BaseException as exc:
                # Never let an exception escape a Qt thread; re-raise on the
                # caller so its existing failure handling remains unchanged.
                self.error = exc

    worker = OperationWorker()
    loop = QEventLoop()
    # Explicitly queue completion on the GUI thread. Even if the operation
    # finishes immediately, quit is delivered only inside the event loop.
    worker.finished.connect(loop.quit, Qt.ConnectionType.QueuedConnection)
    worker.start()
    try:
        loop.exec()
    finally:
        # Keep the worker alive until it exits, including on app shutdown.
        worker.wait()
    if worker.error is not None:
        raise worker.error
    return worker.result


class ProcessingDisplay:
    def __init__(self, application, wait_cursor, exclude_input, dialog_factory=None):
        self.application = application
        self.wait_cursor = wait_cursor
        self.exclude_input = exclude_input
        self.dialog_factory = dialog_factory
        self.depth = 0
        self.paused = 0
        self.owns_cursor = False

    def _sync_cursor(self):
        desired = self.depth > 0 and self.paused == 0
        if desired and not self.owns_cursor:
            self.application.setOverrideCursor(self.wait_cursor)
            self.owns_cursor = True
        elif not desired and self.owns_cursor:
            self.application.restoreOverrideCursor()
            self.owns_cursor = False

    @contextmanager
    def waiting_for_user(self):
        """Human confirmation/input is not processing time."""
        self.paused += 1
        self._sync_cursor()
        try:
            yield
        finally:
            self.paused -= 1
            self._sync_cursor()

    @contextmanager
    def display(self, mode=CURSOR, *, verb='', total=1, parent=None, on_dialog=None):
        if mode not in (CURSOR, MESSAGE, PROGRESS):
            raise ValueError('Unsupported processing display mode: ' + str(mode))
        self.depth += 1
        dialog = None
        try:
            self._sync_cursor()
            if mode != CURSOR:
                if self.dialog_factory is None:
                    raise RuntimeError('Processing display dialog is not configured')
                dialog = self.dialog_factory(parent, verb, total, mode=mode)
                dialog.show()
                if on_dialog is not None:
                    on_dialog(dialog)
                if mode == PROGRESS:
                    dialog.advance(0, total)
            # Paint the closed menu/cursor/dialog before entering synchronous
            # work. Never accept a second user command in this paint pass.
            if dialog is not None:
                self.application.processEvents(self.exclude_input)
            yield dialog.advance if mode == PROGRESS else (lambda *args: None)
        finally:
            try:
                if dialog is not None:
                    try:
                        dialog.close()
                    finally:
                        dialog.deleteLater()
            finally:
                self.depth -= 1
                self._sync_cursor()

    def run(self, callback, mode=CURSOR, **kwargs):
        with self.display(mode, **kwargs):
            return callback()

    def run_background(self, callback, mode=MESSAGE, **kwargs):
        """Keep the shared modal processing display responsive during work.

        Use only for callbacks that are safe off the GUI thread. Native
        Windows Shell operations and Qt widget work stay on their existing
        paths. Return the result or raise the original exception like run().
        """
        if mode not in (MESSAGE, PROGRESS):
            raise ValueError('Background processing requires a modal display')
        with self.display(mode, **kwargs):
            return _run_qt_background(callback)

    def run_reported(self, callback, *, verb='処理', parent=None, source='FRB Launch', modeless=False, trace=None):
        """Run callback(report) on a worker; render the latest event on Qt thread."""
        from PySide6.QtCore import QTimer
        latest = None
        lock = Lock()
        def report(event):
            nonlocal latest
            with lock:
                latest = event.copy()
        dialogs = []
        def drain():
            nonlocal latest
            with lock:
                event, latest = latest, None
            if event is not None:
                dialogs[0].report(event)
                if trace:
                    trace('progress.report', mode=event['type'])
        def ready(dialog):
            dialogs.append(dialog)
            dialog.setWindowTitle(source + ' — 処理中')
        timer = QTimer()
        timer.setInterval(50)
        timer.timeout.connect(drain)
        if modeless:
            # No global wait cursor or input exclusion for independent jobs.
            if trace:
                trace('progress.create')
            dialog = self.dialog_factory(parent, verb, 1, mode=MESSAGE)
            if trace:
                dialog._diagnostic_trace = trace
            shown_at = None
            try:
                dialog.configure_modeless()
                if trace:
                    trace('progress.configured')
                ready(dialog)
                dialog.show()
                dialog.raise_()  # WA_ShowWithoutActivating; never activateWindow.
                self.application.processEvents(self.exclude_input)
                shown_at = monotonic()
                if trace:
                    rect = dialog.geometry()
                    trace('progress.show.returned', visible=dialog.isVisible(),
                          geometry=[rect.x(), rect.y(), rect.width(), rect.height()])
                timer.start()
                if trace:
                    trace('progress.worker.start')
                return _run_qt_background(lambda: callback(report))
            finally:
                timer.stop()
                if trace:
                    trace('progress.worker.end')
                try:
                    drain()
                    if shown_at is not None:
                        _finish_modeless_visibility(shown_at)
                finally:
                    dialog.close()
                    if trace:
                        trace('progress.closed')
                    dialog.deleteLater()
        with self.display(MESSAGE, verb=verb, parent=parent, on_dialog=ready):
            timer.start()
            try:
                return _run_qt_background(lambda: callback(report))
            finally:
                timer.stop()
                drain()


_shared = None


def processing_display(dialog_factory=None):
    """All Qt callers share the same cursor ownership, including nested work."""
    global _shared
    if _shared is None:
        from PySide6.QtCore import Qt, QEventLoop
        from PySide6.QtWidgets import QApplication
        _shared = ProcessingDisplay(QApplication, Qt.CursorShape.WaitCursor,
            QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    if dialog_factory is not None:
        _shared.dialog_factory = dialog_factory
    elif _shared.dialog_factory is None:
        from processing_dialog import FilesOperationProgress
        _shared.dialog_factory = FilesOperationProgress
    return _shared
