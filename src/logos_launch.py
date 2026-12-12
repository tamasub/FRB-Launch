"""Thin Launch adapter; no Logos grammar, execution or list rendering here."""
from pathlib import Path
import importlib.util
import sys
import json
# The container is an external Python package. Ensure its stdlib dependencies
# are discoverable by PyInstaller even though the package is loaded at runtime.
import http.server
import secrets
import threading
import urllib.request
from runtime_paths import portable_runtime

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


def open_host(home, state, configured=None, *, real=False):
    home, state = Path(home), Path(state)
    module = load_container(find_container(home, configured))
    if not real:
        return module.ConsoleHost(home/'config')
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
    return module.ConsoleHost(home/'config', console.qiita_source(client.token), 'Qiita実データ・読み取り専用')


def create_window(host, on_closed, settings=None, *, real=False):
    from PySide6.QtCore import QUrl, Qt, QByteArray
    from PySide6.QtWidgets import QMainWindow
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PySide6.QtWebEngineWidgets import QWebEngineView

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main):
            return url.toString().startswith(host.url)

    key = "logos/geometry/" + ("real" if real else "sample")

    class Window(QMainWindow):
        def closeEvent(self, event):
            if settings is not None:
                settings.setValue(key, self.saveGeometry())
                settings.sync()
            self.view.stop()
            host.close()
            on_closed(self)
            super().closeEvent(event)

    window = Window()
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.setWindowTitle('FRB Logos Console')
    window.resize(1100, 780)
    if settings is not None:
        saved = settings.value(key)
        if isinstance(saved, QByteArray) and not saved.isEmpty():
            window.restoreGeometry(saved)
    window.view = QWebEngineView(window)
    window.profile = QWebEngineProfile(window)
    window.page = Page(window.profile, window.view)
    window.view.setPage(window.page)
    window.setCentralWidget(window.view)
    window.view.setUrl(QUrl(host.url))
    return window
