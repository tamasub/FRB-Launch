"""One List sorting policy: compare text naturally, preserve raw numeric values.

Windows uses the Shell's logical filename comparator. On other platforms the
numeric-token fallback is deterministic, not a claim of exact Shell parity.
Virtual authored ordering and physical folder grouping are separate policies.
"""
import os
import re
from functools import cmp_to_key


def _windows_comparator():
    if os.name != 'nt':
        return None
    import ctypes
    fn = ctypes.windll.shlwapi.StrCmpLogicalW
    fn.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p)
    fn.restype = ctypes.c_int
    return fn


_shell_compare = _windows_comparator()


def _natural_key(value):
    return tuple((1, int(part)) if part.isdecimal() else (0, part.casefold())
                 for part in re.split(r'(\d+)', str(value)))


def compare_text(left, right):
    left, right = str(left), str(right)
    if _shell_compare is not None:
        return _shell_compare(left, right)
    a, b = _natural_key(left), _natural_key(right)
    return (a > b) - (a < b)


def order_text(rows, value, descending=False):
    return sorted(rows, key=cmp_to_key(lambda a, b: compare_text(value(a), value(b))),
                  reverse=descending)


def order_physical(rows, mode, *, type_label=None, description=None, item_kind=None):
    """Sort a projection, never mutate canonical rows. Unknown metadata last."""
    descending = mode.endswith('desc')
    result = order_text(rows, lambda r: r.get('title', ''), mode == 'name_desc')
    if mode.startswith(('date', 'size')):
        field = '_middle_mtime' if mode.startswith('date') else '_middle_size_bytes'
        result.sort(key=lambda r: r.get(field) if r.get(field) is not None else 0,
                    reverse=descending)
        result.sort(key=lambda r: r.get(field) is None)
    elif mode.startswith('type'):
        result = order_text(result, type_label or (lambda r: r.get('_middle_type', '')), descending)
    elif mode.startswith('description') and description:
        result = order_text(result, description, descending)
    elif mode.startswith('item_kind') and item_kind:
        result = order_text(result, item_kind, descending)
    # Preserve Launch's navigation contract (folders always above files).
    result.sort(key=lambda r: r.get('item_kind') not in ('category', 'directory'))
    return result


def chevron_points(x, y, descending):
    """Explorer direction in screen coordinates: up=ascending, down=descending."""
    offset = 2 if descending else -2
    return ((x - 3, y - offset), (x, y + offset), (x + 3, y - offset))
