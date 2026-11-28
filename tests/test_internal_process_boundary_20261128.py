"""Internal synchronous CLI policy is a runtime boundary, not a feature fix."""
import ast
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import launch_option_runtime as options
import process_runner

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def windows_policy(monkeypatch):
    monkeypatch.setattr(process_runner, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    monkeypatch.setattr(subprocess, 'CREATE_NEW_CONSOLE', 0x10, raising=False)


def test_both_startup_composers_use_hidden_cli_and_preserve_json(tmp_path, monkeypatch, windows_policy):
    home, state = tmp_path / 'Launch', tmp_path / 'State'
    (home / 'config').mkdir(parents=True)
    user = state / 'UserConfig'
    user.mkdir(parents=True)
    original = '{"enabled":true}'
    for name in options.EXPOSED_DATA_FILES.values():
        (user / name).write_text(original, encoding='utf-8')
        (home / 'config' / name).write_text('{}', encoding='utf-8')
    monkeypatch.setattr(options, 'find_studio_root', lambda *a: tmp_path / 'Studio')
    monkeypatch.setattr(options, 'find_node', lambda *a: 'node.exe')
    reply = '{"description":"設定"}'
    run = Mock(return_value=subprocess.CompletedProcess([], 0, reply, ''))
    monkeypatch.setattr(subprocess, 'run', run)
    # Same two real adapter calls as Launcher.__init__.
    for id in ('file_index', 'webview'):
        path = options.effective_options_path(home, state, id)
        assert path == state / 'EffectiveOptions' / options.EXPOSED_DATA_FILES[id]
        assert json.loads(path.read_text(encoding='utf-8')) == json.loads(reply)
        assert (user / path.name).read_text(encoding='utf-8') == original
        assert (home / 'config' / path.name).read_text(encoding='utf-8') == '{}'
    assert run.call_count == 2
    for call, id in zip(run.call_args_list, ('file_index', 'webview')):
        assert call.args[0][0] == 'node.exe'
        assert call.args[0][2:4] == ['--id', id]
        assert call.kwargs == dict(capture_output=True, text=True, encoding='utf-8',
                                   timeout=15, creationflags=0x08000000)


def test_composer_error_not_replaced_by_success(tmp_path, monkeypatch, windows_policy):
    user = tmp_path / 'UserConfig'
    user.mkdir()
    (user / 'webview_settings.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(options, 'find_studio_root', lambda *a: tmp_path)
    monkeypatch.setattr(options, 'find_node', lambda *a: 'node.exe')
    monkeypatch.setattr(subprocess, 'run', Mock(return_value=subprocess.CompletedProcess([], 1, '', '失敗')))
    with pytest.raises(RuntimeError, match='失敗'):
        options.effective_options_path(tmp_path, tmp_path, 'webview')
    assert not (tmp_path / 'EffectiveOptions').exists()


def test_runtime_synchronous_cli_cannot_bypass_shared_boundary():
    # Build tools deliberately retain their developer-facing console output.
    allowed = {'process_runner.py', 'make_launch_zip.py', 'refresh_python_environment.py'}
    methods = {'run', 'call', 'check_call', 'check_output', 'getoutput', 'getstatusoutput'}
    offenders = []
    for path in (ROOT / 'src').rglob('*.py'):
        if path.relative_to(ROOT / 'src').as_posix() in allowed:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        aliases = {'subprocess'}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                aliases.update(x.asname or x.name for x in node.names if x.name == 'subprocess')
            if isinstance(node, ast.ImportFrom) and node.module == 'subprocess':
                if any(x.name in methods or x.name == '*' for x in node.names):
                    offenders.append(f'{path.name}:{node.lineno}: direct subprocess import')
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id in aliases and node.attr in methods):
                offenders.append(f'{path.name}:{node.lineno}: {node.attr}')
    assert not offenders, '\n'.join(offenders)
