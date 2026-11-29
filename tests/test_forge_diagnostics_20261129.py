import json
from pathlib import Path
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock
import sys
import log_manager
import processing_display as pd


def test_runtime_trace_uses_managed_json_log(tmp_path, monkeypatch):
    path = tmp_path / 'forge.log'
    writer = Mock(wraps=log_manager.append_json)
    monkeypatch.setattr(log_manager, 'append_json', writer)
    trace = log_manager.runtime_trace(path)
    trace('execution.start', show_progress=True)
    trace('progress.report', mode='MESSAGE')
    rows = [json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
    assert [r['event'] for r in rows] == ['execution.start', 'progress.report']
    assert all(r['time'] for r in rows)
    assert writer.call_count == 2
    writer.side_effect = OSError('read only')
    trace('execution.end')  # diagnostic failure cannot interrupt execution


def test_shared_progress_traces_lifecycle(tmp_path, monkeypatch):
    class Timer:
        def __init__(self): self.timeout = NS(connect=lambda fn: None)
        def setInterval(self, ms): pass
        def start(self): pass
        def stop(self): pass
    qt = ModuleType('PySide6.QtCore'); qt.QTimer = Timer
    monkeypatch.setitem(sys.modules, 'PySide6.QtCore', qt)
    dialog = Mock()
    dialog.geometry.return_value = NS(x=lambda:100, y=lambda:200, width=lambda:350, height=lambda:80)
    dialog.isVisible.return_value = True
    manager = pd.ProcessingDisplay(Mock(), 'wait', 'exclude', lambda *a, **kw:dialog)
    monkeypatch.setattr(pd, '_run_qt_background', lambda fn:fn())
    monkeypatch.setattr(pd, '_finish_modeless_visibility', lambda t:None)
    trace = log_manager.runtime_trace(tmp_path / 'forge.log')
    def work(report):
        report({'type':'MESSAGE','message':'非記録の入力内容'})
        return 'done'
    assert manager.run_reported(work, modeless=True, trace=trace) == 'done'
    raw = (tmp_path / 'forge.log').read_text(encoding='utf8')
    events = [json.loads(line)['event'] for line in raw.splitlines()]
    assert events == ['progress.create','progress.configured','progress.show.returned','progress.worker.start','progress.worker.end','progress.report','progress.closed']
    assert '非記録の入力内容' not in raw
    assert 'progress.paint' not in events  # a Mock is not a paint event
