# -*- coding: utf-8 -*-
"""
The logger module: writes to the Kodi log with a prefix
``[<addon id>-<version>:<topic>]: ``.

    class SomeClass(object):
        log = getLogger(__name__)            # addon id and version from getAddon()

        def doSomething(self):
            self.log.debug('loading {}', self.url)
            self.log.info('loaded {count} items', count=len(items))

Placeholders use ``str.format``. Without arguments the message is written
as it is, so '{' in a message is fine. Logging never raises.
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import xbmc

from . import utils as pyUtils
from .addon import getAddonInfo, isDebugLogging


class Logger(object):

    @classmethod
    def getLogger(cls, topic=None):
        """ A logger for a topic (e.g. ``__name__``), addon id and version from getAddon() """
        return cls(None, None, topic)

    @staticmethod
    def _info_level():
        # Kodi 18 shows LOGINFO only in the debug log, LOGNOTICE is the visible level.
        # Kodi 19+ has no LOGNOTICE, LOGINFO is visible there.
        return getattr(xbmc, 'LOGNOTICE', xbmc.LOGINFO)

    @staticmethod
    def _to_text(value):
        """ Python 2: bytes to unicode (utf-8, never fails); other values unchanged """
        if pyUtils.PY2 and isinstance(value, str):
            return value.decode('utf-8', 'replace')
        return value

    def __init__(self, pPluginName=None, pVersion=None, pClass=None, pDebugCheck=None):
        """
        Args:
            pPluginName(str, optional): addon id. Default from getAddon()

            pVersion(str, optional): addon version. Default from getAddon()

            pClass(str, optional): topic of the logger

            pDebugCheck(function, optional): returns True if debug messages are written.
                Default: Kodi's setting (addon.isDebugLogging)
        """
        if pPluginName is None:
            pPluginName = getAddonInfo('id')
        if pVersion is None:
            pVersion = getAddonInfo('version')
        self.name = self._to_text(pPluginName)
        self.version = self._to_text(pVersion)
        self.debugCheck = pDebugCheck if pDebugCheck is not None else isDebugLogging
        self.prefix = None
        self.set_topic(pClass)

    def getInstance(self, topic=None):
        """
        Generates a new logger instance with a specific topic

        Args:
            topic(str, optional): the topic of the new logger.
                Default is no topic
        """
        return Logger(self.name, self.version, topic, self.debugCheck)

    def isDebug(self):
        """ True if debug messages are written (check it before building expensive arguments) """
        return bool(self.debugCheck())

    def set_topic(self, topic=None):
        """
        Changes the topic of the logger

        Args:
            topic(str, optional): the new topic of the logger.
                If not specified or `None`, the logger will have
                no topic. Default is `None`
        """
        if topic is None:
            self.prefix = u'[%s-%s]: ' % (self.name, self.version)
        else:
            self.prefix = u'[%s-%s:%s]: ' % (self.name, self.version, self._to_text(topic))

    def debug(self, message, *args, **kwargs):
        """ Outputs a debug message (not even formatted if Kodi's debug logging is off) """
        if self.debugCheck():
            self._log(xbmc.LOGDEBUG, message, args, kwargs)

    def info(self, message, *args, **kwargs):
        """ Outputs an info message (visible without debug logging) """
        self._log(self._info_level(), message, args, kwargs)

    def warning(self, message, *args, **kwargs):
        """ Outputs a warning message """
        self._log(xbmc.LOGWARNING, message, args, kwargs)

    # older name
    warn = warning

    def error(self, message, *args, **kwargs):
        """ Outputs an error message """
        self._log(xbmc.LOGERROR, message, args, kwargs)

    def _format(self, message, args, kwargs):
        message = self._to_text(message)
        if not isinstance(message, pyUtils.TEXT_TYPE):
            message = u'{}'.format(message)
        if args or kwargs:
            try:
                message = message.format(*[self._to_text(a) for a in args],
                                         **dict((k, self._to_text(v)) for k, v in kwargs.items()))
            except Exception as err:
                # a wrong placeholder must not break the addon
                message = u'{} {!r} {!r} (format error: {})'.format(message, args, kwargs, err)
        return self.prefix + message

    def _log(self, level, message, args, kwargs):
        try:
            xbmc.log(pyUtils.py2_encode(self._format(message, args, kwargs)), level)
        except Exception:
            pass


# module level name kept for the addons and existing code
getLogger = Logger.getLogger
