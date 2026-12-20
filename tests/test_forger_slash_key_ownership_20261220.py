"""Check native shortcut arbitration independently of Chromium/Windows."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS

import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src' / 'option_settings_window.py'
TYPE = NS(ShortcutOverride=1, KeyPress=2, KeyRelease=3, MouseButtonPress=4,
          MouseButtonDblClick=5, MouseMove=6, MouseButtonRelease=7)
QT = NS(Key=NS(Key_Slash=47), KeyboardModifier=NS(NoModifier=0, ShiftModifier=1))


class Widget:
    def __init__(self, parent=None):
        self._parent = parent

    def parent(self):
        return self._parent


class Base:
    def eventFilter(self, *_):
        return False


def host():
    # Run the actual application-level event filter, not a policy replica.
    cls = next(n for n in ast.parse(SOURCE.read_text('utf-8')).body
               if isinstance(n, ast.ClassDef) and n.name == 'OptionSettingsWindow')
    cls = ast.ClassDef(name='Host', bases=[ast.Name(id='Base', ctx=ast.Load())],
                       keywords=[], decorator_list=[], body=[next(n for n in cls.body
                       if isinstance(n, ast.FunctionDef) and n.name == 'eventFilter')])
    env = dict(Base=Base, QEvent=NS(Type=TYPE), Qt=QT)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])),
                 str(SOURCE), 'exec'), env)
    obj = env['Host']()
    obj.view = Widget()
    obj._airgrid_windows = [Widget()]
    return obj


def event(kind=TYPE.ShortcutOverride, text='/', key=47, modifiers=0):
    result = NS(type=lambda: kind, text=lambda: text, key=lambda: key,
                modifiers=lambda: modifiers, accepted=False)
    result.accept = lambda: setattr(result, 'accepted', True)
    return result


class SlashOwnershipTests(unittest.TestCase):
    def test_web_view_claims_slash_before_launch_qshortcut(self):
        for target in ('view', 'chromium-child', 'airgrid-child', 'rebound-view'):
            for text, modifiers in (('/', 0), ('/', 1), ('', 0)):
                with self.subTest(target=target, text=text, modifiers=modifiers):
                    owner = host()
                    if target == 'view':
                        watched = owner.view
                    elif target == 'chromium-child':
                        watched = Widget(Widget(owner.view))
                    elif target == 'rebound-view':
                        owner.view = Widget()
                        watched = Widget(owner.view)
                    else:
                        watched = Widget(owner._airgrid_windows[0])
                    override = event(text=text, modifiers=modifiers)
                    self.assertTrue(owner.eventFilter(watched, override))
                    self.assertTrue(override.accepted)
                    for kind in (TYPE.KeyPress, TYPE.KeyRelease):
                        key_event = event(kind, text=text, modifiers=modifiers)
                        self.assertFalse(owner.eventFilter(watched, key_event))
                        self.assertFalse(key_event.accepted)

    def test_other_keys_are_not_claimed(self):
        for text, key, modifiers in (('/', 47, 2), ('?', 47, 1), ('a', 65, 0)):
            with self.subTest(text=text, key=key, modifiers=modifiers):
                owner = host()
                override = event(text=text, key=key, modifiers=modifiers)
                self.assertFalse(owner.eventFilter(Widget(owner.view), override))
                self.assertFalse(override.accepted)

    def test_native_launch_and_old_webview_keep_shortcut_routing(self):
        owner = host()
        old = owner.view
        owner.view = Widget()
        for target in (Widget(), Widget(old), Widget(host().view)):
            override = event()
            self.assertFalse(owner.eventFilter(target, override))
            self.assertFalse(override.accepted)


if __name__ == '__main__':
    unittest.main()
