"""Thin Launch adapter; no Logos grammar, execution or list rendering here."""
from pathlib import Path
import importlib.util
import sys
import json
# The container is an external Python package. Ensure its stdlib dependencies
# are discoverable by PyInstaller even though the package is loaded at runtime.
import http.server
import sqlite3
import secrets
import threading
from threading import Event, Lock
import urllib.request
from runtime_paths import portable_runtime, resolve_node

PACKAGE = '_frb_logos_container'


def find_container(home, configured=None):
    home = Path(home).resolve()
    candidates = [home / 'Studio']
    if not portable_runtime(home):
        candidates += [home.parent / 'FRB_Studio', configured]
    for root in candidates:
        if root:
            path = Path(root).resolve() / 'container' / 'logos'
            if (path / '__init__.py').is_file() and (path / 'host.py').is_file():
                return path
    raise FileNotFoundError('FRB_Studio/container/logos が見つかりません。差分ZIPを配置してください。')


def load_container(path):
    path = Path(path).resolve()
    existing = sys.modules.get(PACKAGE)
    if existing is not None:
        if Path(existing.__file__).resolve().parent != path:
            raise RuntimeError('Logosの配置先が変わりました。Launchを再起動してください。')
        return importlib.import_module(PACKAGE + '.host')
    spec = importlib.util.spec_from_file_location(PACKAGE, path/'__init__.py', submodule_search_locations=[str(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    try:
        spec.loader.exec_module(module)
        return importlib.import_module(PACKAGE + '.host')
    except Exception:
        for key in list(sys.modules):
            if key == PACKAGE or key.startswith(PACKAGE + '.'):
                del sys.modules[key]
        raise


def open_host(home, state, configured=None, *, real=False, git_runner=None, document_path=None):
    home, state = Path(home), Path(state)
    container = find_container(home, configured)
    module = load_container(container)
    if document_path is not None:
        document_path = Path(document_path)
        if not document_path.is_absolute():
            document_path = container / "templates" / document_path
        document_path = document_path.resolve()
    if not real and git_runner is None:
        return module.ConsoleHost(home/'config', history_path=state/'UserConfig/logos_history.json', document_path=document_path)
    if git_runner is not None:
        def lazy_source(value, params):
            return qiita_source_for_launch(home, state)(value, params)
        return module.ConsoleHost(home/'config', lazy_source, '業務Console・更新は確認後', git_runner=git_runner, history_path=state/'UserConfig/logos_history.json', document_path=document_path, node=resolve_node(home, container.parents[1]) or False, sql_confirm=lambda intent: git_runner('sql_confirm',intent))
    return module.ConsoleHost(home/'config', qiita_source_for_launch(home,state), 'Qiita実データ・読み取り専用', history_path=state/'UserConfig/logos_history.json', document_path=document_path)


def qiita_source_for_launch(home, state):
    # Use the same CLI default credential selection as the existing blog publisher.
    from blog.clients import Qiita
    config = {}
    for candidate in (state/'UserConfig/blog_publish.json', home/'config/blog_publish.json', home/'defaults/blog_publish.json'):
        if candidate.is_file():
            config = json.loads(candidate.read_text(encoding='utf-8-sig'))
            break
    try:
        client = Qiita(config)
    except Exception:
        raise RuntimeError('Qiita CLIの既定認証情報を確認してください。') from None
    console = importlib.import_module(PACKAGE + '.run_console')
    return console.qiita_source(client.token)


def create_window(host, on_closed, settings=None, *, real=False, bridge=None):
    from PySide6.QtCore import QUrl, Qt, QByteArray
    from PySide6.QtWidgets import QMainWindow
    from PySide6.QtWebEngineCore import QWebEnginePage
    from frb_webview import create_profile, create_view

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main):
            return url.toString().startswith(host.url)

    key = "logos/geometry/" + ("work" if bridge is not None else "real" if real else "sample")

    class Window(QMainWindow):
        def closeEvent(self, event):
            if bridge is not None and not bridge.stop():
                event.ignore()
                return
            if settings is not None:
                settings.setValue(key, self.saveGeometry())
                settings.sync()
            self.view.stop()
            host.close()
            on_closed(self)
            if bridge is not None:
                bridge.owner=None
                bridge.deleteLater()
            super().closeEvent(event)

    window = Window()
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.setWindowTitle('FRB Logos Console')
    window.resize(1100, 780)
    if settings is not None:
        saved = settings.value(key)
        if isinstance(saved, QByteArray) and not saved.isEmpty():
            window.restoreGeometry(saved)
    window.profile = create_profile(window)
    window.view = create_view(window, profile=window.profile, page_factory=Page,
                              clipboard_origin=host.url)
    window.page = window.view.page()
    window.setCentralWidget(window.view)
    if bridge is not None: bridge.owner = window
    window.view.setUrl(QUrl(host.url))
    return window


def create_git_bridge(launcher, config):
    """HTTP worker requests native GUI authorization; never accepts browser approval."""
    from PySide6.QtCore import QObject, Signal, Qt
    from PySide6.QtWidgets import QMessageBox
    from processing_display import processing_display, MESSAGE
    from logos_git import prepare, run_batch, result, execute_confirmed, prepare_push, run_push_batch, execute_push_confirmed
    from script_execution import ScriptResult
    from log_manager import capture_run, write_raw
    from time import monotonic

    class Bridge(QObject):
        requested = Signal(object)

        def __init__(self):
            super().__init__(launcher)
            self.owner = None
            self.lock = Lock()
            self.busy = False
            self.closed = False
            self.requested.connect(self.execute, Qt.ConnectionType.QueuedConnection)

        def stop(self):
            with self.lock:
                if self.busy: return False
                self.closed = True
                return True

        def call(self, kind, intent):
            event = Event()
            job = {'kind': kind, 'intent': intent, 'done': event}
            with self.lock:
                if self.closed or self.busy: raise RuntimeError('Consoleが終了済み、または処理中です')
                self.busy = True
            self.requested.emit(job)
            event.wait()
            if 'error' in job: raise job['error']
            return job['result']

        def execute(self, job):
            locked = False
            try:
                controller = launcher.script_completion_controller()
                if controller._action_running or getattr(controller,'_forge_request_running',False):
                    raise RuntimeError('別の処理が実行中です')
                controller._action_running = locked = True
                intent = job['intent']
                if job['kind']=='sql_confirm':
                    detail = '\n'.join([str(intent['path']), intent['sql'], json.dumps(intent['parameters'],ensure_ascii=False), '更新対象: '+str(intent['count'])+'件'])
                    job['result'] = launcher.ask_remote_confirmation('SQL更新 — 実行確認', detail, owner=self.owner, warning=True, yes_text='更新', no_text='キャンセル') == QMessageBox.StandardButton.Yes
                    return
                display = processing_display()
                push = job['kind']=='ready_push'
                action = 'Git Push' if push else 'Git Commit'
                rows = display.run_background(lambda: (prepare_push if push else prepare)(config,intent['repositories']), MESSAGE, verb='Gitの対象を確認中', parent=self.owner)
                if job['kind']=='status':
                    job['result']=result([[r['name'], str(len(r['changes'])), '\n'.join(r['changes'])] for r in rows], '✓ 実行完了（読み取りのみ）','success')
                    job['result']['columns']=['リポジトリ','変更件数','変更候補']
                    return
                message=intent.get('message','')
                def confirm(dialog_sections):
                    return launcher.ask_remote_confirmation(action+' — 一括実行確認', '指定した全対象をまとめて'+('Push' if push else 'コミット')+'しますか？',sections=dialog_sections,owner=self.owner,warning=True,yes_text=action,no_text='キャンセル')==QMessageBox.StandardButton.Yes
                start=monotonic()
                def work(report):
                    with capture_run(controller.log_dir,retention_days=controller._retention_days()) as (path,stream):
                        write_raw(stream,(action+': '+message+'\n').encode('utf8'))
                        try: response=run_push_batch(config,rows,report) if push else run_batch(config,rows,message,report)
                        except Exception as exc:
                            response=result([[r['name'],'未実行',str(exc)] for r in rows],action+'一括処理失敗','error')
                        detail='\n'.join(' | '.join(r) for r in response['rows'])
                        write_raw(stream,detail.encode('utf8'))
                    return response, ScriptResult(Path(__file__),0 if response['outcome']=='success' else 1,monotonic()-start,path,message=response['completion'],detail=detail,source='FRB Logos')
                def execute():
                    response, completion=display.run_reported(work,verb=action,parent=self.owner,source='FRB Logos',modeless=False)
                    controller.notify(completion)
                    return response
                job['result']=execute_push_confirmed(rows,confirm=confirm,execute=execute) if push else execute_confirmed(rows,message,confirm=confirm,execute=execute)
            except Exception as exc:
                job['error']=exc
            finally:
                if locked: controller._action_running=False
                with self.lock: self.busy=False
                job['done'].set()
    return Bridge()
