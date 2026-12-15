"""Focused engineering checks of the fixed-base boundary; no 1C execution."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

SPEC=importlib.util.spec_from_file_location('onec_runtime',Path(__file__).resolve().parents[1]/'scripts/onec_runtime.py')
r=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)

class RuntimePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'bases.json'
        self.data={'bases':{'test':{'url':'http://127.0.0.1:6003/mcp','environment':'test','confirmed_test_copy':True,'allow_query':True,'allow_code':True,'token_env':'ONEC_TEST_TOKEN'},'production':{'url':'http://127.0.0.1:6004/mcp','environment':'production','read_only_identity':True,'token_env':'ONEC_PROD_TOKEN'}}}
    def load(self, identifier='test'):
        self.path.write_text(json.dumps(self.data))
        self.path.chmod(0o600)
        return r.load_base(self.path,identifier)
    def test_production_code_and_query_denied_even_with_flags(self):
        self.data['bases']['production'].update(allow_query=True,allow_code=True,confirmed_test_copy=True)
        base=self.load('production')
        for name in ('execute_query','execute_code','restart_1c_session','close_1c_session','submit_for_deanonymization'):
            with self.assertRaises(r.PolicyError):r.authorize(base,name,{})
        r.authorize(base,'get_metadata',{})
    def test_unadvertised_future_tools_fail_closed(self):
        base=self.load()
        with self.assertRaises(r.PolicyError):r.authorize(base,'future_admin_tool',{})
    def test_test_binding_supports_query_and_code(self):
        base=self.load()
        r.authorize(base,'execute_query',{'query':'ВЫБРАТЬ 1 КАК Значение'})
        r.authorize(base,'execute_code',{'code':'Результат = 1;'})
    def test_unconfirmed_test_copy_fails_closed(self):
        self.data['bases']['test'].pop('confirmed_test_copy')
        base=self.load()
        with self.assertRaises(r.PolicyError):r.authorize(base,'execute_code',{})
    def test_routing_arguments_denied(self):
        base=self.load()
        for key in ('channel','url','base','endpoint','headers'):
            with self.assertRaises(r.PolicyError):r.authorize(base,'get_metadata',{key:'production'})
    def test_shared_endpoint_is_not_a_boundary(self):
        self.data['bases']['production']['url']=self.data['bases']['test']['url']
        with self.assertRaises(r.PolicyError):self.load()
    def test_urls_require_tls_or_loopback_and_no_channel(self):
        for url in ('http://lan.example.org/mcp','http://127.0.0.1:6003/mcp?channel=test','https://user:secret@example.org/mcp','https://example.org/mcp#test'):
            self.data['bases']['test']['url']=url
            with self.assertRaises(r.PolicyError):self.load()
    def test_production_identity_must_be_explicit(self):
        self.data['bases']['production']['read_only_identity']=False
        with self.assertRaises(r.PolicyError):self.load()
    def test_tokens_not_written_in_config(self):
        self.load()
        config=r.configure('hermes',self.path,'test')
        self.assertNotIn('Bearer',config)
        self.assertNotIn('http://',config)
        self.assertEqual(json.loads(config)['mcp_servers']['onec-runtime-test']['args'][-1], 'onec-test')
        self.assertIn('ssh',config)
        self.assertNotIn(str(self.path),config)
    def test_unknown_base_rejected(self):
        with self.assertRaises(r.PolicyError):self.load('missing')
    def test_malformed_identifier_rejected(self):
        self.data['bases']['bad.id]']=self.data['bases'].pop('test')
        with self.assertRaises(r.PolicyError):self.load('bad.id]')
    @unittest.skipIf(os.name=='nt','Unix permission check')
    def test_registry_permissions(self):
        self.load()
        self.path.chmod(0o644)
        with self.assertRaises(r.PolicyError):r.load_base(self.path,'test')
    def test_policy_flags_do_not_accept_string_true(self):
        self.data['bases']['test']['confirmed_test_copy']='true'
        with self.assertRaises(r.PolicyError):self.load()

    def test_remote_https_is_not_local(self):
        self.data['bases']['test']['url']='https://remote.example.org/mcp'
        with self.assertRaises(r.PolicyError):self.load()

    def test_no_local_serve(self):
        from unittest.mock import patch
        self.data['bases'].pop('production')
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(r.PolicyError):r.private_token(self.load(),self.path)

    def test_wildcard_listener(self):
        from unittest.mock import patch
        from types import SimpleNamespace as Obj
        import psutil
        def listener(ip):return Obj(status=psutil.CONN_LISTEN,laddr=Obj(ip=ip,port=6003))
        with patch.object(psutil,'net_connections',return_value=[listener('127.0.0.1'),listener('::')]):
            with self.assertRaises(r.PolicyError):r.check_listener(self.load())

    def test_auth_probes(self):
        from unittest.mock import AsyncMock
        from types import SimpleNamespace as Obj
        import asyncio
        for codes in [(200,), (401,200), (401,401)]:
            client=Obj(post=AsyncMock(side_effect=[Obj(status_code=c) for c in codes]))
            probe=r.check_auth(client,self.load()['url'])
            if codes==(401,401):asyncio.run(probe)
            else:
                with self.assertRaises(r.PolicyError):asyncio.run(probe)

    def test_parameter_diagnostics(self):
        from types import SimpleNamespace as Obj
        tool=Obj(inputSchema={'type':'object','properties':{'query':{'type':'string'}},'required':['query']})
        for args in [{},{'query':42},{'sql':'private-value'}]:
            message=r.check_arguments(tool,args)
            self.assertIn('query',message)
            self.assertNotIn('private-value',message)
        self.assertIsNone(r.check_arguments(tool,{'query':'example'}))

if __name__=='__main__':unittest.main()
