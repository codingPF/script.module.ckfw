# -*- coding: utf-8 -*-
"""
One shared xbmcaddon.Addon object per process, and the paths of the addon.

Every xbmcaddon.Addon() costs time (and Kodi may write a log line per call),
so classes should use getAddon() instead of creating their own.
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import threading

import xbmc
import xbmcaddon
import xbmcvfs

from . import utils as pyUtils

_lock = threading.Lock()
_state = {'addon': None}


def getAddon():
    """ The Addon object of the running addon (created once) """
    if _state['addon'] is None:
        with _lock:
            if _state['addon'] is None:
                _state['addon'] = xbmcaddon.Addon()
    return _state['addon']


def translatePath(path):
    """ special:// path to a real path as text (xbmcvfs since Kodi 19, xbmc before) """
    path = pyUtils.py2_decode(path)
    if hasattr(xbmcvfs, 'translatePath'):
        return pyUtils.py2_decode(xbmcvfs.translatePath(path))
    return pyUtils.py2_decode(xbmc.translatePath(path))


def getProfilePath(create=True):
    """ The profile folder of the addon (addon_data) as a real path, created if missing """
    path = translatePath(getAddon().getAddonInfo('profile'))
    if create and not xbmcvfs.exists(path):
        xbmcvfs.mkdirs(path)
    return path


def clear():
    """ Forget the Addon object, the next getAddon() creates a new one. Meant for tests. """
    with _lock:
        _state['addon'] = None
