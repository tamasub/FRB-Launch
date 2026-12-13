"""Definition-only work documents; no real Git or user-data mutation."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock
from urllib.request import urlopen
import pytest

LAUNCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAUNCH/'src'))
sys.path.insert(0, str(LAUNCH.parent/'FRB_Studio/container'))
from logos_launch import open_host
from logos_menu import attach, ITEM_ID, GIT_ITEM_ID
from launch_virtual_tree import virtual_lookup_node, virtual_execution_row
from logos.engine.work_document import load_document


def config(host):
    with urlopen(host.url+'api/config', timeout=5) as r:
        return json.load(r)


def test_my_work_projects_two_distinct_items():
    original = {'pages': [{'page_id': 'work', 'title': 'My Work'}], 'items': []}
    runtime = attach(original)
    assert original['items'] == [] and attach(runtime) == runtime
    assert [r['item_id'] for r in runtime['items']] == [ITEM_ID, GIT_ITEM_ID]
    row = virtual_lookup_node(original['pages'], original['items'], 'work', GIT_ITEM_ID, runtime['items'])
    assert row['runtime_catalog'] == 'logos_console'
    assert virtual_execution_row([], runtime['items'], 'work', GIT_ITEM_ID)['launch_actions'] == [
        {'launch_action_type': 'LogosConsole', 'launch_logos_document': 'git_work.json'}]


def test_template_and_external_document_no_execution(tmp_path):
    runner = Mock(side_effect=AssertionError('open must not execute'))
    empty = open_host(LAUNCH, tmp_path, git_runner=runner)
    template = open_host(LAUNCH, tmp_path, git_runner=runner, document_path='git_work.json')
    path = tmp_path/'任意の業務.json'
    obj = {'type': 'logos', 'version': '0.1', 'title': '別の作業', 'blocks': [
        {'command': 'Git.Push(FRB)'}, {'command': 'Git.Status(FRB_Studio)'}]}
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8-sig')
    external = open_host(LAUNCH, tmp_path, git_runner=runner, document_path=path)
    try:
        assert config(empty)['document'] is None and config(empty)['example'] == ''
        expected = load_document(LAUNCH.parent/'FRB_Studio/container/logos/templates/git_work.json')
        assert config(template)['document'] == expected and config(template)['example'] == ''
        assert len(expected['blocks']) == 4
        assert config(external)['document'] == obj
        runner.assert_not_called()
        assert not (tmp_path/'UserConfig/logos_history.json').exists()
    finally:
        for host in (empty, template, external): host.close()


@pytest.mark.parametrize('doc', [None, {}, {'type':'logos','version':'99','title':'x','blocks':[]},
    {'type':'logos','version':'0.1','title':'x','blocks':[{'command':'\n'}]},
    {'type':'logos','version':'0.1','title':'x','blocks':[{'command':123}]}])
def test_invalid_document_rejected(tmp_path, doc):
    path = tmp_path/'bad.json'
    path.write_text(json.dumps(doc), encoding='utf-8')
    with pytest.raises(ValueError): load_document(path)
