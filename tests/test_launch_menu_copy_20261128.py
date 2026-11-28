"""Authored subtree copy, real Studio atomic persistence, and shared UI routes."""
import copy
import json
import os
from pathlib import Path
import shutil

import pytest
from launch_menu_copy import capture_subtree, plan_copy, commit_copy, copy_name
from launch_menu_registration import RegistrationError
from core import load

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'defaults/frb_launch_data.template.json'


def row(i, parent='', **extra):
    return dict(item_id=i, page_id='a', parent_item_id=parent, title=i,
                item_kind='category', sort_order=10, enabled=True, **extra)


@pytest.fixture
def doc():
    return {'pages': [{'page_id': 'a'}, {'page_id': 'b'}], 'items': [
        row('root', guid='original', launch_shortcut_key='Ctrl+Shift+R',
            shuriken_enabled=True, context='# 文脈'),
        dict(row('child', 'root'), sort_order=20, item_kind='command',
             launch_actions=[{'launch_action_type': 'Run', 'launch_program': 'x.ps1'}]),
        dict(row('nested', 'root'), sort_order=10),
        dict(row('leaf', 'nested'), item_kind='command', enabled=False),
        row('destination'), row('protected') ]}


def test_snapshot_is_deep_and_ordered(doc):
    s = capture_subtree(doc, 'a', 'root')
    assert [r['item_id'] for r in s] == ['root', 'nested', 'leaf', 'child']
    s[-1]['launch_actions'][0]['launch_program'] = 'changed'
    assert doc['items'][1]['launch_actions'][0]['launch_program'] == 'x.ps1'


def test_copy_plan_preserves_unknown_fields_and_remaps_tree(doc):
    original = copy.deepcopy(doc)
    s = capture_subtree(doc, 'a', 'root')
    ops = plan_copy(doc, s, 'b', '')
    r, n, l, c = [op['records'][0] for op in ops]
    assert len({x['item_id'] for x in [r,n,l,c]}) == 4
    assert all(x['page_id'] == 'b' for x in [r,n,l,c])
    assert r['parent_item_id'] == '' and n['parent_item_id'] == c['parent_item_id'] == r['item_id']
    assert l['parent_item_id'] == n['item_id'] and l['enabled'] is False
    assert r['guid'] != 'original' and r['context'] == '# 文脈'
    assert r['launch_shortcut_key'] == '' and not r['shuriken_enabled']
    assert c['launch_actions'] == s[-1]['launch_actions'] and doc == original


def test_duplicate_names():
    assert copy_name('ABC', []) == 'ABC'
    assert copy_name('ABC', ['abc']) == 'ABC - コピー'
    assert copy_name('ABC', ['ABC','ABC - コピー','ABC - コピー (2)']) == 'ABC - コピー (3)'


@pytest.mark.parametrize('parent', ['root','nested','child','missing'])
def test_invalid_destination(doc, parent):
    with pytest.raises(RegistrationError):
        plan_copy(doc, capture_subtree(doc, 'a', 'root'), 'a', parent)


def test_guarded_source_and_destination(doc):
    with pytest.raises(RegistrationError):
        capture_subtree(doc, 'a', 'root', protected=(('a','nested'),))
    with pytest.raises(RegistrationError):
        plan_copy(doc, capture_subtree(doc,'a','root'), 'a','protected',protected=(('a','protected'),))


def test_real_core(tmp_path):
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio/Node not supplied')
    (tmp_path/'config').mkdir()
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    p = tmp_path/'config'/'launch.json'
    shutil.copyfile(TEMPLATE,p)
    original = load(p)
    snapshot = capture_subtree(original,'work','dates')
    for i in range(2):
        reply = commit_copy(p,studio,snapshot,'work','')
        assert reply['saved'] and reply['summary']['added'] == len(snapshot)
        assert reply['summary']['changed_existing'] == 0
    updated = load(p)
    assert updated['items'][:len(original['items'])] == original['items']
    assert [r['title'] for r in updated['items'] if r['title'].startswith(snapshot[0]['title']+' - コピー')] == [snapshot[0]['title']+' - コピー',snapshot[0]['title']+' - コピー (2)']
    other = next(x['page_id'] for x in original['pages'] if x['page_id'] != 'work' and x.get('enabled',True))
    result = commit_copy(p,studio,snapshot,other,'')
    assert result['saved'] and len(load(p)['items']) == len(original['items']) + 3*len(snapshot)
    assert all(r['page_id'] == other for r in load(p)['items'][-len(snapshot):])
    before = p.read_bytes()
    bad = copy.deepcopy(snapshot)
    bad[-1]['item_kind'] = 'invalid'
    with pytest.raises(RegistrationError):
        commit_copy(p,studio,bad,other,'')
    assert p.read_bytes() == before

    # An actual Studio dry_run followed by an independent writer must reject
    # the entire commit, not restore/overwrite the other writer's bytes.
    import launch_menu_copy as module
    from unittest.mock import patch
    invoke = module._invoke_delete_cli
    concurrent = before + b'\n'
    def conflicting_writer(root, config, request, mode, timeout):
        reply = invoke(root, config, request, mode, timeout)
        if mode == 'dry_run':
            p.write_bytes(concurrent)
        return reply
    with patch.object(module, '_invoke_delete_cli', conflicting_writer):
        with pytest.raises(RegistrationError, match='CONFLICT'):
            commit_copy(p, studio, snapshot, other, '')
    assert p.read_bytes() == concurrent


def test_shared_ui_route_contract():
    source = (ROOT/'src/app.py').read_text(encoding='utf-8')
    assert 'processing_display(FilesOperationProgress).run_background(\n                lambda: commit_copy' in source
    assert 'self._add_launch_copy_actions(menu, target' in source
    assert 'self._wire_hybrid_context_menu(menu, column=column)' in source
    assert 'install_terminal_menu(menu)' in source
    assert 'mime.setData(COPY_MIME, token)' in source


def test_multi_forest_and_overlap(doc):
    from launch_menu_copy import capture_many, snapshot_roots, common_parent
    # A descendant selected before its ancestor is still copied only once.
    snapshot = capture_many(doc, [('a','child'), ('a','root'), ('a','destination')])
    assert [r['item_id'] for r in snapshot] == ['root','nested','leaf','child','destination']
    assert [r['item_id'] for r in snapshot_roots(snapshot)] == ['root','destination']
    assert common_parent(snapshot) == ('a','')
    ops = plan_copy(doc, snapshot, 'b', '')
    root, nested, leaf, child, other = [o['records'][0] for o in ops]
    assert root['parent_item_id'] == other['parent_item_id'] == ''
    assert nested['parent_item_id'] == child['parent_item_id'] == root['item_id']
    assert leaf['parent_item_id'] == nested['item_id']
    assert len({r['item_id'] for r in (root,nested,leaf,child,other)}) == 5


def test_multi_names_and_protection(doc):
    from launch_menu_copy import capture_many
    doc['items'][-2]['title'] = 'root'
    snapshot = capture_many(doc, [('a','root'),('a','destination')])
    ops = plan_copy(doc, snapshot, 'a', '')
    assert ops[0]['records'][0]['title'] == 'root - コピー'
    assert ops[-1]['records'][0]['title'] == 'root - コピー (2)'
    with pytest.raises(RegistrationError):
        capture_many(doc, [('a','destination'),('a','protected')], protected=(('a','protected'),))
    with pytest.raises(RegistrationError):
        plan_copy(doc, snapshot, 'a', 'nested')
    doc['items'].append(dict(row('physical'),item_kind='directory'))
    mixed = capture_many(doc, [('a','physical'),('a','destination')])
    with pytest.raises(RegistrationError):
        plan_copy(doc, mixed, 'a', 'protected', protected=(('a','protected'),))


def test_multi_real_core(tmp_path):
    from launch_menu_copy import capture_many, snapshot_roots
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio/Node not supplied')
    (tmp_path/'config').mkdir()
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    p = tmp_path/'config'/'launch.json'
    shutil.copyfile(TEMPLATE,p)
    original = load(p)
    s = capture_many(original, [('work','dates'),('work','zip')])
    assert len(snapshot_roots(s)) == 2
    for dest in ['work', 'work', next(x['page_id'] for x in original['pages']
                                      if x['page_id'] != 'work' and x.get('enabled',True))]:
        before = load(p)
        result = commit_copy(p,studio,s,dest,'')
        after = load(p)
        assert result['saved'] and result['summary']['added'] == len(s)
        assert after['items'][:len(before['items'])] == before['items']
        added = after['items'][len(before['items']):]
        assert all(r['page_id'] == dest for r in added)
        assert len([r for r in added if not r['parent_item_id']]) == 2
    before = p.read_bytes()
    bad = copy.deepcopy(s)
    bad[-1]['item_kind'] = 'invalid'
    with pytest.raises(RegistrationError):
        commit_copy(p,studio,bad,'work','')
    assert p.read_bytes() == before


def test_batch_menu_and_shortcut_callbacks():
    import ast
    from types import SimpleNamespace as NS
    from launch_menu_copy import snapshot_roots
    source = ast.parse((ROOT/'src/app.py').read_text(encoding='utf-8'))
    names = {'_launch_batch_destination','_add_launch_copy_actions','launch_json_clipboard_shortcut'}
    methods = [m for c in source.body if isinstance(c,ast.ClassDef) for m in c.body
               if isinstance(m,ast.FunctionDef) and m.name in names]
    ns = dict(snapshot_roots=snapshot_roots, context_action_icon=lambda x:x,
              Qt=NS(Key=NS(Key_C='c',Key_V='v')),
              processing_display=lambda: NS(run=lambda fn:fn()))
    exec(compile(ast.fix_missing_locations(ast.Module(body=methods,type_ignores=[])),'<ui>','exec'),ns)
    calls=[]
    a,b=row('a'),row('b')
    launcher=NS(_launch_copy_row=lambda pg,iid:{'a':a,'b':b}.get(iid),
                _launch_copy_protected=lambda:(), _launch_copy_snapshot=lambda:[a,b],
                _launch_copy_destination=lambda pg,iid:(pg,iid),
                launch_copy_action=lambda *args,**kw:calls.append(('copy',args,kw)),
                launch_paste_action=lambda *args,**kw:calls.append(('paste',args,kw)))
    for name in names:
        setattr(launcher,name,ns[name].__get__(launcher))
    actions={}
    def add_action(name):
        action=NS(setIcon=lambda *a:None,setIconVisibleInMenu=lambda *a:None)
        action.setEnabled=lambda v:setattr(action,'enabled',v)
        action.triggered=NS(connect=lambda cb:setattr(action,'invoke',cb))
        actions[name]=action
        return action
    menu=NS(addSeparator=lambda:None,addAction=add_action)
    targets=[('a','a'),('a','b')]
    launcher._add_launch_copy_actions(menu,'a','b',identities=targets)
    assert all(a.enabled for a in actions.values())
    actions['コピー（2件）'].invoke()
    actions['貼り付け'].invoke()
    actions['複製（2件）'].invoke()
    launcher.launch_json_clipboard_shortcut('c','a','a',identities=targets)
    launcher.launch_json_clipboard_shortcut('v','a','a',identities=targets)
    assert calls == [('copy',('a','b'),{'identities':tuple(targets)}),
                     ('paste',('a',''),{}),('paste',('a',''),{'duplicate_targets':tuple(targets)}),
                     ('copy',('a','a'),{'identities':tuple(targets)}),('paste',('a',''),{})]
