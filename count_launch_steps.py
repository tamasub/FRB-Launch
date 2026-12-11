#!/usr/bin/env python3
"""Count physical source lines in a FRB Launch directory or source ZIP."""
import argparse
import csv
import io
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import zipfile
from collections import defaultdict

EXTENSIONS = set('py pyw spec js mjs cjs ts tsx jsx cs html htm css scss ps1 psm1 bat cmd ahk c cpp h hpp ino java go rs vb xaml sh sql'.split())
SKIP = set('.git .svn .hg .obsidian node_modules __pycache__ .venv venv .tox .pytest_cache .mypy_cache .ruff_cache bin obj build dist out vendor packages .vs coverage 99_test_runtime backups app_zip migration_logs'.split())
GROUPS = {'src': '01 Application (src)', 'tests': '02 Tests', 'scripts': '03 Support scripts', 'tools': '05 Tools', 'experiments': '06 Experiments', 'examples': '07 Examples', '_archive': '09 Archive', 'docs': '10 Docs'}
SELF = {'count_launch_steps.py', 'count_launch_steps.bat'}


def excluded_dir(name):
    name = name.lower()
    return name in SKIP or name.startswith(('.venv_', 'venv_'))


def group_for(parts):
    return '04 Root scripts/build' if len(parts) == 1 else GROUPS.get(parts[0].lower(), '08 Other')


def eligible(parts, args):
    if not parts or any(excluded_dir(p) for p in parts[:-1]):
        return False
    if parts[0].lower() == '_archive' and not args.include_archive:
        return False
    if parts[0].lower() == 'docs' and not args.include_docs:
        return False
    return parts[-1].lower() not in SELF and PurePosixPath(parts[-1]).suffix.lower().lstrip('.') in EXTENSIONS


def measure(raw):
    if raw.startswith((b'\xff\xfe\x00\x00', b'\x00\x00\xfe\xff')):
        text = raw.decode('utf-32')
    elif raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        text = raw.decode('utf-16')
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp932')
    if '\x00' in text:
        raise ValueError('NUL in text (possibly binary or unsupported encoding)')
    lines = list(io.StringIO(text, newline=None))
    blank = sum(not line.strip() for line in lines)
    return len(lines), blank, len(lines) - blank


def directory_entries(root, args):
    def onerror(error):
        raise error
    for directory, dirs, files in os.walk(root, onerror=onerror):
        base = Path(directory)
        dirs[:] = sorted(d for d in dirs if not excluded_dir(d) and not is_link(base / d))
        if base == root:
            dirs[:] = [d for d in dirs if (d.lower() != '_archive' or args.include_archive) and (d.lower() != 'docs' or args.include_docs)]
        for name in sorted(files):
            path = base / name
            parts = path.relative_to(root).parts
            if eligible(parts, args) and not is_link(path):
                yield parts, path.read_bytes


def is_link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def zip_entries(z, args):
    entries = [(tuple(PurePosixPath(i.filename.replace('\\', '/')).parts), i) for i in z.infolist() if not i.is_dir()]
    entries = [(p, i) for p, i in entries if p and p[0] != '__MACOSX' and not stat.S_ISLNK(i.external_attr >> 16)]
    # Support source ZIPs with a single wrapping directory.
    while entries and all(len(p) > 1 for p, _ in entries) and len({p[0] for p, _ in entries}) == 1 and entries[0][0][0].lower() not in GROUPS:
        entries = [(p[1:], i) for p, i in entries]
    seen = set()
    for parts, item in entries:
        if not eligible(parts, args):
            continue
        key = '/'.join(parts).casefold()
        if key in seen:
            raise ValueError('Duplicate source path in ZIP: ' + '/'.join(parts))
        seen.add(key)
        yield parts, lambda i=item: z.read(i)


def collect(entries):
    rows, errors = [], []
    for parts, read in entries:
        name = '/'.join(parts)
        try:
            total, blank, nonblank = measure(read())
        except (OSError, UnicodeError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
            errors.append((name, str(exc)))
            continue
        rows.append((group_for(parts), name, PurePosixPath(name).suffix.lower(), total, blank, nonblank))
    return rows, errors


def aggregate(rows, key):
    data = defaultdict(lambda: [0, 0, 0, 0])
    for row in rows:
        a = data[row[key]]
        a[0] += 1
        for i, value in enumerate(row[3:], 1):
            a[i] += value
    return data


def table(rows, key, label):
    print(f'\n--- By {label} ---')
    print(f'{label:<28} {"Files":>8} {"Lines":>12} {"Blank":>12} {"NonBlank":>12}')
    for name, values in sorted(aggregate(rows, key).items()):
        print(f'{name:<28}' + ''.join(f'{x:>{w},}' for x, w in zip(values, [9, 13, 13, 13])))
    print(f'{"TOTAL":<28}' + ''.join(f'{x:>{w},}' for x, w in zip([len(rows)] + [sum(r[i] for r in rows) for i in (3,4,5)], [9,13,13,13])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', default=str(Path(__file__).resolve().parent), help='Launch root directory or ZIP')
    parser.add_argument('--include-archive', action='store_true')
    parser.add_argument('--include-docs', action='store_true')
    parser.add_argument('--all-files', action='store_true', help='Show every source file instead of top 20')
    parser.add_argument('--csv', type=Path, help='Write per-file CSV (UTF-8 BOM)')
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    try:
        if root.is_dir():
            rows, errors = collect(directory_entries(root, args))
        elif root.is_file() and zipfile.is_zipfile(root):
            with zipfile.ZipFile(root) as z:
                rows, errors = collect(zip_entries(z, args))
        else:
            parser.error('Expected a directory or ZIP: ' + str(root))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        return 1
    print('=== FRB Launch source steps ===')
    print('Target:', root)
    print('Metric: physical lines; NonBlank includes comments and syntax-only lines.')
    print('Archive:', 'included' if args.include_archive else 'excluded', '| Docs:', 'included' if args.include_docs else 'excluded')
    print('Generated/dependency directories and the counter itself are excluded.')
    table(rows, 0, 'Category')
    table(rows, 2, 'Extension')
    print('\n--- By file (' + ('all' if args.all_files else 'top 20') + ', largest first) ---')
    print(f'{"Lines":>12} {"Blank":>12} {"NonBlank":>12}  File')
    ordered = sorted(rows, key=lambda r: (-r[3], r[1]))
    for _, name, _, total, blank, nonblank in ordered if args.all_files else ordered[:20]:
        print(f'{total:>12,} {blank:>12,} {nonblank:>12,}  {name}')
    if args.csv:
        with args.csv.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(('Category', 'File', 'Ext', 'Lines', 'Blank', 'NonBlank'))
            writer.writerows(ordered)
        print('\nCSV:', args.csv.resolve())
    for name, error in errors:
        print(f'ERROR: {name}: {error}', file=sys.stderr)
    if errors or not rows:
        print('INCOMPLETE: read failures or no matching files.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
