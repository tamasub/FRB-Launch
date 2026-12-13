"""Exercise the actual host placement callback without requiring Qt/Windows."""
import ast
import json
import math
import sys
from functools import partial
from pathlib import Path
from types import SimpleNamespace as NS

source = Path(__file__).resolve().parents[1] / 'src' / 'option_settings_window.py'
sys.path.insert(0, str(source.parent))
from frb_webview import create_view
cls = next(n for n in ast.parse(source.read_text(encoding='utf-8')).body
           if isinstance(n, ast.ClassDef) and n.name == 'OptionSettingsWindow')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_open_airgrid_window')
class Point:
    def __init__(self,x,y): self.a,self.b=x,y
    def x(self): return self.a
    def y(self): return self.b
class Rect:
    def __init__(self,*args):
        if len(args)==1: self.a,self.b,self.w,self.h=args[0].a,args[0].b,args[0].w,args[0].h
        elif len(args)==2: self.a,self.b=args[0].x(),args[0].y();self.w,self.h=args[1]
        else: self.a,self.b,self.w,self.h=args
    def x(self): return self.a
    def y(self): return self.b
    def width(self): return self.w
    def height(self): return self.h
    def left(self): return self.a
    def top(self): return self.b
    def right(self): return self.a+self.w-1
    def bottom(self): return self.b+self.h-1
    def topLeft(self): return Point(self.a,self.b)
    def center(self): return Point(self.a+self.w//2,self.b+self.h//2)
    def isValid(self): return self.w>0 and self.h>0
class Signal:
    def connect(self,fn): self.fn=fn
class Page:
    def __init__(self,*args):
        self.permissionRequested=Signal();self.newWindowRequested=Signal();self.windowCloseRequested=Signal();self.titleChanged=Signal();self.geometryChangeRequested=Signal();self.value=None
    def runJavaScript(self,code,cb): cb(self.value)
class Popup:
    def __init__(self,*args): self.destroyed=Signal();self.r=Rect(0,0,300,200);self.visible=False
    def setWindowFlags(self,*a): pass
    def setAttribute(self,*a): pass
    def setWindowTitle(self,*a): pass
    def setPage(self,page): self._page=page
    def page(self): return self._page
    def close(self): pass
    def resize(self,w,h): self.r=Rect(self.r.x(),self.r.y(),w,h)
    def size(self): return self.r.width(),self.r.height()
    def setGeometry(self,r): self.r=r
    def geometry(self): return self.r
    def show(self): self.visible=True
    def raise_(self): pass
    def activateWindow(self): pass
screen=NS(availableGeometry=lambda:Rect(0,0,1600,1000))
ns=dict(json=json,math=math,QPoint=Point,QRect=Rect,create_view=partial(create_view, page_factory=Page),_AirGridPopup=Popup,
        Qt=NS(WindowType=NS(Tool=1,FramelessWindowHint=2),WidgetAttribute=NS(WA_DeleteOnClose=1)),
        QGuiApplication=NS(screenAt=lambda p:screen),QTimer=NS(singleShot=lambda _,cb:cb()))
exec(compile(ast.Module(body=[method],type_ignores=[]),str(source),'exec'),ns)
class Host:
    _open_airgrid_window=ns['_open_airgrid_window']
    def __init__(self,offset,opener):
        self._document_path='test';self._action_origin='http://localhost';self._profile=object();self._airgrid_windows=[]
        self._page=Page();self._page.value=opener;self.events=[]
        self._forge_trace=lambda e,**fields:self.events.append((e,fields))
        self.view=NS(zoomFactor=lambda:1,mapToGlobal=lambda p:Point(p.x()+offset[0],p.y()+offset[1]))
        self._airgrid_dismiss_timer=NS(start=lambda:None)
    def screen(self): return screen
    def dialog_owner(self): return None
    def _reset_airgrid_pointer(self): pass
anchor=json.dumps({'x':300,'top':250,'bottom':270})
for offset,opener in [((550,170),anchor),((80,40),anchor),((550,170),None)]:
    host=Host(offset,opener)
    def open_in(page):
        page.value=anchor
        page.geometryChangeRequested.fn(Rect(950,650,300,340))
    request=NS(isUserInitiated=lambda:True,requestedUrl=lambda:NS(scheme=lambda:'',toString=lambda:'about:blank'),
               requestedGeometry=lambda:Rect(950,650,300,200),openIn=open_in)
    host._open_airgrid_window(request)
    popup=host._airgrid_windows[0]
    assert popup.visible
    assert (popup.r.x(),popup.r.y())==(offset[0]+150,offset[1]+278)
    popup.page().geometryChangeRequested.fn(Rect(950,650,340,300))
    assert (popup.r.x(),popup.r.y())==(offset[0]+130,offset[1]+278)
    assert any(e=='airgrid.root.anchor' and f['valid'] for e,f in host.events)
    print('PASS: view offset',offset,'anchor source', 'opener' if opener else 'popup','resize preserves anchor')

    popup._frb_user_resized=True
    popup.setGeometry(Rect(200,120,800,600))
    popup.page().geometryChangeRequested.fn(Rect(950,650,340,300))
    assert (popup.r.x(),popup.r.y(),popup.r.width(),popup.r.height())==(200,120,800,600)
    print('PASS: late automatic placement cannot undo user resize')
