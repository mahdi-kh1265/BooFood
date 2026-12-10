import re
import tempfile
import unittest
from pathlib import Path
from build_browser import version_shell

class ShellUpgradeTests(unittest.TestCase):
    def test_revision_changes_match_prefetch_and_are_repeatable(self):
        with tempfile.TemporaryDirectory() as folder:
            public=Path(folder)
            (public/'index.html').write_text('<script src="/app.js"></script><script src="/auth.bundle.js?v=old"></script>')
            (public/'sw.js').write_text("const CACHE='old';const SHELL=['/app.js','/auth.bundle.js?v=old'];")
            (public/'app.js').write_text('app1')
            (public/'auth.bundle.js').write_text('auth1')
            version_shell(public)
            first=(public/'index.html').read_text()
            worker=(public/'sw.js').read_text()
            for url in re.findall('src="([^"]+)"',first):
                self.assertIn("'"+url+"'",worker)
                self.assertRegex(url,r'\\?v=[0-9a-f]{16}$')
            version_shell(public)
            self.assertEqual(first,(public/'index.html').read_text())
            self.assertEqual(worker,(public/'sw.js').read_text())
            (public/'app.js').write_text('app2')
            version_shell(public)
            self.assertNotEqual(first,(public/'index.html').read_text())
            self.assertNotEqual(worker,(public/'sw.js').read_text())
