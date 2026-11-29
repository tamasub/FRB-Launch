"""Forge sample. Uses existing Launch Git implementation, not another one."""
import json
import os
from pathlib import Path
import sys

HOME = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HOME / 'src'))
from context_menu_actions import read_git_commit_options, git_commit_preview, commit_tracked_changes
from forge_git_contract import commit_inputs


def main(input_path, result_path):
    def result(message, detail=''):
        Path(result_path).write_text(json.dumps({'message': message, 'detail': detail}, ensure_ascii=False), encoding='utf-8')
    def progress(message):
        print('FRB_PROGRESS ' + json.dumps({'type': 'MESSAGE', 'message': message}, ensure_ascii=False), flush=True)
    try:
        data = json.loads(Path(input_path).read_text(encoding='utf-8'))
        state = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'FRBLaunch'
        config = state / 'UserConfig' / 'git_commit_options.json'
        if not config.is_file():
            config = HOME / 'config' / 'git_commit_options.json'
        selected, message = commit_inputs(data, read_git_commit_options(config))
        progress('Gitの変更内容を確認中')
        preview = git_commit_preview(selected)
        print(str(preview['repository']), *preview['changes'], sep='\n', flush=True)
        progress('Gitコミット中')
        committed = commit_tracked_changes(preview['repository'], message, include_untracked=preview['include_untracked'])
        print(committed, flush=True)
        result('Gitコミット完了', committed)
        return 0
    except Exception as exc:
        print(str(exc), flush=True)
        result('Gitコミット失敗', str(exc))
        return 1

if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: git_commit.py input.json result.json')
    raise SystemExit(main(*sys.argv[1:]))
