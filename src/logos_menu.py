"""Built-in My Work entry, projected without modifying user-owned DataJSON."""
ITEM_ID='__frb_logos_console'
PAGE_ID='work'


def attach(data):
    if not any(p.get('page_id')==PAGE_ID and p.get('enabled',True) for p in data['pages']):
        return data
    if any(r.get('item_id')==ITEM_ID for r in data['items']):
        return data
    row=dict(item_id=ITEM_ID,page_id=PAGE_ID,parent_item_id='',title='FRB Logos Console',
             description='業務Consoleを開く',item_kind='command',icon_key='command',enabled=True,
             sort_order=max([r.get('sort_order',0) or 0 for r in data['items'] if r.get('page_id')==PAGE_ID and not r.get('parent_item_id')]+[0])+10,
             keywords=['Logos','Console','Git'],launch_actions=[{'launch_action_type':'LogosConsole'}],_logos_console=True)
    return {**data,'items':[*data['items'],row]}


def is_builtin(row):
    return (row.get('_logos_console') is True and row.get('page_id')==PAGE_ID and row.get('item_id')==ITEM_ID and not row.get('parent_item_id'))
