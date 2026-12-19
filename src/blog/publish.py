"""Forger Action: publish.py input.json result.json; --preview document.json is offline."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import re
from uuid import uuid4
from datetime import datetime, timezone
from article_core import prepare, image_config
from clients import Qiita, ApiError
from git_images import GitImages
from forge_git_contract import git_confirmation_sections

HERE=Path(__file__).resolve().parent

def progress(message):
    print('FRB_PROGRESS '+json.dumps({'type':'MESSAGE','message':message},ensure_ascii=False),flush=True)

def config_load():
    launch=HERE.parents[1]
    user=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'FRBLaunch' / 'UserConfig' / 'blog_publish.json'
    for candidate in (user,launch/'config'/'blog_publish.json',launch/'defaults'/'blog_publish.json'):
        if candidate.is_file(): return json.loads(candidate.read_text(encoding='utf-8-sig'))
    raise ValueError('blog_publish.json が見つかりません')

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

def journal_path():
    state=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'FRBLaunch' / 'ArticlePublisher'
    return state/'publish_receipts.sqlite3'

def open_journal(path):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS publication_attempts (attempt_key TEXT PRIMARY KEY, account TEXT NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL, article_id TEXT, url TEXT, timestamp TEXT NOT NULL)')
    return db

def now(): return datetime.now(timezone.utc).isoformat()

def inspect_publication(plan,config,*,qiita=None,github=None,journal=None):
    """Preflight may restore missing identical local published copies; no Git commit/push or API writes."""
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
    progress('Git同期対象を確認中')
    github=github or GitImages(config);github.validate()
    sync=github.preview(plan.assets)
    message='Qiita投稿: '+ ' '.join(plan.payload['title'].splitlines())
    # Bind the approval to the exact article, image bytes, account, repository,
    # branch and all current committed/uncommitted changes.
    material=[config,plan.payload,plan.article_id,account,existing and existing.get('updated_at'),
              [(str(a.path),a.digest,a.remote,a.url) for a in plan.assets],sync,message]
    seal=hashlib.sha256(json.dumps(material,ensure_ascii=False,sort_keys=True).encode('utf8')).hexdigest()
    fields=[dict(type='field',caption='投稿先',value='Qiita / '+account+' / '+('限定共有' if plan.payload['private'] else '全体公開')+' / '+('更新' if plan.article_id else '新規投稿'),emphasis=True),
            dict(type='field',caption='記事タイトル',value=plan.payload['title']),
            dict(type='field',caption='タグ',value=', '.join(t['name'] for t in plan.payload['tags']))]
    fields+=git_confirmation_sections(sync['root'],message,sync['changes'],caption='未コミット')
    fields += [dict(type='list',caption='コミット済み・未同期',items=sync['pending']),
               dict(type='list',caption='新規収録画像',items=[str(a.path.name) for a in plan.assets if a.remote in sync['new']]),
               dict(type='list',caption='同期除外（本文外の未公開画像・ローカルに保持）',items=sync.get('excluded_images',[])),
               dict(type='warning',value='同期除外画像を除き、未追跡ファイル・削除を含む上記の変更をコミットし、未同期の履歴と一緒にPushします。GitHub上では一般公開されます。'),
               dict(type='text',value='Git同期成功後にQiitaへ投稿します。投稿に失敗しても同期済みの変更は公開されたままです。'),
               dict(type='details',caption='詳細情報',value='リポジトリ: '+sync['root']+'\nブランチ: '+sync['target'][2]+'\n'+describe(plan,account,existing))]
    return qiita,github,account,existing,sync,message,{'seal':seal,'title':'Qiita 投稿 — 実行確認','question':'Git同期とQiita投稿を実行しますか？','yes_text':'同期して投稿','sections':fields}


def execute(plan,config,*,qiita=None,github=None,approval,journal=None):
    qiita,github,account,existing,sync,message,confirmation=inspect_publication(plan,config,qiita=qiita,github=github,journal=journal)
    key=uuid4().hex
    db=open_journal(journal or journal_path())
    try:
        if not approval(confirmation):
            return None
        progress('Git変更のCommit・Push・公開画像の確認中')
        created=github.ensure_all(plan.assets,approved=sync,message=message)
        for asset in plan.assets:
            print(('新規収録: ' if asset.remote in created else '既存画像再利用: ')+asset.remote,flush=True)
        if plan.article_id:
            # Prevent overwriting a remote revision that changed during confirmation/upload.
            current=qiita.get(plan.article_id)
            if current.get('updated_at')!=existing.get('updated_at'):
                raise ValueError('確認後にQiita記事が更新されました。再確認してください')
        # Persist intent before a non-idempotent POST; ambiguous network errors
        # must not lead to blind retry. PATCH is identified by the article ID.
        with db:
            db.execute('INSERT INTO publication_attempts VALUES (?,?,?,?,?,?,?)',(key,account,plan.payload['title'],'pending',plan.article_id,None,now()))
        progress('Qiitaへ記事を送信中')
        try:
            response=qiita.publish(plan)
        except ApiError as e:
            if e.status in (400,401,403,404,422,429):
                # Explicit HTTP rejection, not an uncertain transport failure.
                with db: db.execute('DELETE FROM publication_attempts WHERE attempt_key=?',(key,))
            raise
        article_id=response.get('id');url=response.get('url')
        if not isinstance(article_id,str) or not re.fullmatch(r'[0-9a-f]{20}',article_id) or not isinstance(url,str) or not url.startswith('https://qiita.com/'):
            raise ValueError('投稿結果のID/URLを確認できません。再投稿する前にQiitaを確認してください')
        with db: db.execute('UPDATE publication_attempts SET state=?,article_id=?,url=?,timestamp=? WHERE attempt_key=?',('success',article_id,url,now(),key))
        return response
    finally: db.close()

def result(path,message,detail='',property_updates=None):
    payload={'message':message,'detail':detail}
    if property_updates is not None: payload['property_updates']=property_updates
    Path(path).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);mode=p.add_mutually_exclusive_group();mode.add_argument('--preview',action='store_true');mode.add_argument('--prepare',action='store_true');p.add_argument('input');p.add_argument('output',nargs='?');args=p.parse_args(argv)
    if not args.preview and not args.output: p.error('Actionには result.json が必要です')
    try:
        config=config_load();snapshot=read_document(args.input);plan=prepare(snapshot,config,image_config(config,HERE))
        if args.preview:
            text=describe(plan);print(text);return 0
        if args.prepare:
            confirmation=inspect_publication(plan,config)[-1]
            Path(args.output).write_text(json.dumps(confirmation,ensure_ascii=False),encoding='utf8')
            return 0
        # Only the Launch host creates this sidecar after its shared native
        # confirmation. Never accept authorization from document properties.
        approved_path=Path(args.input).parent/'approved.json'
        if not approved_path.is_file():
            raise ValueError('Forgerの共通確認画面から投稿してください（承認情報なし）')
        approved=json.loads(approved_path.read_text(encoding='utf8'))
        def approval(current):
            if approved.get('seal')!=current['seal']:
                raise ValueError('確認後に投稿内容またはGit状態が変わりました。再実行してください')
            return True
        response=execute(plan,config,approval=approval)
        if response is None:
            result(args.output,'投稿をキャンセルしました');return 0
        detail='記事URL: '+response['url']+'\nqiita_id: '+response['id']+'\n記事IDを編集中の文書プロパティへ返します。Forgerの保存結果を確認してください。'
        print(detail,flush=True);result(args.output,'Qiita投稿完了',detail,{'qiita_id':response['id']});return 0
    except Exception as e:
        # Do not print raw HTTP bodies, traceback or credential file contents.
        import yaml
        message='Front Matter のYAML形式を確認してください' if isinstance(e,yaml.YAMLError) else str(e) if isinstance(e,(ValueError,ApiError,FileNotFoundError,RuntimeError)) else type(e).__name__+'：処理に失敗しました'
        print(message,flush=True)
        guidance=('Qiitaが投稿内容を拒否しました。上記の理由を確認してください。同名記事がある場合はQiita上の記事IDを確認してください（自動更新は行いません）。'
                  if isinstance(e,ApiError) and e.status==422 else '通信エラー時は再投稿の前にQiita上を確認してください。')
        if args.output and not args.preview: result(args.output,'Qiita投稿失敗',message+'\n'+guidance+'公開済み画像は自動削除しません。')
        return 1

if __name__=='__main__': raise SystemExit(main())
