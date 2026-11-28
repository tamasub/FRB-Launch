"""Shared D&D placement and read-only Explorer context contracts."""
import ast
from pathlib import Path
from unittest.mock import Mock
import pytest

from context_menu_resolver import registered_filesystem_target
from context_menu_config import load_context_menus
from launch_json_move import move_destination_allowed
from launch_menu_registration import records_for_sources

ROOT = Path(__file__).resolve().parents[1]


def row(item, parent='', kind='category', **kw):
    return dict(page_id='p', item_id=item, parent_item_id=parent,
                item_kind=kind, **kw)


@pytest.fixture
def rows():
    return [row('a'), row('b', 'a'), row('c'), row('leaf', 'c', 'command'),
            row('other', launch_source='installed_apps'), row('disabled', enabled=False)]


@pytest.mark.parametrize('parent,position,anchor,allowed', [
    ('c', 'end', None, True), ('', 'before', 'c', True),
    ('c', 'after', 'leaf', True), ('', 'before', 'a', False),
    ('a', 'end', None, False), ('b', 'end', None, False),
    ('b', 'before', 'leaf', False), ('leaf', 'end', None, False),
    ('other', 'end', None, False), ('disabled', 'end', None, False),
    ('missing', 'end', None, False), ('', 'before', 'missing', False),
])
def test_move_preview_matches_eligible_destination(rows, parent, position, anchor, allowed):
    placement = dict(group_id='p', parent_id=parent, position=position, anchor_id=anchor)
    assert move_destination_allowed(('p', 'a'), placement, rows) is allowed


def test_cross_page_identity_is_not_confused(rows):
    rows.append(dict(row('a'), page_id='q'))
    assert move_destination_allowed(('p', 'a'), dict(group_id='q', parent_id='a', position='end'), rows)
    assert not move_destination_allowed(None, {}, rows)


def test_registered_file_and_folder_reuse_actual_registration_format(tmp_path):
    f = tmp_path / '日本語ファイル.bat'; f.write_text('echo test')
    for kind, path, result in [('file', f, 'file'), ('directory', tmp_path, 'folder')]:
        r = records_for_sources([dict(kind=kind, value=str(path), title='登録')])[0]
        assert registered_filesystem_target(r) == (result, str(path))


def test_resolve_variable_and_reject_missing_paths(tmp_path):
    f = tmp_path / 'test.py'; f.touch()
    r = row('x', kind='command', launch_actions=[dict(launch_action_type='Open', launch_target='%file%')])
    assert registered_filesystem_target(r, lambda _: str(f)) == ('file', str(f))
    assert registered_filesystem_target(r, lambda _: str(tmp_path/'missing')) is None
    assert registered_filesystem_target(r, Mock(side_effect=ValueError('undefined'))) is None


@pytest.mark.parametrize('r', [
    row('x', title='demo.txt'),
    row('x', kind='command', launch_actions=[dict(launch_action_type='Open', launch_target='https://example.org')]),
    row('x', kind='command', launch_actions=[dict(launch_action_type='Run', launch_program='test.exe')]),
    row('x', kind='command', launch_actions=[dict(launch_action_type='Open', launch_target='shell:MyComputerFolder')]),
    row('x', kind='command', launch_actions=[dict(launch_action_type='Open', launch_target='relative.txt')]),
    row('x', kind='directory', launch_browse_target=''),
])
def test_nonphysical_rows_have_no_open_verb(r):
    assert registered_filesystem_target(r) is None


def test_multiple_actions_and_runtime_do_not_infer_paths(tmp_path):
    f = tmp_path/'x.txt'; f.touch()
    action = dict(launch_action_type='Open', launch_target=str(f))
    for extra in [dict(launch_actions=[action, action]), dict(_browser_bookmark=True),
                  dict(_installed_app=True), dict(enabled=False), dict(launch_source='installed_apps')]:
        r = row('x', kind='command', launch_actions=[action]); r.update(extra)
        assert registered_filesystem_target(r) is None


def test_same_menu_definitions_and_dispatch():
    menu = load_context_menus(ROOT/'config/context_menu_options.json')
    assert any(a.get('action_id')=='open_parent_folder' for a in menu['file'])
    assert any(a.get('action_id')=='open_explorer' for a in menu['folder'])
    text = (ROOT/'src/app.py').read_text()
    tree = ast.parse(text)
    functions = {n.name: ast.get_source_segment(text,n) for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)}
    helper = functions['_add_registered_filesystem_open_action']
    assert 'load_context_menus(CONTEXT_MENU_OPTIONS)' in helper
    assert 'perform_filesystem_context_action(a, p, k)' in helper
    assert '_add_registered_filesystem_open_action' in functions['show_virtual_launch_context']
    assert '_add_registered_filesystem_open_action' in functions['show_launch_context_menu']


@pytest.mark.parametrize('filename,classname', [('expanded_view.py','_SeparatedFileTree'),
                                               ('remote_files_explorer.py','FilesExpWheelTree')])
def test_both_views_use_resolved_placement_and_clear_on_exit(filename, classname):
    source = (ROOT/'src'/filename).read_text()
    cls = next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.ClassDef) and n.name==classname)
    methods = {n.name: ast.get_source_segment(source,n) for n in cls.body if isinstance(n,ast.FunctionDef)}
    for name in ('dragEnterEvent','dragMoveEvent'):
        assert '_launch_drop_indicator.update(placement, event.position().toPoint())' in methods[name]
        assert 'placement = self._launch_move_target(event)' in methods[name]
    for name in ('dragLeaveEvent','dropEvent','startDrag'):
        assert '_launch_drop_indicator.clear()' in methods[name]
    assert 'self._launch_drop_indicator.paint()' in methods['paintEvent']


def test_qt_indicator_lifecycle_if_available(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    pytest.importorskip('PySide6')
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication, QTreeWidget, QTreeWidgetItem
    from launch_drop_indicator import LaunchDropIndicator
    app = QApplication.instance() or QApplication([])
    class Tree(QTreeWidget):
        def paintEvent(self, event):
            super().paintEvent(event)
            self.guide.paint()
    tree = Tree(); tree.guide = LaunchDropIndicator(tree)
    tree.resize(400, 200)
    item = QTreeWidgetItem(tree, ['destination'])
    tree.show(); app.processEvents()
    point = tree.visualItemRect(item).center()
    for pos in ('before','after','end'):
        tree.guide.update({'position':pos}, point)
        assert tree.guide.index.isValid()
        tree.viewport().grab()
    tree.guide.update(None, QPoint())
    assert tree.guide.placement is None
    tree.close()


@pytest.mark.parametrize('kind', ['file','folder'])
def test_registered_open_uses_existing_dispatcher_without_running_item(tmp_path, kind):
    from types import SimpleNamespace
    from context_menu_config import load_context_menus
    source = (ROOT/'src/app.py').read_text()
    method = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef)
                  and n.name == '_add_registered_filesystem_open_action')
    env = dict(load_context_menus=load_context_menus,
               CONTEXT_MENU_OPTIONS=ROOT/'config/context_menu_options.json',
               context_action_icon=Mock())
    exec(compile(ast.Module(body=[method],type_ignores=[]),'app.py','exec'),env)
    path = tmp_path if kind=='folder' else tmp_path/'日本語.py'
    if kind=='file': path.touch()
    action = Mock(); menu = Mock(); menu.addAction.return_value = action
    dispatcher = Mock()
    owner = SimpleNamespace(expander=lambda: SimpleNamespace(expand=lambda x:x),
                            perform_filesystem_context_action=dispatcher)
    r = row('x',kind='command', launch_actions=[dict(launch_action_type='Open',launch_target=str(path))])
    env[method.name](owner,menu,r)
    callback = action.triggered.connect.call_args.args[0]
    dispatcher.assert_not_called()
    callback(True)
    dispatcher.assert_called_once_with('open_parent_folder' if kind=='file' else 'open_explorer',str(path),kind)
