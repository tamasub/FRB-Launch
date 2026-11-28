"""Shared Exp/List menu layout and action routing, without Windows/Qt."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from launch_item_sort import SortSession, MODES

ROOT = Path(__file__).resolve().parents[1]

class Action:
    def __init__(self, text, submenu=None):
        self.text = text
        self.submenu = submenu
        self.enabled = True
        self.triggered = SimpleNamespace(connect=self.connect)
        self.callback = None
    def connect(self, callback):
        self.callback = callback
    def setIcon(self, icon):
        self.icon = icon
    def setEnabled(self, enabled):
        self.enabled = enabled
    def trigger(self):
        if self.enabled and self.callback:
            self.callback(False)

class Menu:
    def __init__(self):
        self.rows = []
    def addAction(self, text):
        action = Action(text)
        self.rows.append(action)
        return action
    def addSeparator(self):
        self.rows.append(None)
    def addMenu(self, text):
        menu = Menu()
        self.rows.append(Action(text, menu))
        return menu
    def setIcon(self, icon):
        self.icon = icon

@pytest.fixture
def build():
    tree = ast.parse((ROOT/'src/app.py').read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Launcher')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_add_launch_sort_actions')
    env = dict(LAUNCH_SORT_MODES=MODES, context_action_icon=lambda name: name)
    exec(compile(ast.Module(body=[method], type_ignores=[]), 'app.py', 'exec'), env)
    return env[method.name]

@pytest.mark.parametrize('current,filtered,labels', [
    (None, False, ['名前 昇順','説明 昇順','項目の種類 昇順']),
    ('name', False, ['名前 降順','説明 昇順','項目の種類 昇順']),
    ('description_desc', False, ['名前 昇順','説明 昇順','項目の種類 昇順']),
    ('item_kind_asc', True, ['名前 昇順','説明 昇順','項目の種類 降順']),
])
def test_submenu_layout_and_original_routes(build,current,filtered,labels):
    session = SortSession()
    key = ('work','test')
    session.set(key,current)
    calls = []
    owner = SimpleNamespace(launch_sort=session, launch_sort_eligible=lambda k:k==key,
        _launch_sort_filtered=lambda k:filtered,
        set_launch_sort=lambda k,m:calls.append(('set',k,m)),
        save_launch_sort=lambda k:calls.append(('save',k)))
    menu = Menu()
    build(owner,menu,key)
    assert menu.rows[0] is None
    group,save,reset = menu.rows[1:]
    assert [a.text for a in (group,save,reset)] == ['ソート','現在の順序を保存','ソート解除']
    assert group.callback is None
    assert group.submenu.icon == ('sort_desc' if (current or '').endswith('desc') else 'sort_asc')
    assert [a.text for a in group.submenu.rows] == labels
    for col,a in enumerate(group.submenu.rows):
        a.trigger()
        mode = session.toggle(key,col)
        assert calls[-1] == ('set',key,mode)
        assert a.icon == ('sort_desc' if mode.endswith('desc') else 'sort_asc')
    assert len(calls)==3
    assert save.enabled == (bool(current) and not filtered)
    assert reset.enabled == bool(current)
    save.trigger(); reset.trigger()
    expected = ([('save',key)] if current and not filtered else []) + ([('set',key,None)] if current else [])
    assert calls[3:] == expected
    unavailable = Menu(); build(owner,unavailable,('other',''))
    assert unavailable.rows == []
