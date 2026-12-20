"""Common JSON field update routine for operable Forger documents.

A document declares *what* to update; this module is the common execution
side. The safety fence is not a place restriction: the target JSON itself
declares, in its ``update_policy``, which fields it wishes to have updated
(「この項目は更新してよい」). Only declared fields are written.

Every update is recorded automatically in the asset's ``update_history``
(Date / User / Field / Before / After / Note). Automation stops at the
record: what the change means is for the human to judge. Note is an
optional remark, never a required reason.

``approval``, ``update_policy`` and ``update_history`` are meta records,
excluded from the content hash of the asset meaning, so recording history
or declaring a policy never invalidates an existing approval.

The same history form is used for Forger documents: a document that
declares ``update_history: true`` in its document properties gets rows
appended to the Markdown table at the end of its body on save. That
save-time execution lives in the save host
(FRB_Studio/components/generic_editor/update_history.mjs) because the
host owns the atomic write and revision binding; the helpers below are
the Python side of the same format, for actions/scripts that write
documents, and both sides are contract-tested to produce identical rows.
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

META_KEYS = ('approval', 'update_policy', 'update_history')


def canonical(value):
    if isinstance(value, list):
        return [canonical(v) for v in value]
    if isinstance(value, dict):
        return {k: canonical(value[k]) for k in sorted(value) if k not in META_KEYS}
    return value


def content_hash(asset):
    text = json.dumps(canonical(asset), ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def policy_fields(asset):
    """Fields the JSON itself declares as updatable. Simple forms only:
    a list of field names, a list of {field: ...} dicts, or a dict whose
    keys are field names."""
    policy = asset.get('update_policy')
    if isinstance(policy, dict):
        return list(policy.keys())
    fields = []
    if isinstance(policy, list):
        for item in policy:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict) and isinstance(item.get('field'), str):
                fields.append(item['field'])
    return fields


def summarize(value):
    """Short Before/After text for the history table (item granularity)."""
    if value is None:
        return ''
    if isinstance(value, dict):
        if 'status' in value:
            return str(value.get('status') or '')
        text = json.dumps(value, ensure_ascii=False)
    elif isinstance(value, list):
        text = '%d件' % len(value)
    else:
        text = str(value)
    return text if len(text) <= 80 else text[:77] + '...'


def load_json(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('JSONオブジェクトではありません: ' + str(path))
    return data


def save_json(path, data):
    Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def update_fields(path, updates, user, note='', bootstrap_policy=None):
    """Update declared fields of the JSON at path and record history.

    updates: {field: new_value}. Every field must be declared in the
    JSON's own update_policy. bootstrap_policy is only for assets that
    predate update_policy: the declaration is added (and recorded) on
    first update, so an already-approved asset keeps its approval —
    policy and history are meta, outside the content hash.
    Returns the history entries written.
    """
    path = Path(path)
    asset = load_json(path)
    declared = policy_fields(asset)
    if not declared and bootstrap_policy:
        asset['update_policy'] = list(bootstrap_policy)
        declared = policy_fields(asset)
        note = (note + ' ' if note else '') + 'update_policy宣言を初回追加。'
    for field in updates:
        if field not in declared:
            raise ValueError(
                'update_policyに宣言されていない項目は更新できません: ' + field)
    now = datetime.now().astimezone().isoformat(timespec='seconds')
    history = asset.get('update_history')
    if not isinstance(history, list):
        history = []
    entries = []
    for field, value in updates.items():
        entry = history_entry(field, asset.get(field), value,
                              user=user, note=note, date=now)
        asset[field] = value
        history.append(entry)
        entries.append(entry)
    asset['update_history'] = history
    save_json(path, asset)
    return entries


HISTORY_MARKER = '<!-- frb:update-history -->'
HISTORY_HEADING = '## 更新履歴'
HISTORY_COLUMNS = ('Date', 'User', 'Field', 'Before', 'After', 'Note')
_TABLE_HEADER = '| ' + ' | '.join(HISTORY_COLUMNS) + ' |'
_TABLE_SEPARATOR = '| ' + ' | '.join(['---'] * len(HISTORY_COLUMNS)) + ' |'


def history_entry(field, before, after, user='', note='', date=None):
    """One history record: Date/User/Field/Before/After/Note.

    Note is an optional remark, never a required reason. Automation
    stops at the record; what the change means is for the human.
    """
    if date is None:
        date = datetime.now().astimezone().isoformat(timespec='seconds')
    return {
        'date': date,
        'user': user,
        'field': field,
        'before': summarize(before),
        'after': summarize(after),
        'note': note,
    }


def history_declared(body):
    """True when the document properties ask for history:
    front matter ``update_history: true`` (「更新履歴つけてね」申請)."""
    if not isinstance(body, str):
        return False
    m = re.match(r'^---\n(.*?)\n---', body, re.S)
    if not m:
        return False
    return re.search(r'^update_history:[ \t]*true[ \t]*$',
                     m.group(1), re.M) is not None


def _escape_cell(value):
    return (str(value if value is not None else '')
            .replace('\\', '\\\\').replace('|', '\\|')
            .replace('\r\n', ' ').replace('\n', ' '))


def history_row(entry):
    return '| ' + ' | '.join(_escape_cell(entry.get(k, '')) for k in
                               ('date', 'user', 'field',
                                'before', 'after', 'note')) + ' |'


def _history_section(body):
    """(start, section_text, tail) of the marked history section, or
    None. Only the marked section is ours; a hand-written 更新履歴
    heading belongs to the document owner and is never hijacked."""
    at = body.find(HISTORY_MARKER)
    if at < 0:
        return None
    lines = body[at:].split('\n')
    last_table = -1
    for i, line in enumerate(lines):
        if re.match(r'^\s*\|.*\|\s*$', line):
            last_table = i
    end = len(lines)
    if last_table >= 0:
        end = last_table + 1
        while end < len(lines) and lines[end].strip() == '':
            end += 1
    return at, '\n'.join(lines[:end]), '\n'.join(lines[end:])


def strip_history_section(body):
    section = _history_section(body)
    if section is None:
        return body
    start, _, tail = section
    return re.sub(r'\n{3,}', '\n\n', body[:start] + tail).rstrip()


def append_history_rows(body, entries):
    """Append history rows to the marked table at the end of the body,
    creating the section on first use. Same output as update_history.mjs."""
    if not entries:
        return body
    rows = '\n'.join(history_row(e) for e in entries)
    section = _history_section(body)
    if section is None:
        base = body.rstrip()
        return ((base + '\n\n') if base else '') + HISTORY_MARKER + '\n' \
            + HISTORY_HEADING + '\n\n' + _TABLE_HEADER + '\n' \
            + _TABLE_SEPARATOR + '\n' + rows + '\n'
    start, section_text, tail = section
    section_text = section_text.rstrip()
    if _TABLE_HEADER not in section_text:
        section_text += '\n\n' + _TABLE_HEADER + '\n' + _TABLE_SEPARATOR
    out = body[:start] + section_text + '\n' + rows + '\n'
    if tail.strip():
        out += '\n' + tail.lstrip('\n')
    return out
