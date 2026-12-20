"""Development handoff archive contract, without GUI or external runtimes."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import make_launch_zip
from ai_workspace_zip import make_ai_zip, REQUIRED_LAUNCH, REQUIRED_STUDIO


class WorkspaceZipTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.launch=self.root/'FRB_Launch'
        self.studio=self.root/'FRB_Studio'
        for root, required in [(self.launch, REQUIRED_LAUNCH),(self.studio, REQUIRED_STUDIO)]:
            for name in required:
                self.put(root,name)
        self.calls=[]
        # The actual quality gates are tested independently; verify entry point invokes them.
        self.gate=patch.object(make_launch_zip,'check_source_contracts',self.calls.append)
        self.gate.start()
        self.addCleanup(self.gate.stop)

    @staticmethod
    def put(root,name,text='fixture'):
        p=root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(text,encoding='utf-8')
        return p

    def test_default_unified_scope_and_unchanged_source(self):
        launch,studio,put=self.launch,self.studio,self.put
        kept=put(studio,'components/table_editor/日本語.md','表の仕様\n')
        required_extra=('wwwroot/js/ui/other.js','wwwroot/css/example.css',
                        'NativeShell/NativeLaunchOptions.cs','tests/ui/keep.mjs',
                        'SeleniumTaste/keep.mjs','studio_overlays/keep.json',
                        'tools/option_settings/tests/keep.mjs')
        for name in required_extra: put(studio,name)
        put(launch,'UserConfig/private.json')
        put(launch,'templates/forger/Qiita Article Template.json')
        put(launch,'defaults/forger/obsolete.json')
        put(launch,'tools/FRB_Window_Inspector/reports/report.json')
        put(launch,'src/__pycache__/a.pyc')
        put(launch,'src/.env')
        put(launch,'assets/_bk/backup.png')
        put(launch,'src/file_index.db-wal')
        put(studio,'data/json/01_main/private.json')
        put(studio,'data/markdown/99_temp/report.md')
        put(studio,'wwwroot/data/json/private.json')
        put(studio,'wwwroot/data/markdown/private.md')
        put(studio,'wwwroot/js/lib/mermaid/mermaid.min.js')
        put(studio,'NativeShell/bin/Program.exe')
        before=kept.read_bytes()
        target=make_ai_zip(launch)
        self.assertEqual(self.calls,[launch])
        self.assertEqual(target.parent,launch/'app_zip')
        self.assertTrue(target.name.startswith('FRB_Apps_AI_components_'))
        self.assertEqual(kept.read_bytes(),before)
        with ZipFile(target) as z:
            names=set(z.namelist())
            self.assertIsNone(z.testzip())
            self.assertIn('FRB_Launch/templates/forger/Qiita Article Template.json',names)
            self.assertNotIn('FRB_Launch/defaults/forger/obsolete.json',names)
            self.assertTrue({f'FRB_Launch/{p}' for p in REQUIRED_LAUNCH}<=names)
            self.assertTrue({f'FRB_Studio/{p}' for p in (*REQUIRED_STUDIO,*required_extra)}<=names)
            self.assertEqual(z.read('FRB_Studio/components/table_editor/日本語.md'),before)
            for forbidden in ('UserConfig/','/reports/','__pycache__/','/.env','/_bk/','.db-wal',
                              '/01_main/','/99_temp/','/mermaid/','/bin/','/wwwroot/data/'):
                self.assertFalse(any(forbidden in n for n in names),forbidden)
            manifest=json.loads(z.read('AI_WORKSPACE_MANIFEST.json'))
            self.assertEqual(manifest['profile'],'components')
            self.assertFalse(manifest['mermaid_included'])
            self.assertIn('wwwroot',manifest['selected_studio_paths'])
            self.assertIn('NativeShell',manifest['selected_studio_paths'])
            self.assertEqual(len(manifest['selected_studio_paths']),len(set(manifest['selected_studio_paths'])))
            for app,values in manifest['projects'].items():
                self.assertEqual(values['files'],len([n for n in names if n.startswith(app+'/')]))

    def test_common_named_assets_are_included_with_existing_exclusions(self):
        # Common source assets travel with the development handoff.
        samples = (
            'FRB_Assets/NameDictionary/person.json',
            'FRB_Assets/NameDictionary/definition_types.json',
            'FRB_Assets/view_definitions/person_view_definitions.json',
            'FRB_Assets/view_definitions/size_definitions.json',
            'FRB_Assets/format_definitions/format_def.json',
            'FRB_Assets/rules_docs/forger_constitution_doc.json',
            'FRB_Assets/validation_types/registry.json',
        )
        fixture_bytes = {}
        for name in samples:
            fixture_bytes['FRB_Launch/'+name] = self.put(
                self.launch, name, '{"name": "共通資産"}\n').read_bytes()
        for name in ('FRB_Assets/.env', 'FRB_Assets/_bk/archive.json',
                     'FRB_Assets/logs/history.log', 'FRB_Assets/private.sqlite3',
                     'FRB_Assets/backup.zip', 'FRB_Assets/private.key'):
            self.put(self.launch, name)
        target = make_ai_zip(self.launch)
        self.assertEqual(self.calls, [self.launch])
        with ZipFile(target) as z:
            names = set(z.namelist())
            self.assertEqual({n for n in names if n.startswith('FRB_Launch/FRB_Assets/')},
                             set(fixture_bytes))
            for name, expected in fixture_bytes.items():
                self.assertEqual(z.read(name), expected)
            self.assertIsNone(z.testzip())

    def test_legacy_option_same_scope_and_mermaid_optional(self):
        launch,studio,put=self.launch,self.studio,self.put
        put(studio,'wwwroot/js/lib/mermaid/mermaid.min.js')
        put(studio,'NativeShell/bin/Program.exe')
        put(studio,'wwwroot/data/json/private.json')
        default=make_ai_zip(launch)
        legacy=make_ai_zip(launch,studio_ui=True)
        mermaid=make_ai_zip(launch,with_mermaid=True)
        self.assertEqual(len({default,legacy,mermaid}),3)
        for target in (default,legacy,mermaid):
            self.assertTrue(target.name.startswith('FRB_Apps_AI_components_'))
        with ZipFile(default) as a,ZipFile(legacy) as b,ZipFile(mermaid) as c:
            names=set(a.namelist())
            self.assertEqual(names,set(b.namelist()))
            self.assertEqual({n:a.read(n) for n in names if n!='AI_WORKSPACE_MANIFEST.json'},
                             {n:b.read(n) for n in names if n!='AI_WORKSPACE_MANIFEST.json'})
            self.assertEqual(set(c.namelist())-names,{'FRB_Studio/wwwroot/js/lib/mermaid/mermaid.min.js'})
            self.assertIn('FRB_Studio/NativeShell/Program.cs',c.namelist())
            self.assertIn('FRB_Studio/wwwroot/index.html',c.namelist())
            self.assertTrue(json.loads(c.read('AI_WORKSPACE_MANIFEST.json'))['mermaid_included'])

    def test_missing_source_fails_without_artifact(self):
        for missing in ('components/generic_editor/editor.js','wwwroot/index.html','NativeShell/Program.cs','NativeShell/NativeShellForm.cs'):
            with self.subTest(missing=missing):
                p=self.studio/missing
                p.unlink()
                with self.assertRaisesRegex(FileNotFoundError,missing.replace('.','\\.')):
                    make_ai_zip(self.launch)
                self.assertFalse(list(self.launch.glob('app_zip/*.zip')))
                self.assertFalse(self.calls)
                self.put(self.studio,missing)

    def test_quality_gate_failure_leaves_no_zip(self):
        with patch.object(make_launch_zip,'check_source_contracts',side_effect=RuntimeError('contract violation')):
            with self.assertRaisesRegex(RuntimeError,'contract violation'):
                make_ai_zip(self.launch)
        self.assertFalse(list(self.launch.glob('app_zip/*.zip')))

    def test_symlink_to_outside_not_included(self):
        outside=self.put(self.root,'external/private.txt')
        try:
            (self.studio/'components/external').symlink_to(outside.parent,target_is_directory=True)
            (self.launch/'src/private.txt').symlink_to(outside)
        except (OSError,NotImplementedError):
            self.skipTest('symlink creation not available')
        with ZipFile(make_ai_zip(self.launch)) as z:
            self.assertFalse(any('private.txt' in n for n in z.namelist()))

    def test_original_zip_still_works(self):
        root=self.root/'backup'
        self.put(root,'src/sample.py','pass')
        with ZipFile(make_launch_zip.make_zip(root)) as z:
            self.assertEqual(z.namelist(),['src/sample.py'])

    def test_cli_default_and_legacy_command(self):
        # Exercise the real CLI in a synthetic workspace with harmless quality-gate fixtures.
        real_src=Path(make_launch_zip.__file__).parent
        for file in ('make_launch_zip.py','ai_workspace_zip.py'):
            shutil.copyfile(real_src/file,self.launch/'src'/file)
        for gate in ('check_dialog_contract.py','check_context_menu_contract.py','check_common_responsibilities.py'):
            self.put(self.launch,'scripts/'+gate,'print("fixture gate executed")\n')
        base=[sys.executable,str(self.launch/'src/make_launch_zip.py'),'--ai']
        for argv in (base,base+['--studio-ui']):
            result=subprocess.run(argv,capture_output=True,text=True,check=True)
            self.assertEqual(result.stdout.count('fixture gate executed'),3)
        products=sorted((self.launch/'app_zip').glob('FRB_Apps_AI_components_*.zip'))
        self.assertEqual(len(products),2)
        for product in products:
            with ZipFile(product) as z:
                self.assertIn('FRB_Studio/wwwroot/index.html',z.namelist())
                self.assertIn('FRB_Studio/NativeShell/Program.cs',z.namelist())
        # Legacy flag is accepted but not shown as an alternative profile.
        result=subprocess.run([sys.executable,str(self.launch/'src/make_launch_zip.py'),'--help'],capture_output=True,text=True,check=True)
        self.assertNotIn('--studio-ui',result.stdout)


if __name__=='__main__':
    unittest.main()
