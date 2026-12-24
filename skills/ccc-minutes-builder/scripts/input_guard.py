"""First-round checks on an input file, before any script parses it.

A minutes file, deck, transcript or profile can arrive from anyone. A file
that is not what it says it is, or is built to exhaust memory or time, is
refused here with a plain message, and the script stops (fails closed).
Nothing is repaired or partly read.

Refused, by kind:

- every file: missing, not a regular file (a folder, a device such as
  /dev/zero, a pipe), or larger than the size cap for its kind;
- Word (.docx): not a ZIP package, too many entries, too much unpacked
  data, an entry that compresses suspiciously well (a "zip bomb"), an entry
  name that climbs out of the package (`../`, `/`, `C:`), or an XML part that
  declares a DOCTYPE or entity (Word never writes one; it is how "billion
  laughs" and external-entity attacks start);
- PDF: does not start with `%PDF-`;
- text and JSON: contains NUL bytes (a binary file under a text name), is
  not UTF-8, or is JSON nested too deeply to read safely.

`InputRefused` subclasses OSError, so every script's existing error path
already catches it and reports a failure rather than a traceback.
"""
import json
import os
from pathlib import Path
import re
import stat
import zipfile

MB = 1024 * 1024
MAX_BYTES = {'docx': 25 * MB, 'pdf': 100 * MB, 'text': 10 * MB}
MAX_ENTRIES = 1000
MAX_UNPACKED = 200 * MB
MAX_RATIO = 100            # unpacked / packed, checked on entries over 1 MB
RATIO_FLOOR = 1 * MB
SUBPROCESS_TIMEOUT = 60    # seconds, for pdfinfo, pdftotext and pdftoppm
MAX_IMAGE_PIXELS = 60_000_000


class InputRefused(OSError):
    """The file failed a first-round check and was not opened further."""


LABEL_CHARS = re.compile(r'[^A-Za-z0-9 ._()/-]')
XML_ENCODING = re.compile(rb'\A(?:\xef\xbb\xbf)?\s*<\?xml[^>]*?encoding\s*=\s*["\']([A-Za-z0-9._-]+)')


def safe_label(value, limit=40):
    """A short, single-line label that is safe to put in a hook message.

    Hook messages reach Claude through a channel it trusts more than a file's
    contents, so anything taken from a document or a report (a file name, a
    finding's kind or row) is cut to plain characters and a few words. Free
    text from a document is never put in a hook message at all (failure 15)."""
    text = ' '.join(LABEL_CHARS.sub(' ', str(value)).split())
    return text if len(text) <= limit else text[:limit].rstrip() + '...'


def _refuse(path, why):
    raise InputRefused('refused %s: %s. The file was not processed; check it '
                       'came from a trusted source and re-export it if needed.'
                       % (Path(path).name, why))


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


def _head(path, n):
    with open(path, 'rb') as f:
        return f.read(n)


def check_docx(path):
    """Refuse a .docx that is not a safe-looking Word package."""
    check_file(path, 'docx')
    if _head(path, 4) != b'PK\x03\x04':
        _refuse(path, 'it is not a Word (.docx) file')
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ENTRIES:
                _refuse(path, 'it holds %d parts, over the limit of %d'
                        % (len(infos), MAX_ENTRIES))
            total = 0
            for info in infos:
                name = info.filename
                parts = name.replace('\\', '/').split('/')
                if name.startswith(('/', '\\')) or '..' in parts or ':' in parts[0]:
                    _refuse(path, 'a part name points outside the package (%r)' % name)
                total += info.file_size
                if (info.file_size > RATIO_FLOOR and
                        info.file_size > MAX_RATIO * max(info.compress_size, 1)):
                    _refuse(path, 'part %r unpacks to over %dx its packed size '
                            '(a likely zip bomb)' % (name, MAX_RATIO))
            if total > MAX_UNPACKED:
                _refuse(path, 'it unpacks to %d MB, over the %d MB limit'
                        % (total // MB, MAX_UNPACKED // MB))
            # zipfile stops at each entry's declared size and checks its CRC,
            # so the sizes checked above bound what these reads can return.
            for info in infos:
                if info.filename.lower().endswith(('.xml', '.rels')):
                    data = archive.read(info.filename)
                    # The DOCTYPE search below reads bytes as UTF-8; in UTF-16 or
                    # another encoding a DOCTYPE would slip past it (failure 15).
                    # Word always writes UTF-8, so anything else is refused.
                    declared = XML_ENCODING.match(data)
                    if (data[:2] in (b'\xff\xfe', b'\xfe\xff') or b'\x00' in data or
                            (declared and declared.group(1).lower() not in (b'utf-8', b'utf8'))):
                        _refuse(path, 'part %r is not UTF-8 text, which Word always writes '
                                '(it declares another encoding or holds UTF-16 bytes)' % info.filename)
                    if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
                        _refuse(path, 'part %r declares a DOCTYPE or entity, '
                                'which Word never writes' % info.filename)
    except zipfile.BadZipFile as exc:
        _refuse(path, 'it is not a readable Word package (%s)' % exc)


def open_docx(path):
    """check_docx, then open the package for reading."""
    check_docx(path)
    return zipfile.ZipFile(path)


def check_pdf(path):
    check_file(path, 'pdf')
    if _head(path, 5) != b'%PDF-':
        _refuse(path, 'it is not a PDF file')


def read_text(path, encoding='utf-8'):
    """Read a text file after the size, binary and encoding checks."""
    check_file(path, 'text')
    raw = Path(path).read_bytes()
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
