"""Shared message presentation for both notice and confirmation entry points.

Small messages keep the native QMessageBox. Long messages are bounded to the
owner's screen, with native text scrolling and a permanently visible action row.
The existing RemoteConfirmation/RemoteTextDialog controllers still own input.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument, QTextOption
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QMessageBox, QStyle, QTextEdit, QVBoxLayout,
                               QScrollArea, QWidget, QToolButton, QFrame)


def _enum_value(value):
    return value.value if hasattr(value, 'value') else int(value)


def dialog_limits(available_width, available_height):
    return min(760, max(1, available_width - 48)), min(620, max(1, available_height - 64))


def _document(text, font, width, rich):
    doc = QTextDocument()
    doc.setDefaultFont(font)
    option = doc.defaultTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(option)
    if rich:
        doc.setHtml(text)
    else:
        doc.setPlainText(text)
    doc.setTextWidth(max(1, width))
    return doc


def _requires_scroll(owner, message, informative, rich, width, height):
    # Measure at a normal compact dialog width, not the unbounded native hint.
    text_width = min(480, max(1, width - 100))
    primary = _document(message, owner.font(), text_width, rich)
    detail = _document(informative, owner.font(), text_width, rich)
    measured = primary.size().height() + (detail.size().height() if informative else 0)
    return measured > min(230, height * .55) or primary.idealWidth() > text_width + 1 or (informative and detail.idealWidth() > text_width + 1)


class BoundedMessageDialog(QDialog):
    """QMessageBox-compatible buttons/results, not a new interaction controller."""
    def __init__(self, owner, icon, title, message, informative, buttons, rich, width, height, *, sections=None):
        super().__init__(owner)
        self.setWindowTitle(title)
        self._escape = QMessageBox.StandardButton.No if buttons & QMessageBox.StandardButton.No else QMessageBox.StandardButton.Ok
        self._confirmation = bool(buttons & QMessageBox.StandardButton.Yes)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        if sections is not None:
            self._structured_body(layout, message, sections, width, height)
        else:
            body = QHBoxLayout()
            icon_label = QLabel(self)
            icons = {QMessageBox.Icon.Information: QStyle.StandardPixmap.SP_MessageBoxInformation,
                     QMessageBox.Icon.Warning: QStyle.StandardPixmap.SP_MessageBoxWarning,
                     QMessageBox.Icon.Critical: QStyle.StandardPixmap.SP_MessageBoxCritical,
                     QMessageBox.Icon.Question: QStyle.StandardPixmap.SP_MessageBoxQuestion}
            if icon in icons:
                icon_label.setPixmap(self.style().standardIcon(icons[icon]).pixmap(32, 32))
                body.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)
            content = QVBoxLayout()
            # Keep the question visible if it is compact. Very long primary text
            # belongs in the same scrollable body, never an unbounded QLabel.
            primary_doc = _document(message, self.font(), max(1, width - 110), rich)
            separate = bool(informative and primary_doc.size().height() <= 70)
            if separate:
                heading = QLabel(self)
                heading.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
                heading.setText(message)
                heading.setWordWrap(True)
                heading.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                content.addWidget(heading)
            self.body = QTextEdit(self)
            self.body.setObjectName('sharedMessageBody')
            self.body.setReadOnly(True)
            self.body.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
            self.body.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            if rich:
                self.body.setHtml(informative if separate else message + ('<br><br>' + informative if informative else ''))
            else:
                self.body.setPlainText(informative if separate else message + ('\n\n' + informative if informative else ''))
            content.addWidget(self.body, 1)
            body.addLayout(content, 1)
            layout.addLayout(body, 1)
        self.box = QDialogButtonBox(QDialogButtonBox.StandardButton(_enum_value(buttons)), parent=self)
        layout.addWidget(self.box)
        self.box.clicked.connect(self._clicked)
        self.setDefaultButton(self._escape)
        self.setMaximumSize(width, height)
        if sections is None:
            self.resize(width, height)
        else:
            self.resize(width, min(height, max(180, max(self._content.sizeHint().height(), self._content.layout().totalHeightForWidth(max(1, width - 48))) + 76)))
        area = (owner.screen() or QApplication.primaryScreen()).availableGeometry()
        self.move(area.center().x() - width // 2, area.center().y() - self.height() // 2)

    def _structured_body(self, layout, message, sections, width, height):
        # Structured surfaces have their own scoped visual roles. Do not let
        # Launch's generic QWidget / QLabel rules paint every surface green.
        from launch_appearance import theme_palette
        owner = self.parentWidget()
        theme = None
        while owner is not None:
            theme = getattr(owner, 'color_theme', None)
            if theme:
                break
            owner = owner.parentWidget()
        if not theme:
            theme = 'dark' if self.palette().window().color().lightness() < 128 else 'light'
        colors = theme_palette(theme)
        light = colors['family'] == 'light'
        white = '#ffffff' if light else colors['panel']
        warning_bg = '#fff8e8' if light else '#42382b'
        warning_fg = '#78521c' if light else '#f4d39a'
        warning_border = '#dfc38d' if light else '#876b43'
        self.setObjectName('structuredMessageDialog')
        self.setStyleSheet(
            f'QDialog#structuredMessageDialog {{ background:{colors["window"]}; }}'
            f'QWidget#structuredMessageContent, QScrollArea#structuredMessageOverflow '
            f'{{ background:{colors["window"]}; border:0; }}'
            f'QFrame#structuredMessageCard {{ background:{white}; border:1px solid {colors["panel_border"]}; border-radius:7px; }}'
            f'QFrame#structuredMessageWarning {{ background:{warning_bg}; border:1px solid {warning_border}; border-radius:7px; }}'
            f'QLabel[structuredDialogText="true"] {{ background:transparent; border:0; color:{colors["text"]}; font-size:13px; }}'
            f'QLabel[structuredDialogRole="caption"] {{ color:{colors["muted_text"]}; font-size:11px; }}'
            'QLabel[structuredDialogRole="value"] { font-size:13px; font-weight:500; }'
            'QLabel[structuredDialogRole="emphasis"] { font-size:13px; font-weight:700; }'
            'QLabel[structuredDialogRole="heading"] { font-size:13px; font-weight:600; }'
            f'QLabel[structuredDialogRole="warning"] {{ color:{warning_fg}; font-size:13px; font-weight:600; }}'
            f'QTextEdit#structuredMessageList {{ background:{white}; color:{colors["text"]}; border:1px solid {colors["panel_border"]}; border-radius:5px; padding:5px; font-size:13px; }}'
            f'QTextEdit#structuredMessageList[warning="true"] {{ background:{warning_bg}; color:{warning_fg}; border-color:{warning_border}; }}'
            f'QToolButton#structuredMessageDetails {{ background:transparent; color:{colors["text"]}; border:0; padding:4px; font-size:12px; }}'
        )
        self._content = QWidget(self)
        self._content.setObjectName('structuredMessageContent')
        content = QVBoxLayout(self._content)
        content.setContentsMargins(0, 0, 5, 0)
        content.setSpacing(10)
        def label(value, role='text'):
            widget = QLabel(str(value), self._content)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            widget.setProperty('structuredDialogText', True)
            widget.setProperty('structuredDialogRole', role)
            return widget
        def card(warning=False):
            frame = QFrame(self._content)
            frame.setObjectName('structuredMessageWarning' if warning else 'structuredMessageCard')
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(12, 9, 12, 9)
            inner.setSpacing(4)
            content.addWidget(frame)
            return inner
        if message:
            content.addWidget(label(message, 'heading'))
        fields = None
        for section in sections:
            kind, caption = section['type'], section.get('caption', '')
            if kind != 'field':
                fields = None
            if kind == 'field':
                if fields is None:
                    fields = card()
                else:
                    fields.addSpacing(3)
                fields.addWidget(label(caption, 'caption'))
                fields.addWidget(label(section['value'], 'emphasis' if section.get('emphasis') else 'value'))
            elif kind == 'list':
                items = section['items']
                warning = section.get('tone') == 'warning'
                content.addWidget(label(f'{caption}：{len(items)}件', 'warning' if warning else 'heading'))
                view = QTextEdit(self._content)
                view.setObjectName('structuredMessageList')
                view.setProperty('warning', warning)
                view.viewport().setStyleSheet(f'background-color:{warning_bg if warning else white};')
                view.setReadOnly(True)
                view.setPlainText('\n'.join(items) if items else '（なし）')
                view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
                view.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
                view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                row_height = view.fontMetrics().lineSpacing() + 2
                view.setFixedHeight(min(145, max(48, row_height * min(max(len(items), 1), 5) + 18)))
                content.addWidget(view)
            elif kind == 'details':
                toggle = QToolButton(self._content)
                toggle.setObjectName('structuredMessageDetails')
                toggle.setText(caption)
                toggle.setCheckable(True)
                toggle.setArrowType(Qt.ArrowType.RightArrow)
                toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                toggle.setAutoRaise(True)
                content.addWidget(toggle, 0, Qt.AlignmentFlag.AlignLeft)
                details_layout = card()
                details_layout.addWidget(label(section['value']))
                details = details_layout.parentWidget()
                details.hide()
                def reveal(checked, button=toggle, widget=details):
                    widget.setVisible(checked)
                    button.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
                toggle.toggled.connect(reveal)
            else:
                warning = kind == 'warning'
                inner = card(warning)
                inner.addWidget(label(('⚠ ' if warning else '') + section['value'], 'warning' if warning else 'text'))
        content.addStretch(1)
        self.body = QScrollArea(self)
        self.body.setObjectName('structuredMessageOverflow')
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        self.body.setWidgetResizable(True)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setWidget(self._content)
        layout.addWidget(self.body, 1)

    def button(self, standard):
        return self.box.button(QDialogButtonBox.StandardButton(_enum_value(standard)))

    def setDefaultButton(self, value):
        button = value if hasattr(value, 'setDefault') else self.button(value)
        if button is not None:
            for other in self.box.buttons():
                other.setAutoDefault(False)
                other.setDefault(other is button)
            button.setFocus(Qt.FocusReason.OtherFocusReason)

    def setEscapeButton(self, standard):
        self._escape = standard

    def _clicked(self, button):
        standard = self.box.standardButton(button)
        if self._confirmation:
            self.done(_enum_value(standard))
        else:
            self.accept()

    def reject(self):
        if self._confirmation:
            self.done(_enum_value(self._escape))
        else:
            super().reject()


def build_message_dialog(owner, icon, title, message, *, informative='', buttons=None, rich=False, sections=None):
    """Presentation only. Caller MUST use one of the existing shared runners."""
    title, message, informative = str(title), str(message), str(informative or '')
    if buttons is None:
        buttons = QMessageBox.StandardButton.Ok
    screen = owner.screen() or QApplication.primaryScreen()
    area = screen.availableGeometry()
    width, height = dialog_limits(area.width(), area.height())
    if sections is not None:
        from message_dialog_contract import validate_sections
        validated = validate_sections(sections)
        if informative or rich:
            raise ValueError('sections と informative/rich は同時指定できません')
        return BoundedMessageDialog(owner, icon, title, message, '', buttons, False,
                                    min(width, 560), height, sections=validated)
    if _requires_scroll(owner, message, informative, rich, width, height):
        return BoundedMessageDialog(owner, icon, title, message, informative, buttons, rich, width, height)
    dialog = QMessageBox(owner)
    dialog.setIcon(icon)
    dialog.setWindowTitle(title)
    if rich:
        dialog.setTextFormat(Qt.TextFormat.RichText)
    dialog.setText(message)
    if informative:
        dialog.setInformativeText(informative)
    dialog.setStandardButtons(buttons)
    return dialog
