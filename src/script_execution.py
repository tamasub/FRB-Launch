"""Explicit script execution contract; no Qt or automatic notifications here."""
import base64
from dataclasses import dataclass
import os
import json
from pathlib import Path
import subprocess
import time
from log_manager import capture_run, write_raw

from process_runner import run_internal_process, start_process, stream_internal_process

SCRIPT_SUFFIXES = frozenset(('.ps1', '.bat', '.cmd', '.py'))
ACTION_SUFFIXES = SCRIPT_SUFFIXES | frozenset(('.js', '.mjs', '.exe'))
SCRIPT_ACTIONS = frozenset(('run_in_powershell', 'run_with_completion'))


def supports_script(path):
    return Path(path).suffix.casefold() in SCRIPT_SUFFIXES


def checked_script(path, *, extended=False):
    path = Path(path).resolve()
    if path.suffix.casefold() not in (ACTION_SUFFIXES if extended else SCRIPT_SUFFIXES):
        raise ValueError('実行対象の拡張子が未対応です: ' + path.suffix)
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


def hidden_command(path, env, arguments=(), *, extended=False):
    """CMD's fixed command line expands the selected path once, inside quotes.

    /d disables AutoRun; /v:off disables delayed expansion. No CALL (which
    would expand percent signs again), no shell=True, no raw path interpolation.
    """
    path = checked_script(path, extended=extended)
    args = [str(arg) for arg in arguments]
    suffix = path.suffix.casefold()
    if suffix == '.ps1':
        return ['powershell.exe', '-NoProfile', '-NoLogo', '-NonInteractive', '-File', str(path), *args]
    if suffix == '.py':
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUNBUFFERED'] = '1'
        return ['py.exe', '-3', str(path), *args]
    if suffix in ('.js', '.mjs'):
        return ['node.exe', str(path), *args]
    if suffix == '.exe':
        return [str(path), *args]
    env['FRB_COMPLETION_SCRIPT_PATH'] = str(path)
    # CMD arguments must be literal values, not user-defined shell fragments.
    # Only paths/values without quotes, CR/LF/NUL are accepted at this boundary.
    tail = ''
    for index, value in enumerate(args):
        if any(char in value for char in ('"', '\r', '\n', '\x00')):
            raise ValueError('BAT/CMD 引数に使用できない文字があります')
        key = f'FRB_COMPLETION_ARG_{index}'
        env[key] = value
        tail += f' "%{key}%"'
    return 'cmd.exe /d /v:off /s /c ""%FRB_COMPLETION_SCRIPT_PATH%"' + tail + '"'


@dataclass(frozen=True)
class ScriptResult:
    path: Path
    returncode: int | None
    elapsed: float
    log_path: Path | None
    error: str = ''
    message: str = ''
    detail: str = ''
    source: str = 'FRB Launch'
    property_updates: dict | None = None

    @property
    def success(self):
        return self.returncode == 0 and not self.error


def execute_script(path, log_dir, *, arguments=(), result_path=None,
                   progress=None, source='FRB Launch', extended=False, retention_days=30):
    """Called off the GUI thread. Capture both streams in arrival order on disk."""
    path = Path(path).resolve()
    start = time.monotonic()
    log_path = None
    returncode = None
    try:
        path = checked_script(path, extended=extended)
        env = os.environ.copy()
        command = hidden_command(path, env, arguments, extended=extended)
        with capture_run(log_dir, retention_days=retention_days) as (candidate, stream):
            log_path = candidate
            if progress is None:
                result = run_internal_process(command, cwd=str(path.parent), env=env,
                                              stdin=subprocess.DEVNULL, stdout=stream,
                                              stderr=subprocess.STDOUT)
            else:
                def consume(line):
                    write_raw(stream, line)
                    event = parse_progress(line)
                    if event is not None:
                        progress(event)
                result = stream_internal_process(command, cwd=str(path.parent), env=env,
                                                 on_line=consume)
        returncode = result.returncode
        message = detail = ''
        property_updates = None
        if result_path is not None and Path(result_path).exists():
            with Path(result_path).open('rb') as fp:
                raw = fp.read(1024*1024 + 1)
            if len(raw) > 1024*1024:
                raise ValueError('Result JSON が大きすぎます')
            payload = json.loads(raw.decode('utf-8-sig'))
            if not isinstance(payload, dict):
                raise ValueError('Result JSON はオブジェクトである必要があります')
            for key in ('message', 'detail'):
                if not isinstance(payload.get(key, ''), str):
                    raise ValueError('Result JSON の message / detail は文字列です')
            message, detail = payload.get('message', ''), payload.get('detail', '')
            property_updates = payload.get('property_updates')
            if property_updates is not None:
                import re
                if not isinstance(property_updates,dict) or any(not re.fullmatch(r'[\w-]+',k,re.ASCII) or k in ('__proto__','constructor','prototype') or not isinstance(v,str) for k,v in property_updates.items()):
                    raise ValueError('Result JSON の property_updates は文字列プロパティの辞書です')
        return ScriptResult(path, result.returncode, time.monotonic() - start, log_path,
                            message=message, detail=detail, source=source, property_updates=property_updates)
    except Exception as exc:
        return ScriptResult(path, returncode, time.monotonic() - start, log_path,
                            f'{type(exc).__name__}: {exc}', source=source)


def parse_progress(line):
    """Only explicitly tagged UTF-8 JSON lines are control messages."""
    if not line.startswith(b'FRB_PROGRESS ') or len(line) > 65536:
        return None
    try:
        event = json.loads(line[len(b'FRB_PROGRESS '):].decode('utf-8'))
        if not isinstance(event, dict) or event.get('type') not in ('MESSAGE', 'PROGRESS'):
            return None
        if not isinstance(event.get('message'), str):
            return None
        if event['type'] == 'PROGRESS':
            current, total = event.get('current'), event.get('total')
            if type(current) is not int or type(total) is not int or not 0 <= current <= total <= 2147483647 or total == 0:
                return None
        return event
    except (ValueError, UnicodeError):
        return None


def execute_action(path, log_dir, input_path, result_path, *, progress=None, source='FRB Forge', retention_days=30):
    """Trusted host calls this with unique, pre-created input and absent output.

    This is NOT an authorization boundary for arbitrary JSON-supplied paths.
    The caller must authorize the script and supply a private run directory.
    """
    input_path, result_path = Path(input_path).resolve(), Path(result_path).resolve()
    if not input_path.is_file() or result_path.exists() or input_path == result_path:
        return ScriptResult(Path(path), None, 0, None, 'Input JSON / Result JSON のパスが不正です', source=source)
    return execute_script(path, log_dir, arguments=(input_path, result_path),
                          result_path=result_path, progress=progress, source=source,
                          extended=True, retention_days=retention_days)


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
