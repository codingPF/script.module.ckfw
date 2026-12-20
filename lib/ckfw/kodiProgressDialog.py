# -*- coding: utf-8 -*-
"""
Kodi Interface to progress dialog (background progress, DialogProgressBG)

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import xbmcgui
import xbmc

from . import addon as addonPaths
from .logger import getLogger


class KodiProgressDialog(object):
    """ Kodi Progress Dialog Class """

    def __init__(self, pAddon=None, pHeading=addonPaths.PROGRESS_HEADING, pStep=10):
        """
        Args:
            pAddon(Kodi, optional): the addon (for localized texts and the logger).
                Without it, the shared xbmcaddon.Addon object is used.

            pHeading(str|int, optional): default heading of create(),
                a text or a numerical id of a localized text of the addon.
                Default: 'Progress' of the framework (30900)

            pStep(int, optional): smallest change in percent that is passed to Kodi.
                100 is always passed. Default 10
        """
        self._addon = pAddon
        self.logger = pAddon.createLogger('KodiProgressDialog') if pAddon is not None else getLogger('KodiProgressDialog')
        self.heading = pHeading
        self.step = pStep
        self.pgdialog = None
        self.lastProgress = 0

    def __del__(self):
        # may run while the interpreter shuts down, then xbmcgui is gone
        try:
            self.close()
        except Exception:  # pylint: disable=broad-except
            pass

    def create(self, heading=None, message=None):
        """
        Shows a progress dialog to the user. If it is already shown,
        it is reset to 0 % with the new texts.

        Args:
            heading(str|int, optional): Heading text of the progress dialog.
                Can be a string or a numerical id to a localized text.
                Default: pHeading of the constructor

            message(str|int): Text of the progress dialog.
                Can be a string or a numerical id to a localized text.
        """
        heading = addonPaths.localizeValue(self.heading if heading is None else heading)
        message = addonPaths.localizeValue(message)
        self.lastProgress = 0
        if self.pgdialog is None:
            self.pgdialog = xbmcgui.DialogProgressBG()
            self.pgdialog.create(heading, message)
        else:
            self.pgdialog.update(0, heading, message)

    def update(self, percent, heading=None, message=None):
        """
        Updates a progress dialog. Changes below the step (default 10 %) are skipped, 100 % is always shown.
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
        if percent >= self.lastProgress + self.step or (percent == 100 and self.lastProgress < 100):
            self.pgdialog.update(percent, addonPaths.localizeValue(heading), addonPaths.localizeValue(message))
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

    def startBusyDialog(self):
        xbmc.executebuiltin("ActivateWindow(busydialog)")

    def stopBusyDialog(self):
        xbmc.executebuiltin("Dialog.Close(busydialog)")

    # old names with a typo, kept for existing code
    startBussyDialog = startBusyDialog
    stopBussyDialog = stopBusyDialog
