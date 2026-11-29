"""Forge sample: exercise only the shared progress and completion contract."""
import json
from pathlib import Path
import sys
import time


def main(input_path, result_path):
    # Read the input via the same contract as a business script. No writes to it.
    json.loads(Path(input_path).read_text(encoding='utf-8'))
    print('FRB_PROGRESS ' + json.dumps({'type': 'MESSAGE', 'message': '表示テスト開始'}, ensure_ascii=False), flush=True)
    time.sleep(2)
    for current in range(1, 5):
        print('FRB_PROGRESS ' + json.dumps({'type': 'PROGRESS', 'message': '途中経過表示テスト', 'current': current, 'total': 4}, ensure_ascii=False), flush=True)
        time.sleep(1)
    Path(result_path).write_text(json.dumps({'message': '途中経過表示テスト完了', 'detail': 'Gitや業務データは変更していません。'}, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
