"""Build a COMPLETE FRB Launch + Studio System ZIP (never a source-backup ZIP).

Requires prebuilt Windows runtime directories. Does not build binaries or use
user data. The generated ZIP has system/<path> and a release.json inventory.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from frb_update.contracts import safe_relative, sha256_file, version_tuple
from frb_update.updater_core import PACKAGE_SCHEMA, MAX_RELEASE_MANIFEST_SIZE
from ensure_qt_runtime_directories import ensure_qt_runtime_directories

BLOCKED_NAMES={'.git','.venv','.venv_backup','__pycache__','node_modules','build','app_zip','backups','updater','userdata','userconfig','.pytest_cache'}
BLOCKED_SUFFIXES={'.pyc','.pyo','.zip','.log','.bak'}
# PyInstaller --onedir stores its startup standard library (including
# encodings) in this archive. It is an executable runtime dependency, NOT a
# user-created .zip to exclude from the System release.
PYINSTALLER_BASE_LIBRARY = '_internal/base_library.zip'
LAUNCH_ENUM_SOURCE = 'data/json/config/launch_enums_v0_1.json'
# These machine-specific settings have an explicitly maintained distribution source.
RELEASE_DEFAULT_CONFIGS = {
    'git_commit_options.json': 'repositories',
    'file_index_options.json': 'index_folders',
}


def release_default_configs(launch_source):
    result = {}
    for name, private_list in RELEASE_DEFAULT_CONFIGS.items():
        path = launch_source / 'defaults' / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('配布用標準設定がありません（configへの代替は禁止）: ' + str(path))
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValueError('配布用標準設定が不正です: ' + str(path)) from exc
        if not isinstance(data, dict) or data.get(private_list) != []:
            raise ValueError('配布用標準設定の ' + private_list + ' は空配列が必要です: ' + str(path))
        result['defaults/' + name] = path
        result['config/' + name] = path
    return result


def verify_launch_vocabularies(files):
    # Only explicitly approved system vocabularies may be distributed.
    for name, path in files.items():
        if not name.startswith('defs/launch/') or not name.endswith('.json'):
            continue
        doc = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(doc, dict):
            continue
        for source in doc.get('valueVocabularySources', []):
            target = 'Studio/data/json/' + source
            if target not in files:
                raise ValueError('Launch ViewDef vocabulary missing from release: ' + target)
    target = 'Studio/' + LAUNCH_ENUM_SOURCE
    if target not in files:
        raise ValueError('Launch Enum JSON missing from release: ' + target)
    json.loads(files[target].read_text(encoding='utf-8-sig'))


def verify_pyinstaller_runtime(launch_dist: Path):
    runtime = launch_dist / PYINSTALLER_BASE_LIBRARY
    if not runtime.is_file():
        raise ValueError(
            'PyInstaller実行環境が不足しています: ' + str(runtime) + '\n'
            '_build_windows.bat でLaunchを再ビルドし、dist/FRBLaunch/_internal を確認してください'
        )
    try:
        with zipfile.ZipFile(runtime) as archive:
            # Python 3.10-3.15 PyInstaller archives include the encodings
            # module, required BEFORE the application can start.
            if 'encodings/__init__.pyc' not in archive.namelist():
                raise ValueError('encodings/__init__.pyc が見つかりません')
            damaged = archive.testzip()
            if damaged is not None:
                raise ValueError('破損エントリー: ' + damaged)
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ValueError('PyInstaller base_library.zipが不正です: ' + str(exc)) from exc


def selectable(path: Path, rel: str):
    if path.is_symlink() or any(p.casefold() in BLOCKED_NAMES for p in Path(rel).parts):return False
    if rel.lower().endswith(('.downloading','.tmp')):return False
    # Keep excluding arbitrary ZIPs; the one required Python runtime archive
    # is the sole exception, and is validated before package construction.
    if path.suffix.lower() in BLOCKED_SUFFIXES and rel.casefold() != PYINSTALLER_BASE_LIBRARY:
        return False
    if rel.casefold() in {'launch_home.json','config/frb_launch_data.json','state.ini','installed_release.json'}:return False
    # System-only distribution. Studio's wwwroot/data mirror contains user documents,
    # even though it sits below the public web asset tree.
    lower = rel.casefold()
    if lower.startswith('defaults/forger/'):
        return False  # document templates belong to templates/forger
    if lower.startswith(('studio/wwwroot/data/',
                         'studio/wwwroot/images/chat/',
                         'studio/tools/chatgpt-share-export-minimum/output/')):
        return False
    if lower.startswith('studio/tools/') and '/output/' in lower:
        return False
    return True

def collect_files(launch_dist: Path, studio_runtime: Path, launch_source: Path, *, node_exe=None, node_license=None):
    verify_pyinstaller_runtime(launch_dist)
    # Qt-for-Python checks these directories during import. Explicit marker
    # files survive both ZIP builders AND the file-only Update manifest.
    # Legacy mock builds without PySide6 remain valid test fixtures.
    ensure_qt_runtime_directories(launch_dist, create=False, require_qt=False)
    standard_configs = release_default_configs(launch_source)
    reserved = {key.casefold() for key in standard_configs}
    result={}
    for base,prefix in ((launch_dist,''),(studio_runtime,'Studio')):
        if not base.is_dir():raise ValueError(f'ビルド済みディレクトリがありません: {base}')
        for f in sorted(base.rglob('*')):
            if not f.is_file():continue
            rel=f.relative_to(base).as_posix()
            key=f'{prefix}/{rel}' if prefix else rel
            if prefix == 'Studio':
                # Studio has user-authored documents inside data/json/01_main,
                # data/markdown, etc. The updater must NEVER ship these as
                # system-managed payload, even when given a full source tree.
                approved = (rel.startswith(('NativeShell/_publish/', 'wwwroot/',
                                            'defs/', 'tools/', 'runtime/', 'components/'))
                            or rel.startswith('data/json/00_rules/')
                            or rel == LAUNCH_ENUM_SOURCE)
                if not approved or (rel.startswith('components/') and any(part in ('tests','examples','__pycache__') for part in Path(rel).parts)):
                    continue
            if key.casefold() not in reserved and selectable(f,key):result[key]=f
    for folder in ('defs','defaults','templates','scripts','config'):
        base=launch_source/folder
        if not base.is_dir():continue
        for f in sorted(base.rglob('*')):
            if not f.is_file():continue
            key=f.relative_to(launch_source).as_posix()
            if key.casefold() not in reserved and selectable(f,key):result[key]=f
    # External Action runtime is executed by the user's Python, not the frozen GUI.
    # Reuse the existing common modules, never duplicate their implementations.
    blog_root=launch_source/'src/blog'
    if blog_root.is_dir():
        for f in [*blog_root.glob('*.py'),blog_root/'requirements.txt',blog_root/'README.md',
                  *(launch_source/'src'/n for n in ('context_menu_actions.py','process_runner.py','log_manager.py','filesystem_visibility.py','forge_git_contract.py'))]:
            if not f.is_file():raise ValueError('ブログ実行資産が不足しています: '+str(f))
            key=f.relative_to(launch_source).as_posix()
            if selectable(f,key):result[key]=f
        # A distributed installation never inherits the developer's local repository/credentials paths.
        standard_blog=launch_source/'defaults/blog_publish.json'
        if not standard_blog.is_file():raise ValueError('ブログ標準設定がありません')
        result['config/blog_publish.json']=standard_blog
    result.update(standard_configs)
    # Include only README files at the Launch source root (case-insensitive),
    # e.g. README.md and README_Vector_v0.9.11.txt.  Both the portable and
    # updater ZIPs use this same inventory, so they receive identical docs.
    # Do not recurse into docs/ or include backup ZIP/log files.
    for f in sorted(launch_source.iterdir(), key=lambda p: p.name.casefold()):
        if not f.is_file() or not f.name.casefold().startswith('readme'):
            continue
        if selectable(f, f.name):
            result[f.name] = f
    # Node.js is a runtime dependency, not a reason to ship the same binary twice.
    # Prefer the copy already present under Studio or the Launch dist directory.
    node_target = ('runtime/node/node.exe' if 'runtime/node/node.exe' in result else
                   'Studio/runtime/node/node.exe' if 'Studio/runtime/node/node.exe' in result else None)
    if node_exe is not None:
        exe = Path(node_exe)
        if not exe.is_file(): raise ValueError('Node.exeが見つかりません: ' + str(exe))
        if node_target is None:
            node_target = 'runtime/node/node.exe'
            result[node_target] = exe
    if node_license is not None:
        license_file = Path(node_license)
        if not license_file.is_file(): raise ValueError('Node.js LICENSEが見つかりません: ' + str(license_file))
        if node_target:
            parent = node_target.rsplit('/', 1)[0]
            result.setdefault(parent + '/LICENSE', license_file)
    bat=launch_source/'backup_frb_launch_config_log.bat'
    if bat.is_file():result[bat.name]=bat
    for name in result:safe_relative(name)
    if PYINSTALLER_BASE_LIBRARY not in result:
        raise ValueError('配布物からPyInstaller実行環境が除外されました: ' + PYINSTALLER_BASE_LIBRARY)
    if 'FRBLaunch.exe' not in result:raise ValueError('ビルド済みFRBLaunch.exeが見つかりません')
    if 'Studio/NativeShell/_publish/FRBStudio.NativeShell.exe' not in result:
        raise ValueError('Studio/NativeShell/_publish/FRBStudio.NativeShell.exeが見つかりません')
    if 'Studio/tools/option_settings/cli.mjs' not in result:
        raise ValueError('Studioの合成CLI (tools/option_settings/cli.mjs) が不足しています')
    if 'Studio/tools/change_core/cli.mjs' not in result:
        raise ValueError('Studio Change Core (tools/change_core/cli.mjs) が不足しています')
    if 'runtime/node/node.exe' not in result and 'Studio/runtime/node/node.exe' not in result:
        raise ValueError('配布用Node.js実行環境(runtime/node/node.exe)が不足しています')
    verify_launch_vocabularies(result)
    return dict(sorted(result.items()))

def build(args):
    for value in (args.version,args.launch_version,args.studio_version):version_tuple(value)
    files=collect_files(args.launch_dist,args.studio_runtime,args.launch_source,
                        node_exe=getattr(args,'node_exe',None), node_license=getattr(args,'node_license',None))
    if args.archive_url:
        from frb_update.contracts import check_source
        check_source(args.archive_url)
        config=args.launch_source/'defs/update/update_sources.json'
        if not config.is_file():raise ValueError('更新元設定がありません: '+str(config))
        sources=json.loads(config.read_text('utf-8-sig'))
        for name in ('updater_feed_url','product_feed_url'):
            check_source(sources.get(name,''))
    manifest={'schema':PACKAGE_SCHEMA,'product':'FRBLaunchIntegrated',
              'version':args.version,'components':{'launch':args.launch_version,'studio':args.studio_version},
              'notes':args.notes or '',
              'files':{name:sha256_file(path) for name,path in files.items()}}
    output=args.output.resolve();output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():
        raise FileExistsError('既存の配布ZIPは上書きしません: ' + str(output))
    manifest_bytes=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    print(f'[MANIFEST] {len(files):,} files / release.json {len(manifest_bytes):,} bytes / limit {MAX_RELEASE_MANIFEST_SIZE:,} bytes', flush=True)
    if len(manifest_bytes) > MAX_RELEASE_MANIFEST_SIZE:
        raise ValueError(
            f'release.jsonが大きすぎます ({len(manifest_bytes):,} bytes / '
            f'上限 {MAX_RELEASE_MANIFEST_SIZE:,} bytes、{len(files):,} files)'
        )
    # ZIP is not exposed as a release until the archive and every SHA-256
    # have passed validation. On failure, remove only this temporary file.
    with tempfile.NamedTemporaryFile(prefix=output.name+'.', suffix='.building',
                                     dir=output.parent,delete=False) as temp:
        staged=Path(temp.name)
    try:
        with zipfile.ZipFile(staged,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
            archive.writestr('release.json',manifest_bytes)
            for name,path in files.items():archive.write(path,'system/'+name)
        from frb_update.updater_core import validate_zip
        validate_zip(staged,expected_version=args.version)
        if output.exists():
            raise FileExistsError('既存の配布ZIPは上書きしません: ' + str(output))
        staged.rename(output)
    finally:
        staged.unlink(missing_ok=True)
    print('ZIP:',output,'\nFiles:',len(files),'\nSHA256:',sha256_file(output))
    if args.archive_url:
        feed={'schema':'frb-product-feed-v1','product':'FRBLaunchIntegrated','version':args.version,
              'components':manifest['components'],'notes':manifest['notes'],'archive_url':args.archive_url,
              'size':output.stat().st_size,'sha256':sha256_file(output)}
        (output.parent/'product_feed.json').write_text(json.dumps(feed,ensure_ascii=False,indent=2)+'\n','utf-8')
        print('Feed:',output.parent/'product_feed.json')

def main():
    p=argparse.ArgumentParser()
    for x in ('launch-dist','studio-runtime','launch-source','output'):p.add_argument('--'+x,required=True,type=Path)
    for x in ('version','launch-version','studio-version'):p.add_argument('--'+x,required=True)
    p.add_argument('--node-exe',type=Path,default=None)
    p.add_argument('--node-license',type=Path,default=None)
    p.add_argument('--notes',default='')
    p.add_argument('--archive-url',default='')
    build(p.parse_args())
if __name__=='__main__':main()
