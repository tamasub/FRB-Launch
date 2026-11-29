"""Launch item sort: shared projections, canonical Move, atomic persistence."""
import copy
import json
import os
from pathlib import Path
import shutil
from unittest.mock import patch

import pytest
from launch_item_sort import (SortSession, scope, ordered_nodes, order_targets,
                              commit_sorted_order)
from launch_menu_registration import RegistrationError
from launch_virtual_tree import virtual_lookup_node, virtual_exp_folders, virtual_list_rows
from core import load

ROOT = Path(__file__).resolve().parents[1]

def row(i, title, order, kind='command', **extra):
    return dict(item_id=i, page_id='p', parent_item_id='', title=title,
                item_kind=kind, sort_order=order, **extra)

@pytest.fixture
def doc():
    return {'pages': [{'page_id': 'p'}], 'items': [
        row('z', 'Zulu', 10, 'category', description='a'),
        row('hidden', 'Hidden', 20, enabled=False),
        row('b', 'Bravo', 30, description='z'),
        row('only', 'Shuriken', 40, shuriken_only=True),
        row('a', 'Alpha', 50, 'category', description='z'),
        row('c', 'alpha', 60, description='z'),
        dict(row('child', 'Child', 10), parent_item_id='a'),
    ]}

def node_for(doc):
    return virtual_lookup_node(doc['pages'], doc['items'], 'p')

def ids(nodes):
    return [n['item_id'] for n in nodes]

def test_shared_sort_state_and_stable_ties(doc):
    node = node_for(doc)
    before = copy.deepcopy(doc)
    s = SortSession()
    key = scope(node)
    assert key == ('p', '')
    assert s.toggle(key, 0) == 'name'
    assert s.set(key, s.toggle(key, 0))
    assert ids(s.children(node)) == ['a', 'c', 'b', 'z']
    projected = dict(node, children=s.children(node))
    assert ids(virtual_exp_folders(projected)) == ['a', 'z']
    assert [r['item_id'] for r in virtual_list_rows(projected)] == ['a','c','b','z']
    assert s.toggle(key, 0) == 'name_desc'
    s.set(key, s.toggle(key, 0))
    assert ids(s.children(node)) == ['z', 'b', 'a', 'c']
    assert s.mode(('p','a')) is None
    assert s.toggle(key, 4) is None
    s.set(key, None)
    assert ids(s.children(node)) == ['z','b','a','c'] and doc == before

@pytest.mark.parametrize('mode, expected', [
    ('description_asc', ['z','b','a','c']),
    ('description_desc', ['b','a','c','z']),
    ('item_kind_asc', ['z','a','b','c']),
    ('item_kind_desc', ['b','c','z','a']),
])
def test_sort_uses_displayed_json_fields(doc, mode, expected):
    assert ids(ordered_nodes(node_for(doc), mode)) == expected


def simulate(doc, operations):
    order = [r['item_id'] for r in doc['items'] if not r.get('parent_item_id')]
    for op in operations:
        assert op['operation'] == 'move'
        ident = op['targets'][0]['id']; place = op['placement']
        assert ident not in ('hidden','only') and place['parent_id'] == ''
        order.remove(ident)
        order.insert(len(order) if place['position']=='end' else order.index(place['anchor_id']), ident)
    return order


def test_plan_preserves_hidden_slots_and_never_updates_definition(doc):
    original = copy.deepcopy(doc)
    assert simulate(doc, order_targets(doc, ('p',''), ['a','c','b','z'])) == [
        'a','hidden','c','only','b','z']
    assert order_targets(doc, ('p',''), ['z','b','a','c']) == []
    assert doc == original

@pytest.mark.parametrize('bad', [['z'], ['z','b','a','a'], ['z','b','a','hidden']])
def test_incomplete_or_invalid_save_rejected(doc, bad):
    with pytest.raises(RegistrationError): order_targets(doc, ('p',''), bad)


def test_dynamic_scope_rejected(doc):
    node = node_for(doc)
    z = node['children'][0]
    z['row']['launch_source'] = 'installed_apps'
    assert scope(z) is None
    with pytest.raises(RegistrationError): order_targets(doc, ('p','z'), [])


def test_actual_studio_roundtrip_and_conflict(tmp_path):
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio/Node not supplied')
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    (tmp_path/'config').mkdir()
    p = tmp_path/'config/launch.json'
    doc = load(ROOT/'defaults/frb_launch_data.template.json')
    # Use an independent category with deliberately interleaved hidden rows.
    extra = [dict(r, page_id='work', parent_item_id='sorttest', item_id='sort_'+r['item_id'])
             for r in [row('z','Zulu',10,'category'),row('hidden','Hidden',20,enabled=False),
                       row('b','Bravo',30),row('only','Only',40,shuriken_only=True),
                       row('a','Alpha',50,'category'),row('c','alpha',60)]]
    doc['items'] += [dict(row('sorttest','Sort test',999,'category'),page_id='work')]+extra
    p.write_text(json.dumps(doc, ensure_ascii=False),encoding='utf-8')
    key = ('work','sorttest')
    node = virtual_lookup_node(doc['pages'],doc['items'],*key)
    desired = ids(ordered_nodes(node,'name'))
    original = p.read_bytes()
    result = commit_sorted_order(p,studio,key,desired,expected_mtime=p.stat().st_mtime_ns)
    assert result['saved'] and result['summary']['moved'] > 1
    saved = load(p)
    assert ids(virtual_lookup_node(saved['pages'],saved['items'],*key)['children']) == desired
    siblings = sorted((r for r in saved['items'] if r.get('parent_item_id')=='sorttest'),key=lambda r:r['sort_order'])
    assert [r['item_id'] for r in siblings] == ['sort_a','sort_hidden','sort_c','sort_only','sort_b','sort_z']
    before_map = {r['item_id']:r for r in doc['items']}
    after_map = {r['item_id']:r for r in saved['items']}
    for ident, r in before_map.items():
        actual = after_map[ident]
        if r.get('parent_item_id') == 'sorttest':
            assert {k:v for k,v in r.items() if k!='sort_order'} == {k:v for k,v in actual.items() if k!='sort_order'}
        else:
            assert r == actual
    assert {k:v for k,v in doc.items() if k!='items'} == {k:v for k,v in saved.items() if k!='items'}
    before = p.read_bytes(); stamp = p.stat().st_mtime_ns
    assert commit_sorted_order(p,studio,key,desired,expected_mtime=stamp) is None
    assert p.read_bytes() == before
    import launch_item_sort as mod
    real = mod._invoke_delete_cli
    def conflict(root, config, request, mode, timeout):
        answer = real(root,config,request,mode,timeout)
        if mode=='dry_run': p.write_bytes(before+b'\n')
        return answer
    with patch.object(mod,'_invoke_delete_cli',conflict):
        with pytest.raises(RegistrationError,match='CONFLICT'):
            commit_sorted_order(p,studio,key,list(reversed(desired)),expected_mtime=stamp)
    assert p.read_bytes() == before+b'\n' and original != before


def test_ui_contract_shared_sort_and_processing():
    app = (ROOT/'src/app.py').read_text(encoding='utf-8')
    view = (ROOT/'src/expanded_view.py').read_text(encoding='utf-8')
    exp = (ROOT/'src/remote_files_explorer.py').read_text(encoding='utf-8')
    assert 'self.launch_sort = SortSession()' in app
    assert 'self.launch_sort.mode((placement.get(' in app
    assert 'processing_display(FilesOperationProgress).run_background(\n                lambda: commit_sorted_order' in app
    assert 'self._add_launch_sort_actions(menu, sort_key)' in app
    assert 'self.launcher.toggle_launch_sort(scope(self._virtual_directory_node), logical_column)' in view
    assert 'self.launcher.launch_sort_children(virtual)' in view
    assert 'self.launcher.launch_sort_mode(self._virtual_directory_node) or' in view
    assert 'self._launcher.launch_sort_children(virtual)' in exp
    assert 'self.tree.setHeaderHidden(True)' in exp
    assert 'setSectionResizeMode(QHeaderView.ResizeMode.Stretch)' in exp
    assert 'ExplorerSortHeader' not in exp
    assert 'self.tree.customContextMenuRequested.connect(self._show_folder_context)' in exp


def test_save_route_retains_mode_on_failure_and_blocks_filtered_save(doc):
    """Execute the actual Launcher method headlessly, replacing only UI/IO."""
    import ast
    from types import SimpleNamespace as NS
    source = ast.parse((ROOT/'src/app.py').read_text(encoding='utf-8'))
    cls = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name=='Launcher')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name=='save_launch_sort')
    calls = []
    def commit(*args, **kwargs):
        calls.append(('commit', args[3], kwargs['expected_mtime']))
        if fake.fail:
            raise RegistrationError('CONFLICT')
        return {'saved':True}
    env = dict(CONFIG='config', LAUNCH_HOME='home', studio_core_root=lambda *_:'studio',
               processing_display=lambda _: NS(run_background=lambda fn,*a,**k: fn()),
               FilesOperationProgress=object(), MESSAGE='MESSAGE',
               commit_sorted_order=commit, RegistrationError=RegistrationError)
    exec(compile(ast.Module(body=[method], type_ignores=[]),'app.py','exec'),env)
    session = SortSession(); key=('p',''); session.set(key,'name')
    fake = NS(launch_sort=session, fail=True, filtered=True, mtime=123,
        _launch_sort_filtered=lambda _:fake.filtered,
        launch_sort_node=lambda _:node_for(doc), expander=lambda:NS(values={}),
        _launch_copy_protected=lambda:(('system','folders'),),
        reload=lambda **kw:calls.append(('reload',kw)),
        info_notice=lambda msg:calls.append(('info',msg)),
        error=lambda msg:calls.append(('error',msg)),
        _refresh_launch_sort_views=lambda key:calls.append(('refresh',key)))
    save = env['save_launch_sort']
    assert not save(fake,key) and not calls and session.mode(key)=='name'
    fake.filtered=False
    assert not save(fake,key) and session.mode(key)=='name'
    assert calls[-1][0]=='error'
    fake.fail=False
    assert save(fake,key) and session.mode(key) is None
    assert calls[-3][0]=='commit' and calls[-3][1]==['a','c','b','z']
    assert calls[-2]==('reload',{'force':True}) and calls[-1][0]=='info'
