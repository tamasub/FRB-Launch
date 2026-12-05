"""Installed Forger templates: folder layout is the menu definition."""
from pathlib import Path
import stat

DEFAULT_TEMPLATE = 'Forger Document Template.json'

def template_root(launch_home):
    return Path(launch_home) / 'templates' / 'forger'

def _link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))

def template_label(path):
    stem = Path(path).stem
    return stem[:-9].rstrip() if stem.lower().endswith(' template') else stem

def template_entries(root, folder=None):
    """Return (label, path, children-or-None); omit empty folders and links."""
    root = Path(root)
    folder = root if folder is None else Path(folder)
    if not folder.is_dir() or _link(folder):
        return []
    result = []
    for p in sorted(folder.iterdir(), key=lambda x: (not x.is_dir(), x.name.casefold())):
        if p.name.startswith('.') or _link(p):
            continue
        if p.is_dir():
            children = template_entries(root, p)
            if children:
                result.append((p.name, p, children))
        elif p.is_file() and p.suffix.lower() == '.json' and not (folder == root and p.name.casefold() == DEFAULT_TEMPLATE.casefold()):
            result.append((template_label(p), p, None))
    return result

def checked_template(root, path):
    root, path = Path(root), Path(path)
    relative = path.relative_to(root)
    if not relative.parts or '..' in relative.parts or path.suffix.lower() != '.json':
        raise ValueError('テンプレートの指定が不正です')
    at = root
    for part in ('', *relative.parts):
        at = at / part
        if _link(at):
            raise ValueError('リンク先のテンプレートは利用できません')
    if not path.is_file():
        raise ValueError('テンプレートがありません')
    return path
