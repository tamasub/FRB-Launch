"""Promote one existing Qiita document; retain body, ID and existing image references."""
import argparse, json, os, re, tempfile
from pathlib import Path

def upgrade(path):
    path=Path(path); original=path.read_bytes(); data=json.loads(original.decode('utf-8-sig'))
    view=data.get('view_def'); raw=data.get('body')
    if not isinstance(view,dict) or view.get('editor')!='generic_editor' or not isinstance(raw,str): raise ValueError('Qiita Forger文書が必要です')
    actions=view.get('actions',[])
    old=[a for a in actions if a.get('id')=='publish' and a.get('script')=='./publish.py']
    if not old:
        if re.search(r'^actions:.*qiita\.publish',raw,re.M): return False
        raise ValueError('旧Qiita Actionが見つかりません')
    if len(old)!=1: raise ValueError('旧Actionが重複しています')
    m=re.match(r'\A---(\r?\n)(.*?)(?:\r?\n)---(?=\r?\n|$)',raw,re.S)
    if not m: raise ValueError('Front Matterが必要です')
    eol=m[1];lines=m[2].splitlines()
    if any(re.match(r'^actions:',line) for line in lines): raise ValueError('actionsが既にあります。手動で確認してください')
    lines=[line for line in lines if not re.fullmatch(r'publish_target:[ \t]*(?:"qiita"|qiita|\'qiita\')',line)]
    lines.append('actions: ["qiita.publish"]')
    # New pastes can use hash storage without changing existing folder references.
    if not any(line.startswith('image_storage_mode:') for line in lines): lines.append('image_storage_mode: "hash"')
    data['body']='---'+eol+eol.join(lines)+eol+'---'+raw[m.end():]
    view['actions']=[a for a in actions if a not in old]
    for v in view.get('views',[]):
        for section in v.get('sections',[]):
            for f in section.get('fields',[]):
                if f.get('field')=='body': f['propertyDefinitions']=[d for d in f.get('propertyDefinitions',[]) if d.get('key')!='publish_target']
    backup=path.with_name(path.name+'.before-production.bak')
    if not backup.exists():
        with backup.open('xb') as f:f.write(original)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8',newline='\n') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
        if path.read_bytes()!=original: raise ValueError('文書が変更されました。閉じて再実行してください')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return True

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('document');args=p.parse_args();print('移行完了' if upgrade(args.document) else '移行済み')
