"""Native authorization boundary for the single Forge document action entry."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def run_document_action(document, request, *, owner, confirm, controller, launch_home, git_options):
    if getattr(controller, '_forge_request_running', False) or controller._action_running:
        raise RuntimeError('別のForge処理が実行中です')
    controller._forge_request_running = True
    trace = getattr(controller, '_forge_trace', None)
    if trace:
        trace('host.request.start')
    try:
        return _run_document_action(document, request, owner=owner, confirm=confirm, controller=controller, launch_home=launch_home, git_options=git_options)
    finally:
        controller._forge_request_running = False
        if trace:
            trace('host.request.end')


def _prepare_installed_action(script, input_path, output_path):
    """Preflight of an installed, explicitly trusted action only.

    No external writes before approval; the publisher may reconstruct an
    identical missing local image copy.

    Use the same external Python interpreter as normal script execution, so
    PyYAML/Markdown dependencies do not need to be bundled into Launch.exe.
    """
    from script_execution import hidden_command
    from process_runner import run_internal_process
    from message_dialog_contract import validate_sections
    env=os.environ.copy()
    command=hidden_command(script,env,('--prepare',input_path,output_path),extended=True)
    try:
        proc=run_internal_process(command,cwd=str(script.parent),env=env,stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    except subprocess.TimeoutExpired:
        raise RuntimeError('投稿の事前確認がタイムアウトしました。Qiita認証・Git接続を確認してください') from None
    if not output_path.is_file():
        raise ValueError('投稿の事前確認に失敗しました（exit '+str(proc.returncode)+'）')
    if output_path.stat().st_size>16*1024*1024: raise ValueError('確認情報が大きすぎます')
    prepared=json.loads(output_path.read_text(encoding='utf8'))
    if proc.returncode:
        raise ValueError(prepared.get('detail') or prepared.get('message') or '投稿の事前確認に失敗しました')
    if not isinstance(prepared,dict) or not re.fullmatch(r'[0-9a-f]{64}',str(prepared.get('seal',''))):
        raise ValueError('投稿の承認情報が不正です')
    for key in ('title','question','yes_text'):
        if not isinstance(prepared.get(key),str) or not prepared[key].strip() or len(prepared[key])>200:
            raise ValueError('事前確認の表示定義が不正です')
    prepared['sections']=validate_sections(prepared['sections'])
    return prepared


def _prepare_with_feedback(script, input_path, output_path, *, controller, owner, trace):
    """Use the existing processing and completion presenters for preflight too."""
    from processing_display import processing_display
    from script_execution import ScriptResult
    from time import monotonic
    started=monotonic()
    if trace: trace('host.preflight.start')
    def work(report):
        report({'type':'MESSAGE','message':'投稿の事前確認中（Qiita認証・Git状態）'})
        return _prepare_installed_action(script,input_path,output_path)
    try:
        prepared=processing_display().run_reported(work,verb='事前確認',parent=owner,
            source='FRB Forge',modeless=True,**({'trace':trace} if trace else {}))
        if trace: trace('host.preflight.end',success=True)
        return prepared
    except Exception as exc:
        if trace: trace('host.preflight.end',success=False,error_type=type(exc).__name__)
        # No execution result exists yet, so the usual completion presenter
        # would otherwise never receive this failure. Do not open another approval.
        controller.notify(ScriptResult(script,1,monotonic()-started,None,
            message='投稿の事前確認に失敗しました',detail=str(exc),source='FRB Forge'))
        raise


def _run_document_action(document, request, *, owner, confirm, controller, launch_home, git_options):
    from PySide6.QtWidgets import QMessageBox
    from script_execution import checked_script
    from context_menu_actions import read_git_commit_options, git_commit_preview
    if controller._action_running:
        raise RuntimeError('別のForge処理が実行中です')
    trace = getattr(controller, '_forge_trace', None)
    action, snapshot = request['action'], request['snapshot']
    if not isinstance(snapshot, dict) or action.get('enabled') is not True:
        raise ValueError('実行定義が不正です')
    for key in ('show_progress', 'show_completion'):
        if type(action.get(key)) is not bool:
            raise ValueError('表示定義が不正です')
    registered = action.get('action_ref')
    trusted_preflight = False
    trusted_auto_save = False
    # Only an installed, registered action may skip the execution
    # confirmation (registry entry confirm:false). A document-supplied
    # flag can never opt arbitrary code out of confirmation.
    confirm_required = True
    registry_path = Path(launch_home) / 'defaults' / 'forger_actions.json'
    registry_bytes = None
    if registered is not None:
        registry_bytes = registry_path.read_bytes()
        entry = json.loads(registry_bytes.decode('utf-8-sig'))['actions'].get(registered)
        if not isinstance(entry,dict): raise ValueError('未登録のActionです: '+str(registered))
        src = (Path(launch_home)/'src').resolve()
        script = checked_script(Path(launch_home)/entry['script'], extended=True)
        if not script.is_relative_to(src): raise ValueError('共通Actionの実行先が不正です')
        trusted_preflight = entry.get('preflight') is True
        trusted_auto_save = entry.get('auto_save_property_updates') is True
        confirm_required = entry.get('confirm') is not False
    else:
        script = checked_script(Path(document).parent / action['script'], extended=True)
    if trace:
        trace('host.action.validated', script=script.name, show_progress=action['show_progress'],
              show_completion=action['show_completion'])
    fingerprint = hashlib.sha256(script.read_bytes()).digest()
    raw = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('Input JSON が大きすぎます')
    details = f'実行ファイル: {script}\n文書: {document}\n現在の編集内容をJSONとして渡します。\nスクリプトは現在のユーザー権限で動作します。'
    sections = [dict(type='field', caption='実行ファイル', value=str(script), emphasis=True),
                dict(type='warning', value='スクリプトは現在のユーザー権限で動作します。'),
                dict(type='details', caption='詳細情報', value=details)]
    # The example uses the SAME repository selection and preview rules as Launch.
    # No document-supplied flag can impersonate this installed sample path.
    sample = (Path(launch_home) / 'examples/forge/git_commit.py').resolve()
    if script == sample:
        from forge_git_contract import commit_inputs, git_confirmation_sections
        options = read_git_commit_options(git_options)
        selected, message = commit_inputs(snapshot, options)
        # The preflight is read-only; do not freeze Launch during git status.
        from processing_display import _run_qt_background
        if trace:
            trace('host.git.preview.start')
        preview = _run_qt_background(lambda: git_commit_preview(selected))
        if trace:
            trace('host.git.preview.end', count=len(preview['changes']))
        repo_name = next((r.get('name') for r in options['repositories'] if r['id'] == snapshot['repository_id']), None)
        sections = git_confirmation_sections(repo_name or preview['repository'],message,preview['changes']) + [
            dict(type='warning' if preview['include_untracked'] else 'text',
                 value='未追跡ファイルも対象です。' if preview['include_untracked'] else '未追跡ファイルは追加しません。'),
            dict(type='text', value='選択ZIPはメッセージの元だけです。展開・Pushは行いません。'),
            dict(type='details', caption='詳細情報', value=f'リポジトリパス: {preview["repository"]}\n{details}'),
        ]
    # Like the installed Git sample, only this exact installed path receives
    # privileged preflight. A document cannot opt arbitrary code into it.
    installed_preflight_actions={(Path(launch_home)/relative).resolve() for relative in (
        'examples/forge/qiita_publish/publish.py',
    )}
    with TemporaryDirectory(prefix='FRB_Forge_') as directory:
        input_path=Path(directory)/'input.json'
        result_path=Path(directory)/'result.json'
        input_path.write_bytes(raw)
        prepared=None
        if trusted_preflight or script in installed_preflight_actions:
            prepared=_prepare_with_feedback(script,input_path,Path(directory)/'prepared.json',controller=controller,owner=owner,trace=trace)
            sections=prepared['sections']+[dict(type='details',caption='スクリプト実行情報',value=details)]
        if trusted_auto_save:
            sections.append(dict(type='text',value='処理成功後の文書プロパティを書き戻し、実行時の編集内容とともに現在のJSONへ自動保存します。処理中の編集・外部変更がある場合は自動保存を中止します。'))
        title=prepared['title'] if prepared else ('Git Commit — 実行確認' if script==sample else 'FRB Forger — 実行確認')
        question=prepared['question'] if prepared else '指定されたスクリプトを実行しますか？'
        yes=prepared['yes_text'] if prepared else ('Git Commit' if script==sample else '実行')
        if confirm_required:
            if trace: trace('host.confirm.start')
            if confirm(title,question,sections=sections,owner=owner,warning=True,yes_text=yes,no_text='キャンセル') != QMessageBox.StandardButton.Yes:
                if trace: trace('host.confirm.cancelled')
                return {'success': False, 'message': '実行をキャンセルしました'}
            if trace: trace('host.confirm.accepted')
        elif trace: trace('host.confirm.skipped')
        if hashlib.sha256(script.read_bytes()).digest()!=fingerprint or input_path.read_bytes()!=raw or (registry_bytes is not None and registry_path.read_bytes()!=registry_bytes):
            raise ValueError('確認後にスクリプトまたは入力が変更されました。再実行してください')
        if script==sample:
            if read_git_commit_options(git_options)!=options:
                raise ValueError('確認後にGit設定が変更されました。再実行してください')
            if _run_qt_background(lambda: git_commit_preview(selected))!=preview:
                raise ValueError('確認後にGitの変更候補が変わりました。再実行してください')
        if prepared:
            (Path(directory)/'approved.json').write_text(json.dumps({'seal':prepared['seal']}),encoding='utf8')
        if trace: trace('host.execute.start')
        result=controller.run_action(script,input_path,result_path,parent=owner,
            source='FRB Forge',show_progress=action['show_progress'],show_completion=action['show_completion'])
        response={'success':result.success,'message':result.message or result.error or ('処理完了' if result.success else f'異常終了: {result.returncode}')}
        if result.success and getattr(result,'property_updates',None):
            response['property_updates']=result.property_updates
        return response
