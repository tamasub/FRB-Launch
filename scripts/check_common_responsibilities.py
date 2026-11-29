"""Reject new direct calls bypassing common runtime owners.

Known native GUI/interactive/bootstrapping calls are explicit legacy exceptions.
This is a regression guard, not a proof of semantic compliance.
"""
import ast
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def call_path(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return call_path(node.value) + '.' + node.attr
    return ''


def direct_calls(root):
    for path in sorted((root / 'src').rglob('*.py')):
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        aliases = {'subprocess'}
        direct = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                aliases.update(a.asname or a.name for a in node.names if a.name == 'subprocess')
            if isinstance(node, ast.ImportFrom) and node.module == 'subprocess':
                direct.update(a.asname or a.name for a in node.names if a.name in ('Popen','run','call','check_call','check_output'))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = call_path(node.func)
            method = func.rsplit('.', 1)[-1]
            kind = None
            if name != 'src/process_runner.py' and (func in direct or any(func == f'{a}.{m}' for a in aliases for m in ('Popen','run','call','check_call','check_output')) or func == 'QProcess'):
                kind = 'process'
            # Catch fallback forms such as (opener or subprocess.Popen)(...).
            if name != 'src/process_runner.py' and isinstance(node.func, ast.BoolOp) and any(call_path(x) in {a+'.Popen' for a in aliases} for x in node.func.values):
                kind = 'process'
            if name != 'src/list_sort_header.py' and method == 'setSortIndicator':
                kind = 'list sort indicator'
            if name != 'src/processing_display.py' and method in ('setOverrideCursor','restoreOverrideCursor'):
                kind = 'processing display'
            if name != 'src/script_completion_ui.py' and method in ('CompletionBalloon','CompletionStatusIcon'):
                kind = 'completion presenter'
            if name != 'src/log_manager.py':
                if method in ('RotatingFileHandler','FileHandler','TimedRotatingFileHandler','ManagedHandler'):
                    kind = 'log writer'
                if method in ('open','write_text','write_bytes','unlink','replace'):
                    if func == 'open':
                        target = ast.unparse(node.args[0]) if node.args else ''
                        modes = node.args[1:2]
                    else:
                        target = ast.unparse(node.func.value) if isinstance(node.func, ast.Attribute) else ''
                        modes = node.args[:1]
                    modes += [k.value for k in node.keywords if k.arg == 'mode']
                    writing = method != 'open' or any(isinstance(x, ast.Constant) and isinstance(x.value,str) and any(c in x.value for c in 'wax+') for x in modes)
                    if writing and ('.log' in target or '.jsonl' in target or target.lower() in ('log_path','logpath','log_file','logfile','trace_path')):
                        kind = 'log writer'
            if kind:
                yield (name, kind, ast.unparse(node)), node.lineno


# Existing interactive/native launch paths must preserve their distinct behavior.
# Exact call expressions/counts are frozen; new call sites require explicit review.
LEGACY = Counter({('src/app.py', 'process', "subprocess.Popen(['explorer.exe', target])"): 1,
 ('src/cloud_link_shell.py', 'process', "(opener or subprocess.Popen)(['explorer.exe', '/select,', str(path)])"): 1,
 ('src/commander/window.py', 'process', 'QProcess(self)'): 1,
 ('src/context_menu_actions.py', 'process', "subprocess.Popen(['explorer.exe', str(path)])"): 1,
 ('src/context_menu_actions.py', 'process', "subprocess.Popen(['powershell.exe', '-NoExit'], cwd=folder)"): 1,
 ('src/context_menu_actions.py', 'process', "subprocess.Popen(['powershell.exe', '-NoProfile', '-NoExit'], cwd=str(directory), creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))"): 1,
 ('src/context_menu_actions.py', 'process', "subprocess.Popen(['wt.exe', '-d', folder], cwd=folder)"): 1,
 ('src/defender_scan.py', 'process', "(opener or subprocess.Popen)(['powershell.exe', '-NoProfile', '-EncodedCommand', encoded], creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))"): 1,
 ('src/external_preview_route.py', 'process', '(popen or subprocess.Popen)(command, cwd=str(Path(command[0]).parent))'): 1,
 ('src/frb_update/bootstrap.py', 'process', 'subprocess.Popen(cmd, cwd=str(Path(binary).parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)'): 1,
 ('src/frb_updater_main.py', 'process', 'subprocess.Popen([str(binary)], cwd=str(root), close_fds=True)'): 1,
 ('src/frb_updater_main.py', 'process', 'subprocess.Popen([str(fallback)], cwd=str(root), close_fds=True)'): 1,
 ('src/make_launch_zip.py', 'process', "subprocess.run([sys.executable, str(root / 'scripts' / contract_script)], cwd=root, check=True)"): 1,
 ('src/option_settings_window.py', 'process', 'QProcess(self)'): 1,
 ('src/refresh_python_environment.py', 'process', "subprocess.run([str(executable), '-c', PROBE_CODE], capture_output=True, text=True, timeout=30, check=True)"): 1,
 ('src/refresh_python_environment.py', 'process', 'subprocess.run(command, cwd=ROOT, env=env, check=False)'): 1,
 ('src/studio_preview_panel.py', 'process', 'subprocess.Popen(command(executable, self._vscode_profile_dir, target.path, reuse=False), cwd=str(Path(executable).parent))'): 1,
 ('src/studio_preview_panel.py', 'process', 'subprocess.Popen(command(executable, self._vscode_profile_dir, target.path, reuse=True), cwd=str(Path(executable).parent))'): 1,
 ('src/studio_preview_panel.py', 'process', 'subprocess.Popen(command, cwd=working_directory)'): 1,
 ('src/studio_preview_panel.py', 'process', 'subprocess.Popen(external_start_command(target), cwd=str(Path(target.executable).parent))'): 3,
 ('src/studio_preview_panel.py', 'process', 'subprocess.Popen(external_start_command(target, active_group=group_trial), cwd=str(Path(target.executable).parent))'): 1,
 ('src/windows.py', 'process', 'subprocess.Popen([program, url])'): 1,
 ('src/windows.py', 'process', 'subprocess.Popen(args)'): 1,
 ('src/windows_open_with.py', 'process', 'subprocess.Popen([str(exe_path), str(file_path.resolve())], close_fds=True)'): 1})


def violations(root=ROOT):
    remaining = LEGACY.copy()
    problems = []
    for key, line in direct_calls(Path(root)):
        if remaining[key]:
            remaining[key] -= 1
        else:
            problems.append(f'{key[0]}:{line}: bypasses shared {key[1]} ({key[2]})')
    return problems


if __name__ == '__main__':
    problems = violations()
    if problems:
        print('\n'.join('FAIL: '+p for p in problems))
        raise SystemExit(1)
    print('PASS: common runtime responsibility boundary (documented legacy exceptions)')
