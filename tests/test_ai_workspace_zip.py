"""Development handoff archive contract, without GUI or external runtimes."""
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
import make_launch_zip
from ai_workspace_zip import make_ai_zip, REQUIRED_LAUNCH, REQUIRED_STUDIO


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    launch = tmp_path / 'FRB_Launch'
    studio = tmp_path / 'FRB_Studio'
    def put(root, name, text='fixture'):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
        return p
    for root, required in [(launch, REQUIRED_LAUNCH), (studio, REQUIRED_STUDIO)]:
        for name in required:
            put(root, name)
    # The actual quality-gate implementations are tested independently;
    # this fixture checks that the packaging entry point invokes them.
    calls = []
    monkeypatch.setattr(make_launch_zip, 'check_source_contracts', calls.append)
    return launch, studio, put, calls


def test_default_scope_and_unchanged_source(workspace):
    launch, studio, put, calls = workspace
    kept = put(studio, 'components/table_editor/日本語.md', '表の仕様\n')
    put(studio, 'tools/option_settings/tests/keep.mjs')
    put(launch, 'UserConfig/private.json')
    put(launch, 'templates/forger/Qiita Article Template.json')
    put(launch, 'defaults/forger/obsolete.json')
    put(launch, 'tools/FRB_Window_Inspector/reports/report.json')
    put(launch, 'src/__pycache__/a.pyc')
    put(launch, 'src/.env')
    put(launch, 'assets/_bk/backup.png')
    put(launch, 'src/file_index.db-wal')
    put(studio, 'data/json/01_main/private.json')
    put(studio, 'data/markdown/99_temp/report.md')
    put(studio, 'wwwroot/js/lib/mermaid/mermaid.min.js')
    put(studio, 'wwwroot/js/ui/other.js')
    put(studio, 'NativeShell/Program.cs')
    before = kept.read_bytes()
    target = make_ai_zip(launch)
    assert calls == [launch]
    assert target.parent == launch / 'app_zip'
    assert kept.read_bytes() == before
    with ZipFile(target) as z:
        names = set(z.namelist())
        assert z.testzip() is None
        assert 'FRB_Launch/templates/forger/Qiita Article Template.json' in names
        assert 'FRB_Launch/defaults/forger/obsolete.json' not in names
        assert {f'FRB_Launch/{p}' for p in REQUIRED_LAUNCH} <= names
        assert {f'FRB_Studio/{p}' for p in REQUIRED_STUDIO} <= names
        assert z.read('FRB_Studio/components/table_editor/日本語.md') == before
        for forbidden in ('UserConfig/', '/reports/', '__pycache__/', '/.env', '/_bk/', '.db-wal',
                          '/01_main/', '/99_temp/', '/mermaid/', '/other.js', '/NativeShell/'):
            assert not any(forbidden in n for n in names), forbidden
        manifest = json.loads(z.read('AI_WORKSPACE_MANIFEST.json'))
        assert manifest['profile'] == 'components'
        assert manifest['mermaid_included'] is False
        for app, values in manifest['projects'].items():
            assert values['files'] == len([n for n in names if n.startswith(app+'/')])


def test_expanded_scope_and_mermaid_are_independent(workspace):
    launch, studio, put, _ = workspace
    put(studio, 'NativeShell/Program.cs')
    put(studio, 'NativeShell/bin/Program.exe')
    put(studio, 'wwwroot/index.html')
    put(studio, 'wwwroot/data/json/private.json')
    put(studio, 'wwwroot/js/lib/mermaid/mermaid.min.js')
    put(studio, 'data/json/01_main/private.json')
    first = make_ai_zip(launch, studio_ui=True)
    second = make_ai_zip(launch, with_mermaid=True)
    assert first != second
    with ZipFile(first) as z:
        names = z.namelist()
        assert 'FRB_Studio/NativeShell/Program.cs' in names
        assert 'FRB_Studio/wwwroot/index.html' in names
        assert not any('/mermaid/' in n or '/bin/' in n or 'private.json' in n for n in names)
    with ZipFile(second) as z:
        names = z.namelist()
        assert 'FRB_Studio/wwwroot/js/lib/mermaid/mermaid.min.js' in names
        assert 'FRB_Studio/NativeShell/Program.cs' not in names


def test_missing_source_fails_without_artifact(workspace):
    launch, studio, _, calls = workspace
    (studio / REQUIRED_STUDIO[0]).unlink()
    with pytest.raises(FileNotFoundError, match='generic_editor/editor.js'):
        make_ai_zip(launch)
    assert not list(launch.glob('app_zip/*.zip'))
    assert not calls


def test_quality_gate_failure_leaves_no_zip(workspace, monkeypatch):
    launch, _, _, _ = workspace
    def reject(_):
        raise RuntimeError('contract violation')
    monkeypatch.setattr(make_launch_zip, 'check_source_contracts', reject)
    with pytest.raises(RuntimeError, match='contract violation'):
        make_ai_zip(launch)
    assert not list(launch.glob('app_zip/*.zip'))


def test_symlink_to_outside_not_included(workspace, tmp_path):
    launch, studio, put, _ = workspace
    outside = put(tmp_path, 'external/private.txt')
    try:
        (studio/'components/external').symlink_to(outside.parent, target_is_directory=True)
        (launch/'src/private.txt').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('symlink creation not available')
    with ZipFile(make_ai_zip(launch)) as z:
        assert not any('private.txt' in n for n in z.namelist())


def test_original_zip_still_works(tmp_path):
    root = tmp_path / 'launch'
    (root/'src').mkdir(parents=True)
    (root/'src/sample.py').write_text('pass', encoding='utf-8')
    with ZipFile(make_launch_zip.make_zip(root)) as z:
        assert z.namelist() == ['src/sample.py']
