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
import os
import re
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

    def __init__(self, argv=None, viewIds=None, progressDialog=None, logger=None):
        """
        Only the first call creates the instance: the arguments of later calls are
        ignored (a warning is logged). Configure it at the first creation.

        Args:
            argv(list, optional): [plugin url, handle, '?query'] of the call.
                Default: sys.argv, read on each access

            viewIds(dict, optional): {skin: {view name: id}}, added to (or replacing)
                the skins of VIEW_IDS

            progressDialog(KodiProgressDialog, optional): Default: a new one

            logger(Logger, optional): Default: getLogger('Kodi')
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
        self.log = logger if logger is not None else getLogger('Kodi')
        # subclasses usually replace self.logger with their own topic
        self.logger = self.log
        self._progressDialog = progressDialog if progressDialog is not None else PG.KodiProgressDialog(self)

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
        return addonPaths.getAddonInfo('path')

    def getIconPath(self, pName):
        """ Path of an image in resources/icons of the addon """
        return pyUtils.createPath((self.getAddonPath(), 'resources', 'icons', pName))

    ## kodi helper
    def getKodiVersion(self):
        """
        Get Kodi major version
        Returns:
            int: Kodi major version (e.g. 18)
        """
        if self._kodiVersion is None:
            xbmc_version = xbmc.getInfoLabel('System.BuildVersion')
            match = re.match(r'\s*(\d+)', xbmc_version or '')
            if match is None:
                # unknown format: do not raise on every call, 0 gets the oldest (always working) code path
                self.log.error('unknown Kodi version {!r}', xbmc_version)
                return 0
            self._kodiVersion = int(match.group(1))
        return self._kodiVersion

    def translatePath(self, pPath):
        """ special:// path to a real path (xbmcvfs since Kodi 19, xbmc before) """
        return addonPaths.translatePath(pPath)

    def localizeString(self, pParam):
        """ Localized text of a string id, the id as text if there is none """
        return addonPaths.localize(pParam)

    def _text(self, value):
        """ Localized text for a numerical id, '' for None, else the value """
        return addonPaths.localizeValue(value)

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
        """
        Function without arguments: True if Kodi wants to quit. The xbmc.Monitor is created on the
        first call and kept only here, so release() frees it even if an addon keeps the hook.
        """
        return self._abortRequested

    def _abortRequested(self):
        if self._monitor is None:
            self._monitor = xbmc.Monitor()
        return self._monitor.abortRequested()

    def release(self):
        """
        Frees the Kodi objects kept by the framework (Addon, Monitor) and forgets the
        singleton instances. Call it once at the end of a plugin call (try/finally):
        Kodi 18 logs a warning for each script that leaves such objects in memory.
        The instance must not be used afterwards.
        """
        self._monitor = None
        self._addonClass = None
        addonPaths.clear()
        Singleton.clear_instances()

    ## Other wrappers
    def getParameters(self, pName=None, default=None):
        """
        A parameter of the plugin call (first value), default if missing.
        Without name: all parameters as dict of lists.
        """
        if pName is None:
            # copy: the caller may change it without changing the cached call parameters
            return dict((k, list(v)) for k, v in self._parameter.items())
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

    def endOfDirectory(self, pCacheToDisc=False, pUpdateListing=False):
        """
        Ends a listing (also an empty one, e.g. after a dialog)

        Args:
            pCacheToDisc(bool, optional): Kodi caches the listing
            pUpdateListing(bool, optional): the listing replaces the current one (no new entry in the back history)
        """
        xbmcplugin.endOfDirectory(self._addon_handle, cacheToDisc=pCacheToDisc, updateListing=pUpdateListing)

    def playFailed(self, pMessage=None):
        """
        Ends a play call without video (Kodi does not wait endlessly)

        Args:
            pMessage(str|int, optional): text or string id of a notification, None for none
        """
        xbmcplugin.setResolvedUrl(self._addon_handle, False, xbmcgui.ListItem(offscreen=True))
        if pMessage is not None:
            self.showNotification(pMessage)

    def showNotification(self, pMessage, pHeading=None, pTimeMs=5000):
        """
        Shows a notification (Kodi builtin Notification)

        Args:
            pMessage(str|int): text or string id

            pHeading(str|int, optional): text or string id, default the name of the addon

            pTimeMs(int, optional): display time in milliseconds. Default 5000
        """
        heading = addonPaths.getAddonInfo('name') if pHeading is None else self._text(pHeading)
        # in quotes: commas stay in the text; a double quote would end the parameter
        message = u'Notification("{0}","{1}",{2})'.format(
            pyUtils.py2_decode(heading).replace('"', "'"),
            pyUtils.py2_decode(self._text(pMessage)).replace('"', "'"),
            int(pTimeMs))
        self.executebuiltin(pyUtils.py2_encode(message))

    ## download
    # setting of the addon with the download folder (type folder, may be special://)
    DOWNLOAD_SETTING = 'downloadPath'
    # mode of the plugin call that downloads (parameters targetUrl and filename)
    DOWNLOAD_MODE = 'download'
    # streams (playlists of segments) cannot be loaded as one file
    STREAM_EXTENSIONS = ('.m3u8', '.mpd', '.ism', '.f4m')

    def downloadContextMenu(self, pTitle, pUrl, pMode=None):
        """
        Context menu with the entry "Download" for addItems/addListItem (pContextMenu).
        The entry calls the plugin with mode pMode, targetUrl and filename; the addon
        handles DOWNLOAD_MODE with runDownload().

        Args:
            pTitle(str): title, gives the file name

            pUrl(str): the file to load, or what the handler of pMode resolves

            pMode(str, optional): mode of the call. Default DOWNLOAD_MODE

        Returns:
            list: [(text, action)], [] without url or for a stream (STREAM_EXTENSIONS)
        """
        if not pUrl or self._extension(pUrl).lower() in self.STREAM_EXTENSIONS:
            return []
        url = self.generateUrl({'mode': pMode or self.DOWNLOAD_MODE, 'targetUrl': pUrl,
                                'filename': pyUtils.file_cleanupname(pTitle or 'download')})
        return [(addonPaths.localize(addonPaths.DOWNLOAD), 'RunPlugin({})'.format(url))]

    def runDownload(self, pUrl=None):
        """
        Handles a call of the download menu entry (parameters targetUrl and filename)

        Args:
            pUrl(str, optional): the file to load instead of targetUrl (e.g. resolved by the addon)

        Returns:
            bool: True if the file was loaded
        """
        return self.download(pUrl or self.getParameters('targetUrl'), self.getParameters('filename'))

    def download(self, pUrl, pFilename):
        """
        Loads a file into the download folder (setting DOWNLOAD_SETTING) with a progress
        dialog; the extension of the url is added unless the name ends with it. The result is
        shown as notification; on an error or abort no (half) file remains.

        Args:
            pUrl(str): url of the file

            pFilename(str): file name (without folder); the extension of the url is added if missing

        Returns:
            bool: True if the file was loaded
        """
        folder = self.getSetting(self.DOWNLOAD_SETTING)
        if not folder:
            self.showNotification(addonPaths.DOWNLOAD_NO_FOLDER)
            return False
        if not pUrl:
            self.logger.error('download without url')
            self.showNotification(addonPaths.DOWNLOAD_FAILED)
            return False
        name = pyUtils.file_cleanupname(pFilename or 'download')
        # a dot in the title ('17. Dezember') is no extension: add the one of the url if it differs
        extension = self._extension(pUrl)
        if extension and not name.lower().endswith(extension.lower()):
            name += extension
        target = pyUtils.createPath((self.translatePath(folder), name))
        self.logger.info('download {} to {}', pUrl, target)
        progress = self.getProgressDialog()
        progress.create(addonPaths.DOWNLOADING, name)
        try:
            pyUtils.url_retrieve(pUrl, target, reporthook=progress.update, aborthook=self.getAbortHook())
        except Exception as err:  # pylint: disable=broad-except
            self.logger.error('download failed {}: {!r}', pUrl, err)
            self.showNotification(addonPaths.DOWNLOAD_FAILED)
            return False
        finally:
            progress.close()
        self.showNotification(addonPaths.DOWNLOAD_DONE)
        return True

    @staticmethod
    def _extension(pUrl):
        """ Extension of the path of an url ('.mp4'), '' without """
        return os.path.splitext(pUrl.split('?')[0].split('#')[0])[1]

    ## skin stuff
    def getSkinName(self):
        return xbmc.getSkinDir()

    def getCurrentViewId(self):
        window = xbmcgui.Window(xbmcgui.getCurrentWindowId())
        return window.getFocusId()

    def setViewId(self, viewId, pDelay=10):
        """
        Switch the view of the current container (-1: no change)

        Args:
            viewId(int): view id, -1 for no change

            pDelay(int, optional): milliseconds to wait before the switch. Default 10
        """
        if viewId > -1:
            xbmc.sleep(pDelay)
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
