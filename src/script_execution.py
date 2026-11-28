"""Explicit script execution contract; no Qt or automatic notifications here."""
import base64
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import time
import uuid

from process_runner import run_internal_process, start_process

SCRIPT_SUFFIXES = frozenset(('.ps1', '.bat', '.cmd', '.py'))
SCRIPT_ACTIONS = frozenset(('run_in_powershell', 'run_with_completion'))


def supports_script(path):
    return Path(path).suffix.casefold() in SCRIPT_SUFFIXES


def checked_script(path):
    path = Path(path).resolve()
    if not supports_script(path):
        raise ValueError('実行対象は .ps1 / .bat / .cmd / .py です')
    if not path.is_file():
        raise FileNotFoundError('実行ファイルが見つかりません: ' + str(path))
    return path


def _literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def visible_command(path):
    path = checked_script(path)
    literal = _literal(path)
    if path.suffix.casefold() == '.ps1':
        invoke = '& powershell.exe -NoProfile -File ' + literal
    elif path.suffix.casefold() == '.py':
        invoke = '& py.exe -3 ' + literal
    else:
        # The selected path is PowerShell data, not interpolated source.
        invoke = '& ' + literal
    script = (f'Set-Location -LiteralPath {_literal(path.parent)}\n'
              '[Environment]::CurrentDirectory = (Get-Location).ProviderPath\n'
              f'{invoke}\nWrite-Host ("[終了コード] " + $LASTEXITCODE)\n')
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    return ['powershell.exe', '-NoProfile', '-NoLogo', '-NoExit', '-EncodedCommand', encoded]


def run_in_powershell(path):
    path = checked_script(path)
    program, *args = visible_command(path)
    return start_process(program, args, str(path.parent), show_console=True)


def hidden_command(path, env):
    """CMD's fixed command line expands the selected path once, inside quotes.

    /d disables AutoRun; /v:off disables delayed expansion. No CALL (which
    would expand percent signs again), no shell=True, no raw path interpolation.
    """
    path = checked_script(path)
    suffix = path.suffix.casefold()
    if suffix == '.ps1':
        return ['powershell.exe', '-NoProfile', '-NoLogo', '-NonInteractive', '-File', str(path)]
    if suffix == '.py':
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUNBUFFERED'] = '1'
        return ['py.exe', '-3', str(path)]
    env['FRB_COMPLETION_SCRIPT_PATH'] = str(path)
    # A raw Windows CreateProcess command line is required here: list2cmdline
    # uses C-runtime backslash escaping, which CMD does not interpret as quotes.
    return 'cmd.exe /d /v:off /s /c ""%FRB_COMPLETION_SCRIPT_PATH%""'


@dataclass(frozen=True)
class ScriptResult:
    path: Path
    returncode: int | None
    elapsed: float
    log_path: Path | None
    error: str = ''

    @property
    def success(self):
        return self.returncode == 0 and not self.error


def execute_script(path, log_dir):
    """Called off the GUI thread. Capture both streams in arrival order on disk."""
    path = Path(path).resolve()
    start = time.monotonic()
    log_path = None
    try:
        path = checked_script(path)
        env = os.environ.copy()
        command = hidden_command(path, env)
        directory = Path(log_dir)
        directory.mkdir(parents=True, exist_ok=True)
        candidate = directory / (time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex + '.log')
        with candidate.open('xb') as stream:
            log_path = candidate
            result = run_internal_process(command, cwd=str(path.parent), env=env,
                                          stdin=subprocess.DEVNULL, stdout=stream,
                                          stderr=subprocess.STDOUT)
        return ScriptResult(path, result.returncode, time.monotonic() - start, log_path)
    except Exception as exc:
        return ScriptResult(path, None, time.monotonic() - start, log_path,
                            f'{type(exc).__name__}: {exc}')


def read_log(result, limit=1024*1024):
    """Bound UI memory; the complete original byte stream remains on disk."""
    text = ''
    if result.log_path is not None:
        try:
            with result.log_path.open('rb') as stream:
                prefix = stream.read(4)
                size = stream.seek(0, 2)
                offset = max(0, size - limit)
                if prefix.startswith((b'\xff\xfe', b'\xfe\xff')):
                    offset -= offset % 2
                stream.seek(offset)
                data = stream.read()
            if prefix.startswith(b'\xff\xfe'):
                text = data.decode('utf-16-le', errors='replace').lstrip('\ufeff')
            elif prefix.startswith(b'\xfe\xff'):
                text = data.decode('utf-16-be', errors='replace').lstrip('\ufeff')
            else:
                for encoding in ('utf-8-sig', 'cp932'):
                    try:
                        text = data.decode(encoding)
                        break
                    except UnicodeDecodeError:
                        pass
                else:
                    text = data.decode('utf-8', errors='replace')
            if offset:
                text = '（末尾のみ表示。全出力はログファイルを参照）\n' + text
        except OSError as exc:
            text = f'ログ読み込み失敗: {exc}'
    if result.error:
        text += ('\n' if text else '') + '[起動・実行エラー] ' + result.error
    return text or '（出力なし）'
