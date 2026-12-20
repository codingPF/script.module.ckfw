# -*- coding: utf-8 -*-
"""
Kodi Interface to progress dialog (background progress, DialogProgressBG)

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import xbmcgui
import xbmc

from . import utils
from .addon import getAddon
from .logger import getLogger

# smallest change in percent that is passed to Kodi (100 is always passed)
_STEP = 10


class KodiProgressDialog(object):
    """ Kodi Progress Dialog Class """

    def __init__(self, pAddon=None):
        """
        Args:
            pAddon(Kodi, optional): the addon (for localized texts and the logger).
                Without it, the shared xbmcaddon.Addon object is used.
        """
        self._addon = pAddon
        self.logger = pAddon.createLogger('KodiProgressDialog') if pAddon is not None else getLogger('KodiProgressDialog')
        self.pgdialog = None
        self.lastProgress = 0

    def __del__(self):
        self.close()

    def _text(self, value):
        """ Text for Kodi: localized for a numerical id, '' for None """
        if value is None:
            return ''
        if not isinstance(value, int):
            return value
        if self._addon is not None:
            return self._addon.localizeString(value)
        rt = getAddon().getLocalizedString(value)
        return utils.py2_decode(rt) if rt else str(value)

    def create(self, heading=30003, message=None):
        """
        Shows a progress dialog to the user. If it is already shown,
        it is reset to 0 % with the new texts.

        Args:
            heading(str|int): Heading text of the progress dialog.
                Can be a string or a numerical id to a localized text.

            message(str|int): Text of the progress dialog.
                Can be a string or a numerical id to a localized text.
        """
        heading = self._text(heading)
        message = self._text(message)
        self.lastProgress = 0
        if self.pgdialog is None:
            self.pgdialog = xbmcgui.DialogProgressBG()
            self.pgdialog.create(heading, message)
        else:
            self.pgdialog.update(0, heading, message)

    def update(self, percent, heading=None, message=None):
        """
        Updates a progress dialog. Changes below 10 % are skipped, 100 % is always shown.
        Can be used as reporthook of utils.url_retrieve.

        Args:
            percent(int): percentage of progress (0..100)

            heading(str|int, optional): Heading text of the progress dialog.
                Can be a string or a numerical id to a localized text.
                Without it, the heading stays.

            message(str|int, optional): Text of the progress dialog.
                Can be a string or a numerical id to a localized text.
                Without it, the text stays.
        """
        if self.pgdialog is None:
            return
        percent = max(0, min(100, int(percent)))
        if percent >= self.lastProgress + _STEP or (percent == 100 and self.lastProgress < 100):
            self.pgdialog.update(percent, self._text(heading), self._text(message))
            self.lastProgress = percent
            self.logger.debug('update progress {}', percent)

    def updateProgress(self, pDone, pTotal):
        """
        Updates a progress dialog with pDone of pTotal steps done.
        Without a total (0 or None) nothing is shown.
        """
        if not pTotal:
            return
        self.update(int(pDone * 100.0 / pTotal))

    def close(self):
        """ Closes a progress dialog """
        if self.pgdialog is not None:
            self.pgdialog.close()
            self.pgdialog = None
        self.lastProgress = 0

    def startBussyDialog(self):
        xbmc.executebuiltin("ActivateWindow(busydialog)")

    def stopBussyDialog(self):
        xbmc.executebuiltin("Dialog.Close(busydialog)")
