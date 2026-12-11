"""First-round checks on an input file, before any script parses it.

A minutes file, deck, transcript or profile can arrive from anyone. A file
that is not what it says it is, or is built to exhaust memory or time, is
refused here with a plain message, and the script stops (fails closed).
Nothing is repaired or partly read.

Refused, by kind:

- every file: missing, not a regular file (a folder, a device such as
  /dev/zero, a pipe), or larger than the size cap for its kind;
- Word (.docx): not a ZIP package, too many entries, too much unpacked
  data, an entry that compresses suspiciously well (a "zip bomb"), or an
  entry name that climbs out of the package (`../`, `/`, `C:`);
- XML inside a package: any DOCTYPE, so no entity can be declared (Word
  never writes one). This is defusedxml's `forbid_dtd` rule, applied to
  the parsed document, so no encoding trick can hide the declaration;
- PDF: does not start with `%PDF-`;
- text and JSON: contains NUL bytes (a binary file under a text name), is
  not UTF-8, or is JSON nested too deeply to read safely.

The file's type is decided by its content (signature), not its name, as
SKILL.md treats file names as untrusted labels.

`InputRefused` subclasses OSError, so every script's existing error path
already catches it and reports a failure rather than a traceback.

References: Python docs, "XML vulnerabilities" and zipfile "Decompression
pitfalls"; defusedxml README; OWASP File Upload Cheat Sheet; Pillow
handbook, "Security" (decompression bombs).
"""
import json
import os
from pathlib import Path
import stat
import zipfile

from lxml import etree

MB = 1024 * 1024
MAX_BYTES = {'docx': 25 * MB, 'pdf': 100 * MB, 'text': 10 * MB}
MAX_ENTRIES = 1000
MAX_UNPACKED = 200 * MB
MAX_RATIO = 100            # unpacked / packed, checked on entries over 1 MB
RATIO_FLOOR = 1 * MB
SUBPROCESS_TIMEOUT = 60    # seconds, for pdfinfo, pdftotext and pdftoppm
MAX_IMAGE_PIXELS = 60_000_000

# The one XML parser every script uses: no entity expansion, no DTD or
# network fetches, and libxml2's limits on huge trees left on.
XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True,
                             load_dtd=False, huge_tree=False)


class InputRefused(OSError):
    """The file failed a first-round check and was not opened further."""


def _refuse(path, why, label=None):
    raise InputRefused('refused %s: %s. The file was not processed; check it '
                       'came from a trusted source and re-export it if needed.'
                       % (label or Path(path).name, why))


def check_file(path, kind):
    """Refuse a missing, non-regular or oversized file. Returns its size."""
    try:
        info = os.stat(path)
    except OSError as exc:
        _refuse(path, 'cannot be read (%s)' % exc.strerror)
    if not stat.S_ISREG(info.st_mode):
        _refuse(path, 'it is not a regular file')
    if info.st_size > MAX_BYTES[kind]:
        _refuse(path, 'it is %.1f MB, over the %d MB limit for this kind of file'
                % (info.st_size / MB, MAX_BYTES[kind] // MB))
    return info.st_size


def _read_capped(path, kind):
    """The file's bytes, never more than the cap even if it grew after stat."""
    check_file(path, kind)
    with open(path, 'rb') as f:
        raw = f.read(MAX_BYTES[kind] + 1)
    if len(raw) > MAX_BYTES[kind]:
        _refuse(path, 'it is over the %d MB limit for this kind of file'
                % (MAX_BYTES[kind] // MB))
    return raw


def _check_package(path, archive):
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES:
        _refuse(path, 'it holds %d parts, over the limit of %d' % (len(infos), MAX_ENTRIES))
    total = 0
    for info in infos:
        name = info.filename
        parts = name.replace('\\', '/').split('/')
        if name.startswith(('/', '\\')) or '..' in parts or ':' in parts[0]:
            _refuse(path, 'a part name points outside the package (%r)' % name)
        if (info.file_size > RATIO_FLOOR and
                info.file_size > MAX_RATIO * max(info.compress_size, 1)):
            _refuse(path, 'part %r unpacks to over %dx its packed size '
                    '(a likely zip bomb)' % (name, MAX_RATIO))
        total += info.file_size
    if total > MAX_UNPACKED:
        _refuse(path, 'it unpacks to %d MB, over the %d MB limit'
                % (total // MB, MAX_UNPACKED // MB))
    # The sizes above come from the package's own headers. That is safe to
    # rely on: zipfile stops reading an entry at its declared size and then
    # fails its CRC check, so a part cannot unpack to more than it declares.


def open_docx(path):
    """Check a Word package and return it open for reading.

    The package is opened once, so the file checked is the file read."""
    check_file(path, 'docx')
    with open(path, 'rb') as f:
        if f.read(4) != b'PK\x03\x04':
            _refuse(path, 'it is not a Word (.docx) file')
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        _refuse(path, 'it is not a readable Word package (%s)' % exc)
    try:
        _check_package(path, archive)
    except InputRefused:
        archive.close()
        raise
    return archive


def check_docx(path):
    open_docx(path).close()


def parse_xml(data, label):
    """Parse XML safely; refuse it if it declares a DOCTYPE. `label` names
    the file (and part) in the refusal message."""
    root = etree.fromstring(data, parser=XML_PARSER)
    if root.getroottree().docinfo.doctype:
        _refuse(None, 'it declares a DOCTYPE, which Word never writes '
                '(how entity-expansion attacks start)', label=label)
    return root


def read_xml(archive, part):
    """Read and parse one part of a package opened with open_docx."""
    return parse_xml(archive.read(part), '%s (part %s)' % (Path(archive.filename).name, part))


def parse_xml_file(path):
    """parse_xml for an XML file on disk, such as an unpacked Word part."""
    return etree.ElementTree(parse_xml(_read_capped(path, 'docx'), Path(path).name))


def check_pdf(path):
    check_file(path, 'pdf')
    with open(path, 'rb') as f:
        if f.read(5) != b'%PDF-':
            _refuse(path, 'it is not a PDF file')


def read_text(path, encoding='utf-8'):
    """Read a text file after the size, binary and encoding checks."""
    raw = _read_capped(path, 'text')
    if b'\x00' in raw:
        _refuse(path, 'it contains binary data, not text')
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        _refuse(path, 'it is not UTF-8 text')


def load_json(path):
    """read_text, then json.loads; JSON nested too deeply is refused."""
    text = read_text(path)
    try:
        return json.loads(text)
    except RecursionError:
        _refuse(path, 'its JSON is nested too deeply to read safely')
