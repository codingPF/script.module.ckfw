# -*- coding: utf-8 -*-
"""
One shared xbmcaddon.Addon object per process, and the paths of the addon.

Every xbmcaddon.Addon() costs time (and Kodi may write a log line per call),
so classes should use getAddon() instead of creating their own.

The state lives in the class AddonContext. The module functions (getAddon,
getAddonInfo, ...) use one shared default context. Code that needs another
addon (or a test) creates its own AddonContext(addon, profilePath=...).
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import threading
import time

import xbmc
import xbmcaddon
import xbmcvfs

from . import utils as pyUtils

FRAMEWORK_ID = 'script.module.ckfw'


class FrameworkString(int):
    """
    Id of a text in the strings.po of this framework (not of the addon).
    The ids are at the top of the addon range (30900..30999), so they are easy to tell apart.
    """


# texts of the framework
PROGRESS_HEADING = FrameworkString(30900)
AIRED_FORMAT = FrameworkString(30901)
DOWNLOAD = FrameworkString(30902)
DOWNLOADING = FrameworkString(30903)
DOWNLOAD_DONE = FrameworkString(30904)
DOWNLOAD_FAILED = FrameworkString(30905)
DOWNLOAD_NO_FOLDER = FrameworkString(30906)

# used if the framework is not installed as an addon (e.g. copied into an addon)
_FRAMEWORK_FALLBACK = {
    30900: u'Progress',
    30901: u'Airdate: {0:%Y-%m-%d %H:%M}[CR][CR]',
    30902: u'Download',
    30903: u'Downloading',
    30904: u'Download finished',
    30905: u'Download failed',
    30906: u'No download folder set (settings of the addon)',
}

_frameworkLock = threading.Lock()
_frameworkAddon = []


def _getFrameworkAddon():
    """ The Addon object of this framework, None if it is not installed (created once) """
    if not _frameworkAddon:
        with _frameworkLock:
            if not _frameworkAddon:
                try:
                    _frameworkAddon.append(xbmcaddon.Addon(FRAMEWORK_ID))
                except Exception:  # pylint: disable=broad-except
                    _frameworkAddon.append(None)
    return _frameworkAddon[0]


def localizeFramework(stringId):
    """ Localized text of a string id of the framework, the English text if there is none """
    frameworkAddon = _getFrameworkAddon()
    text = frameworkAddon.getLocalizedString(int(stringId)) if frameworkAddon is not None else ''
    if text:
        return pyUtils.py2_decode(text)
    return _FRAMEWORK_FALLBACK.get(int(stringId), u'{}'.format(int(stringId)))


class AddonContext(object):
    """ Addon object, infos, profile folder and debug state of one addon """

    def __init__(self, addon=None, profilePath=None, debug=None, debugRefresh=30):
        """
        Args:
            addon(xbmcaddon.Addon, optional): the addon. Default: xbmcaddon.Addon() on first use

            profilePath(str, optional): the profile folder. Default: from the addon

            debug(bool, optional): fixed debug state. Default: asked from Kodi

            debugRefresh(int, optional): seconds until the debug state of Kodi is read again
                (services and reused interpreters live long, the user may change it). Default 30
        """
        self._lock = threading.Lock()
        self._addon = addon
        self._injected = addon is not None
        self._fixedProfile = profilePath
        self._fixedDebug = debug
        self._debugRefresh = debugRefresh
        self._reset()

    def _reset(self):
        self._info = {}
        self._profile = None
        self._profileExists = False
        self._debug = None
        self._debugTime = 0

    def getAddon(self):
        """ The Addon object of the running addon (created once) """
        if self._addon is None:
            with self._lock:
                if self._addon is None:
                    self._addon = xbmcaddon.Addon()
        return self._addon

    def getAddonInfo(self, key):
        """ An info of the addon as text ('id', 'version', 'name', ...), read once """
        info = self._info
        if key not in info:
            info[key] = pyUtils.py2_decode(self.getAddon().getAddonInfo(key))
        return info[key]

    def localize(self, stringId):
        """
        Localized text of a string id of the addon, the id as text if there is none.
        A FrameworkString is read from the framework.
        """
        if isinstance(stringId, FrameworkString):
            return localizeFramework(stringId)
        text = self.getAddon().getLocalizedString(stringId)
        return pyUtils.py2_decode(text) if text else u'{}'.format(stringId)

    def localizeValue(self, value):
        """ None -> '', a numerical id -> localized text, anything else unchanged """
        if value is None:
            return ''
        if isinstance(value, int) and not isinstance(value, bool):
            return self.localize(value)
        return value

    def isDebugLogging(self):
        """
        True if Kodi writes debug messages to the log (setting 'debug.showloginfo').
        Read again after debugRefresh seconds.
        """
        if self._fixedDebug is not None:
            return self._fixedDebug
        now = time.time()
        if self._debug is None or now - self._debugTime >= self._debugRefresh:
            try:
                self._debug = bool(xbmc.getCondVisibility('System.GetBool(debug.showloginfo)'))
            except Exception:  # pylint: disable=broad-except
                self._debug = True
            self._debugTime = now
        return self._debug

    @staticmethod
    def translatePath(path):
        """ special:// path to a real path as text (xbmcvfs since Kodi 19, xbmc before) """
        path = pyUtils.py2_decode(path)
        if hasattr(xbmcvfs, 'translatePath'):
            return pyUtils.py2_decode(xbmcvfs.translatePath(path))
        return pyUtils.py2_decode(xbmc.translatePath(path))

    def getProfilePath(self, create=True):
        """
        The profile folder of the addon (addon_data) as a real path, created if missing.
        The path is read once; the folder is checked once (create=True).
        """
        if self._profile is None:
            if self._fixedProfile is not None:
                self._profile = pyUtils.py2_decode(self._fixedProfile)
            else:
                self._profile = self.translatePath(self.getAddon().getAddonInfo('profile'))
        path = self._profile
        if create and not self._profileExists:
            if not xbmcvfs.exists(path):
                xbmcvfs.mkdirs(path)
            self._profileExists = True
        return path

    def clear(self):
        """
        Forget the Addon object (if it was not given), everything read from it and the
        Addon object of the framework. Used by Kodi.release() at the end of a call and by tests.
        """
        with self._lock:
            if not self._injected:
                self._addon = None
            self._reset()
        with _frameworkLock:
            del _frameworkAddon[:]


_default = AddonContext()

# module level names: the default context
getAddon = _default.getAddon
getAddonInfo = _default.getAddonInfo
localize = _default.localize
localizeValue = _default.localizeValue
isDebugLogging = _default.isDebugLogging
translatePath = _default.translatePath
getProfilePath = _default.getProfilePath


clear = _default.clear
