"""Build a read-only, combined development-source archive (not a release/backup)."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import stat
from zipfile import ZipFile, ZIP_DEFLATED

# Select by responsibility, not by a blanket recursive copy of FRB_Apps.
LAUNCH_DIRS = ('src', 'scripts', 'tests', 'defs', 'defaults', 'templates', 'config', 'assets', 'FRB_Assets', 'examples', 'tools')
LAUNCH_ROOT_SUFFIXES = {'.py', '.ps1', '.bat', '.cmd', '.spec', '.ini', '.md', '.txt', '.png', '.ico'}
# One source scope: the former components and studio-ui profiles combined.
# Data and runtime files are deliberately not selected by a blanket root walk.
STUDIO_PATHS = (
    'components', 'container', 'defs', 'fielddefs', 'wwwroot', 'NativeShell',
    'tests', 'tools', 'SeleniumTaste', 'studio_overlays', 'playwright.config.ts',
    'cmd_compile_NativeShell.bat', 'cmd_make_FRBStudio_App_zip_v2.bat',
    'count_js_steps.py', 'cmd_file_size_list.py',
    'data/json/config',
    'data/json/00_rules/frb_foundation_rules_data_v0_1.json',
    'data/json/00_rules/frb_coding_constraints_data_v0_3.json',
    'data/json/00_rules/frb_constraint_spec_v0_6.json',
    'data/json/00_rules/frb_view_def_schema_v0_9.json',
    'data/json/00_rules/frb_viewdef_generation_rules_data_v0_1.json',
    'data/json/00_rules/frb_test_evidence_rules_data_v0_2.json',
    'data/json/00_rules/frb_diff_result_format_rules_data_v0_1.json',
)
MERMAID = 'wwwroot/js/lib/mermaid'
# Neither user settings nor generated reports belong in the AI handoff.
SKIP_DIRS = {'.git', '.venv', 'venv', '.venv_backup', '__pycache__', '.pytest_cache',
             '.mypy_cache', 'node_modules', 'build', 'dist', 'bin', 'obj', '_publish',
             'app_zip', 'backups', '_bk', '_archive', 'userconfig', 'effectiveoptions',
             'reports', 'logs', 'output', 'test-results', 'playwright-report', 'driver',
             '99_test_runtime', '.obsidian', 'runtime_logs'}
SKIP_SUFFIXES = {'.zip', '.7z', '.rar', '.pyc', '.pyo', '.log', '.exe', '.dll', '.pdb',
                 '.db', '.sqlite', '.sqlite3', '.db-wal', '.db-shm', '.db-journal', '.bak', '.tmp', '.dmp', '.pfx', '.pem', '.key'}
REQUIRED_LAUNCH = ('src/app.py', 'src/expanded_view.py', 'src/file_index.py',
                   'src/option_settings_window.py', 'src/make_launch_zip.py',
                   'scripts/check_dialog_contract.py', 'scripts/check_context_menu_contract.py',
                   'scripts/check_common_responsibilities.py', 'src/log_manager.py', 'src/processing_dialog.py',
                   'defs/launch/options/options_registry.json', 'config/forger_image_roots.json')
REQUIRED_STUDIO = ('components/generic_editor/editor.js', 'components/generic_editor/editor.css',
                   'components/generic_editor/field_contract.mjs', 'components/generic_editor/document_core.mjs',
                   'components/generic_editor/markdown_assets.mjs',
                   'components/markdown_editor/markdown_editor.js', 'components/markdown_editor/variable_resolver.js', 'components/table_editor/table_editor.js',
                   'components/data_source/read_snapshot.py',
                   'tools/option_settings/server.mjs', 'tools/option_settings/image_storage.mjs', 'tools/option_settings/json_browse.mjs', 'tools/option_settings/options_core.mjs',
                   'tools/option_settings/cli.mjs', 'tools/option_settings/web/index.html',
                   'tools/change_core/cli.mjs', 'wwwroot/js/runtime/tree_model.js',
                   'wwwroot/js/services/changeset/change_diff.js',
                   'wwwroot/js/services/changeset/change_gate.js',
                   'wwwroot/js/services/definition/runtime_field_definition_validation.js',
                   'wwwroot/js/responsibilities/smart_search_engine.js',
                   'wwwroot/js/ui/studio_smart_search_editor.js',
                   'wwwroot/js/components/common_named_asset_resolver/common_named_asset_resolver.js',
                   'wwwroot/js/components/common_named_asset_resolver/asset_sources.mjs',
                   'wwwroot/js/components/common_named_asset_resolver/asset_sources.json',
                   'wwwroot/js/components/choice_combo/choice_combo.js', 'wwwroot/js/components/choice_combo/choice_combo.css',
                   'wwwroot/js/ui/studio_smart_search_help.js',
                   'data/json/config/validation_type_registry_v0_1.json',
                   'defs/document/frb_document_view_def_v0_1.json',
                   'wwwroot/index.html', 'NativeShell/Program.cs', 'NativeShell/NativeShellForm.cs')


def _is_link(path: Path) -> bool:
    # Also skip Windows directory junctions, even on Python versions without isjunction.
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0)
                                    & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def _excluded(rel: Path, *, with_mermaid: bool) -> bool:
    parts = tuple(p.casefold() for p in rel.parts)
    if parts[:2] == ('defaults', 'forger'):
        return True  # obsolete document-template location
    if any(p in SKIP_DIRS or p.startswith(('.venv_backup_', '.venv_failed_')) for p in parts):
        return True
    if not with_mermaid and parts[:4] == ('wwwroot', 'js', 'lib', 'mermaid'):
        return True
    if parts[:2] == ('wwwroot', 'data'):
        return True
    name = rel.name.casefold()
    return (rel.suffix.casefold() in SKIP_SUFFIXES or name in {'.env', '.launch_home_ready', '.frb_launch_data_name_v1'}
            or name.startswith('.env.') or name.endswith(('-wal', '-shm', '-journal')))


def _collect(root: Path, paths, *, with_mermaid=False):
    files = {}
    def walk(rel):
        if _excluded(rel, with_mermaid=with_mermaid):
            return
        path = root / rel
        if not path.exists() or _is_link(path):
            return
        if path.is_dir():
            for child in sorted(path.iterdir(), key=lambda p: p.name.casefold()):
                walk(rel / child.name)
        elif path.is_file():
            files[rel.as_posix()] = path
    for name in paths:
        rel = Path(name)
        # Check every ancestor for explicit selections deep in the source tree.
        if any(_is_link(root / parent) for parent in reversed(rel.parents)
               if parent != Path('.') and (root / parent).exists()):
            continue
        walk(rel)
    return files


def _require(files, required, label):
    missing = sorted(set(required) - files.keys())
    if missing:
        raise FileNotFoundError(f'{label}: required source missing: ' + ', '.join(missing))


def make_ai_zip(launch_root, studio_root=None, *, studio_ui=False, with_mermaid=False):
    from make_launch_zip import check_source_contracts
    launch = Path(launch_root).resolve()
    studio = Path(studio_root or launch.parent / 'FRB_Studio').resolve()
    if launch == studio or launch in studio.parents or studio in launch.parents:
        raise ValueError('Launch and Studio must be separate source trees')
    # Use the existing quality gates; do not build a full source ZIP first.
    launch_paths = list(LAUNCH_DIRS) + [p.name for p in launch.iterdir()
        if p.is_file() and (p.suffix.casefold() in LAUNCH_ROOT_SUFFIXES or p.name == '.gitignore')]
    launch_files = _collect(launch, launch_paths)
    # studio_ui is accepted for existing callers; the unified scope is always used.
    studio_paths = STUDIO_PATHS
    studio_files = _collect(studio, studio_paths, with_mermaid=with_mermaid)
    _require(launch_files, REQUIRED_LAUNCH, 'FRB_Launch')
    _require(studio_files, REQUIRED_STUDIO, 'FRB_Studio')
    if with_mermaid:
        _require(studio_files, (MERMAID + '/mermaid.min.js',), 'Mermaid')
    check_source_contracts(launch)
    groups = {'FRB_Launch': launch_files, 'FRB_Studio': studio_files}
    manifest = {
        'purpose': 'AI development handoff (components + Studio UI source); not a full backup or deployable distribution',
        'profile': 'components',
        'created_at': datetime.now().astimezone().isoformat(timespec='seconds'),
        'quality_checks': ['check_dialog_contract.py: PASS', 'check_context_menu_contract.py: PASS', 'check_common_responsibilities.py: PASS'],
        'mermaid_included': with_mermaid,
        'selected_studio_paths': studio_paths,
        'excluded': ['UserConfig', 'runtime DB/logs', 'bulk Studio business data and Markdown', 'wwwroot/data',
                     'build artifacts/caches', 'Launch docs/reports',
                     *([] if with_mermaid else [MERMAID])],
        'projects': {name: {'files': len(files), 'source_bytes': sum(p.stat().st_size for p in files.values())}
                     for name, files in groups.items()},
        'notes': ['Selected source and fixtures may contain local paths or confidential text; review before sharing.',
                  'Omitted runtime dependencies and test fixtures must be supplied separately when needed.'],
    }
    out = launch / 'app_zip'
    out.mkdir(parents=True, exist_ok=True)
    if _is_link(out):
        raise ValueError('app_zip must not be a link or junction')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    target = out / f'FRB_Apps_AI_{manifest["profile"]}_{stamp}.zip'
    # Reserve the name exclusively. Close the stream before reopening for CRC checks.
    output = target.open('xb')
    try:
        with output, ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            for name, files in groups.items():
                for rel, path in sorted(files.items()):
                    archive.write(path, f'{name}/{rel}')
            archive.writestr('AI_WORKSPACE_MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
        with ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise OSError('ZIP integrity check failed')
    except BaseException:
        output.close()
        target.unlink(missing_ok=True)
        raise
    for name, info in manifest['projects'].items():
        print(f'{name}: {info["files"]} files, {info["source_bytes"]:,} source bytes')
    print(f'ZIP: {target.stat().st_size:,} bytes')
    return target
