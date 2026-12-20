# -*- coding: utf-8 -*-
"""
One shared xbmcaddon.Addon object per process.

Every xbmcaddon.Addon() costs time (and Kodi may write a log line per call),
so classes should use getAddon() instead of creating their own.
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import threading

import xbmcaddon

_lock = threading.Lock()
_state = {'addon': None}


def getAddon():
    """ The Addon object of the running addon (created once) """
    if _state['addon'] is None:
        with _lock:
            if _state['addon'] is None:
                _state['addon'] = xbmcaddon.Addon()
    return _state['addon']


def clear():
    """ Forget the Addon object, the next getAddon() creates a new one. Meant for tests. """
    with _lock:
        _state['addon'] = None
