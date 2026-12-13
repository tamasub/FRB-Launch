"""Built-in My Work entries, projected without modifying user-owned DataJSON."""
ITEM_ID = '__frb_logos_console'
GIT_ITEM_ID = '__frb_logos_git_work'
BUILTIN_IDS = frozenset((ITEM_ID, GIT_ITEM_ID))
PAGE_ID = 'work'


def attach(data):
    if not any(p.get('page_id') == PAGE_ID and p.get('enabled', True) for p in data['pages']):
        return data
    items = list(data['items'])
    order = max([r.get('sort_order', 0) or 0 for r in items if r.get('page_id') == PAGE_ID and not r.get('parent_item_id')] + [0])
    for item_id, title, description, action in (
        (ITEM_ID, 'FRB Logos Console', '業務Consoleを開く', {'launch_action_type': 'LogosConsole'}),
        (GIT_ITEM_ID, 'FRB Git管理', 'Logos Git管理JSONを開く', {'launch_action_type': 'LogosConsole', 'launch_logos_document': 'git_work.json'}),
    ):
        if any(r.get('item_id') == item_id for r in items):
            continue
        order += 10
        items.append(dict(item_id=item_id, page_id=PAGE_ID, parent_item_id='', title=title,
                          description=description, item_kind='command', icon_key='command', enabled=True,
                          sort_order=order, keywords=['Logos','Console','Git'], launch_actions=[action], _logos_console=True))
    return {**data, 'items': items}


def is_builtin(row):
    return (row.get('_logos_console') is True and row.get('page_id') == PAGE_ID
            and row.get('item_id') in BUILTIN_IDS and not row.get('parent_item_id'))
