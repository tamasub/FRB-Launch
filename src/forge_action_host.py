"""Native authorization boundary for the single Forge document action entry."""
import hashlib
import json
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
    script = checked_script(Path(document).parent / action['script'], extended=True)
    if trace:
        trace('host.action.validated', script=script.name, show_progress=action['show_progress'],
              show_completion=action['show_completion'])
    fingerprint = hashlib.sha256(script.read_bytes()).digest()
    raw = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('Input JSON が大きすぎます')
    details = f'実行ファイル: {script}\n文書: {document}\n現在の編集内容をJSONとして渡します。\nスクリプトは現在のユーザー権限で動作します。'
    # The example uses the SAME repository selection and preview rules as Launch.
    # No document-supplied flag can impersonate this installed sample path.
    sample = (Path(launch_home) / 'examples/forge/git_commit.py').resolve()
    if script == sample:
        from forge_git_contract import commit_inputs
        options = read_git_commit_options(git_options)
        selected, message = commit_inputs(snapshot, options)
        # The preflight is read-only; do not freeze Launch during git status.
        from processing_display import _run_qt_background
        if trace:
            trace('host.git.preview.start')
        preview = _run_qt_background(lambda: git_commit_preview(selected))
        if trace:
            trace('host.git.preview.end', count=len(preview['changes']))
        changes = '\n'.join(preview['changes'][:30])
        if len(preview['changes']) > 30:
            changes += f'\n...ほか {len(preview["changes"])-30} 件'
        details += (f'\n\nリポジトリ: {preview["repository"]}\nコミットメッセージ: {message}\n'
                    f'変更候補: {len(preview["changes"])} 件\n{changes}\n'
                    + ('未追跡ファイルも対象です。' if preview['include_untracked'] else '未追跡ファイルは追加しません。')
                    + '\n選択ZIPはメッセージの元だけです。展開・Pushは行いません。')
    if trace:
        trace('host.confirm.start')
    if confirm('Forge — 実行確認', '指定されたスクリプトを実行しますか？',
               informative=details, owner=owner, warning=True) != QMessageBox.StandardButton.Yes:
        if trace:
            trace('host.confirm.cancelled')
        return {'success': False, 'message': '実行をキャンセルしました'}
    if trace:
        trace('host.confirm.accepted')
    if hashlib.sha256(script.read_bytes()).digest() != fingerprint:
        raise ValueError('確認後にスクリプトが変更されました。再実行してください')
    if script == sample:
        if read_git_commit_options(git_options) != options:
            raise ValueError('確認後にGit設定が変更されました。再実行してください')
        if _run_qt_background(lambda: git_commit_preview(selected)) != preview:
            raise ValueError('確認後にGitの変更候補が変わりました。再実行してください')
    with TemporaryDirectory(prefix='FRB_Forge_') as directory:
        input_path = Path(directory) / 'input.json'
        result_path = Path(directory) / 'result.json'
        input_path.write_bytes(raw)
        if trace:
            trace('host.execute.start')
        result = controller.run_action(script, input_path, result_path, parent=owner,
            source='FRB Forge', show_progress=action['show_progress'], show_completion=action['show_completion'])
        return {'success': result.success, 'message': result.message or result.error or ('処理完了' if result.success else f'異常終了: {result.returncode}')}
