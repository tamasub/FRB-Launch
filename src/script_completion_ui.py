"""One opt-in completion presenter for all supported console scripts."""
from collections import deque
from queue import Empty, Queue
import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel, QPushButton,
                               QVBoxLayout, QHBoxLayout, QPlainTextEdit)
from script_execution import execute_script, read_log


def _palette(success, dark):
    if dark:
        return ('#273a32', '#e4f0e8', '#a9cbb5', '#5f9274') if success else ('#402e2e', '#f8e0dc', '#e4aaa0', '#a76a60')
    return ('#f6faf7', '#244a3b', '#597768', '#a7bfb1') if success else ('#fff8f6', '#963f34', '#86594f', '#dfbcb6')


def _label(text, parent=None):
    label = QLabel(parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(str(text))
    label.setWordWrap(True)
    return label


class CompletionStatusIcon(QWidget):
    """FRB status mark: green check on success, red cross on failure."""
    def __init__(self, success, parent=None):
        super().__init__(parent)
        self.success = success
        self.setFixedSize(40, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#468d68' if self.success else '#bd5c4d'))
        painter.drawEllipse(QRectF(0, 0, 40, 40))
        pen = QPen(QColor('#ffffff'), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        if self.success:
            # Same coordinates relative to the disc as the WinForms build notice.
            check = QPainterPath(QPointF(11, 20))
            check.lineTo(18, 27)
            check.lineTo(30, 13)
            painter.drawPath(check)
        else:
            painter.drawLine(QPointF(13, 13), QPointF(27, 27))
            painter.drawLine(QPointF(27, 13), QPointF(13, 27))
        painter.end()


class CompletionBalloon(QWidget):
    def __init__(self, result, dark, open_log, dismissed, queued):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._dismissed = dismissed
        self.setFixedWidth(350)
        bg, fg, muted, border = _palette(result.success, dark)
        layout = QVBoxLayout(self); layout.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(self); frame.setObjectName('completionFrame')
        frame.setStyleSheet(f'QFrame#completionFrame {{background:{bg};border:2px solid {border};border-radius:12px;}} '
                            f'QLabel {{color:{fg};background:transparent;border:0;}} '
                            f'QPushButton {{color:{fg};background:transparent;border:1px solid {border};border-radius:5px;padding:5px 9px;}} '
                            f'QPushButton:hover {{background:{border};}}')
        layout.addWidget(frame)
        body = QVBoxLayout(frame); body.setContentsMargins(14, 10, 14, 12)
        top = QHBoxLayout(); title = _label(result.source, frame)
        title.setStyleSheet(f'color:{muted};'); top.addWidget(title); top.addStretch()
        self.pending = _label('', frame); top.addWidget(self.pending); self.set_pending(queued)
        close = QPushButton('×', frame); close.setFixedWidth(29); close.clicked.connect(self.close); top.addWidget(close)
        body.addLayout(top)
        status = QHBoxLayout(); status.setSpacing(10)
        status.addWidget(CompletionStatusIcon(result.success, frame), 0, Qt.AlignmentFlag.AlignVCenter)
        headline = _label('処理が完了しました！' if result.success else '処理が異常終了しました', frame)
        headline.setStyleSheet('font-size:16px;font-weight:600;'); status.addWidget(headline, 1)
        body.addLayout(status)
        name = _label(result.path.name, frame); name.setToolTip(str(result.path)); body.addWidget(name)
        if result.message or result.error:
            body.addWidget(_label((result.message or result.error)[:2000], frame))
        if result.detail:
            body.addWidget(_label(result.detail[:2000], frame))
        code = '起動失敗' if result.returncode is None else str(result.returncode)
        meta = _label(f'実行時間：{result.elapsed:.1f}秒　終了コード：{code}', frame)
        meta.setStyleSheet(f'color:{muted};'); body.addWidget(meta)
        buttons = QHBoxLayout(); buttons.addStretch()
        logs = QPushButton('実行ログを表示', frame)
        logs.clicked.connect(lambda: self._show_log(open_log, result)); buttons.addWidget(logs); body.addLayout(buttons)
        # A completion message is an acknowledgement, not a transient toast.
        # Both success and failure remain visible until explicitly closed.
        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 15, area.bottom() - self.height() - 15)

    def set_pending(self, count):
        self.pending.setText(f'ほか {count} 件' if count else '')

    def _show_log(self, callback, result):
        # Viewing the output does not acknowledge the completion message.
        callback(result)

    def closeEvent(self, event):
        super().closeEvent(event)
        self._dismissed()


class CompletionPresenter(QObject):
    """App-owned dispatcher: worker threads never access Qt widgets.

    Results queue instead of overlapping. Every result stays until closed.
    Log windows are independent of Launch.
    """
    def __init__(self, app, is_dark):
        super().__init__(app)
        self.is_dark = is_dark
        self.results = Queue()
        self.pending = deque()
        self.balloon = None
        self.log_windows = set()
        self.timer = QTimer(self); self.timer.setInterval(100)
        self.timer.timeout.connect(self._poll); self.timer.start()

    def notify(self, result):
        """Thread-safe entry for an already executed operation."""
        self.results.put(result)

    def _poll(self):
        while True:
            try:
                self.pending.append(self.results.get_nowait())
            except Empty:
                break
        if self.balloon is not None:
            self.balloon.set_pending(len(self.pending))
        elif self.pending:
            result = self.pending.popleft()
            self.balloon = CompletionBalloon(result, self.is_dark(), self._open_log,
                                             self._dismissed, len(self.pending))
            self.balloon.show()
            trace = getattr(self, '_forge_trace', None)
            if trace and result.source == 'FRB Forge':
                trace('completion.shown', visible=self.balloon.isVisible())

    def _dismissed(self):
        self.balloon = None

    def _open_log(self, result):
        window = QWidget(None, Qt.WindowType.Window)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.setWindowTitle(result.source + ' — 実行ログ')
        window.resize(760, 480)
        layout = QVBoxLayout(window)
        code = '起動失敗' if result.returncode is None else str(result.returncode)
        layout.addWidget(_label(f'{result.path}\n実行時間：{result.elapsed:.1f}秒　終了コード：{code}'))
        output = QPlainTextEdit(window); output.setReadOnly(True)
        output.setPlainText(read_log(result)); layout.addWidget(output)
        row = QHBoxLayout(); row.addStretch()
        copy = QPushButton('コピー'); copy.clicked.connect(lambda: QApplication.clipboard().setText(output.toPlainText())); row.addWidget(copy)
        if result.log_path is not None:
            layout.addWidget(_label(str(result.log_path)))
            open_file = QPushButton('ログファイルを開く')
            def open_original():
                try:
                    os.startfile(str(result.log_path))
                except OSError as exc:
                    output.appendPlainText(f'\nログを開けません: {exc}')
            open_file.clicked.connect(open_original); row.addWidget(open_file)
        close = QPushButton('閉じる'); close.clicked.connect(window.close); row.addWidget(close); layout.addLayout(row)
        self.log_windows.add(window)
        window.destroyed.connect(lambda *_: self.log_windows.discard(window))
        window.show(); window.raise_(); window.activateWindow()


class ScriptCompletionController(CompletionPresenter):
    """Compatibility adapter for Launch's opt-in background command."""
    def __init__(self, app, log_dir, is_dark, *, retention_options=None):
        super().__init__(app, is_dark)
        self.log_dir = log_dir
        self._action_running = False
        self.retention_options = retention_options
        from log_manager import runtime_trace
        from pathlib import Path
        self._forge_trace = runtime_trace(Path(log_dir).parent / 'forge.log')

    def _retention_days(self):
        from log_retention import script_run_retention_days
        return 30 if self.retention_options is None else script_run_retention_days(self.retention_options)

    def submit(self, path):
        directory, days = self.log_dir, self._retention_days()
        def work():
            self.notify(execute_script(path, directory, retention_days=days))
        threading.Thread(target=work, daemon=True, name='FRB-script-execution').start()

    def run_action(self, path, input_path, result_path, *, parent=None, source='FRB Forge', show_progress=True, show_completion=True):
        """Trusted host entry: shared progress + result + persistent balloon.

        Authorization and snapshot creation are owned by the calling host.
        Must be called on the GUI thread, never from untrusted document JS.
        """
        from processing_display import processing_display
        from script_execution import execute_action
        if self._action_running:
            raise RuntimeError('処理実行中です')
        self._action_running = True
        trace = getattr(self, '_forge_trace', None) if source == 'FRB Forge' else None
        if trace:
            trace('execution.start', show_progress=show_progress, show_completion=show_completion)
        try:
            days = self._retention_days()
            work = lambda report: execute_action(path, self.log_dir, input_path, result_path,
                                                   progress=report, source=source, retention_days=days)
            if show_progress:
                result = processing_display().run_reported(work, verb='処理', parent=parent, source=source, modeless=True, **({'trace': trace} if trace else {}))
            else:
                from processing_display import _run_qt_background
                result = _run_qt_background(lambda: work(None))
            if trace:
                trace('execution.result', success=result.success, returncode=result.returncode,
                      elapsed=round(result.elapsed, 3), log_file=result.log_path.name if result.log_path else None)
            if show_completion:
                self.notify(result)
                if trace:
                    trace('completion.queued')
            elif trace:
                trace('completion.suppressed')
            return result
        except Exception as exc:
            if trace:
                trace('execution.error', error_type=type(exc).__name__)
            raise
        finally:
            self._action_running = False
            if trace:
                trace('execution.end')
