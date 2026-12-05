from pathlib import Path
import json
import pytest
from forger_templates import DEFAULT_TEMPLATE, template_entries, template_label, template_root, checked_template
from windows_shellnew import create_new_item, suggest_name


def test_catalog_and_copy(tmp_path):
    root=template_root(tmp_path);root.mkdir(parents=True)
    (root/DEFAULT_TEMPLATE).write_bytes(b'{}')
    qiita=root/'Qiita Article Template.json';qiita.write_bytes(b'{"body":"template"}\n')
    sub=root/'Work';sub.mkdir();(sub/'Meeting Template.json').write_bytes(b'{}')
    (root/'Empty').mkdir();(root/'old.bak').write_bytes(b'{}')
    entries=template_entries(root)
    assert [x[0] for x in entries]==['Work','Qiita Article']
    assert entries[0][2][0][0]=='Meeting'
    dest=tmp_path/'articles';dest.mkdir();before=qiita.read_bytes()
    for expected in ['Qiita Article.json','Qiita Article (2).json']:
        name=suggest_name(dest,template_label(qiita),'.json');assert name==expected
        out=create_new_item(dest,name,'template',template=checked_template(root,qiita))
        assert out.read_bytes()==before
    with pytest.raises(FileExistsError):create_new_item(dest,'qiita article.json','template',template=qiita)
    assert qiita.read_bytes()==before
    # Discovered each time the menu is built, no registry edit.
    (root/'Zenn Article Template.json').write_bytes(b'{}')
    assert [x[0] for x in template_entries(root)]==['Work','Qiita Article','Zenn Article']


def test_reject_outside_and_link(tmp_path):
    root=template_root(tmp_path);root.mkdir(parents=True)
    outside=tmp_path/'outside.json';outside.write_text('{}')
    with pytest.raises(ValueError):checked_template(root,outside)
    try:(root/'link.json').symlink_to(outside)
    except OSError:pytest.skip('symlink unavailable')
    assert template_entries(root)==[]
    with pytest.raises(ValueError):checked_template(root,root/'link.json')


def test_installed_templates():
    home=Path(__file__).resolve().parents[1];root=template_root(home)
    for name in [DEFAULT_TEMPLATE,'Qiita Article Template.json']:
        doc=json.loads((root/name).read_text(encoding='utf8'))
        assert 'title' not in doc
        assert [f['field'] for f in doc['view_def']['views'][0]['sections'][0]['fields']]==['body']
        assert doc['body'].startswith('---\ntitle:')
        if name==DEFAULT_TEMPLATE:assert 'qiita.publish' not in doc['body']
        else:assert 'actions: ["qiita.publish"]' in doc['body'] and 'qiita_id: ""' in doc['body']
