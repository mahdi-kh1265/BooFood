import tempfile
import unittest
from pathlib import Path
from build_runtime import stage

class RuntimeBundleTests(unittest.TestCase):
    def test_only_transitive_local_imports_are_staged(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,source in {'worker':'import json\nfrom helper import value\n','helper':'from nested import value\n','nested':'value=1\n','password_admin':'SECRET_TOOL=True\n'}.items():
                (root/(name+'.py')).write_text(source)
            (root/'.venv').mkdir()
            (root/'.venv'/'secret.py').write_text('not_runtime=True')
            self.assertEqual(stage(root),['helper','nested','worker'])
            self.assertEqual(sorted(p.name for p in (root/'runtime').iterdir()),['helper.py','nested.py','worker.py'])
            (root/'helper.py').write_text('value=2\n')
            self.assertEqual(stage(root),['helper','worker'])
            self.assertFalse((root/'runtime'/'nested.py').exists())
