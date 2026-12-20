"""Contract tests for the Python side of the common update history.

The entry shape, summaries and Markdown table format are shared with
FRB_Studio/components/generic_editor/update_history.mjs (the save-time
execution side); the expected strings here are the same ones asserted
in update_history_contract.test.mjs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'assets'))
import json_update as j  # noqa: E402

DATE = '2026-12-20T15:00:00+09:00'


def test_history_declared_reads_front_matter():
    assert j.history_declared(
        '---\ntitle: "x"\nupdate_history: true\n---\n\nbody')
    assert not j.history_declared('---\nupdate_history: false\n---\n\nbody')
    assert not j.history_declared('# no front matter\n')
    assert not j.history_declared(None)


def test_append_history_rows_creates_common_table():
    entry = j.history_entry('body', 'a', 'b', user='tamasub', date=DATE)
    out = j.append_history_rows('# T\n\n本文\n', [entry])
    assert out == (
        '# T\n\n本文\n\n'
        '<!-- frb:update-history -->\n'
        '## 更新履歴\n\n'
        '| Date | User | Field | Before | After | Note |\n'
        '| --- | --- | --- | --- | --- | --- |\n'
        f'| {DATE} | tamasub | body | a | b |  |\n')


def test_append_history_rows_accumulates_and_keeps_tail():
    e1 = j.history_entry('body', 'a', 'b', user='tamasub', date=DATE)
    e2 = j.history_entry('approved', False, True, user='tamasub',
                         note='備考|あり', date=DATE)
    body = j.append_history_rows('# T\n', [e1]) + '\nあとがき\n'
    out = j.append_history_rows(body, [e2])
    assert out.count('## 更新履歴') == 1
    assert f'| {DATE} | tamasub | approved | False | True | 備考\\|あり |' in out
    assert out.rstrip().endswith('あとがき')
    assert j.strip_history_section(body) == '# T\n\nあとがき'
    assert j.append_history_rows(body, []) == body


def test_summarize_item_granularity():
    assert j.summarize(None) == ''
    assert j.summarize([1, 2, 3]) == '3件'
    assert j.summarize({'status': '未承認'}) == '未承認'
    assert j.summarize('x' * 100) == 'x' * 77 + '...'


def test_update_fields_still_records_history(tmp_path):
    target = tmp_path / 'asset.json'
    target.write_text('{"approval": {"status": "未承認"},'
                      ' "update_policy": ["approval"]}', encoding='utf-8')
    entries = j.update_fields(
        target, {'approval': {'status': '承認済み'}},
        user='tamasub', note='承認')
    assert entries[0]['field'] == 'approval'
    assert entries[0]['before'] == '未承認'
    assert entries[0]['after'] == '承認済み'
    saved = j.load_json(target)
    assert saved['update_history'][-1]['note'] == '承認'
