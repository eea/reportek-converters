"""The PRJ converter shows the content of the file as text."""

import os
import subprocess
import sys
import tempfile
import unittest

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PrjAsHtmlTest(unittest.TestCase):
    def convert(self, text, name="test.prj"):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        script = os.path.join(PACKAGE, "bin", "converters", "prj_as_html")
        return subprocess.check_output([sys.executable, script, path]).decode()

    def test_markup_in_the_file_is_shown_as_text(self):
        output = self.convert('PROJCS["<script>alert(1)</script>",GEOGCS["&"]]')
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", output)
        self.assertIn("&amp;", output)
        self.assertIn("&quot;", output)

    def test_markup_in_the_file_name_is_shown_as_text(self):
        output = self.convert("PROJCS[]", name="<b>.prj")
        self.assertNotIn("<b>", output)
        self.assertIn("&lt;b&gt;", output)

    def test_layout_is_kept(self):
        output = self.convert('A["x",B[1,2]]')
        self.assertIn('A[\n    &quot;x&quot;,\n    B[\n        1,', output)
