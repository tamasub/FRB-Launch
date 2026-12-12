"""Logos adapter for the existing Git implementation and native confirmation."""
from forge_git_contract import git_confirmation_sections
from context_menu_actions import read_git_commit_options, selected_git_commit_options, git_commit_preview, commit_tracked_changes


def prepare(config, ids):
    options=read_git_commit_options(config)
    if not ids or len(ids)!=len(set(ids)):
        raise ValueError('リポジトリを重複なく指定してください')
    rows=[]
    for ident in ids:
        selected=selected_git_commit_options(options,ident)
        preview=git_commit_preview(selected,allow_empty=True)
        name=next(r['name'] for r in options['repositories'] if r['id']==ident)
        rows.append({'id':ident,'name':name,**preview})
    if len({r['repository'] for r in rows})!=len(rows):
        raise ValueError('同じリポジトリが重複しています')
    return rows


def sections(rows,message):
    result=[dict(type='field',caption='コミットメッセージ',value=message,emphasis=True)]
    for row in rows:
        shared=git_confirmation_sections(f"{row['name']} [{row['repository']}]",message,row['changes'] or ['変更なし（スキップ）'],caption=f"変更対象 {len(row['changes'])}件")
        result.extend([shared[0],shared[2]])
    result.append(dict(type='warning' if rows[0]['include_untracked'] else 'text',value='未追跡ファイルも対象です。' if rows[0]['include_untracked'] else '未追跡ファイルは追加しません。'))
    result.append(dict(type='text',value='ZIPはコメントの元のみ。展開・Pushは行いません。途中失敗時は残りを中止します。'))
    return result


def result(rows, message, status):
    return {'columns':['リポジトリ','結果','詳細'],'rows':rows,'trace':[], 'completion':message,'outcome':status}


def run_batch(config, rows, message, report=lambda *_:None):
    # Re-read all target status before any staging. Never silently add a new candidate.
    current=prepare(config,[r['id'] for r in rows])
    if current!=rows:
        raise ValueError('確認後にGit設定または変更候補が変わりました。再実行してください')
    outcomes=[]; failed=False
    for i,row in enumerate(rows):
        if failed:
            outcomes.append([row['name'],'未実行','先行リポジトリの失敗']); continue
        if not row['changes']:
            outcomes.append([row['name'],'スキップ','変更なし']); continue
        try:
            report({'type':'MESSAGE','message':f"Gitコミット中 ({i+1}/{len(rows)}) {row['name']}"})
            selected={'enabled':True,'repository_path':str(row['repository']),'include_untracked':row['include_untracked']}
            if git_commit_preview(selected,allow_empty=True)['changes']!=row['changes']:
                raise ValueError('確認後に変更候補が変わりました')
            committed=commit_tracked_changes(row['repository'],message,include_untracked=row['include_untracked'])
            outcomes.append([row['name'],'成功',committed])
        except Exception as exc:
            failed=True; outcomes.append([row['name'],'失敗',str(exc)])
    return result(outcomes,'Gitコミット一括処理失敗（成功済みは維持）' if failed else 'Gitコミット一括処理完了','error' if failed else 'success')


def execute_confirmed(rows, message, *, confirm, execute):
    """One approval for a frozen batch; no mutation for cancel or all-clean."""
    if not any(r['changes'] for r in rows):
        return result([[r['name'],'スキップ','変更なし'] for r in rows], '変更なし（コミットなし）','success')
    if not confirm(sections(rows,message)):
        return result([[r['name'],'未実行','キャンセル'] for r in rows], '実行をキャンセルしました','cancelled')
    return execute()


# Push only the approved HEAD to the configured upstream branch, never force.
def prepare_push(config, ids):
    from context_menu_actions import _git
    rows = prepare(config, ids)
    out = []
    for row in rows:
        repo = row['repository']
        branch = _git(repo, 'symbolic-ref', '--quiet', '--short', 'HEAD').strip()
        remote = _git(repo, 'config', '--get', f'branch.{branch}.remote').strip()
        ref = _git(repo, 'config', '--get', f'branch.{branch}.merge').strip()
        if not remote or remote == '.' or remote.startswith('-') or not ref.startswith('refs/heads/') or '\n' in ref:
            raise ValueError(f"{row['name']}: 有効な上流ブランチが必要です")
        _git(repo, 'check-ref-format', ref)
        urls = _git(repo, 'remote', 'get-url', '--push', '--all', remote).splitlines()
        if len(urls) != 1:
            raise ValueError(f"{row['name']}: Push先は1件に限定してください")
        # A mirror remote can override ordinary ref selection. Refuse it.
        mirror = _git(repo, 'config','--type=bool','--default=false','--get',f'remote.{remote}.mirror').strip()
        if mirror == 'true':
            raise ValueError(f"{row['name']}: mirror Pushは対象外です")
        head = _git(repo, 'rev-parse', '--verify', 'HEAD').strip()
        out.append({k:row[k] for k in ('id','name','repository')} | {'branch':branch,'remote':remote,'ref':ref,'head':head,'url':urls[0]})
    return out


def push_sections(rows):
    def destination(url):
        import re
        url = re.sub(r'^(\w[\w+.-]*://)[^/]*@', r'\1[認証情報]@', url)
        return url.split('?',1)[0].split('#',1)[0]
    return [dict(type='field', caption=r['name'], value=f"{r['repository']}\n{r['branch']} → {r['remote']}/{r['ref'].removeprefix('refs/heads/')}\nHEAD: {r['head'][:12]}\n送信先: {destination(r['url'])}") for r in rows] + [dict(type='warning',value='コミット済みの変更のみ送信します。強制Push・Commit・上流設定は行いません。途中失敗時は残りを中止します。')]


def run_push_batch(config, rows, report=lambda *_:None):
    from context_menu_actions import _git
    if prepare_push(config,[r['id'] for r in rows]) != rows:
        raise ValueError('確認後にPush対象が変わりました。再実行してください')
    outcomes=[]; failed=False
    for i,r in enumerate(rows):
        if failed:
            outcomes.append([r['name'],'未実行','先行リポジトリの失敗']);continue
        try:
            if prepare_push(config,[r['id']]) != [r]: raise ValueError('確認後にPush対象が変わりました')
            report({'type':'MESSAGE','message':f"Git Push中 ({i+1}/{len(rows)}) {r['name']}"})
            output=_git(r['repository'],'-c','push.followTags=false','-c','push.recurseSubmodules=no','push','--porcelain','--no-follow-tags','--recurse-submodules=no','--',r['remote'],r['head']+':'+r['ref'],timeout=120)
            unchanged=any(line.startswith('=\t') for line in output.splitlines())
            outcomes.append([r['name'],'スキップ' if unchanged else '成功','送信済み' if unchanged else 'Push完了'])
        except Exception as exc:
            failed=True
            # Do not expose credentials that may be embedded in remote URLs.
            detail=str(exc).replace(r['url'],'[Push先]')
            import re
            detail=re.sub(r'(https?://)[^/\s@]+@',r'\1[認証情報]@',detail)
            outcomes.append([r['name'],'失敗',detail])
    return result(outcomes,'Git Push一括処理失敗（成功済みは維持）' if failed else 'Git Push一括処理完了','error' if failed else 'success')


def execute_push_confirmed(rows, *, confirm, execute):
    if not confirm(push_sections(rows)):
        return result([[r['name'],'未実行','キャンセル'] for r in rows],'実行をキャンセルしました','cancelled')
    return execute()
