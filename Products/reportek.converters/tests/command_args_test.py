"""Values of a request reach a converter's command as words, never as shell
syntax."""

import os
import tempfile
import unittest
from unittest.mock import patch

import convert
from convert import Converter, call


class CommandArgumentsTest(unittest.TestCase):
    """The values of a request are passed to the command as they are, one
    word each, whatever characters they have."""

    def run_echo(self, *args):
        converter = Converter(
            name="echo_args",
            command="printf '%s\\n' {0} {1}",
            accepted_content_types=[],
        )
        with patch.dict(convert.converters, {"echo_args": converter}):
            return call("echo_args", args[0], list(args[1:])).decode()

    def test_shell_syntax_is_not_run(self):
        marker = os.path.join(tempfile.mkdtemp(), "ran")
        for value in (
            "x;touch${IFS}%s" % marker,
            "$(touch${IFS}%s)" % marker,
            "`touch${IFS}%s`" % marker,
            "x&&touch${IFS}%s" % marker,
            "x|touch${IFS}%s" % marker,
            "x;touch %s" % marker,
            "x\ntouch %s" % marker,
            "x>%s" % marker,
        ):
            output = self.run_echo("file", value)
            self.assertFalse(os.path.exists(marker), repr(value))
            self.assertEqual(
                output, "file\n%s\n" % "\n".join(value.split()), repr(value)
            )

    def test_quotes_are_kept(self):
        self.assertEqual(self.run_echo("f", "it's\"q\""), "f\nit's\"q\"\n")

    def test_several_xpaths_in_one_value_are_several_words(self):
        # EnvelopeCustomDataflows.update_doc_metadata sends "xpath1 xpath2"
        self.assertEqual(
            self.run_echo("f", "//A/* //B[@x='1']"), "f\n//A/*\n//B[@x='1']\n"
        )

    def test_xml_to_json_xpaths_are_quoted_words(self):
        command = convert.converters["xml_to_json"].command
        self.assertIn("{1}", command)
        with patch.object(convert.subprocess, "check_output") as check_output:
            check_output.return_value = b"{}"
            call("xml_to_json", "/tmp/f.xml", ["//a;id //b"])
        sent = check_output.call_args[0][0]
        self.assertTrue(sent.endswith(" --k '//a;id' //b"), sent)


class AdditionalFilesTest(unittest.TestCase):
    """The shapefile converters get the .shx and .dbf saved by the service,
    whatever values the request has."""

    def test_values_of_the_request_are_not_passed(self):
        import io

        import web

        client = web.create_app().test_client()
        with patch.object(web, "call", return_value=b"png") as called:
            client.post(
                "/convert/shp2img",
                data={
                    "extraparams": "/etc/passwd",
                    "file": (io.BytesIO(b"shp"), "a.shp"),
                    "shx": (io.BytesIO(b"shx"), "a.shx"),
                    "dbf": (io.BytesIO(b"dbf"), "a.dbf"),
                },
            )
        name, filepath, extra = called.call_args[0]
        self.assertEqual(name, "shp2img")
        self.assertEqual(
            [os.path.splitext(p)[1] for p in extra], [".shx", ".dbf"]
        )
        self.assertNotIn("/etc/passwd", extra)

    def test_empty_value(self):
        # gives no word, as the shell did with an empty unquoted value
        converter = Converter(name="echo_args", command="printf '%s|' {0} {1}", accepted_content_types=[])
        with patch.dict(convert.converters, {"echo_args": converter}):
            self.assertEqual(call("echo_args", "f", [""]).decode(), "f|")
