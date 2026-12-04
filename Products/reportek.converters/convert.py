#!/usr/bin/env python
import json
import logging
import os
import shlex
import subprocess
import sys
import tempfile

import flask
from path import Path

logging.basicConfig(
    format="%(asctime)s [%(levelname)s]: %(message)s",
    datefmt="%d/%m/%Y %I:%M:%S %p",
)
conversion_log = logging.getLogger(__name__ + ".monitoring")
conversion_log.setLevel(logging.DEBUG)


class ConversionError(Exception):
    """Raised when returncode is not 0"""


def init_converters():
    config_path = Path(__file__).parent.absolute() / "config"
    params = json.loads((config_path / "converters.json").bytes())
    return {args.get("name"): Converter(**args) for args in params}


def shell_words(value):
    """A value for a command run by the shell: split on white space, as the
    shell did (Reportek sends several xpaths in one value), each word quoted
    so that nothing else in it is read by the shell."""
    return " ".join(shlex.quote(word) for word in str(value).split())


def call(converter_id, filename, extra_args=[]):
    format_params = [shell_words(arg) for arg in [filename] + list(extra_args)]
    converter = converters.get(converter_id, None)
    if converter:
        command = converter.command
        package_dir = Path(__file__).parent.absolute()
        tmp_dir = tempfile.mkdtemp(prefix="tmp")
        try:
            virtualenv_aware_path = (
                os.path.dirname(sys.executable) + ":" + os.environ.get("PATH")
            )
            response = subprocess.check_output(
                command.format(*format_params),
                stderr=subprocess.STDOUT,
                cwd=tmp_dir,
                env=dict(
                    os.environ,
                    SCRIPTS=package_dir / "bin",
                    LIB=package_dir / "lib",
                    TMPDIR=tmp_dir,
                    TEMP=tmp_dir,
                    TMP=tmp_dir,
                    PATH=virtualenv_aware_path,
                ),
                shell=True,
            )
            return response
        except subprocess.CalledProcessError as exp:
            cexp = ConversionError()
            cexp.output = exp.output
            message = "[CONVERSION ERROR]\n" "converter id: %s\n" "output: %s"
            try:
                exp.output.decode("ascii")
            except UnicodeDecodeError:
                conversion_log.warning(
                    message % (converter_id, "[unable to display]\n")
                )
            else:
                conversion_log.warning(message % (converter_id, exp.output))
            raise cexp
        finally:
            Path(tmp_dir).rmtree()
    else:
        raise NotImplementedError


def list_converters():
    return list(converters.keys())


def list_converters_params():
    results = []
    app = flask.current_app
    for conv in list(converters.values()):
        name = "{prefix}{name}".format(
            prefix=app.config.get("PREFIX", ""), name=conv.name
        )
        tag = app.config.get("TAG", "")
        if tag:
            title = "{title} {tag}".format(title=conv.title, tag="(%s)" % tag)
        else:
            title = "{title}".format(title=conv.title)

        results.append(
            [
                name,  # id
                title,  # title
                "convert/%s" % (conv.name),  # convert_url
                conv.ct_input,  # ct_input
                conv.ct_output,  # ct_output
                conv.ct_schema,  # ct_schema
                conv.extraparams,  # ct_extraparams
                conv.description,  # description
                conv.suffix,  # suffix
                conv.internal,
            ]  # internal converter (bool)
        )
    return results


class Converter(object):
    def __init__(
        self,
        name,
        command,
        accepted_content_types,
        returned_content_type='text/plain;charset="utf-8"',
        title="",
        extraparams=[],
        description="",
        ct_schema="",
        additional_files=None,
        suffix="",
        internal=False,
    ):
        self.name = name
        self.command = command
        self.accepted_content_types = accepted_content_types  # lista
        self.returned_content_type = returned_content_type
        self.extraparams = extraparams
        self.additional_files = additional_files
        self.internal = internal
        self.suffix = suffix
        self.__compatibility__init__(title, ct_schema, description)

    def __compatibility__init__(self, title, ct_schema, description):
        """used for compatibility"""
        # TODO refactor Reportek and eliminate this function

        self.title = title or self.name
        self.description = description
        if self.accepted_content_types:
            self.ct_input = self.accepted_content_types
        else:
            self.ct_input = ""
        self.ct_output = self.returned_content_type
        self.ct_schema = ct_schema


converters = init_converters()
