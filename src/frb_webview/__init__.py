"""FRB Python/Qt WebView: shared construction and local clipboard policy.

Owners choose page/profile lifetime, navigation and layout. No business UI here.
Qt imports are lazy so Launch does not load WebEngine before first use.
"""
from pathlib import Path
from urllib.parse import urlsplit


def _loopback_port(url):
    try:
        parts = urlsplit(url.toString() if hasattr(url, 'toString') else str(url))
        if (parts.scheme == 'http' and parts.hostname == '127.0.0.1'
                and parts.username is None and parts.password is None):
            port = parts.port
            if port is not None and 0 < port <= 65535:
                return port
    except (ValueError, TypeError):
        pass
    return None


def trusted_loopback(request_origin, configured_url):
    port = _loopback_port(configured_url)
    return port is not None and _loopback_port(request_origin) == port


def configure_clipboard(page, origin):
    """Grant ClipboardReadWrite only for the exact private HTTP loopback origin.

    origin can be a callable because the editor's server starts asynchronously.
    Other permissions retain the private-editor deny policy. Older Qt versions
    use featurePermissionRequested rather than permissionRequested.
    """
    def allowed(url):
        return trusted_loopback(url, origin() if callable(origin) else origin)

    if hasattr(page, 'permissionRequested'):
        def permission(request):
            if request.permissionType().name == 'ClipboardReadWrite' and allowed(request.origin()):
                request.grant()
            else:
                request.deny()
        page.permissionRequested.connect(permission)
    else:
        def feature(url, kind):
            if kind.name == 'ClipboardReadWrite':
                policy = page.PermissionPolicy
                page.setFeaturePermission(url, kind, policy.PermissionGrantedByUser
                                          if allowed(url) else policy.PermissionDeniedByUser)
        page.featurePermissionRequested.connect(feature)


def create_profile(parent, *, name=None, root=None):
    """Private profile by default; named browser profile only when requested."""
    from PySide6.QtWebEngineCore import QWebEngineProfile
    if name is None and root is None:
        return QWebEngineProfile(parent)
    if not isinstance(name, str) or not name.strip() or root is None:
        raise ValueError('Named WebView profile requires both name and root')
    root = Path(root)
    data_dir, cache_dir = root / 'data', root / 'cache'
    data_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    profile = QWebEngineProfile(name, parent)
    profile.setPersistentStoragePath(str(data_dir))
    profile.setCachePath(str(cache_dir))
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    return profile


def create_view(parent, *, profile=None, page=None, page_factory=None,
                page_owner=None, view_factory=None, attach=None,
                clipboard_origin=None, zoom=None):
    """Create a surface and bind a new or existing page.

    Existing pages keep their profile, permissions and JS state. attach(view)
    establishes native ancestry before setPage, as required by Forger docking.
    No permission elevation for ordinary web pages (clipboard_origin=None).
    """
    if page is not None:
        if any(value is not None for value in (profile, page_factory, page_owner, clipboard_origin)):
            raise ValueError('Existing WebView page already owns its profile and policy')
    elif profile is None:
        raise ValueError('New WebView page requires an explicit profile')
    if view_factory is None:
        from PySide6.QtWebEngineWidgets import QWebEngineView
        view_factory = QWebEngineView
    view = view_factory(parent)
    if attach is not None:
        attach(view)
    if page is None:
        if page_factory is None:
            from PySide6.QtWebEngineCore import QWebEnginePage
            page_factory = QWebEnginePage
        page = page_factory(profile, view if page_owner is None else page_owner)
        if clipboard_origin is not None:
            configure_clipboard(page, clipboard_origin)
    view.setPage(page)
    if zoom is not None:
        view.setZoomFactor(zoom)
    return view
