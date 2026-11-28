"""Regression for short context menus and explicit EXE/click Z-order repair.

The Win32 requests are simulated here; Windows visual acceptance is separate.
"""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / 'src/app.py').read_text(encoding='utf-8'))


def extract(owner, method, env):
    cls = next(n for n in TREE.body if getattr(n, 'name', None) == owner)
    fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])),
                 '<isolated app>', 'exec'), env)
    return env[method]


@pytest.mark.parametrize('fg,allowed,active_after,raise_expected', [
    (100, (100, 200), 100, True),  # Win32 says already active; still raise.
    (200, (100, 200), 100, True),  # activation succeeds from Chrome.
    (200, (100, 200), 200, True),  # activation denied, non-activating raise.
    (300, (100, 200), 300, False), # unrelated app; never raise.
    (200, (100, 200), 300, False), # user switches during activation.
])
def test_executable_native_zorder(fg, allowed, active_after, raise_expected):
    state = {'fg': fg}
    def activate(hwnd, expected_foreground):
        if state['fg'] in expected_foreground:
            state['fg'] = active_after
        return state['fg'] == hwnd
    raise_window = Mock(return_value=True)
    windows = NS(foreground=lambda: state['fg'], activate_keyboard_window=activate,
                 raise_normal_window=raise_window)
    owner = NS(isVisible=lambda: True, isMinimized=lambda: False, menu=None,
               dismiss_on_outside_click=False, winId=lambda: 100,
               activateWindow=Mock(), restore_last_current=Mock(), _last_focus_area='directory')
    fn = extract('Launcher', 'restore_keyboard_focus', {'windows': windows, 'DIAG': NS(info=Mock())})
    fn(owner, allowed, reason='exe_startup_first', restore_current=False)
    assert raise_window.call_count == int(raise_expected)
    if raise_expected:
        raise_window.assert_called_once_with(100)
    owner.restore_last_current.assert_not_called()


def test_executable_retry_does_not_raise_after_new_user_input():
    ticks = {'value': 10}
    scheduled = []
    restore = Mock()
    env = {'windows': NS(foreground=lambda: 100, last_user_input_tick=lambda: ticks['value']),
           'QTimer': NS(singleShot=lambda delay, fn: scheduled.append((delay, fn))),
           'window': NS(restore_keyboard_focus=restore)}
    request = extract('main', 'request_executable_open_focus', env)
    request(200, 'exe_startup')
    assert [ms for ms, _ in scheduled] == [0, 120]
    scheduled[0][1]()
    restore.assert_called_once_with((200, 100), 'exe_startup_first', restore_current=True)
    ticks['value'] += 1
    scheduled[1][1]()
    assert restore.call_count == 1


@pytest.mark.parametrize('later,expected', [(100, True), (200, True), (300, False)])
def test_click_foreground_guard(monkeypatch, later, expected):
    import obsidian_popout_activation_trace as trace
    monkeypatch.setattr(trace, 'active', lambda: False)
    monkeypatch.setattr(trace, 'launch_click_needs_zorder_repair', lambda _: False)
    monkeypatch.setattr(trace, 'record', lambda *a, **kw: None)
    state = {'fg': 200}
    queue = []
    raised = Mock(return_value=True)
    owner = NS(isVisible=lambda: True, isMinimized=lambda: False,
               dismiss_on_outside_click=False, winId=lambda: 100,
               restore_keyboard_focus=Mock())
    class Widget:
        def window(self): return owner
    method = extract('NormalWindowClickActivationFilter', 'eventFilter', {
        'QEvent': NS(Type=NS(MouseButtonPress='press')), 'QWidget': Widget,
        'qt_object_is_valid': lambda _: True,
        'windows': NS(foreground=lambda: state['fg'], raise_normal_window=raised),
        'DIAG': NS(info=Mock()), 'QTimer': NS(singleShot=lambda _, fn: queue.append(fn))})
    assert method(NS(launcher=owner), Widget(), NS(type=lambda: 'press')) is False
    state['fg'] = later
    queue[0]()
    assert raised.call_count == int(expected)
    assert owner.restore_keyboard_focus.call_count == int(later == 200)


def test_native_menu_minimum_width_offscreen(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    widgets = pytest.importorskip('PySide6.QtWidgets')
    from context_menu_presentation import style_context_menu, CONTEXT_MENU_MIN_WIDTH
    app = widgets.QApplication.instance() or widgets.QApplication([])
    menu = widgets.QMenu()
    menu.addAction('コピー')
    child = menu.addMenu('ソート')
    child.addAction('名前 昇順')
    style_context_menu(menu, 'light')
    for m in (menu, child):
        m.adjustSize()
        assert m.minimumWidth() == CONTEXT_MENU_MIN_WIDTH
        assert m.width() >= CONTEXT_MENU_MIN_WIDTH
    menu.close()
    app.processEvents()
