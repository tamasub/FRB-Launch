"""Sample-specific input adapter; Git operations remain in context_menu_actions."""
from pathlib import Path
from context_menu_actions import selected_git_commit_options


def commit_inputs(data, options):
    file = Path(data.get('zip_path', ''))
    if not file.is_file() or file.suffix.casefold() != '.zip':
        raise ValueError('存在するZIPファイルを選択してください')
    selected = selected_git_commit_options(options, data.get('repository_id'))
    message = data.get('commit_message', '')
    if not isinstance(message, str):
        raise ValueError('コミットメッセージは文字列です')
    message = message.strip() or file.name
    if '\n' in message or '\r' in message:
        raise ValueError('コミットメッセージを1行で入力してください')
    return selected, message
