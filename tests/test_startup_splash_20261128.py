"""Static and pure-function checks for Launch startup splash."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'src/app.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)


def _function(name):
    return next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _class(name):
    return next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == name)


def _run_function(name, **env):
    fn = _function(name)
    module = ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[]))
    exec(compile(module, f'<{name}>', 'exec'), env)
    return env[name]


def test_should_show_startup_splash_visible_only():
    fn = _run_function('should_show_startup_splash')
    assert fn(None, False) is True
    assert fn('folders', False) is True
    assert fn('folders', True) is True
    assert fn(None, True) is False


def test_launch_startup_splash_text_and_form():
    cls = _class('LaunchStartupSplash')
    rendered = ast.unparse(cls)
    assert "FRB Launch  起動中..." in rendered
    assert '画面を準備しています' in rendered
    assert 'Qt.SplashScreen | Qt.FramelessWindowHint' in rendered
    assert 'QGraphicsDropShadowEffect' in rendered
    assert '340, 112' in rendered


def test_main_creates_and_closes_splash_only_for_visible_startup():
    main = _function('main')
    rendered = ast.unparse(main)
    assert "startup_splash = None" in rendered
    assert "if should_show_startup_splash(requested_jump_item, silent_start):" in rendered
    assert "startup_splash = LaunchStartupSplash(load_startup_splash_light())" in rendered
    assert 'startup_splash.show()' in rendered
    assert 'app.processEvents()' in rendered
    normal = next(n for n in main.body if isinstance(n, ast.If) and ast.unparse(n.test) == 'requested_jump_item')
    normal_body = ast.unparse(normal.orelse[0])
    assert normal_body.index('close_startup_splash()') < normal_body.index('window.summon()') < normal_body.index('request_executable_open_focus(')
    assert "else:\n        close_startup_splash()" in rendered
