"""Document close must use the existing Launch/Remote confirmation, not a native modal."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

ROOT = Path(__file__).resolve().parents[1]


def method(file, name, env):
    tree = ast.parse((ROOT / 'src' / file).read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    env['json'] = json
    exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), env)
    return env[name]


@pytest.mark.parametrize('state,answer,confirm,closed', [
    ({'dirty': False}, 2, False, True),
    ({'dirty': True}, 2, True, False),
    ({'dirty': True}, 1, True, True),
    ('{"dirty":false,"saving":false}', 2, False, True),
    ('{"dirty":true,"saving":false}', 2, True, False),
    ('{"dirty":false,"saving":true}', 2, False, False),
    ('invalid JSON', 2, True, False),
    ({}, 2, True, False),
    (None, 2, True, False),
    (None, 1, True, True),
    ({'saving': True, 'dirty': True}, 1, False, False),
])
def test_close_confirmation(state, answer, confirm, closed):
    close = method('option_settings_window.py', '_confirm_document_close',
                   {'QMessageBox': NS(StandardButton=NS(Yes=1, No=2))})
    widget = NS(_close_pending=True, _close_approved=False, isVisible=lambda: True,
                close=Mock(), label=NS(setText=Mock()))
    def ask(*args, **kwargs):
        assert widget._close_pending is True
        assert kwargs == {'owner': widget, 'warning': True}
        return answer
    widget.dialog_owner = lambda: widget
    widget._confirm_close = Mock(side_effect=ask)
    close(widget, state)
    assert widget._confirm_close.call_count == int(confirm)
    assert widget.close.call_count == int(closed)
    assert widget._close_approved is closed
    assert widget._close_pending is False


def test_confirmation_failure_keeps_document_open():
    close = method('option_settings_window.py', '_confirm_document_close',
                   {'QMessageBox': NS(StandardButton=NS(Yes=1))})
    widget = NS(_close_pending=True, _close_approved=False, isVisible=lambda: True,
                close=Mock(), label=NS(setText=Mock()),
                _confirm_close=Mock(side_effect=RuntimeError('failed')))
    widget.dialog_owner = lambda: widget
    close(widget, {'dirty': True})
    widget.close.assert_not_called()
    assert widget._close_pending is False and widget._close_approved is False
    widget.label.setText.assert_called_once()


def test_document_window_receives_existing_launcher_confirmation():
    tree = ast.parse((ROOT / 'src/app.py').read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'open_generic_document')
    call = next(n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'OptionSettingsWindow')
    assert ast.unparse(next(k.value for k in call.keywords if k.arg == 'confirm_close')) == 'self.ask_remote_confirmation'


def test_close_stores_layout_separately(tmp_path):
    heights=method('option_settings_window.py','_valid_editor_heights',{})
    store=method('option_settings_window.py','_store_editor_heights',{})
    close=method('option_settings_window.py','_confirm_document_close',{'QMessageBox':NS(StandardButton=NS(Yes=1))})
    document=tmp_path/'doc.json';document.write_bytes(b'{"keep":true}')
    widget=NS(_layout_path=tmp_path/'UserConfig'/'forger_layout'/'doc.json',_editor_heights={},_forge_trace=None,
              _valid_editor_heights=heights,_close_pending=True,_close_approved=False,close=Mock(),
              label=NS(setText=Mock()),_confirm_close=Mock())
    widget._store_editor_heights=lambda value:store(widget,value)
    close(widget,json.dumps({'dirty':False,'saving':False,'editorHeights':{'body':587,'note':300,'bad':True,'negative':-1,'str':'500'}}))
    assert json.loads(widget._layout_path.read_text())=={'body':587,'note':300}
    assert document.read_bytes()==b'{"keep":true}'
    widget.close.assert_called_once();widget._confirm_close.assert_not_called()
    assert heights(json.loads(widget._layout_path.read_text()))==widget._editor_heights
