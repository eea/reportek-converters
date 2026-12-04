"""Office files and PDFs are shown as HTML by Apache Tika, with its default
options: what was deleted in a document is not shown."""

import io
import shutil
import unittest
import zipfile
from unittest.mock import patch

import convert

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

DOCUMENT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="%s"><w:body><w:p>
<w:r><w:t>Kept text</w:t></w:r>
<w:del w:id="1" w:author="a" w:date="2026-01-01T00:00:00Z">
<w:r><w:delText>Deleted text</w:delText></w:r></w:del>
</w:p></w:body></w:document>""" % W

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


@unittest.skipUnless(shutil.which("java"), "java is not installed")
class TikaTest(unittest.TestCase):
    def test_deleted_content_is_not_shown(self):
        import os
        import tempfile

        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as docx:
            docx.writestr("[Content_Types].xml", CONTENT_TYPES)
            docx.writestr("_rels/.rels", RELS)
            docx.writestr("word/document.xml", DOCUMENT)
        fd, path = tempfile.mkstemp(suffix=".docx")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "wb") as f:
            f.write(data.getvalue())
        output = convert.call("tohtml", path).decode()
        self.assertIn("Kept text", output)
        self.assertNotIn("Deleted text", output)
        # only the page: no messages of Tika before it
        self.assertTrue(output.lstrip().startswith("<html"), output[:200])
