"""Shared Qt presentation for processing_display; no Launch host dependency."""
from PySide6.QtCore import Qt, QTimer, QEventLoop
from PySide6.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QSizePolicy, QProgressBar
from launch_appearance import theme_palette
from processing_display import MESSAGE, PROGRESS


class FilesOperationProgress(QDialog):
    """Reusable, noncancelable progress display for filesystem operations.

    Keep native filesystem APIs on the GUI thread (especially Windows recycle
    bin); repaint safely only between individual operations. A single large
    file/dir may still occupy the UI until its filesystem call returns.
    """
    def __init__(self, parent, verb, total, *, mode=PROGRESS):
        super().__init__(parent)
        self.setWindowTitle('FRB Launch — 処理中')
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(360)
        self._total = max(1, int(total))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        self._verb = str(verb)
        self._reported_message = None
        self._spinner_frames = ('◐', '◓', '◑', '◒')
        self._spinner_index = 0
        self.heading = QLabel(f'{self._spinner_frames[0]}  {self._verb}しています…', self)
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.heading.setStyleSheet('font-size:14px;font-weight:600;')
        layout.addWidget(self.heading)
        colors = theme_palette(getattr(parent, 'color_theme', 'light'))
        self.setStyleSheet(
            f'QDialog {{ background:{colors["panel"]};color:{colors["text"]}; }}'
            f'QLabel {{ color:{colors["text"]}; }}'
            f'QProgressBar {{ border:1px solid {colors["panel_border"]};'
            'border-radius:6px;height:16px;text-align:center; }}'
            'QProgressBar::chunk { background:#65b99b;border-radius:5px; }')
        self._spinner = QTimer(self)
        self._spinner.setInterval(120)
        self._spinner.timeout.connect(self._animate)
        self._spinner.start()
        self.detail = QLabel('準備中…', self)
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        # A long filename must NEVER widen the dialog or wrap to two lines.
        # The per-file detail is always elided at the right edge.
        self.detail.setWordWrap(False)
        self.detail.setMinimumWidth(0)
        self.detail.setSizePolicy(QSizePolicy.Policy.Ignored,
                                  QSizePolicy.Policy.Fixed)
        self._detail_values = (0, self._total, '')
        layout.addWidget(self.detail)
        self.bar = QProgressBar(self)
        # Indeterminate animation for a single potentially massive directory.
        self.bar.setRange(0, 0 if self._total == 1 else self._total)
        self.bar.setValue(0)
        self.bar.setTextVisible(True)
        layout.addWidget(self.bar)
        if mode == MESSAGE:
            self.detail.hide()
            self.bar.hide()

    def configure_modeless(self):
        """Background jobs use the same renderer, without blocking other work."""
        self._modeless_colors = theme_palette(getattr(self.parent(), 'color_theme', 'light'))
        self.setParent(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                       Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumWidth(0)
        self.setFixedWidth(350)
        self.setStyleSheet(self.styleSheet()+'QDialog {background:transparent;} QLabel {background:transparent;}')
        self.layout().setContentsMargins(14, 10, 14, 10)
        self.layout().setSpacing(6)
        self.heading.setMinimumHeight(26)
        self.heading.setWordWrap(True)
        self._modeless = True
        self.adjustSize()
        self._position_modeless()

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, '_modeless', False):
            self._position_modeless()

    def paintEvent(self, event):
        if getattr(self, '_modeless', False):
            from PySide6.QtGui import QPainter, QColor, QPen
            from PySide6.QtCore import QRectF
            painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(self._modeless_colors['panel_border']),2))
            painter.setBrush(QColor(self._modeless_colors['panel']))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),12,12);painter.end()
        else:
            super().paintEvent(event)
        trace = getattr(self, '_diagnostic_trace', None)
        if trace and not getattr(self, '_diagnostic_painted', False):
            self._diagnostic_painted = True
            trace('progress.paint', visible=self.isVisible())

    def _position_modeless(self):
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right()-self.width()-15, area.bottom()-self.height()-15)

    def keyPressEvent(self, event):
        # The processing display is not a cancellation control. In particular,
        # Escape must not dismiss it while a background operation is running.
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)

    def _update_detail_text(self):
        completed, total, name = self._detail_values
        prefix = f'{completed} / {total} 件'
        if name:
            prefix += ' — '
        fm = self.detail.fontMetrics()
        available = max(1, self.detail.width() - 4)
        remaining = max(1, available - fm.horizontalAdvance(prefix))
        shown = fm.elidedText(name, Qt.TextElideMode.ElideRight, remaining) if name else ''
        self.detail.setText(prefix + shown)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'detail') and hasattr(self, '_detail_values'):
            # Layout width settles after the initial show, and can change
            # with Windows DPI or a user resizing the dialog.
            QTimer.singleShot(0, self._update_detail_text)

    def _animate(self):
        self._spinner_index = (self._spinner_index + 1) % len(self._spinner_frames)
        self.heading.setText(f'{self._spinner_frames[self._spinner_index]}  ' + (self._reported_message if self._reported_message is not None else f'{self._verb}しています…'))

    def advance(self, completed, total, name=''):
        if int(total) == 1:
            if int(completed) >= 1:
                self.bar.setRange(0, 1)
                self.bar.setValue(1)
        else:
            self.bar.setMaximum(max(1, int(total)))
            self.bar.setValue(int(completed))
        self._detail_values = (completed, total, str(name or ''))
        self._update_detail_text()
        # Repaint/timers may run, but exclude new mouse/keyboard operations.
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)


    def report(self, event):
        """Worker notifications are delivered here on the GUI thread only."""
        self._reported_message = event['message'][:2000]
        self._animate()
        progress = event['type'] == PROGRESS
        self.detail.setVisible(progress)
        self.bar.setVisible(progress)
        if getattr(self, '_modeless', False):
            self.adjustSize()
            self._position_modeless()
        if progress:
            current, total = event['current'], event['total']
            self.bar.setRange(0, total)
            self.bar.setValue(current)
            self._detail_values = (current, total, '')
            self._update_detail_text()


