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
        # Fixed action row; individual lists scroll independently. The outer
        # scroll area is only a safety net for small screens/expanded details.
        self._content = QWidget(self)
        content = QVBoxLayout(self._content)
        content.setContentsMargins(0, 0, 5, 0)
        content.setSpacing(8)
        def label(value, *, bold=False, caption=False):
            widget = QLabel(str(value), self._content)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            widget.setProperty('structuredDialogText', True)
            font = widget.font()
            font.setBold(bold)
            if caption:
                font.setPointSizeF(max(8, font.pointSizeF() - 1) if font.pointSizeF() > 0 else 9)
            widget.setFont(font)
            return widget
        if message:
            content.addWidget(label(message, bold=True))
            line = QFrame(self._content)
            line.setFrameShape(QFrame.Shape.HLine)
            content.addWidget(line)
        for section in sections:
            kind, caption = section['type'], section.get('caption', '')
            if kind == 'field':
                content.addWidget(label(caption, caption=True))
                content.addWidget(label(section['value'], bold=section.get('emphasis', False)))
            elif kind == 'list':
                items = section['items']
                content.addWidget(label(f'{caption}：{len(items)}件', bold=True))
                view = QTextEdit(self._content)
                view.setObjectName('structuredMessageList')
                view.setReadOnly(True)
                view.setPlainText('\n'.join(items) if items else '（なし）')
                view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
                view.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
                view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                row_height = view.fontMetrics().lineSpacing() + 2
                view.setFixedHeight(min(150, max(44, row_height * min(max(len(items), 1), 5) + 14)))
                content.addWidget(view)
            elif kind == 'details':
                toggle = QToolButton(self._content)
                toggle.setText(caption)
                toggle.setCheckable(True)
                toggle.setArrowType(Qt.ArrowType.RightArrow)
                toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                toggle.setAutoRaise(True)
                details = label(section['value'])
                details.hide()
                content.addWidget(toggle, 0, Qt.AlignmentFlag.AlignLeft)
                content.addWidget(details)
                def reveal(checked, button=toggle, widget=details):
                    widget.setVisible(checked)
                    button.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
                toggle.toggled.connect(reveal)
            else:
                content.addWidget(label(('⚠ ' if kind == 'warning' else '') + section['value'], bold=kind == 'warning'))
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
