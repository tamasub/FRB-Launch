"""Test the canonical constructor/policy with Qt-shaped doubles, not real Qt."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from frb_webview import create_view, create_profile, configure_clipboard, trusted_loopback

SRC = Path(__file__).resolve().parents[1] / 'src'
ORIGIN = 'http://127.0.0.1:43210/private/token/'

@pytest.mark.parametrize('url,expected', [
    ('http://127.0.0.1:43210', True), ('http://127.0.0.1:43210/other', True),
    ('http://127.0.0.1:43211', False), ('https://127.0.0.1:43210', False),
    ('http://localhost:43210', False), ('http://127.0.0.1.evil:43210', False),
    ('http://evil@127.0.0.1:43210', False), ('file:///tmp/a', False),
    ('http://127.0.0.1:bad', False), (None, False)])
def test_exact_private_origin(url, expected):
    assert trusted_loopback(url, ORIGIN) is expected
    assert not trusted_loopback(url, None)

class Signal:
    def __init__(self): self.callbacks = []
    def connect(self, fn): self.callbacks.append(fn)
    def emit(self, *args):
        for fn in self.callbacks: fn(*args)

class Page:
    def __init__(self, profile, owner):
        self.profile, self.owner = profile, owner
        self.permissionRequested = Signal()

class View:
    def __init__(self, parent): self.parent, self.events = parent, []
    def setPage(self, page): self.events.append('page'); self._page = page
    def page(self): return self._page
    def setZoomFactor(self, zoom): self.events.append(('zoom', zoom))

@pytest.mark.parametrize('host', ['Logos', 'Treasure', 'Forger', 'AirGrid'])
def test_private_page_policy_and_reattach(host):
    owner, profile = object(), object()
    origin = [None]
    view = create_view(owner, profile=profile, page_factory=Page, view_factory=View,
                       clipboard_origin=lambda: origin[0], page_owner=owner,
                       attach=lambda v: v.events.append('attach'), zoom=0.9)
    page = view.page()
    assert view.events == ['attach', 'page', ('zoom', 0.9)]
    assert page.owner is owner and page.profile is profile
    def request(url, kind='ClipboardReadWrite'):
        p = NS(permissionType=lambda: NS(name=kind), origin=lambda: url, grant=Mock(), deny=Mock())
        page.permissionRequested.emit(p)
        return p.grant.call_count, p.deny.call_count
    assert request(ORIGIN) == (0, 1)
    origin[0] = ORIGIN
    assert request(ORIGIN) == (1, 0)
    assert request('http://127.0.0.1:43211') == (0, 1)
    assert request(ORIGIN, 'Geolocation') == (0, 1)
    replacement = create_view(object(), page=page, view_factory=View)
    assert replacement.page() is page and len(page.permissionRequested.callbacks) == 1
    assert request(ORIGIN) == (1, 0)

def test_legacy_permission():
    page = NS(featurePermissionRequested=Signal(), setFeaturePermission=Mock(),
              PermissionPolicy=NS(PermissionGrantedByUser='grant', PermissionDeniedByUser='deny'))
    configure_clipboard(page, ORIGIN)
    kind = NS(name='ClipboardReadWrite')
    page.featurePermissionRequested.emit(ORIGIN, kind)
    page.setFeaturePermission.assert_called_once_with(ORIGIN, kind, 'grant')
    page.featurePermissionRequested.emit('https://example.com', kind)
    page.setFeaturePermission.assert_called_with('https://example.com', kind, 'deny')
    page.featurePermissionRequested.emit(ORIGIN, NS(name='Geolocation'))
    assert page.setFeaturePermission.call_count == 2

def test_browser_has_no_automatic_permission_grant():
    view = create_view(object(), profile=object(), page_factory=Page, view_factory=View)
    assert not view.page().permissionRequested.callbacks
    with pytest.raises(ValueError): create_view(object(), page=view.page(), clipboard_origin=ORIGIN)
    with pytest.raises(ValueError): create_view(object())

def test_profile_modes(monkeypatch, tmp_path):
    class Profile:
        PersistentCookiesPolicy = NS(ForcePersistentCookies='persist')
        def __init__(self, *args): self.args=args; self.setPersistentStoragePath=Mock();self.setCachePath=Mock();self.setPersistentCookiesPolicy=Mock()
    monkeypatch.setitem(sys.modules, 'PySide6.QtWebEngineCore', NS(QWebEngineProfile=Profile))
    parent = object()
    private = create_profile(parent)
    assert private.args == (parent,)
    private.setPersistentStoragePath.assert_not_called()
    named = create_profile(parent, name='FRBLaunchWeb', root=tmp_path)
    assert named.args == ('FRBLaunchWeb', parent)
    named.setPersistentStoragePath.assert_called_once_with(str(tmp_path/'data'))
    named.setCachePath.assert_called_once_with(str(tmp_path/'cache'))
    named.setPersistentCookiesPolicy.assert_called_once_with('persist')
    with pytest.raises(ValueError): create_profile(parent, name='missing root')

def test_all_host_constructors_use_canonical_entry():
    for name in ['logos_launch.py','option_settings_window.py','forger_workspace.py','launch_web_view.py']:
        text = (SRC/name).read_text(encoding='utf8')
        tree = ast.parse(text)
        calls = [n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
        assert 'create_view' in calls
        assert not {'QWebEngineView','QWebEngineProfile','QWebEnginePage','_EditorPage','_LaunchWebPage','_AirGridPopup','Page'}.intersection(calls)
        assert 'permissionRequested.connect' not in text and 'featurePermissionRequested.connect' not in text
    assert 'clipboard_origin=host.url' in (SRC/'logos_launch.py').read_text(encoding='utf8')
