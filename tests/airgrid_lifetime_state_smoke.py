"""Exercise the exact host cursor-lifetime methods without requiring Qt."""
import ast
from pathlib import Path
from types import SimpleNamespace

source = Path(__file__).resolve().parents[1] / 'src' / 'option_settings_window.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'OptionSettingsWindow')
names = {'_reset_airgrid_pointer', '_poll_airgrid_lifetime'}
methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
clock = SimpleNamespace(t=0., pos=0)
ns = {'time': SimpleNamespace(monotonic=lambda: clock.t), 'QCursor': SimpleNamespace(pos=lambda: clock.pos)}
exec(compile(ast.Module(body=methods, type_ignores=[]), str(source), 'exec'), ns)
class Host:
    _reset_airgrid_pointer = ns['_reset_airgrid_pointer']
    _poll_airgrid_lifetime = ns['_poll_airgrid_lifetime']
    _airgrid_windows = [object()]
    closed = False
    def _airgrid_contains(self, pos): return 10 <= pos <= 20 or 30 <= pos <= 40
    def _dismiss_airgrid(self): self.closed = True
    def step(self, t, pos):
        clock.t, clock.pos = t, pos
        self._poll_airgrid_lifetime()

h=Host();h._reset_airgrid_pointer();h.step(.1,0);h.step(2,0);assert not h.closed
h.step(2.1,5);h.step(3,5);assert not h.closed
h.step(3.1,15);h.step(3.2,25);h.step(3.4,35);h.step(4,35);assert not h.closed
h.step(4.1,50);h.step(4.5,50);assert not h.closed
h.step(4.6,50);assert h.closed
print('PASS: startup outside, unarmed motion, parent/child crossing, sustained departure')
h=Host();h._reset_airgrid_pointer();h.step(4.7,15);h.step(4.8,25);h.step(5.2,25);assert not h.closed
h.step(5.7,25);assert h.closed
print('PASS: startup grace even after actual movement')
h=Host();h._reset_airgrid_pointer();h.step(7,15);h.step(7.1,25);h._reset_airgrid_pointer();h.step(9,25);assert not h.closed
print('PASS: reset on keyboard/new window cancels departure')
