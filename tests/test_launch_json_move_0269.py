"""Move UX contract: JSON-only drag/drop, stable order, Studio CLI integration."""
import ast
import json
from pathlib import Path
import os
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from launch_json_move import (MOVE_MIME, encode_source, decode_source,
                              drop_placement, exp_folder_placement)
from launch_menu_registration import (RegistrationError, prepare_move, commit_move,
                                      prepare_delete_many, commit_delete)


def node(item_id, *, parent='', kind='command', page='work', runtime=''):
    return {'source':'launch_json','kind':'folder' if kind == 'category' else 'file',
            'page_id':page,'item_id':item_id,'parent_item_id':parent,
            'node_id':f'item:{page}:{item_id}',
            'runtime_catalog':runtime,'row':{'item_kind':kind}}


def test_move_mime_has_no_uri_or_physical_file_path():
    assert MOVE_MIME.startswith('application/x-frb-launch-json-')
    value = encode_source('work', '日本語メニュー')
    assert decode_source(value) == ('work','日本語メニュー')
    assert b'file:///' not in value
    assert decode_source(b'invalid') is None
    assert decode_source(b'{}') is None
    assert decode_source(b'{"version":1,"page_id":"","item_id":"a"}') is None


def test_drop_positions_before_after_inside_and_blank():
    folder = node('home',kind='category')
    entry = node('leaf', parent='home')
    subfolder = node('sub',kind='category',parent='home')
    assert drop_placement(folder, entry, fraction=.1) == {
        'group_id':'work','parent_id':'home','position':'before','anchor_id':'leaf'}
    assert drop_placement(folder, entry, fraction=.9)['position']=='after'
    assert drop_placement(folder, subfolder, fraction=.5) == {
        'group_id':'work','parent_id':'sub','position':'end'}
    assert drop_placement(folder) == {'group_id':'work','parent_id':'home','position':'end'}
    assert exp_folder_placement(subfolder) == {
        'group_id':'work','parent_id':'sub','position':'end'}


def test_physical_runtime_and_noncategory_destinations_are_rejected():
    folder = node('home',kind='category')
    physical = {'source':'filesystem','kind':'folder','path':r'F:\\FRB'}
    runtime = node('runtime', parent='home',runtime='browser_bookmarks')
    leaf = node('leaf')
    assert drop_placement(physical) is None
    assert drop_placement(folder, physical) is None
    assert drop_placement(folder, runtime) is None
    assert drop_placement(folder, node('foreign',page='other')) is None
    assert drop_placement(leaf) is None
    assert exp_folder_placement(physical) is None
    assert exp_folder_placement(runtime) is None
    assert exp_folder_placement(leaf) is None


def test_virtual_list_header_click_sort_shared_but_physical_preserved():
    source = (ROOT/'src/expanded_view.py').read_text(encoding='utf-8')
    module = ast.parse(source)
    view = next(c for c in module.body if isinstance(c,ast.ClassDef) and
                c.name=='ExpandedLauncherView')
    header = next(m for m in view.body if isinstance(m,ast.FunctionDef) and
                  m.name=='_middle_header_clicked')
    # Global search must remain isolated; physical path still enters
    # sort_mode_for_header and set_middle_sort.
    assert isinstance(header.body[0],ast.If)
    assert isinstance(header.body[0].body[-1],ast.Return)
    segment = ast.get_source_segment(source,header)
    assert 'sort_mode_for_header' in segment and 'self.set_middle_sort(mode)' in segment
    assert 'rows.sort(key=lambda r: source_order' in source
    assert 'self.launcher.toggle_launch_sort(scope(self._virtual_directory_node), logical_column)' in segment
    assert 'visible=bool(mode)' in source and 'set_list_sort(header, column,' in source
    assert 'self.launcher.sort_search_column(logical_column)' in segment


def test_launch_disables_move_during_search_and_keeps_file_copy():
    source = (ROOT/'src/expanded_view.py').read_text(encoding='utf-8')
    assert 'self.middle_search.text().strip()' in source
    assert 'super().startDrag(supported_actions)' in source
    assert 'virtual_studio_target(hovered' in source
    assert 'sender=event.source()' in source
    exp = (ROOT/'src/remote_files_explorer.py').read_text(encoding='utf-8')
    # Authored Files Exp roots can reorder; descendants and PC remain static.
    assert 'item.setDragEnabled(registered)' in exp
    assert 'item.parent() is not None' in exp
    assert 'source != active_root' in exp
    assert 'virtual_studio_target(node' in exp
    assert 'exp_folder_placement(node, fraction=fraction)' in exp


def test_multi_delete_and_move_cli_on_temp_copy(tmp_path):
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio source and Node required')
    doc = json.loads((ROOT/'defaults/frb_launch_data.template.json').read_text('utf-8'))
    doc['items'].extend([
        {'item_id':'move_a','page_id':'work','parent_item_id':'',
         'item_kind':'category','title':'A','sort_order':990,'enabled':True},
        {'item_id':'move_b','page_id':'work','parent_item_id':'',
         'item_kind':'category','title':'B','sort_order':991,'enabled':True},
        {'item_id':'move_c','page_id':'work','parent_item_id':'',
         'item_kind':'category','title':'C','sort_order':992,'enabled':True},
        {'item_id':'leaf_test','page_id':'work','parent_item_id':'move_a',
         'item_kind':'command','title':'Leaf','sort_order':990,'enabled':True},
    ])
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    (tmp_path/'config').mkdir()
    file = tmp_path/'config'/'launch.json'
    file.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    physical = tmp_path/'physical_keep';physical.mkdir()
    (physical/'important.txt').write_text('keep',encoding='utf-8')
    before = file.read_bytes()
    plan = prepare_move(file,studio,'work','move_c',
                        {'group_id':'work','parent_id':'',
                         'position':'before','anchor_id':'move_b'})
    assert plan and file.read_bytes() == before
    committed = commit_move(plan)
    assert committed['status']=='COMMITTED'
    rows = json.loads(file.read_text('utf-8'))['items']
    group = sorted((r for r in rows if r.get('page_id')=='work' and
                    not r.get('parent_item_id')),
                   key=lambda r:r.get('sort_order',0))
    ids = [r['item_id'] for r in group]
    assert ids.index('move_a') < ids.index('move_c') < ids.index('move_b')
    plan = prepare_move(file,studio,'work','move_b',
                        {'group_id':'work','parent_id':'move_a','position':'end'})
    commit_move(plan)
    rows = json.loads(file.read_text('utf-8'))['items']
    assert next(r for r in rows if r.get('item_id')=='move_b')['parent_item_id']=='move_a'
    # Multi-delete is a single atomic ChangeSet, including descendants.
    plan = prepare_delete_many(file,studio,[('work','move_a'),('work','move_c')])
    assert plan['selected_count']==2
    assert plan['deleted']==4
    assert plan['descendants']==2
    commit_delete(plan)
    rows = json.loads(file.read_text('utf-8'))['items']
    assert not any(r.get('item_id') in {'move_a','move_b','move_c','leaf_test'} for r in rows)
    assert (physical/'important.txt').read_text('utf-8')=='keep'


def test_nested_selected_parent_and_child_delete_is_not_double_counted(tmp_path):
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio source and Node required')
    doc = json.loads((ROOT/'defaults/frb_launch_data.template.json').read_text('utf-8'))
    doc['items'] += [
        {'item_id':'test-parent','page_id':'work','parent_item_id':'',
         'item_kind':'category','title':'Parent','sort_order':990,'enabled':True},
        {'item_id':'test-child','page_id':'work','parent_item_id':'test-parent',
         'item_kind':'category','title':'Child','sort_order':991,'enabled':True},
        {'item_id':'test-leaf','page_id':'work','parent_item_id':'test-child',
         'item_kind':'command','title':'Leaf','sort_order':992,'enabled':True},
    ]
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    (tmp_path/'config').mkdir()
    file=tmp_path/'config'/'launch.json'
    file.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf-8')
    plan=prepare_delete_many(file,studio,
                             [('work','test-parent'),('work','test-child')])
    assert plan['deleted']==3  # not four: nested targets overlap
    assert plan['descendants']==1
    commit_delete(plan)
    remaining=json.loads(file.read_text('utf-8'))['items']
    assert not any(r.get('item_id') in {'test-parent','test-child','test-leaf'}
                   for r in remaining)


@pytest.mark.parametrize('fraction,position,parent,anchor', [
    (0.0, 'before', 'parent', 'target'),
    (.29, 'before', 'parent', 'target'),
    (.30, 'end', 'target', None),
    (.50, 'end', 'target', None),
    (.70, 'end', 'target', None),
    (.71, 'after', 'parent', 'target'),
    (.99, 'after', 'parent', 'target'),
])
def test_exp_category_zones_match_list(fraction, position, parent, anchor):
    directory = node('parent', kind='category')
    target = node('target', parent='parent', kind='category')
    expected = dict(group_id='work', parent_id=parent, position=position)
    if anchor:
        expected['anchor_id'] = anchor
    assert exp_folder_placement(target, fraction=fraction) == expected
    assert drop_placement(directory, target, fraction=fraction) == expected


@pytest.mark.parametrize('fraction', [.1, .5, .9])
def test_exp_page_heading_is_not_an_item_anchor(fraction):
    page = dict(source='launch_json', kind='page', page_id='work', item_id='')
    alias = node('__browser_bookmarks_root', kind='category', page='system')
    alias['kind'] = 'page'
    assert exp_folder_placement(page, fraction=fraction) == dict(
        group_id='work', parent_id='', position='end')
    assert exp_folder_placement(alias, fraction=fraction) == dict(
        group_id='system', parent_id='__browser_bookmarks_root', position='end')


def test_exp_actual_target_handler_uses_row_zones_and_guards():
    # Exercise the actual UI routing method without needing Windows or Qt.
    from types import SimpleNamespace as NS
    from launch_json_move import move_destination_allowed, registered_root_reorder_placement
    from launch_virtual_tree import virtual_studio_target
    from unittest.mock import Mock
    code = (ROOT/'src/remote_files_explorer.py').read_text('utf-8')
    method = next(n for n in ast.walk(ast.parse(code)) if isinstance(n, ast.FunctionDef)
                  and n.name == 'launch_move_target_at')
    env = dict(MOVE_MIME=MOVE_MIME, decode_source=decode_source,
               virtual_studio_target=virtual_studio_target,
               exp_folder_placement=exp_folder_placement,
               registered_root_reorder_placement=registered_root_reorder_placement,
               move_destination_allowed=move_destination_allowed, _DATA_ROLE=1)
    exec(compile(ast.Module(body=[method], type_ignores=[]), 'remote_files_explorer.py', 'exec'), env)
    def row(i, parent=''):
        return dict(page_id='work', item_id=i, item_kind='category', parent_item_id=parent)
    target = node('target', parent='parent', kind='category')
    index = NS(isValid=lambda: True)
    tree = NS(indexAt=lambda _: index, visualRect=lambda _: NS(top=lambda: 100, height=lambda: 20),
              _active_registered_root_drag=None)
    launcher = NS(launch_json_move_sender_valid=lambda s: s is tree,
                  pages=[dict(page_id='work')],
                  authored_items=[row('parent'), row('target','parent'), row('moving','parent'), row('desc','moving')],
                  launch_sort=NS(mode=Mock(return_value=None)))
    owner = NS(_launcher=launcher, tree=tree, model=NS(itemFromIndex=lambda _: NS(data=lambda _: {'virtual':target})))
    mime = NS(hasFormat=lambda k:k==MOVE_MIME, data=lambda _:encode_source('work','moving'))
    call = lambda y: env[method.name](owner, NS(y=lambda:y), mime, tree)
    assert call(102) == dict(group_id='work', parent_id='parent', position='before', anchor_id='target')
    assert call(110) == dict(group_id='work', parent_id='target', position='end')
    assert call(118) == dict(group_id='work', parent_id='parent', position='after', anchor_id='target')
    launcher.launch_sort.mode.side_effect=lambda scope: scope==('work','parent')
    assert call(102) is None and call(118) is None
    assert call(110)['position']=='end'
    launcher.launch_sort.mode.side_effect=None
    target.update(node('desc', parent='moving', kind='category'))
    assert all(call(y) is None for y in (102,110,118))
    target.update(node('moving', parent='parent', kind='category'))
    assert all(call(y) is None for y in (102,110,118))


def test_exp_nested_edge_moves_persist_with_real_studio(tmp_path):
    studio = os.environ.get('FRB_STUDIO_TEST_ROOT')
    if not studio or not shutil.which('node'):
        pytest.skip('Studio source and Node required')
    doc = json.loads((ROOT/'defaults/frb_launch_data.template.json').read_text('utf-8'))
    for i, (name, parent, kind) in enumerate([
        ('exp-parent', '', 'category'), ('exp-moving', 'exp-parent', 'category'),
        ('exp-leaf', 'exp-parent', 'command'), ('exp-target', 'exp-parent', 'category'),
        ('exp-child', 'exp-moving', 'command'),
    ]):
        doc['items'].append(dict(item_id=name,page_id='work',parent_item_id=parent,
                                 item_kind=kind,title=name,sort_order=990+i,enabled=True))
    shutil.copytree(ROOT/'defs',tmp_path/'defs')
    (tmp_path/'config').mkdir()
    path=tmp_path/'config'/'launch.json'
    path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf-8')
    target=node('exp-target',parent='exp-parent',kind='category')
    for fraction, expected in [(.9,['exp-leaf','exp-target','exp-moving']),
                               (.1,['exp-leaf','exp-moving','exp-target'])]:
        before=path.read_bytes()
        plan=prepare_move(path,studio,'work','exp-moving',exp_folder_placement(target,fraction=fraction))
        assert plan and path.read_bytes()==before
        assert commit_move(plan)['status']=='COMMITTED'
        rows=json.loads(path.read_text('utf-8'))['items']
        siblings=sorted((r for r in rows if r.get('page_id')=='work' and r.get('parent_item_id')=='exp-parent'),key=lambda r:r['sort_order'])
        assert [r['item_id'] for r in siblings]==expected
        assert next(r for r in rows if r['item_id']=='exp-child')['parent_item_id']=='exp-moving'
