"""Qt-free extracted-method tests for routing keypad presses through Qt UI."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / 'src' / 'expanded_view.py'


def extract(name, env):
    parsed = ast.parse(VIEW.read_text(encoding='utf-8'))
    cls = next(n for n in parsed.body if isinstance(n, ast.ClassDef)
               and n.name == 'ExpandedLauncherView')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                  and n.name == name)
    code = compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])),
                   str(VIEW), 'exec')
    ns = dict(env)
    exec(code, ns)
    return ns[name]


class QWidget:
    def __init__(self, window):
        self._window = window
    def window(self):
        return self._window


class QDialog(QWidget):
    pass


class QMenu(QWidget):
    pass


class Event:
    def __init__(self, kind, key, *, vk=0, modifiers=0, repeat=False):
        self.kind, self.k, self.vk = kind, key, vk
        self.mods, self.repeat = modifiers, repeat
        self.accepted = False
    def type(self): return self.kind
    def key(self): return self.k
    def modifiers(self): return self.mods
    def nativeVirtualKey(self): return self.vk
    def isAutoRepeat(self): return self.repeat
    def accept(self): self.accepted = True


def make_bridge():
    from sys import path
    path.insert(0, str(ROOT / 'src'))
    from finger_zero_keys import finger_zero_action
    sent = []
    toggles = []
    qt = NS(Key=NS(Key_Return=1001, Key_Tab=1002, Key_Backtab=1003, Key_Escape=1004, Key_Home=1005, Key_End=1006), KeyboardModifier=NS(NoModifier=0, ShiftModifier=0x02000000))
    qevent = NS(Type=NS(KeyPress=10, KeyRelease=11))
    fake_app = NS(sendEvent=lambda target, event: sent.append((target, event)),focusWidget=lambda:None,activePopupWidget=lambda:None)
    bridge = extract('_finger_zero_keyboard', {
        'QEvent': qevent, 'Qt': qt, 'QApplication': fake_app,
        'QWidget': QWidget, 'QDialog': QDialog, 'QMenu': QMenu,
        'finger_zero_action': finger_zero_action,
        'QKeyEvent': lambda kind, key, mods: NS(kind=kind, key=key, mods=mods),
    })
    owner = NS(_launch_owns_keyboard_source=lambda obj: True,
               _finger_zero_is_text_entry=lambda obj: False,
               launcher=NS(toggle_slash_exp_shortcut=lambda: toggles.append('slash')))
    return bridge, owner, sent, toggles, qt, qevent


def test_numpad_zero_reuses_enter_routing_once():
    fn, owner, sent, toggles, qt, types = make_bridge()
    view = QMenu(QWidget(None))
    event = Event(types.Type.KeyPress, 0x30, vk=0x60)
    assert fn(owner, view, event) and event.accepted
    assert len(sent) == 1 and sent[0][0] is view
    assert sent[0][1].key == qt.Key.Key_Return
    assert not toggles
    release = Event(types.Type.KeyRelease, 0x30, vk=0x60)
    assert fn(owner, view, release) and release.accepted
    assert len(sent) == 1, 'Key release cannot execute a second time'
    repeat = Event(types.Type.KeyPress, 0x30, vk=0x60, repeat=True)
    assert fn(owner, view, repeat) and len(sent) == 1


def test_zero_remains_numeric_outside_menus():
    fn, owner, sent, _, _, types = make_bridge()
    for widget in (QWidget(QDialog(None)), QWidget(QWidget(None))):
        event=Event(types.Type.KeyPress,0x30,vk=0x60)
        assert not fn(owner,widget,event) and not event.accepted
    assert not sent


def test_one_keeps_digit_in_dialog_and_files_focus_ring():
    fn, owner, sent, _, _, types = make_bridge()
    editor = QWidget(QDialog(None))
    owner._workspace_mode = 'files'
    owner._files_keyboard_focus_area = lambda obj: 'main_search'
    for key, vk in ((0x31, 0x61), (0x01000011, 0x23), (0x31, 0x31)):
        assert fn(owner, editor, Event(types.Type.KeyPress, key, vk=vk)) is False
    assert sent == []


def test_ctrl_arrows_native_keys_in_dialog_and_files():
    fn, owner, sent, _, qt, types = make_bridge()
    owner._finger_zero_is_text_entry = lambda obj: True
    for widget in (QWidget(QDialog(None)), QWidget(QWidget(None))):
        for key, expected, mods in ((0x01000014, qt.Key.Key_Tab, 0),
                                    (0x01000012, qt.Key.Key_Escape, 0),
                                    (0x01000013, qt.Key.Key_Home, 0),
                                    (0x01000015, qt.Key.Key_End, 0)):
            press = Event(types.Type.KeyPress, key, modifiers=0x04000000)
            assert fn(owner, widget, press) and press.accepted
            assert sent[-1][0] is widget
            assert sent[-1][1].key == expected
            assert sent[-1][1].mods == mods
            before = len(sent)
            release = Event(types.Type.KeyRelease, key, modifiers=0x04000000)
            repeat = Event(types.Type.KeyPress, key, modifiers=0x04000000, repeat=True)
            assert fn(owner, widget, release)
            assert fn(owner, widget, repeat)
            assert len(sent) == before
    # Existing numeric 1 and other apps keep native keyboard behavior.
    owner._launch_owns_keyboard_source = lambda obj: False
    assert not fn(owner, QWidget(QDialog(None)),
                  Event(types.Type.KeyPress, 0x01000014, modifiers=0x04000000))

def test_zero_keeps_number_when_editor_is_focused():
    fn, owner, sent, _, _, types = make_bridge()
    owner._finger_zero_is_text_entry = lambda obj: True
    editor = QWidget(QDialog(None))
    assert fn(owner, editor, Event(types.Type.KeyPress, 0x30, vk=0x60)) is False
    assert sent == []


def test_menu_key_uses_slash_and_never_injects_right_click():
    fn, owner, sent, toggles, _, types = make_bridge()
    pane = QWidget(QWidget(None))
    assert fn(owner, pane, Event(types.Type.KeyPress, 0x01000055, vk=0x5D))
    assert toggles == ['slash']
    assert sent == []
    # Events outside Launcher-owned widgets are never modified.
    owner._launch_owns_keyboard_source = lambda obj: False
    assert fn(owner, pane, Event(types.Type.KeyPress, 0x01000055, vk=0x5D)) is False
    assert toggles == ['slash']


def test_physical_keys_and_other_modifiers_remain_native():
    fn, owner, sent, _, _, types = make_bridge()
    widget = QWidget(QWidget(None))
    for key in (0x01000000, 0x01000010, 0x01000011, 0x01000001, 0x01000002):
        assert not fn(owner, widget, Event(types.Type.KeyPress, key))
    for key in (0x01000012, 0x01000013, 0x01000014, 0x01000015):
        assert not fn(owner, widget, Event(types.Type.KeyPress, key, modifiers=0x06000000))
    widget.ime_composing = True
    for key in (0x01000012, 0x01000013, 0x01000014, 0x01000015):
        assert not fn(owner, widget, Event(types.Type.KeyPress, key, modifiers=0x04000000))
    assert sent == []
