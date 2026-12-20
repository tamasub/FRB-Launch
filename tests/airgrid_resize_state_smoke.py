"""Exercise the real native resize event filter and physical-button fallback with Qt stand-ins."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
from dataclasses import dataclass

source=Path(__file__).resolve().parents[1]/'src'/'option_settings_window.py'
tree=ast.parse(source.read_text(encoding='utf8'))
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='OptionSettingsWindow')
funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'_airgrid_resize_edge','_airgrid_resize_rect'}]
methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {'eventFilter','_update_airgrid_resize','_finish_airgrid_drag','_poll_airgrid_lifetime','_reset_airgrid_pointer'}]
@dataclass(frozen=True)
class Point:
    a:int;b:int
    def x(self):return self.a
    def y(self):return self.b
    def toPoint(self):return self
    def __add__(self,p):return Point(self.a+p.a,self.b+p.b)
    def __sub__(self,p):return Point(self.a-p.a,self.b-p.b)
class Rect:
    def __init__(self,*args):self.t=args[0].t if len(args)==1 else args
    def x(self):return self.t[0]
    def y(self):return self.t[1]
    def width(self):return self.t[2]
    def height(self):return self.t[3]
    def center(self):return Point(self.x()+self.width()//2,self.y()+self.height()//2)
    def __eq__(self,r):return self.t==r.t
class Popup:
    def __init__(self,rect):self.r=Rect(*rect);self._frb_resize_minimum=(480,440);self._frb_user_resized=False;self.grabbed=False
    def geometry(self):return self.r
    def setGeometry(self,r):self.r=r
    def width(self):return self.r.width()
    def height(self):return self.r.height()
    def pos(self):return Point(self.r.x(),self.r.y())
    def windowHandle(self):return None
    def mapFromGlobal(self,p):return p-Point(self.r.x(),self.r.y())
    def zoomFactor(self):return 1
    def grabMouse(self,cursor):self.grabbed=True
    def releaseMouse(self):self.grabbed=False
class Base:
    def eventFilter(self,*args):return False
kind=NS(MouseButtonPress=1,MouseButtonDblClick=2,MouseMove=3,MouseButtonRelease=4,ShortcutOverride=5)
state=NS(pos=Point(0,0),buttons=0)
class Cursor:
    def __init__(self,*a):pass
    @staticmethod
    def pos():return state.pos
area=Rect(-200,0,1600,1000)
ns=dict(Base=Base,QRect=Rect,QEvent=NS(Type=kind),QCursor=Cursor,
        QGuiApplication=NS(screenAt=lambda p:NS(availableGeometry=lambda:area)),sys=NS(platform='win32'),
        Qt=NS(MouseButton=NS(LeftButton=1),CursorShape=NS(SizeFDiagCursor=1,SizeBDiagCursor=2,SizeHorCursor=3,SizeVerCursor=4)))
# Preserve zero-argument super() in the actual eventFilter method.
cls_def=ast.parse('class NativeHost(Base):\n    pass').body[0];cls_def.body=methods
exec(compile(ast.fix_missing_locations(ast.Module(body=funcs+[cls_def],type_ignores=[])),str(source),'exec'),ns)
class Host(ns['NativeHost']):
    def __init__(self):
        self.p=Popup((100,100,650,500));self.other=Popup((-150,50,320,280));self._airgrid_windows=[self.p,self.other];self._airgrid_drag=None;self.closed=False;self._airgrid_buttons=0
    def _airgrid_mouse_buttons(self):return state.buttons
    def _airgrid_contains(self,pos):return any(w.r.x()<=pos.x()<w.r.x()+w.width() and w.r.y()<=pos.y()<w.r.y()+w.height() for w in self._airgrid_windows)
    def _dismiss_airgrid(self):self.closed=True
    def event(self,k,pos,buttons,watch=None):
        state.pos,state.buttons=Point(*pos),buttons
        event=NS(type=lambda:k,globalPosition=lambda:state.pos,buttons=lambda:buttons,button=lambda:1)
        return self.eventFilter(self.p if watch is None else watch,event)
edge=ns['_airgrid_resize_edge'];geom=ns['_airgrid_resize_rect']
for x,y,expected in [(2,2,'nw'),(649,2,'ne'),(2,499,'sw'),(649,499,'se'),(325,2,'n'),(325,499,'s'),(2,250,'w'),(649,250,'e'),(25,20,''),(628,20,'')]:assert edge(x,y,650,500)==expected
assert edge(973,748,975,750,1.5)=='se'
assert geom((100,100,650,500),200,150,'se',(480,440),area.t)==(100,100,850,650)
assert geom((100,100,650,500),-70,-60,'nw',(480,440),area.t)==(30,40,720,560)
assert geom((100,100,650,500),-999,-999,'se',(480,440),area.t)==(100,100,480,440)
assert geom((100,100,650,500),999,999,'se',(480,440),area.t)==(100,100,1300,900)
assert geom((-250,100,650,500),0,0,'w',(480,440),area.t)==(-250,100,650,500)
print('PASS: eight hit zones, zoom, min/max and monitor geometry')
h=Host();other_before=h.other.r
assert h.event(kind.MouseButtonPress,(743,593),1) and h.p.grabbed and h.p._frb_user_resized
assert h.event(kind.MouseMove,(943,743),1) and h.p.r.t==(100,100,850,650)
# Release over another surface must not close the cascade.
assert h.event(kind.MouseButtonRelease,(943,743),0,watch=h.other) and not h.p.grabbed and not h.closed
assert h.other.r==other_before and h._airgrid_drag is None
h._poll_airgrid_lifetime();state.pos,state.buttons=Point(1399,999),1;h._poll_airgrid_lifetime();assert h.closed
print('PASS: Qt event resize, independent windows, release and outside click lifetime')
h=Host();h.event(kind.MouseButtonPress,(743,593),1)
# Physical-button fallback receives movement and release even if WebEngine loses the Qt event.
state.pos,state.buttons=Point(900,700),1;h._poll_airgrid_lifetime();assert h.p.r.t==(100,100,807,607)
state.buttons=0;h._poll_airgrid_lifetime();assert h._airgrid_drag is None and not h.p.grabbed and not h.closed
print('PASS: Windows pointer polling fallback releases resize without dismissing')

# The title strip must let the DOM receive field/caption and close clicks.
h=Host();assert not h.event(kind.MouseButtonPress,(670,120),1) and h._airgrid_drag is None and not h.closed
h=Host();assert not h.event(kind.MouseButtonPress,(727,120),1) and h._airgrid_drag is None and not h.closed
h=Host();assert h.event(kind.MouseButtonPress,(300,120),1) and h._airgrid_drag is not None
print('PASS: field/caption and close are not consumed by native title drag')
