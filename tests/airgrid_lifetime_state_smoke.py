"""Exercise the actual host physical-button lifetime state without Qt."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
source=Path(__file__).resolve().parents[1]/'src'/'option_settings_window.py'
cls=next(n for n in ast.parse(source.read_text(encoding='utf-8')).body if isinstance(n,ast.ClassDef) and n.name=='OptionSettingsWindow')
methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {'_reset_airgrid_pointer','_poll_airgrid_lifetime'}]
state=NS(pos=0,buttons=0)
ns={'sys':NS(platform='win32'),'QCursor':NS(pos=lambda:state.pos)}
exec(compile(ast.Module(body=methods,type_ignores=[]),str(source),'exec'),ns)
class Host:
    _reset_airgrid_pointer=ns['_reset_airgrid_pointer'];_poll_airgrid_lifetime=ns['_poll_airgrid_lifetime']
    def __init__(self):
        self._airgrid_windows=[object()];self._airgrid_drag=None;self.closed=False;self._reset_airgrid_pointer()
    def _airgrid_mouse_buttons(self):return state.buttons
    def _airgrid_contains(self,pos):return 10<=pos<=20 or 30<=pos<=40
    def _dismiss_airgrid(self):self.closed=True
    def step(self,pos,buttons):state.pos,state.buttons=pos,buttons;self._poll_airgrid_lifetime()
h=Host()
for pos in [15,25,35,50]*100:h.step(pos,0)
assert not h.closed
h.step(15,1);h.step(50,1);h.step(50,0);assert not h.closed
h.step(35,2);h.step(35,0);assert not h.closed
h.step(50,1);assert h.closed
print('PASS: arbitrary hover, parent/child crossing, press inside then release outside; outside press dismisses')
h=Host();h.step(50,1);assert not h.closed # already held when opening
h.step(50,0);h.step(50,2);assert h.closed
print('PASS: opening click is ignored, next outside right click dismisses')
