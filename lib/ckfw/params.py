# -*- coding: utf-8 -*-

"""
p = Params()                                            # base_url aus sys.argv[0]
p.load()                                                # params aus sys.argv[2]
print(p.action)                                         # 'list'
print(p['action'])                                      # 'list'

p.dump()                                                # base_url aus sys.argv[0]
p.dump(data={'action': 'list', 'site': 'mySite'})      # base_url aus sys.argv[0]
p.dump('plugin://plugin.video.foo')                     # eigene base_url
p.dump('plugin://plugin.video.foo', {'action': 'list'})
"""

import sys
from urllib.parse import parse_qsl, urlencode, urlparse


class Params(dict):

    def __init__(self):
        super(Params, self).__init__()
        self._base_url = sys.argv[0] if len(sys.argv) > 0 else ""

    def __getattr__(self, key):
        return self.get(key)

    def __setattr__(self, key, value):
        # interne Attribute nicht in den Dict schreiben
        if key.startswith("_"):
            super(Params, self).__setattr__(key, value)
        else:
            self[key] = value

    def load(self, url=None):
        if url is None:
            query = sys.argv[2].lstrip("?") if len(sys.argv) > 2 else ""
        else:
            query = urlparse(url).query

        for key, value in parse_qsl(query):
            self[key] = value

        return self

    def dump(self, data=None, base_url=None):
        url = base_url if base_url is not None else self._base_url
        params = data if data is not None else self
        if not params:
            return url
        return "%s?%s" % (url, urlencode(params))
