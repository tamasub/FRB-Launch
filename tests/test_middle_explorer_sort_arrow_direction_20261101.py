"""Test the semantic direction and shared drawing, not native Qt enum inversion."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
from list_sort import chevron_points

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / 'src' / 'expanded_view.py'


def _method(path, name, scope):
    module = ast.parse(path.read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), str(path), 'exec'), scope)
    return scope[name]


class Header:
    def __init__(self):
        self.indicator = None
        self.shown = False

    def setSortIndicator(self, column, order):
        self.indicator = (column, order)

    def setSortIndicatorShown(self, shown):
        self.shown = shown


def test_all_columns_show_explorer_arrows_without_reversing_sort_mode():
    Qt = NS(SortOrder=NS(AscendingOrder='asc', DescendingOrder='desc'))
    set_sort = _method(ROOT/'src/list_sort_header.py', 'set_list_sort', {'Qt': Qt})
    update = _method(VIEW, '_update_middle_header_sort', {'set_list_sort': set_sort})
    for prefix, column in [('name', 0), ('date', 1), ('size', 2), ('type', 3)]:
        for descending in (False, True):
            mode = prefix + ('_desc' if descending else '' if prefix == 'name' else '_asc')
            header = Header()
            view = NS(_middle_sort_mode=mode, middle=NS(tree=NS(header=lambda: header)))
            update(view)
            assert header.indicator == (column, 'desc' if descending else 'asc')
            assert header.shown and view._middle_sort_mode == mode
            left, tip, right = chevron_points(10, 10, descending)
            assert left[1] == right[1]
            assert (tip[1] > left[1]) == descending
    set_sort(header, 0, visible=False)
    assert not header.shown


def test_sort_order_is_still_managed_by_folder_data_not_qt_header():
    source = VIEW.read_text(encoding='utf-8')
    assert 'self.tree.setSortingEnabled(False)' in source
    assert 'rows = filter_sort_folder_rows(' in source
    assert 'sort_mode_for_header(logical_column, self._middle_sort_mode)' in source
    assert 'self._update_middle_header_sort()' in source
