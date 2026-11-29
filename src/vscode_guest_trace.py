"""Best-effort VS Code guest lifecycle trace: no document paths or bodies."""
from log_manager import append_json
import os
from datetime import datetime, timezone
from pathlib import Path


def trace(event, **fields):
    try:
        folder = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'FRBLaunch'
        record = {'time': datetime.now(timezone.utc).isoformat(), 'event': event}
        record.update(fields)
        append_json(folder / 'vscode_guest_trace.jsonl', record, utc=True)
    except (OSError, ValueError, TypeError):
        pass
