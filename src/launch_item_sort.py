"""Session-only sibling sorting shared by Files Exp and List.

The projected order never mutates source rows. Only an explicit save commits
sort_order through Studio Change Core; runtime and hidden records are not
sortable. Exp is a folder-only projection of the *same* complete sibling list.
"""
from hashlib import sha256
import json
from pathlib import Path
import uuid

from launch_menu_registration import (
    RegistrationError, eligible_parent, _delete_trusted_config, _invoke_delete_cli,
    DOCUMENT_REF, VIEW_DEF, VIEW_ID, move_operation,
)
from middle_column_presentation import virtual_sort_mode_for_header
from list_sort import order_text

MODES = {
    'name': '名前 昇順', 'name_desc': '名前 降順',
    'description_asc': '説明 昇順', 'description_desc': '説明 降順',
    'item_kind_asc': '項目の種類 昇順', 'item_kind_desc': '項目の種類 降順',
}


def scope(node):
    if not isinstance(node, dict) or node.get('source') != 'launch_json' or node.get('runtime_catalog'):
        return None
    row = node.get('row') or {}
    page, item = str(node.get('page_id') or ''), str(node.get('item_id') or '')
    if not page or (item and (row.get('item_kind') != 'category' or
                             row.get('launch_source') in ('installed_apps', 'browser_bookmarks'))):
        return None
    return page, item


def visible_row(row, excluded_id='folders'):
    return bool(row.get('enabled', True) and not row.get('shuriken_only', False)
                and row.get('item_id') != excluded_id)


def ordered_nodes(node, mode=None):
    children = list((node or {}).get('children', ()))
    if mode not in MODES or scope(node) is None:
        return children
    field = ('description' if mode.startswith('description') else
             'item_kind' if mode.startswith('item_kind') else 'title')
    def key(child):
        row = child.get('row') or {}
        value = child.get('title') if field == 'title' else row.get(field)
        return str(value or '')
    return order_text(children, key, mode.endswith('desc'))


class SortSession:
    def __init__(self):
        self.modes = {}

    def mode(self, key):
        return self.modes.get(key)

    def set(self, key, mode):
        if key is None:
            return False
        if mode is None:
            self.modes.pop(key, None)
        elif mode in MODES:
            self.modes[key] = mode
        else:
            return False
        return True

    def toggle(self, key, column):
        return virtual_sort_mode_for_header(column, self.mode(key)) if key else None

    def children(self, node):
        return ordered_nodes(node, self.mode(scope(node)))


def order_targets(document, key, ids, *, excluded_id='folders', protected=()):
    page, parent = key
    owner = eligible_parent(document, page, parent)
    if key in protected or owner.get('launch_source') in ('installed_apps', 'browser_bookmarks'):
        raise RegistrationError('内部管理・動的フォルダーは順序保存できません。')
    rows = [r for r in document['items'] if r.get('page_id') == page
            and (r.get('parent_item_id') or '') == parent]
    rows.sort(key=lambda r: float(r.get('sort_order') or 0))
    visible = {r['item_id']: r for r in rows if visible_row(r, excluded_id)}
    ids = list(ids)
    if len(ids) != len(visible) or set(ids) != set(visible):
        raise RegistrationError('並べ替え対象が変わりました。再読込してください。')
    if ids == list(visible):
        return []
    # Hidden siblings retain their original slots and relative order. Move
    # visible rows from right to left against a stable anchor, using exactly
    # the same TreeModel operation as manual D&D. No Update of protected
    # sort_order fields, no intermediate writes.
    ordered = iter(ids)
    desired = [next(ordered) if visible_row(r, excluded_id) else r['item_id'] for r in rows]
    current = [r['item_id'] for r in rows]
    operations = []
    anchor = None
    for ident in reversed(desired):
        if ident in visible:
            i = current.index(ident)
            if (anchor is None and i != len(current)-1) or (anchor is not None and
                    (i+1 == len(current) or current[i+1] != anchor)):
                if (page, ident) in protected:
                    raise RegistrationError('内部管理項目の順序を変更できません。')
                placement = {'group_id': page, 'parent_id': parent,
                             'position': 'end' if anchor is None else 'before'}
                if anchor is not None:
                    placement['anchor_id'] = anchor
                operations.append(move_operation(page, ident, placement))
                current.remove(ident)
                current.insert(len(current) if anchor is None else current.index(anchor), ident)
        anchor = ident
    if current != desired:
        raise RegistrationError('表示順の再構築に失敗しました。')
    return operations


def commit_sorted_order(config_path, studio_root, key, ids, *, expected_mtime,
                        excluded_id='folders', protected=(), timeout=40):
    filename = Path(config_path).resolve()
    if filename.stat().st_mtime_ns != expected_mtime:
        raise RegistrationError('設定JSONが更新されています。再読込してください。')
    raw = filename.read_bytes()
    if filename.stat().st_mtime_ns != expected_mtime:
        raise RegistrationError('設定JSONが更新されています。再読込してください。')
    doc = json.loads(raw.decode('utf-8-sig'))
    targets = order_targets(doc, key, ids, excluded_id=excluded_id, protected=protected)
    if not targets:
        return None
    request = {'schema_version': 'studio_changeset_v0_1',
               'request_id': 'launch-sort-' + uuid.uuid4().hex,
               'mode': 'dry_run', 'document_ref': DOCUMENT_REF,
               'base_sha256': sha256(raw).hexdigest(), 'view_def': VIEW_DEF,
               'view_id': VIEW_ID, 'operations': targets}
    config = _delete_trusted_config(filename)
    for mode in ('dry_run', 'commit'):
        reply = _invoke_delete_cli(Path(studio_root).resolve(), config, request, mode, timeout)
        if (reply.get('summary', {}).get('moved') != len(targets)
                or bool(reply.get('saved')) != (mode == 'commit')):
            raise RegistrationError('Studio CLIの順序変更結果が不正です。')
        if mode == 'dry_run' and reply.get('base_sha256') != request['base_sha256']:
            raise RegistrationError('Studio CLIの順序変更事前検証に失敗しました。')
    return reply
