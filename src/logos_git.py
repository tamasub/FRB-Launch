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
