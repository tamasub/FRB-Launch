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
        top = QHBoxLayout(); title = _label('FRB Launch', frame)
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


class ScriptCompletionController(QObject):
    """App-owned dispatcher: worker threads never access Qt widgets.

    Results queue instead of overlapping. Every result stays until closed.
    Log windows are independent of Launch.
    """
    def __init__(self, app, log_dir, is_dark):
        super().__init__(app)
        self.log_dir = log_dir
        self.is_dark = is_dark
        self.results = Queue()
        self.pending = deque()
        self.balloon = None
        self.log_windows = set()
        self.timer = QTimer(self); self.timer.setInterval(100)
        self.timer.timeout.connect(self._poll); self.timer.start()

    def submit(self, path):
        results, directory = self.results, self.log_dir
        def work():
            results.put(execute_script(path, directory))
        threading.Thread(target=work, daemon=True, name='FRB-script-execution').start()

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

    def _dismissed(self):
        self.balloon = None

    def _open_log(self, result):
        window = QWidget(None, Qt.WindowType.Window)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.setWindowTitle('FRB Launch — 実行ログ')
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
