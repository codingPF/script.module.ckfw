# -*- coding: utf-8 -*-
"""
Utilities module

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""

import base64
import binascii
import calendar
import datetime
import io
import json
import numbers
import os
import re
import stat
import sys
import time
import xml.etree.ElementTree as ET
import zlib
# Kodi runs every plugin call in a new interpreter of the same process: without this import at load
# time strptime may fail in a later call (ImportError _strptime, import lock of another thread)
import _strptime  # noqa: F401  pylint: disable=unused-import
from collections import OrderedDict
from contextlib import closing
try:
    # Python 3.x
    from urllib.parse import urlencode
    from urllib.request import urlopen
    from html import unescape as _html_unescape
except ImportError:
    # Python 2.x
    from urllib import urlencode
    from urllib2 import urlopen
    from HTMLParser import HTMLParser
    _html_unescape = HTMLParser().unescape

#########################################################################
# PYTHON 2 / 3 compatibility
#########################################################################
PY2 = sys.version_info[0] == 2

if PY2:
    TEXT_TYPE = unicode  # noqa: F821
else:
    TEXT_TYPE = str


def py2_encode(s, encoding='utf-8'):
    """
    Encode Python 2 ``unicode`` to ``str``

    In Python 3 the string is not changed.
    """
    if PY2 and isinstance(s, unicode):  # noqa: F821
        s = s.encode(encoding)
    return s


def py2_decode(s, encoding='utf-8'):
    """
    Decode Python 2 ``str`` to ``unicode``

    In Python 3 the string is not changed.
    """
    if PY2 and isinstance(s, str):
        s = s.decode(encoding)
    return s


def _py2_value_to_utf(v):
    """ One value: dicts and lists recursively, other values via py2_encode """
    if isinstance(v, dict):
        return py2_dict_to_utf(v)
    if isinstance(v, list):
        return py2_array_to_utf(v)
    return py2_encode(v)


def py2_array_to_utf(a):
    """
    Build a new list. In Python 2 all ``unicode`` elements are encoded to ``str``
    (nested lists and dicts included). In Python 3 the elements are not changed.
    """
    return [_py2_value_to_utf(v) for v in a]


def py2_dict_to_utf(d):
    """
    Build a new dict. In Python 2 all ``unicode`` values are encoded to ``str``
    (nested lists and dicts included). In Python 3 the values are not changed.
    """
    return dict((k, _py2_value_to_utf(v)) for k, v in list(d.items()))


#########################################################################
# TIME
#########################################################################

_TZ_SUFFIX = re.compile(r'(Z|[+-]\d{2}:?\d{2})$')


def _tz_offset_seconds(pTz):
    """ Offset of a timezone suffix ('Z', '+0100', '-01:30') in seconds """
    if pTz == 'Z':
        return 0
    sign = -1 if pTz[0] == '-' else 1
    digits = pTz[1:].replace(':', '')
    return sign * (int(digits[:2]) * 3600 + int(digits[2:]) * 60)


def strptime(pText, pPattern):
    """
    datetime.datetime.strptime that also works in later plugin calls of Kodi 18.

    Python 2 datetime.strptime keeps the module _strptime of the first interpreter of the
    process; in the next plugin call (new interpreter) that module is cleared and every call
    fails ("'NoneType' object is not callable"). time.strptime imports it on each call.
    Fractions of a second (%f) are dropped.

    Raises:
        ValueError: if the text does not match the pattern
    """
    return datetime.datetime(*time.strptime(pText, pPattern)[:6])


def epoch_from_timestamp(pTimestampString, pTsPatter='%Y-%m-%dT%H:%M:%S.%f%z'):
    """
    Convert a timestamp string to epoch seconds (int).

    A trailing ``%z`` in the pattern accepts 'Z', '+0100' and '+01:00' and
    is evaluated here (Python 2 has no ``%z``). Without ``%z`` the
    timestamp is read as local time.

    Args:
        pTimestampString(str): e.g. '2020-11-07T16:12:13.987+0100'

        pTsPatter(str, optional): ``strptime`` pattern.
            Default is '%Y-%m-%dT%H:%M:%S.%f%z'

    Raises:
        ValueError: if the string does not match the pattern
    """
    text = pTimestampString.strip()
    if pTsPatter.endswith('%z'):
        match = _TZ_SUFFIX.search(text)
        if match is None:
            raise ValueError('timezone missing in {}'.format(pTimestampString))
        offset = _tz_offset_seconds(match.group(1))
        naive = strptime(text[:match.start()], pTsPatter[:-2])
        return calendar.timegm(naive.timetuple()) - offset
    naive = strptime(text, pTsPatter)
    return int(time.mktime(naive.timetuple()))


_ISO_DATE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')


def date_from_iso(pText):
    """
    Day of a text 'YYYY-MM-DD' (without strptime, see the import of _strptime).

    Returns:
        datetime.date: the day, None if the text is no valid day
    """
    if not isinstance(pText, (TEXT_TYPE, str)):
        return None
    match = _ISO_DATE.match(pText)
    if match is None:
        return None
    try:
        return datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def local_datetime_from_epoch(pEpoch):
    """
    Local time (naive datetime) of epoch seconds (number or digits as text).

    Returns:
        datetime.datetime: the local time, None if the value is no valid epoch
        (e.g. milliseconds: Python 3 raises OSError on Windows, ValueError or OverflowError elsewhere)
    """
    if isinstance(pEpoch, bool) or not isinstance(pEpoch, (numbers.Real, TEXT_TYPE, str)) or pEpoch == '':
        return None
    try:
        return datetime.datetime.fromtimestamp(int(float(pEpoch)))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def local_time_from_epoch(pEpoch):
    """
    Local time 'YYYY-MM-DD HH:MM:SS' of epoch seconds (see local_datetime_from_epoch).

    Returns:
        str: the local time as text, None if the value is no valid epoch
    """
    local = local_datetime_from_epoch(pEpoch)
    return None if local is None else py2_decode(local.strftime('%Y-%m-%d %H:%M:%S'))


def epoch_or_none(pTimestamp, pPattern):
    """
    Epoch seconds of a timestamp text (see epoch_from_timestamp), None if it is missing or invalid.

    Args:
        pTimestamp(str): e.g. '2026-12-19T19:00:00+0000'

        pPattern(str): strptime pattern, a trailing %z accepts 'Z', '+0100' and '+01:00'
    """
    if not pTimestamp or not isinstance(pTimestamp, (TEXT_TYPE, str)):
        return None
    try:
        return epoch_from_timestamp(pTimestamp, pPattern)
    except (AttributeError, TypeError, ValueError):
        return None


def int_or_none(pValue):
    """ A number or a number as text ('90', '90.7') as int (cut off), None if missing or invalid """
    try:
        return int(float(pValue))
    except (TypeError, ValueError, OverflowError):
        return None


def datetime_from_utc_to_local(utc_datetime):
    """
    Convert a UTC datetime to local time (naive datetime).

    The offset is the one valid at that date (daylight saving time),
    not the current one.
    """
    epoch = calendar.timegm(utc_datetime.utctimetuple())
    return datetime.datetime.fromtimestamp(epoch).replace(microsecond=utc_datetime.microsecond)


#########################################################################
# JSON
#########################################################################

def extractJsonValue(rootElement, *args):
    """
    Walk down a json structure: ``extractJsonValue(data, 'a', 0, 'b')``
    returns ``data['a'][0]['b']``.

    Strings address dict keys, ints address list positions.
    Returns None if a step does not exist or does not fit the type.
    """
    root = rootElement
    for searchPath in args:
        if isinstance(root, list):
            if not isinstance(searchPath, int):
                return None
            try:
                root = root[searchPath]
            except IndexError:
                return None
        elif isinstance(root, dict):
            if searchPath in root:
                root = root[searchPath]
            else:
                return None
        else:
            return None
    return root


def json_loads(pText):
    """
    Parse a json text. Objects keep the order of the text, also in Python 2
    (there as OrderedDict, a dict).

    Args:
        pText(str|bytes): the json text, bytes as utf-8

    Raises:
        ValueError: no json
    """
    if isinstance(pText, bytes):
        pText = pText.decode('utf-8')
    if PY2:
        return json.loads(pText, object_pairs_hook=OrderedDict)
    return json.loads(pText)


def html_unescape(pText):
    """ Text with html entities (&amp;, &quot;, &#252;, ...) replaced by their characters """
    return _html_unescape(py2_decode(pText))


def xml_fromstring(pText):
    """
    Parse a xml document; text is passed as utf-8 bytes (Python 2 cannot parse text with
    non-ascii characters)

    Returns:
        xml.etree.ElementTree.Element: the root element

    Raises:
        xml.etree.ElementTree.ParseError: no xml
    """
    if isinstance(pText, TEXT_TYPE):
        pText = pText.encode('utf-8')
    return ET.fromstring(pText)


def loadJson(filename):
    """ Read a json file (utf-8), objects in the order of the file (see json_loads) """
    with io.open(filename, 'r', encoding='utf-8') as json_file:
        return json_loads(json_file.read())


def saveJson(filename, data):
    """ Write data as json file (utf-8) """
    text = json.dumps(data)
    if PY2 and isinstance(text, str):
        text = text.decode('utf-8')
    with io.open(filename, 'w', encoding='utf-8') as json_file:
        json_file.write(text)


#########################################################################
# BASE64
#########################################################################

def b64encode(pMessage):
    """
    Base64 encode a text (utf-8) or bytes. Returns text.
    """
    if isinstance(pMessage, TEXT_TYPE):
        message_bytes = pMessage.encode('utf-8')
    else:
        message_bytes = pMessage
    return base64.b64encode(message_bytes).decode('ascii')


def b64decode(pMessage):
    """
    Decode a base64 text or bytes to text (utf-8).
    """
    if isinstance(pMessage, TEXT_TYPE):
        pMessage = pMessage.encode('ascii')
    return base64.b64decode(pMessage).decode('utf-8')


_URLSAFE_B64 = re.compile(r'^[A-Za-z0-9_-]*$')


def json_to_b64(data):
    """
    Pack json data (dict, list, ...) into a compact, url safe text:
    json -> zlib -> url safe base64 without trailing '='.
    The result contains only A-Z, a-z, 0-9, '-' and '_'.

    Use ``b64_to_json`` to unpack.
    """
    json_text = json.dumps(data, separators=(',', ':'))
    if isinstance(json_text, TEXT_TYPE):
        json_text = json_text.encode('utf-8')
    packed = base64.urlsafe_b64encode(zlib.compress(json_text))
    return packed.decode('ascii').rstrip('=')


def b64_to_json(pText):
    """
    Unpack a text (or bytes) created by ``json_to_b64``. Trailing '='
    are optional.

    Raises:
        ValueError: if the text is not a valid packed json
    """
    if isinstance(pText, bytes):
        try:
            pText = pText.decode('ascii')
        except UnicodeDecodeError:
            raise ValueError('invalid characters in base64 text')
    payload = pText.strip().rstrip('=')
    if not _URLSAFE_B64.match(payload):
        raise ValueError('invalid characters in base64 text')
    payload += '=' * (-len(payload) % 4)
    try:
        json_text = zlib.decompress(base64.urlsafe_b64decode(payload.encode('ascii'))).decode('utf-8')
    except (TypeError, binascii.Error, zlib.error) as err:
        # Python 2 raises TypeError on wrong padding
        raise ValueError('invalid packed json: {}'.format(err))
    return json_loads(json_text)


#########################################################################
# COLLECTIONS
#########################################################################

def makeDictUnique(pEntries, pAttribute='name'):
    """
    Remove entries with the same value in ``pAttribute``. The first entry wins,
    the order is kept. The entries are not changed.
    """
    seen = set()
    unique = []
    for item in pEntries:
        name = item[pAttribute]
        if name not in seen:
            seen.add(name)
            unique.append(item)
    return unique


#########################################################################
# FILE functions
#########################################################################

def createPath(params):
    """ Join path elements: ``createPath(('a', 'b'))`` """
    return os.path.join(*params)


def _stat(name):
    """ os.stat of a path, None if it does not exist """
    try:
        return os.stat(name)
    except OSError:
        return None


def dir_exists(name):
    """
    Tests if a directory exists

    Args:
        name(str): full pathname of the directory
    """
    state = _stat(name)
    return state is not None and stat.S_ISDIR(state.st_mode)


def file_exists(name):
    """
    Tests if a file exists

    Args:
        name(str): full pathname of the file
    """
    state = _stat(name)
    return state is not None and stat.S_ISREG(state.st_mode)


def file_size(name):
    """
    Get the size of a file (0 if it does not exist)

    Args:
        name(str): full pathname of the file
    """
    state = _stat(name)
    return state.st_size if state is not None else 0


def file_remove(name):
    """
    Delete a file. Returns True if the file was deleted.

    Args:
        name(str): full pathname of the file
    """
    if file_exists(name):
        try:
            os.remove(name)
            return True
        except OSError:
            pass
    return False


def file_rename(srcname, dstname):
    """
    Rename a file, an existing destination is replaced
    (atomic with os.replace since Python 3.3, else remove and rename on Windows).
    Returns True on success.

    Args:
        srcname(str): name of the source file
        dstname(str): name of the file after the rename operation
    """
    if file_exists(srcname):
        try:
            getattr(os, 'replace', os.rename)(srcname, dstname)
            return True
        except OSError:
            # Python 2 on Windows: rename does not overwrite, try non atomic
            try:
                os.remove(dstname)
                os.rename(srcname, dstname)
                return True
            except OSError:
                return False
    return False


def file_cleanupname(val):
    """
    Strips strange characters from a string in order
    to create a valid filename: spaces become '_', everything
    except letters, digits, '-', '_' and '.' is removed.

    Args:
        val(str): input string
    """
    cStr = py2_decode(val).strip().replace(' ', '_')
    cStr = re.sub(r'(?u)[^-\w.]', '', cStr)
    return cStr


#########################################################################
# URL functions
#########################################################################

def url_to_string(url, chunk_size=65536, encoding='utf-8', timeout=10):
    """
    Download a url and return the content as text. The download itself is
    ``WebResource`` (headers, gzip/deflate, chunks), the only implementation.

    Args:
        url(str): the url

        chunk_size(int, optional): read size. Default is 65536

        encoding(str, optional): encoding of the content. Default is utf-8

        timeout(int, optional): seconds per network access. Default is 10
    """
    # imported here: the modules import utils
    from .logger import getLogger
    from .webResource import WebResource
    resource = WebResource(None, url, pAbortHook=lambda: False, pProgressListener=lambda done, total: None,
                           pChunkSize=chunk_size, pTimeout=timeout, pLogger=getLogger('url_to_string'))
    return resource.retrieveAsText(encoding)


def url_retrieve(url, filename, reporthook=None, chunk_size=65536, aborthook=None, timeout=10):
    """
    Copy a network object denoted by a URL to a local file.
    The data is written to ``<filename>.part`` first and renamed when complete,
    so on an error or abort no half file remains under the name.

    Args:
        url(str): the source url of the object to retrieve

        filename(str): the destination filename

        reporthook(function, optional): called with the progress in
            percent (int 0..100): once on establishment of the network
            connection and once after each block read. Without
            Content-Length the progress stays 0 until the end.

        chunk_size(int, optional): size of the chunks read by the function.
            Default is 65536

        aborthook(function, optional): called before each block read.
            If it returns `True` the operation is aborted with an Exception.

        timeout(int, optional): seconds per network access. Default is 10
    """
    part = filename + '.part'
    try:
        with closing(urlopen(url, timeout=timeout)) as src, io.open(part, 'wb') as dst:
            _chunked_url_copier(src, dst, reporthook, chunk_size, aborthook)
    except BaseException:
        file_remove(part)
        raise
    if not file_rename(part, filename):
        file_remove(part)
        raise OSError('rename failed: {}'.format(filename))


def build_url(query):
    """
    Builds a valid plugin url (``sys.argv[0]``) with the parameters
    of the query object. All url builders (``Kodi.generateUrl``, ``Params.dump``)
    end in ``build_external_url``, the only place that encodes.

    Args:
        query(dict): the parameters
    """
    return build_external_url(sys.argv[0] if sys.argv else '', query)


def build_external_url(pHost, pQuery):
    """
    Builds an url with the parameters of the query object:
    ``<pHost>?<parameters>``. Values None are left out; without
    parameters only pHost is returned.

    Args:
        pHost(str): url without parameters, e.g. 'https://api.de/graphql'

        pQuery(dict): the parameters
    """
    params = dict((k, v) for k, v in (pQuery or {}).items() if v is not None)
    if not params:
        return pHost
    return pHost + '?' + urlencode(py2_dict_to_utf(params))


def content_length(response):
    """ Content-Length of an open url as int, 0 if missing or invalid """
    info = response.info()
    length = info.get('Content-Length') if info else None
    try:
        return int(length.strip()) if length else 0
    except ValueError:
        return 0


def read_chunks(src, chunk_size, aborthook=None):
    """
    Generator: the chunks of an open url until it is empty.

    Args:
        src: object with ``read(size)``

        chunk_size(int): bytes per read

        aborthook(function, optional): called before each read.
            If it returns True an Exception is raised.

    Raises:
        Exception: 'Reception interrupted.' on abort
    """
    aborthook = aborthook if aborthook is not None else (lambda: False)
    while True:
        if aborthook():
            raise Exception('Reception interrupted.')
        chunk = src.read(chunk_size)
        if not chunk:
            return
        yield chunk


def _chunked_url_copier(src, dst, reporthook, chunk_size, aborthook):
    reporthook = reporthook if reporthook is not None else (lambda p: True)
    total_size = content_length(src)
    done = 0
    reporthook(0)
    for chunk in read_chunks(src, chunk_size, aborthook):
        dst.write(chunk)
        done += len(chunk)
        if total_size > 0:
            reporthook(min(100, int(done * 100 / total_size)))
    # operation has finished
    reporthook(100)
