"""Paint the resolved JSON Move destination, not Qt's internal model drop.

Both Exp and List use the same visual contract. Nothing here performs a move
or decides its placement; the caller supplies its existing resolved placement.
"""
from PySide6.QtCore import Qt, QModelIndex, QPersistentModelIndex, QRect, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPalette


class LaunchDropIndicator:
    def __init__(self, tree):
        self.tree = tree
        self.placement = None
        self.index = QPersistentModelIndex()
        self.point = None
        self.has_row = False

    def update(self, placement, point):
        if placement is None:
            self.clear()
            return
        index = self.tree.indexAt(point)
        self.has_row = index.isValid()
        self.index = QPersistentModelIndex(index.siblingAtColumn(0)) if self.has_row else QPersistentModelIndex()
        self.placement = dict(placement)
        self.point = point
        self.tree.viewport().update()

    def clear(self):
        if self.placement is None:
            return
        self.placement = None
        self.index = QPersistentModelIndex()
        self.point = None
        self.has_row = False
        self.tree.viewport().update()

    def paint(self):
        if self.placement is None:
            return
        viewport = self.tree.viewport()
        bounds = viewport.rect()
        index = QModelIndex(self.index)
        rect = self.tree.visualRect(index) if index.isValid() else QRect()
        # A viewport refresh/scroll must not paint a stale absolute row rect.
        if self.has_row and (not index.isValid() or not rect.isValid() or not bounds.intersects(rect)):
            return
        color = QColor('#1687cc' if self.tree.palette().color(QPalette.ColorRole.Base).lightness() > 128 else '#69caff')
        painter = QPainter(viewport)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(color, 2))
            position = self.placement.get('position')
            if rect.isValid():
                left = max(4, rect.left() + 2)
                right = max(left + 1, bounds.right() - 5)
                if position in ('before', 'after'):
                    # Exp may have expanded children: 'after' means after the
                    # entire visible subtree, not before the first child.
                    edge = rect
                    if position == 'after' and hasattr(self.tree, 'indexBelow'):
                        below = self.tree.indexBelow(index)
                        while below.isValid():
                            parent = below.parent()
                            while parent.isValid() and parent != index:
                                parent = parent.parent()
                            if not parent.isValid():
                                break
                            edge = self.tree.visualRect(below)
                            below = self.tree.indexBelow(below)
                    y = edge.top() + 1 if position == 'before' else edge.bottom() - 1
                    if bounds.top() <= y <= bounds.bottom():
                        painter.drawLine(left, y, right, y)
                        painter.setBrush(color)
                        painter.drawEllipse(left - 2, y - 3, 6, 6)
                    label = '前へ' if position == 'before' else '後へ'
                else:
                    fill = QColor(color)
                    fill.setAlpha(35)
                    painter.setBrush(fill)
                    painter.drawRoundedRect(QRectF(left, rect.top()+2, right-left, max(1, rect.height()-4)), 4, 4)
                    label = 'このフォルダー内へ'
                y = rect.center().y()
            else:
                # Empty-space drop appends within the existing destination
                # scope. Label it explicitly, not as an arbitrary row edge.
                label = '末尾へ追加'
                y = self.point.y() if self.point is not None else bounds.bottom()
            # A compact badge explains the gesture even when the line is off
            # screen. It is drawn over the row without changing selection.
            width = min(max(1, bounds.width()-8), painter.fontMetrics().horizontalAdvance(label)+16)
            height = painter.fontMetrics().height()+4
            x = max(4, bounds.right()-width-7)
            y = max(0, min(y-height//2, bounds.height()-height))
            badge = QRect(x, y, width, height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(badge), 4, 4)
            painter.setPen(QColor('#ffffff' if color.lightness() < 150 else '#102c3e'))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)
        finally:
            painter.end()
