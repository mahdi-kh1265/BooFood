import importlib.util,json,unittest,uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]/'worker-ts'
spec=importlib.util.spec_from_file_location('typescript_deploy_config',ROOT/'deploy_config.py')
config=importlib.util.module_from_spec(spec);spec.loader.exec_module(config)

class TypeScriptDeployTests(unittest.TestCase):
    def test_private_existing_binding_and_no_python_runtime(self):
        base=json.loads((ROOT/'wrangler.jsonc').read_text());identifier=str(uuid.uuid5(uuid.NAMESPACE_URL,'synthetic-deployment-binding'))
        result=config.render(base,{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':identifier})
        self.assertEqual(result['name'],'boofood');self.assertTrue(result['workers_dev']);self.assertFalse(result['preview_urls'])
        self.assertEqual(result['main'],'index.ts');self.assertNotIn('python_workers',result.get('compatibility_flags',[]))
        self.assertEqual(result['d1_databases'][0]['database_id'],identifier)
        self.assertEqual(result['d1_databases'][0]['migrations_dir'],'../backend/migrations')
        self.assertEqual(base['name'],'boofood-ts-local-test')
    def test_requires_free_confirmation_and_real_existing_binding(self):
        for env in [{},{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':'invalid'},{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':'00000000-0000-0000-0000-000000000000'}]:
            with self.assertRaises(ValueError):config.render({},env)

