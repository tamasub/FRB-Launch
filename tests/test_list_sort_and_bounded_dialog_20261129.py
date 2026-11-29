"""Explorer direction/order and shared long-message responsibility."""
import ast
import os
from pathlib import Path
import pytest
from list_sort import order_text, order_physical, chevron_points
from middle_folder_filter import filter_sort_folder_rows
from folder_popup_sort import sort_physical_popup_records
from search_result_order import sort_search_pairs

ROOT = Path(__file__).resolve().parents[1]


def test_all_text_sort_consumers_use_numeric_names(tmp_path):
    paths = [tmp_path/n for n in ('file10.txt','file2.txt','file1.txt')]
    for p in paths:
        p.touch()
    rows = [dict(title=p.name, _browse_file=str(p), item_kind='command') for p in paths]
    expected = ['file1.txt','file2.txt','file10.txt']
    for mode, names in [('name', expected), ('name_desc', expected[::-1])]:
        assert [r['title'] for r in filter_sort_folder_rows(rows, mode=mode)] == names
        assert sort_physical_popup_records([(False, str(p), p.name, p.name) for p in paths], mode) == names
        assert [r['title'] for r,_ in sort_search_pairs([(r,'') for r in rows], 0, mode.endswith('desc'))] == names
    assert [r['title'] for r in rows] == [p.name for p in paths]


def test_numeric_sort_unknown_last_folders_first_and_type_label():
    rows = [dict(title='x10', _middle_mtime=20, _middle_size_bytes=4),
            dict(title='x2', _middle_mtime=20, _middle_size_bytes=3),
            dict(title='folder', item_kind='directory', _middle_mtime=0),
            dict(title='unknown'), dict(title='x1', _middle_mtime=10, _middle_size_bytes=100)]
    names = lambda mode, **kw: [r['title'] for r in order_physical(rows, mode, **kw)]
    assert names('date_desc') == ['folder','x2','x10','x1','unknown']
    assert names('date_asc') == ['folder','x1','x2','x10','unknown']
    assert names('size_desc') == ['folder','x1','x10','x2','unknown']
    assert names('size_asc') == ['folder','x2','x10','x1','unknown']
    labels = {'x1':'Z', 'x2':'A2','x10':'A10','unknown':'B','folder':'folder'}
    assert names('type_asc', type_label=lambda r: labels[r['title']]) == ['folder','x2','x10','unknown','x1']


def test_no_independent_native_indicator_in_src():
    for path in (ROOT/'src').rglob('*.py'):
        if path.name == 'list_sort_header.py':
            continue
        assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr == 'setSortIndicator' for n in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig')))), path


def test_both_dialog_paths_use_shared_builder_and_guard():
    app = (ROOT/'src/app.py').read_text('utf8')
    remote = (ROOT/'src/remote_confirmation.py').read_text('utf8')
    assert 'dialog = build_message_dialog(' in app and 'self.run_launch_button_dialog(dialog)' in app
    assert 'self.dialog = build_message_dialog(' in remote and 'ConfirmationInputGuard(self.dialog, remote, self)' in remote
    assert 'self.dialog.setDefaultButton(self.NO)' in remote


@pytest.fixture
def qt_app():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    pytest.importorskip('PySide6')
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_qt_long_notice_scroll_and_confirmation_safe_default(qt_app):
    from PySide6.QtWidgets import QWidget, QMessageBox
    from message_dialog import build_message_dialog, BoundedMessageDialog
    owner = QWidget()
    owner.show()
    short = build_message_dialog(owner, QMessageBox.Icon.Information, '短文', '短文です')
    assert isinstance(short, QMessageBox)
    long = '\n'.join(f'行 {i} C:/'+'長いパス/'*80 for i in range(100))
    notice = build_message_dialog(owner, QMessageBox.Icon.Information, 'ファイル索引の状態', long)
    assert isinstance(notice, BoundedMessageDialog)
    notice.show(); qt_app.processEvents()
    assert notice.body.toPlainText() == long
    assert notice.body.verticalScrollBar().maximum() > 0
    assert notice.button(QMessageBox.StandardButton.Ok).isVisible()
    assert notice.width() <= owner.screen().availableGeometry().width()
    assert notice.height() <= owner.screen().availableGeometry().height()
    notice.button(QMessageBox.StandardButton.Ok).click()
    confirm = build_message_dialog(owner, QMessageBox.Icon.Warning, '確認', '実行しますか？', informative=long,
                                   buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    assert isinstance(confirm, BoundedMessageDialog)
    confirm.show(); qt_app.processEvents()
    assert confirm.button(QMessageBox.StandardButton.No).isDefault()
    confirm.reject()
    assert confirm.result() == QMessageBox.StandardButton.No.value
    confirm.show(); confirm.button(QMessageBox.StandardButton.Yes).click()
    assert confirm.result() == QMessageBox.StandardButton.Yes.value
    owner.close()


def test_qt_header_renders_both_directions_without_native_sort(qt_app):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
    from list_sort_header import ExplorerSortHeader, set_list_sort
    tree = QTreeWidget(); tree.resize(320, 200)
    header = ExplorerSortHeader(Qt.Orientation.Horizontal, tree)
    tree.setHeader(header); tree.setHeaderLabels(['更新日時']); header.setFixedHeight(28)
    tree.setSortingEnabled(False)
    for text in ('new','old'): QTreeWidgetItem(tree, [text])
    tree.show(); qt_app.processEvents()
    set_list_sort(header, 0, False); qt_app.processEvents()
    asc = header.grab().toImage()
    set_list_sort(header, 0, True); qt_app.processEvents()
    desc = header.grab().toImage()
    assert asc != desc
    assert [tree.topLevelItem(i).text(0) for i in range(2)] == ['new','old']
    set_list_sort(header, 0, visible=False); assert not header.isSortIndicatorShown()
    tree.close()
