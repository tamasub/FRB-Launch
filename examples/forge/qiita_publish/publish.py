"""Forger Action: publish.py input.json result.json; --preview document.json is offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from datetime import datetime, timezone
from article_core import prepare, image_config, github_target
from clients import Qiita, GitHubImages, ApiError

HERE=Path(__file__).resolve().parent

def progress(message):
    print('FRB_PROGRESS '+json.dumps({'type':'MESSAGE','message':message},ensure_ascii=False),flush=True)

def config_load():
    return json.loads((HERE/'publish_config.json').read_text(encoding='utf-8-sig'))

def read_document(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def describe(plan,user=None,existing=None):
    p=plan.payload
    lines=['投稿先: Qiita','アカウント: '+str(user or '（未認証・オフライン確認）'),'操作: '+('更新 '+plan.article_id if plan.article_id else '新規投稿（ID未設定）'), '公開範囲: '+('限定共有（URLを知る人は閲覧可能）' if p['private'] else '全体公開'), 'タイトル: '+p['title'],'タグ: '+', '.join(t['name'] for t in p['tags'])]
    if existing: lines.append('更新対象の現在のタイトル: '+str(existing.get('title','')))
    if not plan.article_id: lines.append('新規投稿です。以前の投稿を更新する場合は qiita_id を設定してください。')
    lines.append(f'公開対象のローカル画像: {len(plan.assets)}件（内容SHA-256で重複排除）')
    if plan.assets:
        lines.append('注意: 記事が限定共有でも、GitHub画像自体は一般公開されます。記事投稿が失敗しても画像は公開されたままになります。')
        for a in plan.assets: lines += [str(a.path), '  → '+a.url]
    lines += ['','--- 投稿する本文（変換済み） ---',p['body']]
    return '\n'.join(lines)

def confirm(text):
    # Separate per-publication confirmation, because existing Forger host only
    # authorizes script execution, not article / image publication.
    import tkinter as tk
    from tkinter.scrolledtext import ScrolledText
    root=tk.Tk();root.title('FRB — Qiita 投稿内容の確認');root.geometry('850x660');root.minsize(520,400)
    root.attributes('-topmost',True)
    result=False
    tk.Label(root,text='公開対象を確認してから投稿してください',font=('Yu Gothic UI',12,'bold')).pack(pady=8)
    box=ScrolledText(root,wrap='word',font=('Yu Gothic UI',10));box.pack(fill='both',expand=True,padx=12,pady=4);box.insert('1.0',text);box.configure(state='disabled')
    row=tk.Frame(root);row.pack(fill='x',padx=12,pady=10)
    checked=tk.BooleanVar(value=False)
    def accept():
        nonlocal result
        if checked.get(): result=True;root.destroy()
    yes=tk.Button(row,text='投稿実行',state='disabled',command=accept,width=12);yes.pack(side='right')
    tk.Button(row,text='キャンセル',command=root.destroy,width=12).pack(side='right',padx=6)
    tk.Checkbutton(row,text='公開範囲と画像を確認しました',variable=checked,command=lambda:yes.configure(state='normal' if checked.get() else 'disabled')).pack(side='left')
    root.protocol('WM_DELETE_WINDOW',root.destroy);root.bind('<Escape>',lambda e:root.destroy());root.mainloop();return result

def journal_path():
    state=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'FRBLaunch' / 'ArticlePublisher'
    state.mkdir(parents=True,exist_ok=True)
    return state/'publish_receipts.sqlite3'

def open_journal(path):
    db=sqlite3.connect(path,timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS publication_attempts (attempt_key TEXT PRIMARY KEY, account TEXT NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL, article_id TEXT, url TEXT, timestamp TEXT NOT NULL)')
    return db

def now(): return datetime.now(timezone.utc).isoformat()

def attempt_key(plan,account):
    raw=json.dumps([account,plan.article_id,plan.payload],ensure_ascii=False,sort_keys=True).encode('utf8')
    return hashlib.sha256(raw).hexdigest()

def execute(plan,config,*,qiita=None,github=None,approval=confirm,journal=None):
    progress('Qiita認証を確認中')
    qiita=qiita or Qiita(config)
    user=qiita.user();account=user.get('id')
    if not isinstance(account,str) or not account: raise ValueError('Qiitaアカウントが確認できません')
    existing=None
    if plan.article_id:
        existing=qiita.get(plan.article_id)
        if existing.get('user',{}).get('id')!=account: raise ValueError('ログインユーザーの記事ではありません')
        if existing.get('private') is False and plan.payload['private'] is True:
            raise ValueError('公開記事を限定共有へ戻す処理は行いません')
    if plan.assets:
        github=github or GitHubImages(github_target(config));github.validate()
    key=attempt_key(plan,account)
    db=open_journal(journal or journal_path())
    try:
        if not plan.article_id:
            prior=db.execute('SELECT state,article_id,url FROM publication_attempts WHERE attempt_key=?',(key,)).fetchone()
            if prior: raise ValueError('同じ新規投稿は実行済みまたは結果不明です。Qiita上を確認し、更新なら qiita_id を設定してください。 '+str(prior[1] or '')+' '+str(prior[2] or ''))
        if not approval(describe(plan,account,existing)):
            return None
        # All files were read/hashed before confirmation; upload those exact bytes.
        for i,asset in enumerate(plan.assets,1):
            progress(f'公開画像 {i}/{len(plan.assets)} を確認中')
            created=github.ensure(asset)
            print(('新規収録: ' if created else '既存画像再利用: ')+asset.remote,flush=True)
        if plan.article_id:
            # Prevent overwriting a remote revision that changed during confirmation/upload.
            current=qiita.get(plan.article_id)
            if current.get('updated_at')!=existing.get('updated_at'):
                raise ValueError('確認後にQiita記事が更新されました。再確認してください')
        # Persist intent before a non-idempotent POST; ambiguous network errors
        # must not lead to blind retry. PATCH is identified by the article ID.
        with db:
            if plan.article_id:
                db.execute('INSERT OR REPLACE INTO publication_attempts VALUES (?,?,?,?,?,?,?)',(key,account,plan.payload['title'],'pending',plan.article_id,None,now()))
            else:
                db.execute('INSERT INTO publication_attempts VALUES (?,?,?,?,?,?,?)',(key,account,plan.payload['title'],'pending',None,None,now()))
        progress('Qiitaへ記事を送信中')
        try:
            response=qiita.publish(plan)
        except ApiError as e:
            if e.status in (400,401,403,404,422,429):
                # Explicit HTTP rejection, not an uncertain transport failure.
                with db: db.execute('DELETE FROM publication_attempts WHERE attempt_key=?',(key,))
            raise
        article_id=response.get('id');url=response.get('url')
        if not isinstance(article_id,str) or not article_id or not isinstance(url,str) or not url.startswith('https://qiita.com/'):
            raise ValueError('投稿結果のID/URLを確認できません。再投稿する前にQiitaを確認してください')
        with db: db.execute('UPDATE publication_attempts SET state=?,article_id=?,url=?,timestamp=? WHERE attempt_key=?',('success',article_id,url,now(),key))
        return response
    finally: db.close()

def result(path,message,detail=''):
    Path(path).write_text(json.dumps({'message':message,'detail':detail},ensure_ascii=False,indent=2),encoding='utf8')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--preview',action='store_true');p.add_argument('input');p.add_argument('output',nargs='?');args=p.parse_args(argv)
    if not args.preview and not args.output: p.error('Actionには result.json が必要です')
    try:
        config=config_load();snapshot=read_document(args.input);plan=prepare(snapshot,config,image_config(config,HERE))
        if args.preview:
            text=describe(plan);print(text);return 0
        response=execute(plan,config)
        if response is None:
            result(args.output,'投稿をキャンセルしました');return 0
        detail='記事URL: '+response['url']+'\nqiita_id: '+response['id']+'\n新規投稿なら、再投稿する前に qiita_id を文書ヘッダーに設定して保存してください。\n元のJSONは変更していません。'
        print(detail,flush=True);result(args.output,'Qiita投稿完了',detail);return 0
    except Exception as e:
        # Do not print raw HTTP bodies, traceback or credential file contents.
        import yaml
        message='Front Matter のYAML形式を確認してください' if isinstance(e,yaml.YAMLError) else str(e) if isinstance(e,(ValueError,ApiError,FileNotFoundError,RuntimeError)) else type(e).__name__+'：処理に失敗しました'
        print(message,flush=True)
        if args.output and not args.preview: result(args.output,'Qiita投稿失敗',message+'\n通信エラー時は再投稿の前にQiita上を確認してください。公開済み画像は自動削除しません。')
        return 1

if __name__=='__main__': raise SystemExit(main())
