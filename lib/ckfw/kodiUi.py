# -*- coding: utf-8 -*-
"""
Kodi Interface to build a directory listing

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
Kodi 18-19 get the infos with ListItem.setInfo, Kodi 20+ with the InfoTag API.
SPDX-License-Identifier: MIT
"""
import time
import datetime
import numbers
import xbmcplugin
import xbmcgui
from . import addon as addonPaths
from . import utils as pyUtils


class KodiUI(object):

    # sort methods for pSortMethods (the addons need no xbmcplugin)
    SORT_UNSORTED = xbmcplugin.SORT_METHOD_UNSORTED
    SORT_TITLE = xbmcplugin.SORT_METHOD_TITLE
    SORT_DATE = xbmcplugin.SORT_METHOD_DATE
    SORT_DATEADDED = xbmcplugin.SORT_METHOD_DATEADDED
    SORT_DURATION = xbmcplugin.SORT_METHOD_DURATION
    # art types that get the icon of an item
    ART_TYPES = ('thumb', 'icon', 'banner', 'fanart', 'clearart', 'clearlogo')

    @staticmethod
    def _seconds(value):
        """ Duration in seconds as int (from int, float or text), None if missing or invalid """
        seconds = pyUtils.int_or_none(value)
        return seconds if seconds is not None and seconds > 0 else None

    @staticmethod
    def _aired(value):
        """
        Air date as local datetime (naive), None if missing or invalid.

        Args:
            value(str|int|float): epoch seconds (UTC, number or digits as text), or text 'YYYY-MM-DD',
                'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DDTHH:MM:SS...' (local time,
                anything after the seconds is ignored)
        """
        if not value:
            return None
        try:
            if isinstance(value, numbers.Real) and not isinstance(value, bool):
                return pyUtils.local_datetime_from_epoch(value)
            text = pyUtils.py2_decode(value).strip()
            if text.isdigit() and len(text) != 8:
                # epoch seconds as text (a date is never written without separators)
                return pyUtils.local_datetime_from_epoch(text)
            if len(text) == 10:
                day = pyUtils.date_from_iso(text)
                return None if day is None else datetime.datetime(day.year, day.month, day.day)
            if len(text) >= 19 and text[4] == '-' and text[7] == '-' and text[10] in ' T' \
                    and text[13] == ':' and text[16] == ':':
                # the usual format without strptime (slow, many items)
                return datetime.datetime(int(text[0:4]), int(text[5:7]), int(text[8:10]),
                                         int(text[11:13]), int(text[14:16]), int(text[17:19]))
            return pyUtils.strptime(text[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S')
        except (TypeError, ValueError, OverflowError, OSError, AttributeError):
            return None

    def __init__(self, pAddon, pContentType='video', pSortMethods=None, pCacheToDisc=False,
                 pAiredFormat=addonPaths.AIRED_FORMAT, pModeParam='mode', pUrlParam='urlB64', pArtTypes=None,
                 pPlotFromTitle=True, pLogger=None):
        """
        Args:
            pAddon(Kodi): the addon

            pContentType(str, optional): content of the listing ('', 'video', 'movies', 'audio', ...)

            pSortMethods(list, optional): KodiUI.SORT_* (xbmcplugin.SORT_METHOD_*) offered to the user.
                Default: unsorted, title, date, date added, duration

            pCacheToDisc(bool, optional): let Kodi cache the listing

            pAiredFormat(str|int|None, optional): text put before the plot of items with
                an air date, '{}' is the date as datetime ('{}' gives 'YYYY-MM-DD HH:MM:SS',
                '{0:%d.%m.%Y %H:%M}' a strftime format). A text or a numerical id of a localized
                text of the addon; None or '': nothing.
                Default: 'Airdate: {0:%Y-%m-%d %H:%M}[CR][CR]' of the framework (30901)

            pModeParam(str, optional): url parameter for the mode in addDirectories/addItems

            pUrlParam(str, optional): url parameter for the base64 url in addDirectories/addItems

            pArtTypes(list, optional): art types that get the icon. Default ART_TYPES

            pPlotFromTitle(bool, optional): addItems uses the title as plot. Default True

            pLogger(Logger, optional): Default: logger of the addon with topic 'KodiUI'
        """
        self.addon = pAddon
        self.logger = pLogger if pLogger is not None else pAddon.createLogger('KodiUI')
        self.plotFromTitle = pPlotFromTitle
        #
        self.allSortMethods = [self.SORT_UNSORTED, self.SORT_TITLE, self.SORT_DATE, self.SORT_DATEADDED,
                               self.SORT_DURATION]
        if pSortMethods is not None:
            self.allSortMethods = pSortMethods
        #
        self.contentType = pContentType
        self.cacheToDisc = pCacheToDisc
        if isinstance(pAiredFormat, int):
            pAiredFormat = pAddon.localizeString(pAiredFormat)
        self.airedFormat = pAiredFormat or ''
        self.modeParam = pModeParam
        self.urlParam = pUrlParam
        self.artTypes = tuple(pArtTypes) if pArtTypes is not None else self.ART_TYPES
        self.listItems = []
        self.startTime = time.time()

    ######################################

    def _entryUrl(self, e, pmode):
        """ Plugin url of an entry: mode and the entry url as base64 """
        return self.addon.generateUrl({
            self.modeParam: (pmode or e.mode),
            self.urlParam: pyUtils.b64encode(e.url or '')
        })

    def addDirectories(self, pDataArray, pmode=None):
        """ A folder for each entry (attributes mode, id, title, url, image) """
        debug = self.logger.isDebug()
        for e in pDataArray:
            if debug:
                self.logger.debug('addDirectory {} : {} - {} - {} - {}', (pmode or e.mode), e.id, e.title, e.url, e.image)
            self.addDirectoryItem(pTitle=e.title, pUrl=self._entryUrl(e, pmode), pIcon=e.image)

    def addItems(self, pDataArray, pmode=None):
        """
        A playable item for each entry (attributes mode, id, title, channel, aired, duration, image, url).
        An entry with downloadUrl gets the context menu entry "Download" (Kodi.downloadContextMenu,
        mode downloadMode, default Kodi.DOWNLOAD_MODE).
        """
        debug = self.logger.isDebug()
        for e in pDataArray:
            if debug:
                self.logger.debug('addItems {} : {} - {} - {} - {} - {} - {} - {}', (pmode or e.mode), e.id, e.title, e.channel, e.aired, e.duration, e.image, e.url)
            downloadUrl = getattr(e, 'downloadUrl', None)
            cm = self.addon.downloadContextMenu(e.title, downloadUrl, getattr(e, 'downloadMode', None)) if downloadUrl else None
            self.addListItem(pTitle=e.title, pUrl=self._entryUrl(e, pmode), pPlot=e.title if self.plotFromTitle else None, pDuration=e.duration, pAired=e.aired, pIcon=e.image,
                             pContextMenu=cm)

    ######################################

    @staticmethod
    def _setInfoLabels(listItem, pTitle, sortTitle, plot, duration, aired, airedstring):
        """ Kodi 18-19: video info labels (type 'video' gives plot and aired date) """
        info_labels = {
            'title': pTitle,
            'sorttitle': sortTitle,
            'tvshowtitle': pTitle,
            'plot': plot
        }
        if duration:
            info_labels['duration'] = duration
        if aired is not None:
            info_labels['date'] = pyUtils.py2_decode(aired.strftime('%d.%m.%Y'))  # DD.MM.YYYY
            info_labels['aired'] = airedstring[:10]
            info_labels['premiered'] = airedstring[:10]
            info_labels['year'] = aired.year
            info_labels['dateadded'] = airedstring
        listItem.setInfo(type='video', infoLabels=info_labels)

    @staticmethod
    def _setInfoTag(listItem, pTitle, sortTitle, plot, duration, aired, airedstring):
        """ Kodi 20+: InfoTag API """
        tag = listItem.getVideoInfoTag()
        tag.setTitle(pTitle)
        tag.setOriginalTitle(pTitle)
        tag.setSortTitle(sortTitle)
        tag.setTvShowTitle(pTitle)
        tag.setPlot(plot)
        if duration:
            tag.setDuration(duration)
        if aired is not None:
            tag.setDateAdded(airedstring)  # YYYY-MM-DD HH:MM:SS
            tag.setFirstAired(airedstring[:10])
            tag.setPremiered(airedstring[:10])
            tag.setYear(aired.year)
            listItem.setDateTime(airedstring.replace(' ', 'T'))  # YYYY-MM-DDThh:mm:ss

    def addDirectoryItem(self, pTitle, pUrl, pSortTitle=None, pIcon=None, pContextMenu=None):
        """ A folder; see addListItem """
        self.addListItem(
            pTitle=pTitle,
            pUrl=pUrl,
            pSortTitle=pSortTitle,
            pIcon=pIcon,
            pContextMenu=pContextMenu,
            pPlayable='False',
            pFolder=True)

    def addListItem(self, pTitle, pUrl, pSortTitle=None, pPlot=None, pDuration=None, pAired=None, pIcon=None, pContextMenu=None, pPlayable='True', pFolder=False):
        """
        Adds an item to the listing (shown by render).
        Titles, plot, duration and air date are set for playable items only.

        Args:
            pTitle(str): label

            pUrl(str): url to play or plugin url of the folder

            pSortTitle(str, optional): title to sort by, default the lower case title

            pPlot(str, optional): description

            pDuration(int|float|str, optional): duration in seconds

            pAired(int|float|str, optional): epoch seconds or local time as text
                'YYYY-MM-DD[ HH:MM:SS]' (also with 'T' and anything after the seconds)

            pIcon(str, optional): image for all art types

            pContextMenu(list, optional): [(title, action), ...]

            pPlayable(bool|str, optional): True/'True' (default) or False/'False'

            pFolder(bool, optional): the item is a folder
        """
        pTitle = pTitle if pTitle is not None else ''
        playable = pPlayable in (True, 'True', 'true')
        pPlayable = 'True' if playable else 'False'
        listItem = xbmcgui.ListItem(label=pTitle, path=pUrl, offscreen=True)
        #
        if playable:
            sortTitle = pSortTitle if pSortTitle else pTitle.lower()
            plot = pPlot if pPlot else ''
            duration = self._seconds(pDuration)
            aired = self._aired(pAired)
            airedstring = None
            if aired is not None:
                airedstring = pyUtils.py2_decode(aired.strftime('%Y-%m-%d %H:%M:%S'))  # YYYY-MM-DD HH:MM:SS
                if self.airedFormat:
                    plot = self.airedFormat.format(aired) + plot
            #
            if self.addon.getKodiVersion() < 20:
                self._setInfoLabels(listItem, pTitle, sortTitle, plot, duration, aired, airedstring)
            else:
                self._setInfoTag(listItem, pTitle, sortTitle, plot, duration, aired, airedstring)
        #
        listItem.setProperty('IsPlayable', pPlayable)
        #
        # thumb 16:9 960x540 (music 1:1 500x500), icon 16:9 640x360, banner 200:37 1000x185,
        # fanart 16:9 1920x1080, clearart 16:9 1000x562, clearlogo 80:31 800x310
        if pIcon and self.artTypes:
            listItem.setArt(dict((art, pIcon) for art in self.artTypes))
        # [('title1','action1'),('title2','action2'),...]
        if pContextMenu:
            listItem.addContextMenuItems(pContextMenu)
        #
        self.listItems.append((pUrl, listItem, pFolder))

    def render(self, pUpdateListing=False):
        """
        Passes all items to Kodi in one go and ends the listing

        Args:
            pUpdateListing(bool, optional): the listing replaces the current one (no new entry in the back history)
        """
        handle = self.addon.getAddonHandle()
        for method in self.allSortMethods:
            xbmcplugin.addSortMethod(handle, method)
        #
        xbmcplugin.setContent(handle, self.contentType)
        #
        xbmcplugin.addDirectoryItems(
            handle=handle,
            items=self.listItems,
            totalItems=len(self.listItems)
        )
        #
        self.addon.endOfDirectory(self.cacheToDisc, pUpdateListing)
        #
        self.logger.debug('generated {} item(s) in {} sec', len(self.listItems), round(time.time() - self.startTime, 4))
        # a second listing with this object starts empty
        self.listItems = []
        self.startTime = time.time()
