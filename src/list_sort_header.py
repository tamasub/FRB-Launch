"""Qt adapter for the List sort owner; no native-style arrow inversion."""
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPen, QPolygonF, QPainter, QPalette
from PySide6.QtWidgets import QHeaderView, QStyle, QStyleOptionHeader
from list_sort import chevron_points


class ExplorerSortHeader(QHeaderView):
    def paintSection(self, painter, rect, logicalIndex):
        if (not rect.isValid() or not self.isSortIndicatorShown()
                or logicalIndex != self.sortIndicatorSection()):
            return super().paintSection(painter, rect, logicalIndex)
        # Render the ordinary header without the style-dependent native arrow.
        option = QStyleOptionHeader()
        self.initStyleOption(option)
        self.initStyleOptionForIndex(option, logicalIndex)
        option.rect = rect
        option.sortIndicator = QStyleOptionHeader.SortIndicator.None_
        painter.save()
        try:
            painter.setClipRect(rect)
            style = self.style()
            style.drawControl(QStyle.ControlElement.CE_HeaderSection, option, painter, self)
            label = QStyleOptionHeader(option)
            label.rect = rect.adjusted(0, 5, 0, 0) if rect.height() >= 26 else rect.adjusted(0, 0, -15, 0)
            style.drawControl(QStyle.ControlElement.CE_HeaderLabel, label, painter, self)
            # Draw a small Explorer chevron in the top-centre of the section.
            # A short classic header instead reserves the right-hand edge.
            x = rect.center().x() if rect.height() >= 26 else rect.right() - 8
            y = rect.top() + 4 if rect.height() >= 26 else rect.center().y()
            color = option.palette.color(QPalette.ColorRole.ButtonText)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(color, 1.15)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPolygonF([QPointF(*p) for p in chevron_points(
                x, y, self.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder)]))
        finally:
            painter.restore()


def set_list_sort(header, column, descending=False, *, visible=True):
    """Pass logical direction unchanged; the shared header owns its artwork."""
    if visible:
        header.setSortIndicator(column, Qt.SortOrder.DescendingOrder if descending
                                else Qt.SortOrder.AscendingOrder)
    header.setSortIndicatorShown(bool(visible))
