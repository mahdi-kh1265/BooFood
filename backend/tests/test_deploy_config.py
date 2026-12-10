import unittest
import uuid
from deploy_config import render

class DeploymentGuardTests(unittest.TestCase):
    def test_free_confirmation_and_real_binding_required(self):
        for env in [{},{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':'00000000-0000-0000-0000-000000000000'}]:
            with self.assertRaises(ValueError):render({},env)
    def test_config_does_not_mutate_local_binding(self):
        source={'d1_databases':[{'database_name':'local'}]};id=str(uuid.uuid4())
        out=render(source,{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':id})
        self.assertEqual(source['d1_databases'][0]['database_name'],'local')
        self.assertEqual(out['d1_databases'][0]['database_id'],id)
        self.assertEqual(out['d1_databases'][0]['binding'],'DB')

    def test_existing_build_pipeline_targets_typescript_only(self):
        base={'main':'runtime/worker.py','base_dir':'runtime','python_modules':{'exclude':[]},'compatibility_flags':['python_workers']}
        out=render(base,{'BOOFOOD_FREE_CONFIRMED':'yes','BOOFOOD_D1_ID':str(uuid.uuid4())})
        self.assertEqual(out['main'],'../worker-ts/index.ts')
        self.assertEqual(out['compatibility_flags'],[])
        self.assertNotIn('base_dir',out);self.assertNotIn('python_modules',out)
        self.assertEqual(base['main'],'runtime/worker.py')
