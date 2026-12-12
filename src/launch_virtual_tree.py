"""Read-only Launch JSON -> Files Exp virtual tree projection.

Every virtual node carries a stable page/item identity.  The source JSON is
never mutated here; future Studio copy/cut/paste must use an explicit changeset
against that identity, not filesystem operations or an in-memory UI row.
"""

from page_presentation import ordered_pages, page_display_title
from logos_menu import is_builtin


def virtual_launch_pages(pages, authored_items, runtime_items=(), *, system_files_item_id='folders'):
    """Return ordered enabled Page trees from *authored* Launch JSON.

    A row is a folder when it has enabled children, or is an explicit category;
    all executable terminal rows are virtual files. Missing/disabled parents
    and broken cyclic references do not become runnable phantom entries.

    Installed apps are the sole runtime-generated exception: the normal Launch
    menu synthesizes them from apps_cache.json beneath a user-authored category
    marked launch_source=installed_apps. Project those same rows into the
    virtual Files List, but never treat them as Studio-authored JSON items.
    """
    result = []
    for page in ordered_pages(pages):
        page_id = str(page.get('page_id') or '')
        if not page_id:
            continue
        label = page_display_title(page)
        # The Files item is a SYSTEM anchor for Exp/List. It is never also
        # listed under My Work (including when its JSON enabled=false).
        rows = [r for r in (authored_items or ())
                if isinstance(r, dict) and r.get('enabled', True)
                and not r.get('shuriken_only', False)
                and str(r.get('item_id')) != system_files_item_id
                and str(r.get('page_id')) == page_id and r.get('item_id')]
        app_categories = {str(r['item_id']) for r in rows
                          if r.get('item_kind') == 'category'
                          and r.get('launch_source') == 'installed_apps'}
        authored_ids = {str(r['item_id']) for r in rows}
        rows.extend(r for r in (runtime_items or ()) if isinstance(r,dict) and is_builtin(r) and r.get('page_id')==page_id and r.get('enabled',True) and r['item_id'] not in authored_ids)
        # Runtime applications live immediately below their authored category.
        rows.extend(r for r in (runtime_items or ())
                    if isinstance(r, dict) and r.get('_installed_app')
                    and r.get('enabled', True)
                    and str(r.get('page_id')) == page_id and r.get('item_id')
                    and str(r.get('item_id')) not in authored_ids
                    and str(r.get('parent_item_id') or '') in app_categories)
        # Browser bookmarks have the same authored-root / runtime-descendant
        # contract, but can be arbitrarily nested. Never import a free-floating
        # runtime item or one whose parent chain is not an enabled bookmark root.
        bookmark_roots = {str(r['item_id']) for r in rows
                          if r.get('item_kind') == 'category'
                          and r.get('launch_source') == 'browser_bookmarks'}
        accepted = set(bookmark_roots)
        pending = [r for r in (runtime_items or ())
                   if isinstance(r, dict) and r.get('_browser_bookmark')
                   and r.get('enabled', True)
                   and str(r.get('page_id')) == page_id and r.get('item_id')
                   and str(r.get('item_id')) not in authored_ids]
        # Breadth-first promotion ensures no bookmarks from invalid parents,
        # disabled roots, other pages, or cyclic chains can appear in Files.
        for _ in range(40):
            newly = [r for r in pending
                     if str(r.get('parent_item_id') or '') in accepted]
            if not newly:
                break
            rows.extend(newly)
            accepted.update(str(r['item_id']) for r in newly)
            promoted = {id(r) for r in newly}
            pending = [r for r in pending if id(r) not in promoted]
        by_parent = {}
        for pos, row in enumerate(rows):
            parent = str(row.get('parent_item_id') or '')
            by_parent.setdefault(parent, []).append((pos, row))
        for siblings in by_parent.values():
            siblings.sort(key=lambda pair: (int(pair[1].get('sort_order') or 0), pair[0]))

        def gather(parent_id, ancestry, depth, breadcrumbs, lineage):
            if depth > 30:
                return []
            children = []
            for _, row in by_parent.get(parent_id, ()):
                item_id = str(row.get('item_id'))
                if item_id in ancestry:
                    continue
                title = str(row.get('title') or item_id)
                descendants = gather(item_id, ancestry | {item_id}, depth + 1,
                                     breadcrumbs + (title,), lineage + (f'item:{page_id}:{item_id}',))
                is_linked_directory = row.get('item_kind') == 'directory' and bool(
                    row.get('launch_browse_target'))
                is_folder = bool(descendants) or row.get('item_kind') == 'category'
                children.append({
                    'source': 'launch_json',
                    'kind': 'linked_directory' if is_linked_directory else 'folder' if is_folder else 'file',
                    'page_id': page_id,
                    'item_id': item_id,
                    'parent_item_id': parent_id,
                    'node_id': f'item:{page_id}:{item_id}',
                    'title': title,
                    'breadcrumbs': breadcrumbs + (title,),
                    'lineage': lineage + (f'item:{page_id}:{item_id}',),
                    'children': descendants,
                    # Preserve source row data for the existing Launch execute path.
                    'row': row,
                    'runtime_catalog': ('installed_apps' if row.get('_installed_app')
                                        else 'browser_bookmarks' if row.get('_browser_bookmark')
                                        else 'logos_console' if is_builtin(row) else ''),
                })
            return children
        result.append({
            'source': 'launch_json', 'kind': 'page', 'page_id': page_id,
            'item_id': '', 'parent_item_id': '',
            'node_id': f'page:{page_id}', 'title': label,
            'breadcrumbs': (label,),
            'lineage': (f'page:{page_id}',),
            'children': gather('', frozenset(), 0, (label,), (f'page:{page_id}',)),
        })
    return result



def virtual_exp_presentation(node, *, system_page_id='system',
                             bookmarks_item_id='__browser_bookmarks_root',
                             bookmark_label='🔖 ブックマーク'):
    """Present System's bookmark category as a Page-level Files Exp root.

    The authored page/item IDs, source rows and runtime bookmark identities are
    untouched. This is a *view-only* alias, also used by List-to-Exp navigation
    so the hidden System ancestor never resurfaces in breadcrumbs or lineage.
    """
    if not isinstance(node, dict) or str(node.get('page_id')) != system_page_id:
        return node
    bookmark_node_id = f'item:{system_page_id}:{bookmarks_item_id}'
    lineage = tuple(node.get('lineage') or ())
    if bookmark_node_id not in lineage:
        return node
    index = lineage.index(bookmark_node_id)
    breadcrumbs = tuple(node.get('breadcrumbs') or ())
    result = dict(node)
    result['lineage'] = lineage[index:]
    result['breadcrumbs'] = (bookmark_label,) + breadcrumbs[index + 1:]
    if node.get('node_id') == bookmark_node_id:
        result['title'] = bookmark_label
        result['kind'] = 'page'  # presentation only; item identity remains intact
    result['children'] = [virtual_exp_presentation(
        child, system_page_id=system_page_id,
        bookmarks_item_id=bookmarks_item_id,
        bookmark_label=bookmark_label) for child in node.get('children', ())]
    return result


def virtual_exp_roots(pages, authored_items, runtime_items=(), *,
                      system_page_id='system',
                      system_files_item_id='folders',
                      bookmarks_item_id='__browser_bookmarks_root'):
    """Files Exp visual roots: normal Pages + a promoted bookmark Page alias.

    The System Page is still a real editable Page in Studio, but not a visible
    Files Exp row. The Files anchor is managed by the physical-root projection;
    do not duplicate it as a virtual folder. Other Pages are unaffected.
    """
    result = []
    for page in virtual_launch_pages(
            pages, authored_items, runtime_items,
            system_files_item_id=system_files_item_id):
        if page['page_id'] != system_page_id:
            result.append(page)
            continue
        for child in page['children']:
            if child.get('item_id') == bookmarks_item_id:
                result.append(virtual_exp_presentation(
                    child, system_page_id=system_page_id,
                    bookmarks_item_id=bookmarks_item_id))
    return result


def virtual_item_identity(node):
    """Future Studio changeset reference; never a physical file path."""
    if not isinstance(node, dict) or node.get('source') != 'launch_json':
        return None
    return {key: str(node.get(key, ''))
            for key in ('source', 'page_id', 'item_id', 'parent_item_id', 'node_id')}



def virtual_studio_target(identity, pages, authored_items):
    """Resolve Properties only for real, enabled Studio-owned Page/items.

    Files Exp also projects bookmarks/apps from runtime catalogs. Those are
    deliberately not editable, even when their IDs resemble user items.
    Never trust a node ID copied from a displayed QStandardItem by itself.
    """
    if not isinstance(identity, dict) or identity.get('source') != 'launch_json':
        return None
    page_id = str(identity.get('page_id') or '')
    item_id = str(identity.get('item_id') or '')
    page = next((p for p in (pages or ()) if isinstance(p, dict)
                 and str(p.get('page_id') or '') == page_id
                 and p.get('enabled', True)), None)
    if page is None:
        return None
    node_id = str(identity.get('node_id') or '')
    if not item_id:
        return ({'kind': 'page', 'page_id': page_id}
                if node_id == f'page:{page_id}' else None)
    if node_id != f'item:{page_id}:{item_id}':
        return None
    for row in (authored_items or ()):
        if (isinstance(row, dict) and row.get('enabled', True)
                and str(row.get('page_id') or '') == page_id
                and str(row.get('item_id') or '') == item_id
                and not row.get('_installed_app')
                and not row.get('_browser_bookmark')):
            return {'kind': 'item', 'page_id': page_id, 'item_id': item_id}
    return None


def virtual_exp_folders(node):
    """Only menu groups (never executable leaves) belong in Files Exp."""
    return [child for child in (node or {}).get('children', ())
            if child.get('kind') != 'file']


def virtual_list_rows(node):
    """Immediate children rendered in Files List; no filesystem path/write.

    Folder-like children can also appear in List, just as Windows Explorer
    shows both directories and files. Executable leaves are never Exp rows.
    The original authored Launch row is preserved for activation by stable ID.
    """
    result = []
    for child in (node or {}).get('children', ()):
        row = dict(child.get('row') or {})
        row['title'] = child['title']
        row['_launch_virtual_node'] = child
        row['item_kind'] = ('directory' if child['kind'] == 'linked_directory'
                            else 'category' if child['kind'] != 'file'
                            else 'virtual_launch_file')
        row.pop('_browse_file', None)
        row.pop('_file', None)
        row.pop('_indexed_file', None)
        result.append(row)
    return result


def virtual_lookup_node(pages, authored_items, page_id, item_id='', runtime_items=()):
    """Find a folder by stable Launch JSON ID, e.g. for List -> Exp return."""
    for page in virtual_launch_pages(pages, authored_items, runtime_items):
        if page['page_id'] != str(page_id):
            continue
        if not item_id:
            return page
        pending = [page]
        while pending:
            entry = pending.pop()
            if entry.get('item_id') == str(item_id):
                return entry
            pending.extend(reversed(entry['children']))
    return None


def virtual_bookmark_execution_row(authored_items, runtime_items, page_id, item_id):
    """Resolve a current browser bookmark only under its enabled authored root.

    The incoming List row is display data, never an execution authority.
    Bookmark folders are not runnable; URL/scheme validation is done by the
    caller via bookmark_web_url, so stale or deleted bookmarks fail closed.
    """
    page_id, item_id = str(page_id or ''), str(item_id or '')
    authored = {str(row.get('item_id')): row for row in (authored_items or ())
                if isinstance(row, dict) and str(row.get('page_id')) == page_id
                and row.get('enabled', True)}
    runtime = {str(row.get('item_id')): row for row in (runtime_items or ())
               if isinstance(row, dict) and str(row.get('page_id')) == page_id
               and row.get('_browser_bookmark') and row.get('enabled', True)}
    leaf = runtime.get(item_id)
    if leaf is None or leaf.get('item_kind') != 'command':
        return None
    seen = {item_id}
    parent_id = str(leaf.get('parent_item_id') or '')
    for _ in range(40):
        if not parent_id or parent_id in seen:
            return None
        seen.add(parent_id)
        root = authored.get(parent_id)
        if root is not None:
            return leaf if (root.get('item_kind') == 'category' and
                            root.get('launch_source') == 'browser_bookmarks') else None
        parent = runtime.get(parent_id)
        if parent is None or parent.get('item_kind') != 'category':
            return None
        parent_id = str(parent.get('parent_item_id') or '')
    return None


def virtual_execution_row(authored_items, runtime_items, page_id, item_id):
    """Resolve a virtual leaf against current data, not a stale UI snapshot.

    Authored entries must still be enabled. Dynamic app rows are allowed only
    under an enabled, user-authored installed_apps category. Thus a virtual
    row can never cause a filesystem operation or execute an arbitrary runtime
    catalog item by forging a page/item ID.
    """
    page_id, item_id = str(page_id or ''), str(item_id or '')
    if not page_id or not item_id:
        return None
    authored = [r for r in (authored_items or ()) if isinstance(r, dict)]
    for row in authored:
        if (str(row.get('page_id') or '') == page_id
                and str(row.get('item_id') or '') == item_id):
            return row if row.get('enabled', True) else None
    for row in (runtime_items or ()):
        if isinstance(row,dict) and is_builtin(row) and row.get('enabled',True) and row['page_id']==page_id and row['item_id']==item_id:
            return row
    app_parents = {str(row.get('item_id')) for row in authored
                   if str(row.get('page_id') or '') == page_id
                   and row.get('enabled', True)
                   and row.get('item_kind') == 'category'
                   and row.get('launch_source') == 'installed_apps'}
    for row in (runtime_items or ()):
        if (isinstance(row, dict) and row.get('_installed_app')
                and row.get('enabled', True)
                and str(row.get('page_id') or '') == page_id
                and str(row.get('item_id') or '') == item_id
                and str(row.get('parent_item_id') or '') in app_parents):
            return row
    return None
