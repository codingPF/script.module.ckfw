# -*- coding: utf-8 -*-
"""
Kodi Interface: base class of the plugin main classes (one instance per class).

    class Main(Kodi):
        def __init__(self):
            super(Main, self).__init__()
            self.logger = self.createLogger('Main')

Url, handle and parameters of the plugin call are read from sys.argv on each
access (also right with reuselanguageinvoker, where the instance outlives the
call), or from the argv given to the constructor.

Runs on Kodi 18 (Python 2.7) to Kodi 22.
SPDX-License-Identifier: MIT
"""
import sys
import xbmc
import xbmcgui
import xbmcplugin
try:
    # Python 3.x
    from urllib.parse import parse_qs
except ImportError:
    # Python 2.x
    from urlparse import parse_qs

from .singleton import Singleton
from .logger import getLogger
from .addon import getAddon
from . import addon as addonPaths
from . import utils as pyUtils
from . import kodiProgressDialog as PG


class Kodi(Singleton):

    # view ids per skin and view name (see resolveViewId)
    VIEW_IDS = {
        'skin.estuary': {'MAIN': 55, 'SHOWS': 55, 'LIST': 55, 'THUMBNAIL': 500},
        'skin.estouchy': {'MAIN': 500, 'SHOWS': 500, 'LIST': 550, 'THUMBNAIL': 55},
        'skin.confluence': {'MAIN': 51, 'SHOWS': 51, 'LIST': 504, 'THUMBNAIL': 500},
    }

    def __init__(self, argv=None, viewIds=None):
        """
        Args:
            argv(list, optional): [plugin url, handle, '?query'] of the call.
                Default: sys.argv, read on each access

            viewIds(dict, optional): {skin: {view name: id}}, added to (or replacing)
                the skins of VIEW_IDS
        """
        self._addonClass = getAddon()
        self._argv = argv
        self._query = None
        self._queryParams = {}
        self._kodiVersion = None
        self._monitor = None
        self._viewIds = dict(self.VIEW_IDS)
        if viewIds:
            self._viewIds.update(viewIds)
        self.log = getLogger('Kodi')
        # subclasses usually replace self.logger with their own topic
        self.logger = self.log
        self._progressDialog = PG.KodiProgressDialog(self)

    ## call arguments
    def _args(self):
        return self._argv if self._argv is not None else sys.argv

    @property
    def _addonUrl(self):
        args = self._args()
        return args[0] if len(args) > 0 else ''

    @property
    def _addon_handle(self):
        """ handle of the plugin call, -1 without (script, service) """
        args = self._args()
        try:
            return int(args[1])
        except (IndexError, ValueError):
            return -1

    @property
    def _parameter(self):
        args = self._args()
        query = args[2] if len(args) > 2 else ''
        if query != self._query:
            self._queryParams = parse_qs(query[1:] if query.startswith('?') else query)
            self._query = query
        return self._queryParams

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
        return addonPaths.getProfilePath()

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
        return addonPaths.translatePath(pPath)

    def localizeString(self, pParam):
        """ Localized text of a string id, the id as text if there is none """
        return addonPaths.localize(pParam)

    def _text(self, value):
        """ Localized text for a numerical id, '' for None, else the value """
        if value is None:
            return ''
        return self.localizeString(value) if isinstance(value, int) else value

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
        if self._monitor is None:
            self._monitor = xbmc.Monitor()
        return self._monitor.abortRequested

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
        return pyUtils.build_external_url(self._addonUrl, params)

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
        viewId = self._viewIds.get(skinName, {}).get(pViewname, -1)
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
        heading = self._text(heading)
        deftext = self._text(deftext)
        keyboard = xbmc.Keyboard(deftext, heading, hidden)
        keyboard.doModal()
        if keyboard.isConfirmed():
            enteredText = pyUtils.py2_decode(keyboard.getText())
            return (enteredText, True, )
        return (deftext, False, )
