"""Single owner of Launch log persistence and retention.

Human-readable logs and JSONL keep their existing formats; child stdout is
intentionally byte-preserving. Callers choose the destination and policy,
not the write/rotate/delete implementation. Locking is process-local.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import threading
import time
import uuid
import warnings

_LOCK = threading.RLock()
_SESSION_LOGS = set()
_RUN_NAME = re.compile(r'\d{8}_\d{6}_[0-9a-f]{32}\.log\Z')


class ManagedHandler(RotatingFileHandler):
    def emit(self, record):
        with _LOCK:
            super().emit(record)


def rotating_handler(path, *, maxBytes=1024*1024, backupCount=3, encoding='utf-8'):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return ManagedHandler(path, maxBytes=maxBytes, backupCount=backupCount,
                          encoding=encoding, delay=True)


def _rotate_old(path, max_bytes):
    if path.exists() and path.stat().st_size >= max_bytes:
        path.replace(path.with_name(path.name + '.old'))


def append_text(path, message, *, max_bytes=1024*1024, timestamp=True,
                iso=False):
    """UTF-8 append; keep one .old rotation. Return False on I/O failure."""
    path = Path(path)
    try:
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                _rotate_old(path, max_bytes)
            except OSError as exc:
                warnings.warn(f'Log rotation failed: {exc}', RuntimeWarning)
            prefix = ((datetime.now().astimezone().isoformat(timespec='milliseconds')
                       if iso else datetime.now().strftime('%Y-%m-%d %H:%M:%S')) + ' '
                      if timestamp else '')
            with path.open('a', encoding='utf-8') as stream:
                stream.write(prefix + str(message) + '\n')
        return True
    except OSError:
        return False


def json_record(fields, *, utc=False, compact=False):
    data = dict(fields)
    data.setdefault('time', datetime.now(timezone.utc if utc else None).astimezone(
        timezone.utc if utc else None).isoformat(timespec='milliseconds'))
    return json.dumps(data, ensure_ascii=False, default=str,
                      separators=(',', ':') if compact else None)


def append_json(path, fields, *, max_bytes=1024*1024, utc=False, compact=False):
    return append_text(path, json_record(fields, utc=utc, compact=compact),
                       max_bytes=max_bytes, timestamp=False)


def runtime_trace(path):
    """Return a diagnostic event sink using the same managed log writer.

    Callers supply metadata only; never pass input snapshots or credentials.
    A failed diagnostic write must not prevent the business operation.
    """
    def record(event, **fields):
        try:
            if not append_json(path, {'event': event, **fields}, compact=True):
                warnings.warn('Runtime diagnostic log write failed', RuntimeWarning)
        except Exception:
            # Diagnostics are best effort, including under warnings-as-errors.
            pass
    return record


def open_raw_append(path):
    """Process output is not re-encoded. Caller owns the returned handle."""
    path = Path(path)
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.open('ab')


def write_raw(stream, data):
    """Preserve captured stdout/stderr bytes without recoding."""
    stream.write(data)
    stream.flush()


def prune_matching(folder, pattern, *, keep=0, min_age=0, now=None, protected=()):
    """Delete only exact matching regular files; no recursive deletion."""
    folder = Path(folder)
    now = time.time() if now is None else now
    if not folder.is_dir() or folder.is_symlink():
        return 0
    with _LOCK:
        candidates = []
        protected = {Path(path).resolve() for path in protected} | _SESSION_LOGS
        for path in folder.iterdir():
            if not pattern.fullmatch(path.name) or path.is_symlink() or not path.is_file():
                continue
            try:
                candidates.append((path.stat().st_mtime, path))
            except OSError:
                continue
        candidates.sort(key=lambda item: (item[0], item[1].name), reverse=True)
        removed = 0
        for mtime, path in candidates[keep:]:
            if path.resolve() in protected or (min_age is not None and now-mtime < min_age):
                continue
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
        return removed


@contextmanager
def capture_run(folder, *, retention_days=30):
    """Create a unique raw log; retain current-session results for their viewers.

    Only older generated run logs are removed. No user-selected file is pruned.
    Windows refuses deletion of open files under ordinary subprocess sharing.
    """
    folder = Path(folder)
    with _LOCK:
        folder.mkdir(parents=True, exist_ok=True)
        if retention_days is not None:
            try:
                prune_matching(folder, _RUN_NAME, min_age=retention_days*86400)
            except OSError as exc:
                warnings.warn(f'Log retention failed: {exc}', RuntimeWarning)
        path = folder / (time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex+'.log')
        stream = path.open('xb')
        _SESSION_LOGS.add(path.resolve())
    try:
        yield path, stream
    finally:
        stream.close()
