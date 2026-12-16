"""Targeted engineering checks for the nine independent FAILs, not a QA rerun.

Set TOOLKIT_UPSTREAM to the pinned checkout or fetch into the standard cache.
Missing source bytes skip execution checks; independent acceptance remains pending.
"""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('patches', ROOT / 'scripts/patches.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
COMMIT = '052f5bb18f7120f033f2f302fd4ddb5945db3edb'
SOURCE = Path(os.environ.get('TOOLKIT_UPSTREAM', ROOT / '.toolkit/sources/cc-1c-skills' / COMMIT))

class PatchIntegrity(unittest.TestCase):
    def test_manifest_covers_nine_scenarios(self):
        manifest = json.loads((ROOT/'patches/manifest.json').read_text())
        old_ids = {'qa-cf-info', 'qa-meta-info', 'qa-meta-decompile', 'qa-cfe-init',
                   'qa-cfe-validate', 'qa-form-add', 'qa-skd-edit', 'qa-subsystem-edit'}
        old = [x for x in manifest['patches'] if x['id'] in old_ids]
        self.assertEqual(len(old), 8)
        self.assertEqual(sum(len(x['scenarios']) for x in old), 9)
        self.assertGreaterEqual(len(manifest['patches']), 10)
        self.assertGreaterEqual(sum(len(x['scenarios']) for x in manifest['patches']), 11)
        for entry in manifest['patches']:
            raw = (ROOT/'patches'/entry['file']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),entry['patch_sha256'])
            with self.assertRaisesRegex(ValueError, 'preimage mismatch'):
                p.apply_patch(entry['path'], b'wrong upstream revision')
    def test_unrelated_bytes_unchanged(self):
        self.assertEqual(p.apply_patch('.agents/skills/other/SKILL.md',b'original'),b'original')

@unittest.skipUnless((SOURCE/'.agents/skills/cf-info/scripts/cf-info.py').is_file(), 'Pinned upstream source not fetched')
class DefectChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
    def source(self,skill):
        name = f'.agents/skills/{skill}/scripts/{skill}.py'
        return p.apply_patch(name,(SOURCE/name).read_bytes()).decode()
    def run_script(self,skill,*args):
        script=self.work/f'{skill}.py'; script.write_text(self.source(skill))
        return subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,text=True)
    @unittest.skipUnless((ROOT / '.toolkit/sources/cc-1c-skills' / COMMIT / 'LICENSE').is_file(), 'Complete pinned install cache required')
    def test_fresh_install_contains_all_corrected_script_bytes(self):
        manifest=json.loads((ROOT/'patches/manifest.json').read_text())
        home=self.work/'installed-home'
        args=[sys.executable,str(ROOT/'scripts/toolkit.py'),'install','--agent','hermes','--home',str(home),'--offline','--allow','admin,web-testing']
        for entry in manifest['patches']:
            args += ['--skill', entry['path'].split('/')[2]]
        env=dict(os.environ);env.pop('HERMES_HOME',None)
        result=subprocess.run(args,capture_output=True,text=True,env=env)
        self.assertEqual(result.returncode,0,result.stderr)
        old_ids = {'qa-cf-info', 'qa-meta-info', 'qa-meta-decompile', 'qa-cfe-init',
                   'qa-cfe-validate', 'qa-form-add', 'qa-skd-edit', 'qa-subsystem-edit'}
        for entry in manifest['patches']:
            target=home/'.hermes/skills'/Path(entry['path']).relative_to('.agents/skills')
            if entry['id'] in old_ids:
                self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(),entry['output_sha256'])
            elif target.suffix == '.py':
                self.assertIn('runtime policy guard', target.read_text(encoding='utf-8-sig'))
        init=home/'.hermes/skills/cfe-init/scripts/cfe-init.py'
        output=self.work/'invalid-extension'
        result=subprocess.run([sys.executable,str(init),'-Name','','-OutputDir',str(output)],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(output.exists())

    def test_three_broken_xml_errors_are_controlled(self):
        broken=self.work/'broken.xml'; broken.write_text('<MetaDataObject><Name>')
        for skill,flag in [('cf-info','-ConfigPath'),('meta-info','-ObjectPath'),('meta-decompile','-ObjectPath')]:
            with self.subTest(skill=skill):
                result=self.run_script(skill,flag,broken)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('[ERROR]',result.stderr)
                self.assertNotIn('Traceback',result.stderr)
    def test_empty_and_whitespace_names_create_nothing(self):
        for name in ('','   ','../escape','Bad/Name'):
            out=self.work/'output'
            result=self.run_script('cfe-init','-Name',name,'-OutputDir',out)
            self.assertNotEqual(result.returncode,0);self.assertFalse(out.exists())
            result=self.run_script('form-add','-ObjectPath',self.work/'absent.xml','-FormName',name)
            self.assertNotEqual(result.returncode,0);self.assertNotIn('Traceback',result.stderr)
    def test_language_normalization_preserves_real_mismatch(self):
        code=self.source('cfe-validate')
        start=code.index('            src_def_lang = re.sub(')
        stop=code.index('\n        # Дубль связи:',start)
        # Execute the actual patched comparison and its existing error branch.
        import textwrap,re
        fragment=textwrap.dedent(code[start:stop]); fragment=fragment[:fragment.index('        #') ] if '        #' in fragment else fragment
        # This range starts inside `if src_root`; execute only the compare block.
        tree=ast.parse(code)
        for left,right,expected in [('Language.Русский','Русский',True),('Русский','Language.Русский',True),('Language.Русский','English',False)]:
            class Result:
                def __init__(self):self.errors=[]
                def error(self,message):self.errors.append(message)
            scope={'re':re,'src_def_lang':right,'ext_def_lang':left,'def_lang':left,'check18_count':0,'check18_ok':True,'r':Result()}
            exec(fragment,scope)
            self.assertEqual(scope['check18_ok'],expected)
    def test_subsystem_missing_object_refused_without_write(self):
        cfg=self.work/'Configuration.xml'
        cfg.write_text('<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"><Configuration><ChildObjects><Report>Exists</Report></ChildObjects></Configuration></MetaDataObject>')
        sub=self.work/'Subsystems'/'Demo.xml'; sub.parent.mkdir()
        sub.write_text('<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"><Subsystem><Properties><Name>Demo</Name><Content/></Properties><ChildObjects/></Subsystem></MetaDataObject>')
        original=sub.read_bytes()
        result=self.run_script('subsystem-edit','-SubsystemPath',sub,'-Operation','add-content','-Value','Report.Missing')
        self.assertNotEqual(result.returncode,0);self.assertIn('Object not found',result.stderr);self.assertEqual(sub.read_bytes(),original)
        valid=self.run_script('subsystem-edit','-SubsystemPath',sub,'-Operation','add-content','-Value','Report.Exists','-NoValidate')
        self.assertEqual(valid.returncode,0,valid.stderr)
        self.assertIn('Report.Exists',sub.read_text())
    def test_skd_invalid_field_rejected_by_actual_parser(self):
        tree=ast.parse(self.source('skd-edit'))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='parse_field_shorthand')
        import re
        scope={'re':re,'sys':sys,'resolve_type_str':lambda s:s}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'actual-parser','exec'),scope)
        with self.assertRaises(SystemExit):scope['parse_field_shorthand']('::broken::')
        self.assertEqual(scope['parse_field_shorthand']('Amount:xs:decimal')['dataPath'],'Amount')

if __name__=='__main__':unittest.main()
