# -*- coding: utf-8 -*-
"""
Kodi Interface: base class of the plugin main classes (one instance per call).

    class Main(Kodi):
        def __init__(self):
            super(Main, self).__init__()
            self.logger = self.createLogger('Main')

Runs on Kodi 18 (Python 2.7) to Kodi 22.
SPDX-License-Identifier: MIT
"""
import sys
import time
import xbmc
import xbmcvfs
import xbmcgui
import xbmcplugin
try:
    # Python 3.x
    from urllib.parse import urlencode
    from urllib.parse import parse_qs
except ImportError:
    # Python 2.x
    from urllib import urlencode
    from urlparse import parse_qs

from .singleton import Singleton
from .logger import Logger
from .addon import getAddon
from . import utils as pyUtils
from . import kodiProgressDialog as PG


class Kodi(Singleton):

    def __init__(self):
        self._addonClass = getAddon()
        self._addonUrl = sys.argv[0]
        self._addon_handle = int(sys.argv[1])
        self._parameter = parse_qs(sys.argv[2][1:])
        self._kodiVersion = None
        self.log = Logger(self._addonClass.getAddonInfo('id'), self._addonClass.getAddonInfo('version'), 'Kodi')
        # subclasses usually replace self.logger with their own topic
        self.logger = self.log
        self._progressDialog = PG.KodiProgressDialog(self)
        self._localizeString = self._addonClass.getLocalizedString
        # we do store last access for later use
        self._lastUsed = self.getSetting('LastUsed', '0')
        self.setSetting('LastUsed', str(int(time.time())))

    ## Wrap settings
    def setSetting(self, setting_id, value):
        return self._addonClass.setSetting(setting_id, value)

    def getSetting(self, setting_id, defaultValue=None):
        """
        Value of a setting as text. Kodi returns '' for an empty or
        unknown setting, then defaultValue is returned (if given).
        """
        value = pyUtils.py2_decode(self._addonClass.getSetting(setting_id))
        if (value is None or value == '') and defaultValue is not None:
            return defaultValue
        return value

    ## General Plugin info
    def getAddonDataPath(self):
        """ The profile folder of the addon (addon_data), created if missing """
        path = self.translatePath(self._addonClass.getAddonInfo('profile'))
        if not xbmcvfs.exists(path):
            xbmcvfs.mkdirs(path)
        return path

    def getAddonPath(self):
        return pyUtils.py2_decode(self._addonClass.getAddonInfo('path'))

    ## kodi helper
    def getKodiVersion(self):
        """
        Get Kodi major version
        Returns:
            int: Kodi major version (e.g. 18)
        """
        if self._kodiVersion is None:
            xbmc_version = xbmc.getInfoLabel('System.BuildVersion')
            self._kodiVersion = int(xbmc_version.split('-')[0].split('.')[0])
        return self._kodiVersion

    def translatePath(self, pPath):
        """ special:// path to a real path (xbmcvfs since Kodi 19, xbmc before) """
        path = pyUtils.py2_decode(pPath)
        if hasattr(xbmcvfs, 'translatePath'):
            return pyUtils.py2_decode(xbmcvfs.translatePath(path))
        return pyUtils.py2_decode(xbmc.translatePath(path))

    def localizeString(self, pParam):
        """ Localized text of a string id, the id as text if there is none """
        rt = self._localizeString(pParam)
        if rt == '':
            rt = str(pParam)
        return pyUtils.py2_decode(rt)

    def getAddonHandle(self):
        return self._addon_handle

    ## wrappers
    def createLogger(self, topic=None):
        return self.log.getInstance(topic)

    def getProgressDialog(self):
        return self._progressDialog

    def executebuiltin(self, builtin):
        xbmc.executebuiltin(builtin)

    def getAbortHook(self):
        return xbmc.Monitor().abortRequested

    ## Other wrappers
    def getParameters(self, pName=None, default=None):
        """
        A parameter of the plugin call (first value), default if missing.
        Without name: all parameters as dict of lists.
        """
        if pName is None:
            return self._parameter
        try:
            argument = self._parameter[pName][0]
            argument = pyUtils.py2_decode(argument)
            return argument
        except TypeError:
            return default
        except KeyError:
            return default

    def generateUrl(self, params):
        """
        Builds a valid plugin url passing the supplied
        parameters object

        Args:
            params(dict): the parameters
        """
        if params is None:
            return self._addonUrl
        # BUG in urlencode which is solved in python 3
        utfEnsuredParams = pyUtils.py2_dict_to_utf(params)
        return self._addonUrl + '?' + urlencode(utfEnsuredParams)

    def playItem(self, pUrl, pSubTitle=None):
        """ Resolve the plugin call to a playable url (optional subtitles: list of urls) """
        listitem = xbmcgui.ListItem(path=pUrl, offscreen=True)
        listitem.setProperty('IsPlayable', 'true')
        if pSubTitle is not None:
            listitem.setSubtitles(pSubTitle)
        xbmcplugin.setResolvedUrl(self._addon_handle, True, listitem)

    ## skin stuff
    def getSkinName(self):
        return xbmc.getSkinDir()

    def getCurrentViewId(self):
        window = xbmcgui.Window(xbmcgui.getCurrentWindowId())
        return window.getFocusId()

    def setViewId(self, viewId):
        """ Switch the view of the current container (-1: no change) """
        if viewId > -1:
            xbmc.sleep(10)
            # twice on purpose, some skins ignore the first call
            self.executebuiltin('Container.SetViewMode({})'.format(viewId))
            self.executebuiltin('Container.SetViewMode({})'.format(viewId))

###############################################################

    def resolveViewId(self, pViewname):
        """
        View id for a view name ('MAIN', 'SHOWS', 'LIST', 'THUMBNAIL')
        in the current skin, -1 if unknown
        """
        skinName = self.getSkinName()
        viewId = -1
        # skin.estuary
        skinEstuary = 'skin.estuary'
        skinEstouchy = 'skin.estouchy'
        skinConfluence = 'skin.confluence'
        #
        viewMain = 'MAIN'
        viewShow = 'SHOWS'
        viewList = 'LIST'
        viewThump = 'THUMBNAIL'
        #
        if skinName == skinEstuary:
            if pViewname == viewMain:
                viewId = 55
            elif pViewname == viewShow:
                viewId = 55
            elif pViewname == viewList:
                viewId = 55
            elif pViewname == viewThump:
                viewId = 500
        elif skinName == skinEstouchy:
            if pViewname == viewMain:
                viewId = 500
            elif pViewname == viewShow:
                viewId = 500
            elif pViewname == viewList:
                viewId = 550
            elif pViewname == viewThump:
                viewId = 55
        elif skinName == skinConfluence:
            if pViewname == viewMain:
                viewId = 51
            elif pViewname == viewShow:
                viewId = 51
            elif pViewname == viewList:
                viewId = 504
            elif pViewname == viewThump:
                viewId = 500
        #
        self.log.debug('proposed view id {} for {} in mode {}', viewId, skinName, pViewname)
        return viewId

##############################################################

    def get_entered_text(self, deftext=None, heading=None, hidden=False):
        """
        Asks the user to enter a text. The method returnes a tuple with
        the text and the confirmation status: `( "Entered Text", True, )`

        Args:
            deftext(str|int, optional): Default text in the text entry box.
                Can be a string or a numerical id to a localized text. This
                text will be returned if the user selects `Cancel`

            heading(str|int, optional): Heading text of the text entry UI.
                Can be a string or a numerical id to a localized text.

            hidden(bool, optional): If `True` the entered text is not
                desplayed. Placeholders are used for every char. Default
                is `False`
        """
        heading = self.localizeString(heading) if isinstance(heading, int) else heading if heading is not None else ''
        deftext = self.localizeString(deftext) if isinstance(deftext, int) else deftext if deftext is not None else ''
        keyboard = xbmc.Keyboard(deftext, heading, hidden)
        keyboard.doModal()
        if keyboard.isConfirmed():
            enteredText = pyUtils.py2_decode(keyboard.getText())
            return (enteredText, True, )
        return (deftext, False, )
