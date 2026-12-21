# -*- coding: utf-8 -*-
"""
Plugin parameters and simple data objects: a dict with attribute access.

    p = Params()                                         # base_url from sys.argv[0]
    p.load()                                             # parameters from sys.argv[2]
    print(p.action)                                      # 'list' (None if missing)
    print(p['action'])                                   # 'list'

    p.dump()                                             # url with all parameters
    p.dump(data={'action': 'list', 'site': 'mySite'})    # url with other parameters
    p.dump(base_url='plugin://plugin.video.foo')         # other base url

    text = p.to_base64()                                 # compact, url safe
    q = Params().from_base64(text)

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""

import json
import sys
try:
    # Python 3.x
    from urllib.parse import parse_qsl, urlparse
except ImportError:
    # Python 2.x
    from urlparse import parse_qsl, urlparse

from . import utils as pyUtils


class Params(dict):
    """
    Dict with attribute access: ``p.title`` is ``p['title']``, a missing
    key returns None. Names starting with '_' are normal attributes and
    never stored in the dict.

    Limit: names of dict methods (``get``, ``items``, ``keys``, ``update``,
    ``pop``, ``copy``, ``clear``, ``load``, ``dump``, ...) are the methods, not
    the values. Such parameters are read with ``p['name']``.
    """

    def __init__(self, baseUrl=None):
        super(Params, self).__init__()
        if baseUrl is not None:
            self._base_url = baseUrl
        else:
            self._base_url = pyUtils.py2_decode(sys.argv[0]) if len(sys.argv) > 0 else ''

    def __getattr__(self, key):
        # internal and special names (_x, __getstate__, ...) are not taken
        # from the dict, otherwise pickle, copy and hasattr break
        if key.startswith('_'):
            raise AttributeError(key)
        return self.get(key)

    def __setattr__(self, key, value):
        if key.startswith('_'):
            super(Params, self).__setattr__(key, value)
        else:
            self[key] = value

    def __delattr__(self, key):
        if key.startswith('_'):
            super(Params, self).__delattr__(key)
        else:
            self.pop(key, None)

    def __reduce__(self):
        # pickle: keep the dict content and the base url
        return (Params, (self._base_url,), None, None, iter(self.items()))

    def load(self, url=None):
        """
        Add the parameters of a plugin call (``sys.argv[2]``) or of an url.
        Empty values are kept as ''. Returns self.
        """
        if url is None:
            query = sys.argv[2] if len(sys.argv) > 2 else ''
            query = query[1:] if query.startswith('?') else query
        else:
            query = urlparse(url).query
        # Python 2: parse only bytes, else %-sequences are read as latin-1
        query = pyUtils.py2_encode(query)
        for key, value in parse_qsl(query, keep_blank_values=True):
            self[pyUtils.py2_decode(key)] = pyUtils.py2_decode(value)
        return self

    def dump(self, data=None, base_url=None):
        """
        Build an url: ``<base_url>?<parameters>``. Without data the content
        of this object is used. Values None are left out. Without parameters
        only the base url is returned.
        """
        url = base_url if base_url is not None else self._base_url
        return pyUtils.build_external_url(url, data if data is not None else self)

    def to_json(self):
        """ Content as json text """
        return json.dumps(self)

    def from_json(self, json_str):
        """ Add the content of a json object text. Returns self. """
        return self._update_from(pyUtils.json_loads(json_str))

    def to_base64(self):
        """ Content as compact, url safe text (see ``utils.json_to_b64``) """
        return pyUtils.json_to_b64(self)

    def from_base64(self, b64_str):
        """
        Replace the content by a text created with ``to_base64``. Returns self.

        Raises:
            ValueError: if the text is invalid or contains no json object
        """
        data = pyUtils.b64_to_json(b64_str)
        if not isinstance(data, dict):
            raise ValueError('payload must contain a json object')
        self.clear()
        return self._update_from(data)

    def _update_from(self, data):
        if not isinstance(data, dict):
            raise ValueError('json object expected')
        self.update(data)
        return self
