"""Small, DPI-friendly, locally painted icons for FRB Launch context actions.

No Windows resources, icon themes or external assets are required.
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def context_action_icon(action_id):
    size = 24
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = '#ce5657' if action_id == 'delete' else '#8662b9' if action_id == 'git_commit_from_zip' else '#487ca6'
    stroke = QPen(QColor(color), 1.8)
    stroke.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroke.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(stroke)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    def line(x1, y1, x2, y2):
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    if action_id in ('copy', 'copy_path', 'copy_full_path', 'copy_file_name'):
        painter.drawRoundedRect(QRectF(7, 7, 12, 13), 2, 2)
        line(5, 16, 4, 16)
        painter.drawRoundedRect(QRectF(4, 4, 12, 13), 2, 2)
        line(7, 8, 12, 8)
    elif action_id == 'copy_cloud_link':
        # Cloud link: two chain loops (not a local-path/document copy icon).
        painter.drawRoundedRect(QRectF(3.5, 9.5, 11, 6), 3, 3)
        painter.drawRoundedRect(QRectF(9.5, 9.5, 11, 6), 3, 3)
        line(9, 12.5, 15, 12.5)
    elif action_id == 'expand_exp_to_breadcrumb':
        # Connected folder nodes + a downward expansion arrow.
        painter.drawRoundedRect(QRectF(3, 4, 7, 6), 1.1, 1.1)
        painter.drawRoundedRect(QRectF(13, 14, 8, 6), 1.1, 1.1)
        line(6.5, 10, 6.5, 17)
        line(6.5, 17, 12, 17)
        line(10, 14, 13, 17)
        line(10, 20, 13, 17)
    elif action_id == 'refresh_directory':
        # Compact clockwise refresh arrow, in the same stroke as other verbs.
        painter.drawArc(QRectF(5, 5, 14, 14), 45 * 16, 290 * 16)
        line(18, 5, 19, 11)
        line(18, 5, 12, 7)
    elif action_id in ('sort_asc', 'sort_desc'):
        line(5, 6, 12, 6); line(5, 11, 10, 11); line(5, 16, 8, 16)
        line(17, 5, 17, 19)
        y = 5 if action_id == 'sort_asc' else 19
        d = 4 if action_id == 'sort_asc' else -4
        line(17, y, 13, y+d); line(17, y, 21, y+d)
    elif action_id == 'save_order':
        painter.drawRoundedRect(QRectF(4, 4, 16, 16), 2, 2)
        line(8, 4, 8, 10); line(8, 10, 16, 10); line(16, 10, 16, 4)
        painter.drawRoundedRect(QRectF(8, 14, 8, 6), 1, 1)
    elif action_id == 'paste':
        painter.drawRoundedRect(QRectF(6, 6, 13, 15), 2, 2)
        painter.drawRoundedRect(QRectF(9, 3, 7, 5), 1.2, 1.2)
        line(9, 12, 16, 12)
        line(9, 16, 15, 16)
    elif action_id == 'cut':
        painter.drawEllipse(QRectF(3, 13, 6, 6))
        painter.drawEllipse(QRectF(13, 13, 6, 6))
        line(8, 15, 17, 5)
        line(16, 15, 7, 5)
    elif action_id == 'delete':
        line(5, 7, 19, 7)
        line(9, 5, 15, 5)
        painter.drawRoundedRect(QRectF(7, 9, 10, 11), 1, 1)
        line(11, 12, 11, 17)
        line(14, 12, 14, 17)
    elif action_id in ('open_explorer', 'open_parent_folder', 'new_category'):
        painter.setBrush(QColor('#e9c76f'))
        path = QPainterPath()
        path.moveTo(3, 8); path.lineTo(9, 8); path.lineTo(11, 10)
        path.lineTo(21, 10); path.lineTo(19, 19); path.lineTo(3, 19)
        path.closeSubpath()
        painter.drawPath(path)
        line(3, 8, 3, 18)
        if action_id == 'new_category':
            line(15, 12, 15, 17); line(12.5, 14.5, 17.5, 14.5)
    elif action_id == 'extract_all':
        # ZIP package with downward extraction arrow.
        painter.drawRoundedRect(QRectF(4, 3, 16, 18), 2, 2)
        line(8, 6, 16, 6)
        line(12, 8, 12, 17)
        line(9, 14, 12, 17)
        line(15, 14, 12, 17)
    elif action_id == 'treasure_explore':
        painter.drawRoundedRect(QRectF(3, 7, 18, 13), 2, 2)
        line(3, 12, 21, 12)
        painter.drawRoundedRect(QRectF(10, 10, 4, 5), 1, 1)
        line(8, 7, 8, 5); line(8, 5, 16, 5); line(16, 5, 16, 7)
    elif action_id == 'quick_dive':
        painter.drawEllipse(QRectF(3, 3, 12, 12))
        line(13, 13, 21, 21)
    elif action_id == 'open_with':
        # App-window silhouette with small chooser dots: one-off file action.
        painter.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        line(3, 9, 21, 9)
        painter.setBrush(QColor(color))
        for x in (8, 12, 16):
            painter.drawEllipse(QRectF(x - 0.8, 13 - 0.8, 1.6, 1.6))
    elif action_id in ('open_terminal', 'open_parent_terminal', 'run_in_powershell'):
        painter.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        line(7, 9, 10, 12); line(10, 12, 7, 15); line(12, 16, 17, 16)
    elif action_id == 'commander_run':
        painter.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
        line(7, 9, 11, 12); line(11, 12, 7, 15)
        line(13, 16, 19, 16)
    elif action_id == 'run_with_completion':
        painter.drawRoundedRect(QRectF(3, 4, 18, 13), 3, 3)
        line(7, 17, 7, 21); line(7, 21, 12, 17)
        line(7, 10, 10, 13); line(10, 13, 16, 7)
    elif action_id == 'rename':
        path = QPainterPath()
        path.moveTo(5, 17); path.lineTo(7, 12); path.lineTo(17, 4)
        path.lineTo(20, 8); path.lineTo(10, 17); path.closeSubpath()
        painter.drawPath(path)
        line(5, 19, 19, 19)
    elif action_id == 'git_commit_from_zip':
        painter.drawEllipse(QRectF(5, 3, 6, 6))
        painter.drawEllipse(QRectF(5, 15, 6, 6))
        painter.drawEllipse(QRectF(14, 9, 6, 6))
        line(8, 9, 8, 15); line(10.5, 7, 15.5, 11.5)
    elif action_id in ('back', 'forward', 'back_to_exp'):
        if action_id == 'forward':
            line(8, 6, 14, 12); line(14, 12, 8, 18)
        else:
            line(16, 6, 10, 12); line(10, 12, 16, 18)
            if action_id == 'back_to_exp':
                line(6, 5, 6, 19)
    elif action_id == 'search_history':
        painter.drawEllipse(QRectF(4, 4, 12, 12)); line(14, 14, 20, 20)
        line(7, 10, 13, 10)
    elif action_id == 'folder_history':
        painter.drawRoundedRect(QRectF(3, 8, 18, 11), 2, 2)
        line(5, 6, 10, 6); line(10, 6, 12, 8)
        line(9, 14, 15, 14)
    elif action_id == 'new_file':
        painter.drawRoundedRect(QRectF(5, 3, 14, 18), 2, 2)
        line(12, 9, 12, 16); line(8.5, 12.5, 15.5, 12.5)
    elif action_id == 'properties':
        painter.drawRoundedRect(QRectF(5, 3, 14, 18), 2, 2)
        line(9, 8, 15, 8); line(9, 12, 15, 12); line(9, 16, 13, 16)
    else:
        painter.drawEllipse(QRectF(6, 6, 12, 12))
        line(12, 9, 12, 15)
    painter.end()
    return QIcon(pix)
