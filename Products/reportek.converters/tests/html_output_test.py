"""The converters that show a file as HTML show its content as text, and only
the links that go to web, mail or ftp addresses or are relative."""

import os
import re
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


STYLES = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
    xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
    xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
    xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
    office:version="1.2">
<office:automatic-styles>
  <style:style style:name="%(name)s" style:family="paragraph">
    <style:text-properties fo:font-weight="bold" fo:color="%(value)s"
        style:font-name="%(value)s" fo:text-align="%(value)s"/>
  </style:style>
  <style:style style:name="T1" style:family="table">
    <style:table-properties style:width="%(value)s"/>
  </style:style>
  <text:list-style style:name="L1">
    <text:list-level-style-bullet text:level="%(value)s"/>
  </text:list-style>
</office:automatic-styles>
<office:body>%(body)s</office:body>
</office:document-content>
"""


@unittest.skipUnless(shutil.which("xsltproc"), "xsltproc is not installed")
class OdfStylesTest(unittest.TestCase):
    """The names and values of the styles of a document are written into the
    CSS of the page only as names and values: they add no rules."""

    def convert(self, stylesheet, name, value):
        paragraph = '<text:p text:style-name="%s">the text</text:p>' % name
        body = BODIES[stylesheet] % paragraph
        content = STYLES % {"name": name, "value": value, "body": body}
        output = subprocess.run(
            ["xsltproc", os.path.join(CONVERTERS, stylesheet), "-"],
            input=content.encode(),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.decode()
        css = output.split("<style", 1)[1].split("</style>", 1)[0]
        return output, css

    def test_the_names_and_values_of_the_styles(self):
        rule = "} body{background:url(https://evil\\2e example/t\\2e gif)} \\2e x{"
        for stylesheet in ("odt_to_xhtml.xsl", "ods_to_xhtml.xsl"):
            for name, value in (
                ("P1" + rule, "red"),
                ("P1", "red" + rule),
                ("P1", "Arial&quot;" + rule + "&quot;"),
                ("P1&lt;/style&gt;&lt;script&gt;alert(1)&lt;/script&gt;", "red"),
            ):
                with self.subTest(stylesheet=stylesheet, name=name, value=value):
                    output, css = self.convert(stylesheet, name, value)
                    self.assertNotIn("body{", css.replace(" ", ""))
                    self.assertNotIn("url(", css)
                    self.assertNotIn("\\", css)
                    self.assertNotIn("<script", output)
                    # each rule starts its own line: none starts inside another
                    rules = re.findall(r"^[^{}\n]*\{", css, re.M)
                    self.assertEqual(len(rules), css.count("{"))
                    self.assertEqual(css.count("{"), css.count("}"))
                    # and the class of the paragraph is the one of its rule
                    selectors = re.findall(r"^\s*\.([^{\s]*)\{", css, re.M)
                    div = re.search(r'<div class="([^"]*)">the text', output)
                    self.assertIn(div.group(1), selectors)

    def test_a_value_starts_no_comment(self):
        for stylesheet in ("odt_to_xhtml.xsl", "ods_to_xhtml.xsl"):
            output, css = self.convert(stylesheet, "P1", "red /* x */")
            self.assertNotIn("/*", css)
            self.assertNotIn("*/", css)
            self.assertIn("color: red / x /;", css)

    def test_the_usual_names_are_kept(self):
        for stylesheet in ("odt_to_xhtml.xsl", "ods_to_xhtml.xsl"):
            output, css = self.convert(stylesheet, "Heading_20_1.A-2", "#ff0000")
            self.assertIn(".Heading_20_1_A-2{", css)
            self.assertIn("color: #ff0000;", css)
            self.assertIn('<div class="Heading_20_1_A-2">the text</div>', output)
