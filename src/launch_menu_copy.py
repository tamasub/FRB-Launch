"""Copy authored Launch definitions, never physical files or runtime catalogs."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import uuid

from core import validate
from launch_menu_registration import (
    RegistrationError, eligible_parent, _delete_trusted_config, _invoke_delete_cli,
    DOCUMENT_REF, VIEW_DEF, VIEW_ID, SECTION_ID,
)

COPY_MIME = 'application/x-frb-launch-registration-copy'


def capture_subtree(document, page_id, item_id, *, protected=()):
    rows = document.get('items') or []
    by_id = {r['item_id']: r for r in rows if r.get('page_id') == page_id}
    root = by_id.get(item_id)
    if not root or not root.get('enabled', True):
        raise RegistrationError('コピー元が設定JSONに見つかりません。')
    eligible_parent(document, page_id, root.get('parent_item_id') or '')
    result, seen = [], set()

    def visit(row):
        key = (page_id, row['item_id'])
        if key in seen or key in protected:
            raise RegistrationError('循環または内部管理ルートを含むためコピーできません。')
        if row.get('launch_source') == 'browser_bookmarks':
            raise RegistrationError('ブラウザブックマークの専用ルートは複製できません。')
        seen.add(key)
        result.append(deepcopy(row))
        children = [r for r in rows if r.get('page_id') == page_id
                    and r.get('parent_item_id') == row['item_id']]
        if children and row.get('item_kind') != 'category':
            raise RegistrationError('子を持てない項目に子が存在します。')
        for child in sorted(children, key=lambda r: float(r.get('sort_order') or 0)):
            visit(child)
    visit(root)
    return result


def capture_many(document, identities, *, protected=()):
    """Capture an ordered forest, with overlapping selected subtrees only once."""
    identities = tuple(dict.fromkeys(tuple(pair) for pair in identities))
    if not identities:
        raise RegistrationError('コピー元が選択されていません。')
    trees = [capture_subtree(document, pg, iid, protected=protected)
             for pg, iid in identities]
    descendants = {(r['page_id'], r['item_id']) for tree in trees for r in tree[1:]}
    return [r for identity, tree in zip(identities, trees)
            if identity not in descendants for r in tree]


def read_copy_many(config_path, identities, *, protected=()):
    document = json.loads(Path(config_path).read_bytes().decode('utf-8-sig'))
    return capture_many(document, identities, protected=protected)


def read_copy(config_path, page_id, item_id, *, protected=()):
    return read_copy_many(config_path, [(page_id, item_id)], protected=protected)


def snapshot_roots(snapshot):
    keys = {(r['page_id'], r['item_id']) for r in snapshot}
    return [r for r in snapshot if (r['page_id'], r.get('parent_item_id') or '') not in keys]


def common_parent(snapshot):
    parents = {(r['page_id'], r.get('parent_item_id') or '') for r in snapshot_roots(snapshot)}
    return next(iter(parents)) if len(parents) == 1 else None


def copy_name(title, existing):
    used = {str(n).casefold() for n in existing}
    if title.casefold() not in used:
        return title
    for n in range(1, 10001):
        candidate = title + (' - コピー' if n == 1 else f' - コピー ({n})')
        if candidate.casefold() not in used:
            return candidate
    raise RegistrationError('複製用の名前を確保できません。')


def plan_copy(document, snapshot, page_id, parent_id, *, protected=()):
    eligible_parent(document, page_id, parent_id)
    if not snapshot:
        raise RegistrationError('コピーされた登録情報がありません。')
    roots = snapshot_roots(snapshot)
    if not roots:
        raise RegistrationError('コピー元の階層が不正です。')
    root_ids = {r['item_id'] for r in roots}
    if (page_id, parent_id) in protected and any(r.get('item_kind') != 'directory' for r in roots):
        raise RegistrationError('Files Expの内部管理ルートには実フォルダー参照のみ登録できます。')
    # A snapshot is finite, but pasting into itself/descendants is ambiguous.
    if any((r.get('page_id'), r.get('item_id')) == (page_id, parent_id) for r in snapshot):
        raise RegistrationError('コピー元自身またはその配下には貼り付けできません。複製を使用してください。')
    ids = {r['item_id']: uuid.uuid4().hex for r in snapshot}
    if len(ids) != len(snapshot):
        raise RegistrationError('コピー元のIDが重複しています。')
    siblings = [r.get('title', '') for r in document['items']
                if r.get('page_id') == page_id and (r.get('parent_item_id') or '') == parent_id]
    operations = []
    for original in snapshot:
        row = deepcopy(original)
        row['item_id'] = ids[original['item_id']]
        row['page_id'] = page_id
        is_root = original['item_id'] in root_ids
        row['parent_item_id'] = parent_id if is_root else ids[original['parent_item_id']]
        row.pop('sort_order', None)  # Studio owns placement/order.
        for key in ('guid', 'GUID', 'item_guid'):
            if key in row:
                row[key] = str(uuid.uuid4())
        for key in ('launch_shortcut_key', 'shuriken_context_action_id'):
            if key in row:
                row[key] = ''
        for key in ('shuriken_enabled', 'shuriken_only'):
            if key in row:
                row[key] = False
        for key in ('shuriken_order', 'shuriken_button_index', 'shuriken_direction'):
            row.pop(key, None)
        if is_root:
            row['title'] = copy_name(str(row.get('title') or original['item_id']), siblings)
            siblings.append(row['title'])
        operations.append({'operation': 'add', 'section_id': SECTION_ID,
                           'placement': {'group_id': page_id, 'parent_id': row['parent_item_id'], 'position': 'end'},
                           'records': [row]})
    return operations


def commit_copy(config_path, studio_root, snapshot, page_id, parent_id, *, protected=(), timeout=40):
    filename, root = Path(config_path).resolve(), Path(studio_root).resolve()
    raw = filename.read_bytes()
    document = json.loads(raw.decode('utf-8-sig'))
    operations = plan_copy(document, snapshot, page_id, parent_id, protected=protected)
    # Studio owns mutation, but Launch's existing loader must also accept
    # the entire prospective document (including runtime-specific rules).
    candidate = deepcopy(document)
    candidate['items'].extend(deepcopy(op['records'][0]) for op in operations)
    try:
        validate(candidate)
    except (ValueError, KeyError, TypeError) as exc:
        raise RegistrationError('Launch登録定義の事前検証に失敗: ' + str(exc)) from exc
    request = {'schema_version': 'studio_changeset_v0_1', 'request_id': 'launch-copy-' + uuid.uuid4().hex,
               'mode': 'dry_run', 'document_ref': DOCUMENT_REF,
               'base_sha256': hashlib.sha256(raw).hexdigest(), 'view_def': VIEW_DEF,
               'view_id': VIEW_ID, 'operations': operations}
    config = _delete_trusted_config(filename)
    preview = _invoke_delete_cli(root, config, request, 'dry_run', timeout)
    if (preview.get('saved') or preview.get('base_sha256') != request['base_sha256']
            or preview.get('summary', {}).get('added') != len(snapshot)):
        raise RegistrationError('Studio CLIのコピー事前検証に失敗しました。')
    reply = _invoke_delete_cli(root, config, request, 'commit', timeout)
    if not reply.get('saved') or reply.get('summary', {}).get('added') != len(snapshot):
        raise RegistrationError('Studio CLIのコピー保存結果が不正です。')
    return reply
