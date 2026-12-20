"""Forger Action: asset.approve — approve an asset definition file.

approve.py input.json result.json; --preview document.json is offline.

This is not an approval program of its own: it is one action in the common
Forger action mechanism (defaults/forger_actions.json), declared from an
operable document's front matter as actions:["asset.approve"]. The human
flips the approval toggle in Forger (the document records only true/false);
only then does this script write the approval record into the asset file.
Flipping OFF revokes: the record returns to 未承認. AI never grants approval.

The write itself is the common JSON field update routine (json_update.py):
the asset JSON declares in its update_policy that its approval field may
be updated, and every update is recorded in update_history automatically.
There is no place restriction; the declaration is the safety fence.
Approval covers the whole asset. The record carries a content hash of the
asset meaning (everything except meta records, canonical JSON, SHA-256);
if the content changes afterwards, the approval reads as 未承認 again.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from json_update import content_hash, load_json, update_fields  # noqa: E402

HERE = Path(__file__).resolve().parent
LAUNCH = HERE.parents[1]
ASSETS_ROOT = LAUNCH / 'FRB_Assets'
APPROVER = 'tamasub'


def front_matter(body):
    props = {}
    if not isinstance(body, str):
        return props
    m = re.match(r'^---\n(.*?)\n---', body, re.S)
    if not m:
        return props
    for line in m.group(1).splitlines():
        km = re.match(r'^([A-Za-z_][\w]*):\s*(.+)$', line)
        if km:
            raw = km.group(2).strip().strip('"').strip("'")
            props[km.group(1)] = raw
    return props


def asset_path(snapshot):
    props = front_matter(snapshot.get('body'))
    name = snapshot.get('asset_file') or props.get('asset_file') or ''
    if not name:
        raise ValueError('資産ファイル（asset_file）が指定されていません')
    path = Path(name)
    if not path.is_absolute():
        path = ASSETS_ROOT / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError('資産ファイルが見つかりません: ' + str(path))
    return path


def load_asset(path):
    asset = load_json(path)
    if not (isinstance(asset.get('formats'), dict)
            or isinstance(asset.get('rules'), list)):
        raise ValueError('資産定義の形ではありません: ' + str(path))
    return asset


def describe(path, asset):
    approval = asset.get('approval') or {}
    count = len(asset['formats']) if isinstance(asset.get('formats'), dict) \
        else len(asset.get('rules') or [])
    lines = ['資産ファイル: ' + str(path),
             '項目の数: %d' % count,
             '現在の承認状態: ' + str(approval.get('status') or '未承認')]
    if approval.get('approved_by'):
        lines.append('承認者: %s（%s）' % (approval['approved_by'], approval.get('approved_at', '')))
        if approval.get('content_hash') and approval['content_hash'] != content_hash(asset):
            lines.append('注意: 承認後に内容が変わっています（未承認として扱われます）')
    lines.append('操作: トグルONで資産全体を承認（承認者 ' + APPROVER + '）、OFFで取り消し')
    return '\n'.join(lines)


def revoke(path):
    update_fields(path, {'approval': {
        'status': '未承認',
        'approved_by': '',
        'approved_at': '',
        'note': 'Forger承認文書のトグルOFFで承認取り消し。',
    }}, user=APPROVER, note='承認取り消し', bootstrap_policy=['approval'])


def approve(path, asset):
    now = datetime.now().astimezone().isoformat(timespec='seconds')
    digest = content_hash(asset)
    update_fields(path, {'approval': {
        'status': '承認済み',
        'approved_by': APPROVER,
        'approved_at': now,
        'content_hash': digest,
        'note': 'Forger承認文書から承認。内容が変われば未承認に戻る。',
    }}, user=APPROVER, note='承認', bootstrap_policy=['approval'])
    return now, digest


def result(path, message, detail='', property_updates=None):
    # Result JSON contract (same as qiita.publish): property_updates is a
    # dict of string properties only. The boolean `approved` is recorded
    # by the document toggle itself, so it must not be returned here.
    if property_updates is not None and not all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in property_updates.items()):
        raise ValueError('property_updates は文字列プロパティの辞書です')
    payload = {'message': message, 'detail': detail}
    if property_updates is not None:
        payload['property_updates'] = property_updates
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--preview', action='store_true')
    mode.add_argument('--prepare', action='store_true')
    p.add_argument('input')
    p.add_argument('output', nargs='?')
    args = p.parse_args(argv)
    if not args.preview and not args.output:
        p.error('Actionには result.json が必要です')
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding='utf-8-sig'))
        path = asset_path(snapshot)
        asset = load_asset(path)
        if args.preview:
            print(describe(path, asset))
            return 0
        if args.prepare:
            Path(args.output).write_text(json.dumps(
                {'message': describe(path, asset)}, ensure_ascii=False), encoding='utf-8')
            return 0
        # The document records only true/false. approved=false is the
        # toggle flipped OFF: revoke. Missing means the legacy button.
        props = front_matter(snapshot.get('body'))
        approved = snapshot.get('approved', props.get('approved', True))
        if approved is False or (isinstance(approved, str) and approved.lower() == 'false'):
            revoke(path)
            detail = '資産: %s\n承認を取り消しました' % path
            print(detail, flush=True)
            result(args.output, '資産の承認を取り消しました', detail,
                   {'approved_by': '', 'approved_at': ''})
            return 0
        now, digest = approve(path, asset)
        detail = '資産: %s\n承認者: %s\n承認日時: %s\n内容ハッシュ: %s' % (path, APPROVER, now, digest)
        print(detail, flush=True)
        result(args.output, '資産を承認しました', detail,
               {'approved_by': APPROVER, 'approved_at': now})
        return 0
    except Exception as e:
        message = str(e) if isinstance(e, (ValueError, FileNotFoundError)) else type(e).__name__ + '：処理に失敗しました'
        print(message, flush=True)
        if args.output and not args.preview:
            result(args.output, '資産承認に失敗しました', message)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
