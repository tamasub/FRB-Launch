"""Global Treasure entries use the existing read-only host (no native GUI)."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock
import sys

from launch_action_menu_model import action_is_available

APP = (Path(__file__).resolve().parents[1] / 'src/app.py').read_text('utf-8')
CLASS = next(c for c in ast.parse(APP).body if isinstance(c, ast.ClassDef) and c.name == 'Launcher')

def method(name, env):
    fn = next(n for n in CLASS.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), name, 'exec'), env)
    return env[name]

class Menu:
    def __init__(self): self.rows = []
    def addAction(self, title):
        action = NS(title=title, setIcon=Mock(), setEnabled=Mock(), triggered=NS(connect=Mock()))
        self.rows.append(action)
        return action
    def addSection(self, title): self.addAction(title)
    def addSeparator(self): self.addAction('|')


def test_virtual_list_category_entry_before_registration_and_dispatches_once():
    jobs = []
    execute = method('execute_launch_action', {'action_is_available': action_is_available})
    owner = NS(pages=[], authored_items=[{'page_id':'work','item_id':'cat','item_kind':'category'}],
               expanded_view=NS(isVisible=lambda:True, _workspace_mode='files', _virtual_directory_node=None),
               expanded_options={}, _create_files_context_menu=lambda *_:Menu(),
               _selected_launch_json_items=lambda *_a, **_kw:[],
               _add_registration_menu_actions=lambda m,*_a,**_kw:m.addAction('カテゴリーフォルダーを作成...'),
               _add_launch_copy_actions=Mock(), _add_registered_filesystem_open_action=Mock(),
               _add_launch_sort_actions=Mock(), open_treasure_explorer=Mock())
    owner.execute_launch_action = lambda action: execute(owner, action)
    builder = method('show_virtual_launch_context', {
        'virtual_studio_target':lambda *_:{'kind':'item','page_id':'work','item_id':'cat'},
        'context_action_icon':lambda k:k, 'launch_sort_scope':lambda _:None,
        'QTimer':NS(singleShot=lambda _,cb:jobs.append(cb)), 'QApplication':NS()})
    identity = {'source':'launch_json','page_id':'work','item_id':'cat'}
    menu = builder(owner, identity, None, list_context=True, return_menu=True)
    labels = [a.title for a in menu.rows]
    assert labels.count('宝箱から探索') == 1
    assert labels[1:4] == ['宝箱から探索','|','カテゴリーフォルダーを作成...']
    action = menu.rows[1]
    action.setIcon.assert_called_once_with('treasure_explore')
    action.triggered.connect.call_args.args[0](False)
    owner.open_treasure_explorer.assert_not_called()
    assert len(jobs) == 1
    jobs.pop()()
    owner.open_treasure_explorer.assert_called_once_with()
    exp = builder(owner, identity, None, list_context=False, return_menu=True)
    assert '宝箱から探索' not in [a.title for a in exp.rows]


def test_global_and_folder_entries_share_host_and_keep_existing_window_lifecycle(tmp_path, monkeypatch):
    folder = tmp_path/'folder'; folder.mkdir()
    home = tmp_path/'launch'; home.mkdir()
    old = Mock()
    host = ModuleType('option_settings_window')
    host.OptionSettingsWindow = Mock(side_effect=lambda *a,**k:Mock())
    monkeypatch.setitem(sys.modules,'option_settings_window',host)
    owner = NS(_quick_dive_window=old,expander=lambda:NS(values={}),color_theme='light',
               ask_remote_confirmation=Mock(),show_launch_notice=Mock(),error=Mock())
    open_explorer = method('open_treasure_explorer', {'Path':Path,'LAUNCH_HOME':home,'STATE':tmp_path,
        'Qt':NS(WidgetAttribute=NS(WA_DeleteOnClose=1))})
    open_explorer(owner)
    old.close.assert_called_once()
    first = owner._quick_dive_window
    assert host.OptionSettingsWindow.call_args.kwargs['treasure_folder']==home.resolve()
    open_explorer(owner,folder)
    first.close.assert_called_once()
    assert host.OptionSettingsWindow.call_args.kwargs['treasure_folder']==folder.resolve()
    # Late destruction of the old window must not clear the new reference.
    first.destroyed.connect.call_args.args[0]()
    assert owner._quick_dive_window is not None
    owner.error.assert_not_called()
