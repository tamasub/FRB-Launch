"""Opt-in migration of the embedded Treasure Box Data Source editor definition.
Never replaces registered sources or other definitions with the shipped defaults.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

SUPPORTED = ('qiita_articles', 'sqlite_table')


def fields_of(definition):
    return [field for view in definition.get('views', [])
            for section in view.get('sections', [])
            for field in section.get('fields', [])]


def repair(data):
    if not isinstance(data, dict) or not isinstance(data.get('data_sources'), list):
        raise ValueError('Not a Treasure Box document (data_sources missing)')
    registry = data.get('view_defs', {})
    root = registry.get(data.get('view_def_id')) if 'view_def_id' in data else data.get('view_def')
    if not isinstance(root, dict) or root.get('editor') != 'generic_editor':
        raise ValueError('Unsupported Treasure Box root ViewDef')
    arrays = [f for f in fields_of(root) if f.get('field') == 'data_sources' and f.get('type') == 'objectArray']
    if len(arrays) != 1:
        raise ValueError('Expected exactly one data_sources editor')
    array = arrays[0]
    groups = {}
    for row in [*data['data_sources'], array.get('new_item')]:
        if row is None:
            continue
        if not isinstance(row, dict):
            raise ValueError('Invalid data source')
        key = row.get('view_def_id') if 'view_defs' in data else None
        definition = registry.get(key) if key is not None else array.get('item_view_def')
        if not isinstance(definition, dict) or definition.get('editor') != 'generic_editor':
            raise ValueError('Unsupported Data Source ViewDef: ' + str(key))
        groups.setdefault(key, (definition, []))[1].append(row)
    if not groups:
        raise ValueError('Data Source ViewDef could not be resolved')
    for definition, rows in groups.values():
        fields = fields_of(definition)
        type_fields = [f for f in fields if f.get('field') == 'data_type']
        template_fields = [f for f in fields if f.get('field') == 'output_template']
        if len(type_fields) != 1 or len(template_fields) != 1:
            raise ValueError('Expected one data_type and one output_template field')
        field = type_fields[0]
        field['type'] = 'select'
        options = list(SUPPORTED)
        # Retain already registered legacy/custom values so unrelated sources
        # cannot become invalid simply because the editor changed to a select.
        for row in rows:
            value = row.get('data_type')
            if not isinstance(value, str) or not value.strip():
                raise ValueError('Invalid existing data_type; correct it before migration')
            if value not in options:
                options.append(value)
        field['options'] = options
        field.setdefault('edit', {})['required'] = True
        for optional in fields:
            if optional.get('field') in ('table', 'output_template'):
                optional.setdefault('edit', {})['required'] = False
    return data


def migrate(file):
    file = Path(file)
    original = file.read_bytes()
    data = json.loads(original.decode('utf-8-sig'))
    before = json.loads(original.decode('utf-8-sig'))
    repair(data)
    if before == data:
        return None
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    # Keep the exact original bytes. A failed replace leaves the original intact.
    backup = file.with_name(file.name + '.' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8] + '.bak')
    with backup.open('xb') as stream:
        stream.write(original)
    fd, tmp = tempfile.mkstemp(prefix='.' + file.name + '.', suffix='.tmp', dir=file.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        if file.read_bytes() != original:
            raise RuntimeError('Document changed during migration. Close Forger and retry.')
        os.replace(tmp, file)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', type=Path)
    args = parser.parse_args()
    file = args.file
    if file is None:
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            parser.error('LOCALAPPDATA is not set; specify the Treasure Box JSON path')
        file = Path(local) / 'FRBLaunch' / 'UserData' / 'frb_treasure_box.json'
    if file.name.lower() != 'frb_treasure_box.json':
        parser.error('Only frb_treasure_box.json can be migrated')
    if not file.exists():
        print('No existing UserData file; use the updated defaults when creating it.')
        return
    backup = migrate(file)
    if backup:
        print('Updated: ' + str(file))
        print('Backup:  ' + str(backup))
    else:
        print('Already up to date: ' + str(file))


if __name__ == '__main__':
    main()
