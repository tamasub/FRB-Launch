"""Create a source/config backup in the app_zip directory (no build artifacts)."""
from datetime import datetime
from pathlib import Path
import os
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

EXCLUDED = {'.venv','.venv_backup', 'venv', '.git', '__pycache__', '.pytest_cache', 'build', 'dist', 'node_modules', 'backups', 'app_zip'}

def check_source_contracts(root):
    root = Path(root).resolve()
    # A new button dialog must never silently bypass the ぐりぐり selector.
    # Fail source-ZIP creation BEFORE writing the artifact if this contract breaks.
    if (root / 'src/app.py').is_file():  # Actual Launch source, not a config-only backup fixture.
        for contract_script in ('check_dialog_contract.py', 'check_context_menu_contract.py', 'check_common_responsibilities.py'):
            subprocess.run([sys.executable, str(root / 'scripts' / contract_script)],
                           cwd=root, check=True)

def make_zip(root):
    root = Path(root).resolve()
    check_source_contracts(root)
    output_dir = root / 'app_zip'
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / ('launch_app_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '.zip')
    # Exclusive creation avoids overwriting a backup made in the same second.
    with target.open('xb') as output:
        try:
            with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
                for directory, dirs, files in os.walk(root, followlinks=False):
                    def allowed(name):
                        path = Path(directory) / name
                        junction = getattr(os.path, 'isjunction', lambda p: False)
                        return (name.casefold() not in EXCLUDED
                                and not name.casefold().startswith((".venv_backup_", ".venv_failed_"))
                                and not path.is_symlink() and not junction(path))
                    dirs[:] = sorted(d for d in dirs if allowed(d))
                    for name in sorted(files):
                        path = Path(directory) / name
                        if name in {'.launch_home_ready', '.frb_launch_data_name_v1'}:
                            continue
                        if path.is_symlink() or path.suffix.lower() in {'.zip', '.pyc', '.pyo', '.log'}:
                            continue
                        archive.write(path, path.relative_to(root))
        except BaseException:
            output.close()
            target.unlink(missing_ok=True)
            raise
    return target

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ai', action='store_true', help='Combined Launch + Studio development source ZIP (including Studio UI)')
    parser.add_argument('--studio-root', type=Path, help='Override sibling FRB_Studio source root')
    parser.add_argument('--studio-ui', action='store_true', help=argparse.SUPPRESS)  # Legacy option; Studio UI is always included
    parser.add_argument('--with-mermaid', action='store_true', help='Include existing Mermaid library')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.ai:
        from ai_workspace_zip import make_ai_zip
        print(make_ai_zip(root, args.studio_root, studio_ui=args.studio_ui,
                          with_mermaid=args.with_mermaid))
    else:
        if args.studio_root or args.studio_ui or args.with_mermaid:
            parser.error('Studio options require --ai')
        print(make_zip(root))
