import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from file_index import launch_steps, studio_managed_json, generic_editor_json, route_registered_open_step
from studio_preview_route import studio_preview_target
from registered_editor_preview import registered_editor_preview

def test_document_routes(tmp_path):
    root=tmp_path/'Studio';defs=root/'defs';defs.mkdir(parents=True)
    exe=root/'NativeShell/_publish/FRBStudio.NativeShell.exe';exe.parent.mkdir(parents=True);exe.touch()
    (defs/'doc.json').write_text('{"editor":"generic_editor"}')
    (defs/'legacy.json').write_text('{}')
    outside=tmp_path/'outside';outside.mkdir()
    doc=outside/'日本語 100%.json';doc.write_text(json.dumps({'view_def':'doc.json'}))
    legacy=outside/'legacy.json';legacy.write_text(json.dumps({'view_def':'legacy.json'}))
    ordinary=outside/'ordinary.json';ordinary.write_text('{}')
    assert studio_managed_json(doc,root) and generic_editor_json(doc,root)
    assert launch_steps(doc,root)==[{'launch_action_type':'GenericEditor','launch_target':str(doc)}]
    step={'launch_action_type':'Open','launch_target':str(doc)}
    assert route_registered_open_step(step,root)==launch_steps(doc,root)
    assert studio_preview_target({'_file':str(doc)},root) is None
    assert registered_editor_preview(step,root) is None
    assert launch_steps(legacy,root)[0]['launch_action_type']=='Run'
    assert launch_steps(ordinary,root)[0]['launch_action_type']=='Open'
    exe.unlink()
    assert launch_steps(doc,root)[0]['launch_action_type']=='GenericEditor'
    (outside/'local.json').write_text('{"editor":"generic_editor"}')
    ordinary.write_text('{"view_def":"local.json"}')
    assert generic_editor_json(ordinary,root)


def test_inline_viewdef_routes_without_external_file_or_studio_root(tmp_path, monkeypatch):
    import vscode_guest_bridge
    monkeypatch.setattr(vscode_guest_bridge, 'enabled', lambda: True)
    root=tmp_path/'Studio';exe=root/'NativeShell/_publish/FRBStudio.NativeShell.exe';exe.parent.mkdir(parents=True);exe.touch()
    doc=tmp_path/'内包 文書 100%.json';doc.write_text(json.dumps({'view_def':{'editor':'generic_editor','views':[]},'body':'日本語'}),encoding='utf8')
    before=doc.read_bytes()
    step={'launch_action_type':'Open','launch_target':str(doc)}
    for configured in (root, ''):
        assert generic_editor_json(doc,configured) and studio_managed_json(doc,configured)
        assert launch_steps(doc,configured)==[{'launch_action_type':'GenericEditor','launch_target':str(doc)}]
        assert route_registered_open_step(step,configured)==launch_steps(doc,configured)
        assert studio_preview_target({'_file':str(doc)},configured) is None
        assert registered_editor_preview(step,configured) is None
    assert doc.read_bytes()==before


def test_inline_unsupported_definition_never_enters_legacy_studio(tmp_path):
    root=tmp_path/'Studio';exe=root/'NativeShell/_publish/FRBStudio.NativeShell.exe';exe.parent.mkdir(parents=True);exe.touch()
    doc=tmp_path/'x.json'
    for definition in (None, [], {}, {'editor':'studio'}, {'editor':'other'}):
        doc.write_text(json.dumps({'view_def':definition}))
        assert not generic_editor_json(doc,root)
        assert not studio_managed_json(doc,root)
        assert studio_preview_target({'_file':str(doc)},root) is None
        assert launch_steps(doc,root)[0]['launch_action_type']=='Open'


def test_files_list_preview_intercepts_inline_document_before_native_shell(tmp_path):
    import ast
    from types import SimpleNamespace
    doc=tmp_path/'内部.json';doc.write_text('{"view_def":{"editor":"generic_editor"}}',encoding='utf8')
    source=Path(__file__).resolve().parents[1]/'src/expanded_view.py'
    method=next(n for n in ast.walk(ast.parse(source.read_text(encoding='utf8'))) if isinstance(n,ast.FunctionDef) and n.name=='preview_bookmark_from_list')
    env={};exec(compile(ast.Module(body=[method],type_ignores=[]),str(source),'exec'),env)
    calls=[];launcher=SimpleNamespace(expander=lambda:SimpleNamespace(values={}),generic_document_root=lambda root:root)
    view=SimpleNamespace(_workspace_mode='files',launcher=launcher,show_generic_document_preview=lambda path:calls.append(path) or True)
    for key in ('_browse_file','_indexed_file','_file'):
        row={key:str(doc)}
        assert env['preview_bookmark_from_list'](view,row) is True
        assert calls[-1]==str(doc)
    assert len(calls)==3


def test_id_viewdef_routes_without_studio_root(tmp_path):
    doc=tmp_path/'横からつまめ.json'
    data={'view_def_id':'box','view_defs':{'box':{'editor':'generic_editor'}}}
    doc.write_text(json.dumps(data),encoding='utf8')
    assert generic_editor_json(doc,'') and studio_managed_json(doc,'')
    assert launch_steps(doc,'')==[{'launch_action_type':'GenericEditor','launch_target':str(doc)}]
    for bad in ('missing','__proto__',None,{},''):
        # Explicit invalid ID must never silently use an inline legacy definition.
        doc.write_text(json.dumps({**data,'view_def_id':bad,'view_def':{'editor':'generic_editor'}}),encoding='utf8')
        assert not generic_editor_json(doc,'') and not studio_managed_json(doc,'')
