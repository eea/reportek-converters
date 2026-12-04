"""The converters that show a file as HTML show its content as text, and only
the links that go to web, mail or ftp addresses or are relative."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONVERTERS = os.path.join(PACKAGE, "bin", "converters")

CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
    xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
    xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    xmlns:xlink="http://www.w3.org/1999/xlink"
    office:version="1.2">
<office:body>%s</office:body>
</office:document-content>
"""

BODIES = {
    "odt_to_xhtml.xsl": "<office:text>%s</office:text>",
    "ods_to_xhtml.xsl": (
        '<office:spreadsheet><table:table table:name="S"><table:table-row>'
        "<table:table-cell>%s</table:table-cell>"
        "</table:table-row></table:table></office:spreadsheet>"
    ),
}


class DbfAsHtmlTest(unittest.TestCase):
    def test_markup_in_values_is_shown_as_text(self):
        import dbf

        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "test.dbf")
        table = dbf.Table(path, "name C(60)")
        table.open(dbf.READ_WRITE)
        table.append(("<script>alert(1)</script>&",))
        table.close()
        output = subprocess.check_output(
            [sys.executable, os.path.join(CONVERTERS, "dbf_to_html"), path]
        ).decode()
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;&amp;", output)
        self.assertIn("<th>", output)


@unittest.skipUnless(shutil.which("xsltproc"), "xsltproc is not installed")
class OdfLinksTest(unittest.TestCase):
    def convert(self, stylesheet, href):
        link = '<text:p><text:a xlink:href="%s">the text</text:a></text:p>' % href
        body = BODIES[stylesheet] % link
        return subprocess.run(
            ["xsltproc", os.path.join(CONVERTERS, stylesheet), "-"],
            input=(CONTENT % body).encode(),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.decode()

    def test_links(self):
        kept = (
            "https://example.org/a?b=c:d",
            "HTTP://example.org/",
            "mailto:someone@example.org",
            "ftp://example.org/f",
            "#bookmark",
            "../file.pdf",
            "folder/a:b",
            "/x:y",
        )
        dropped = (
            "javascript:alert(1)",
            "  JavaScript:alert(1)",
            "java&#9;script:alert(1)",
            "java&#10;script:alert(1)",
            "javascript&#58;alert(1)",
            "data:text/html,x",
            "vbscript:x",
        )
        for stylesheet in ("odt_to_xhtml.xsl", "ods_to_xhtml.xsl"):
            for href in kept:
                output = self.convert(stylesheet, href)
                self.assertIn("<a href=", output, (stylesheet, href))
                self.assertIn("the text", output)
            for href in dropped:
                output = self.convert(stylesheet, href)
                self.assertNotIn("<a href=", output, (stylesheet, href))
                self.assertIn("the text", output, (stylesheet, href))
