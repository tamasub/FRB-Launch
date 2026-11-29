"""Make physical Keyboard Ex children match the Files List sort for that folder.

Records are (directory?, pathname, title, original_object); no Qt imports and
no separate popup preference. The pinned '(current folder)' action is excluded.
"""
from middle_folder_filter import filter_sort_folder_rows
from list_sort import order_physical


def sort_physical_popup_records(records, mode, *, type_label=None):
    rows = []
    for i, (is_directory, path, title, _item) in enumerate(records):
        rows.append({'item_kind': 'directory' if is_directory else 'command',
                     'title': str(title), '_browse_file': str(path),
                     '_popup_index': i})
    # Name sorting does not need disk metadata.
    sorted_rows = (order_physical(rows, mode) if mode in ('name', 'name_desc')
                   else filter_sort_folder_rows(rows, '', mode, type_label=type_label))
    return [records[row['_popup_index']][3] for row in sorted_rows]
