# -*- coding: utf-8 -*-
"""
Kodi Interface to build a directory listing

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
Kodi 18-19 get the infos with ListItem.setInfo, Kodi 20+ with the InfoTag API.
SPDX-License-Identifier: MIT
"""
import time
import datetime
import xbmcplugin
import xbmcgui
from . import utils as pyUtils


def _seconds(value):
    """ Duration in seconds as int (from int, float or text), None if missing or invalid """
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        return None
    return seconds if seconds > 0 else None


def _aired(value):
    """
    Air date as local datetime (naive), None if missing or invalid.

    Args:
        value(str|int|float): epoch seconds (UTC), or text 'YYYY-MM-DD',
            'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DDTHH:MM:SS...' (local time,
            anything after the seconds is ignored)
    """
    if not value:
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.datetime.fromtimestamp(int(value))
        text = pyUtils.py2_decode(value).strip()
        if len(text) == 10:
            return datetime.datetime.strptime(text, '%Y-%m-%d')
        return datetime.datetime.strptime(text[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError, OverflowError, OSError, AttributeError):
        return None


class KodiUI(object):

    def __init__(self, pAddon, pContentType='video', pSortMethods=None, pCacheToDisc=False):
        """
        Args:
            pAddon(Kodi): the addon

            pContentType(str, optional): content of the listing ('', 'video', 'movies', 'audio', ...)

            pSortMethods(list, optional): xbmcplugin.SORT_METHOD_* offered to the user.
                Default: unsorted, title, date, date added, duration

            pCacheToDisc(bool, optional): let Kodi cache the listing
        """
        self.addon = pAddon
        self.logger = pAddon.createLogger('KodiUI')
        #
        self.allSortMethods = [
            xbmcplugin.SORT_METHOD_UNSORTED,
            xbmcplugin.SORT_METHOD_TITLE,
            xbmcplugin.SORT_METHOD_DATE,
            xbmcplugin.SORT_METHOD_DATEADDED,
            xbmcplugin.SORT_METHOD_DURATION
        ]
        if pSortMethods is not None:
            self.allSortMethods = pSortMethods
        #
        self.contentType = pContentType
        self.cacheToDisc = pCacheToDisc
        self.listItems = []
        self.startTime = time.time()

    ######################################

    def addDirectories(self, pDataArray, pmode=None):
        """ A folder for each entry (attributes mode, id, title, url, image) """
        self.logger.debug('addDirectory')
        for e in pDataArray:
            self.logger.debug('addDirectory {} : {} - {} - {} - {}', (pmode or e.mode), e.id, e.title, e.url, e.image)
            tgtUrl = self.addon.generateUrl({
                'mode': (pmode or e.mode),
                'urlB64': pyUtils.b64encode(e.url)
            })
            self.addDirectoryItem(pTitle=e.title, pUrl=tgtUrl, pIcon=e.image)

    def addItems(self, pDataArray, pmode=None):
        """ A playable item for each entry (attributes mode, id, title, channel, aired, duration, image, url) """
        self.logger.debug('addItems')
        for e in pDataArray:
            self.logger.debug('addItems {} : {} - {} - {} - {} - {} - {} - {}', (pmode or e.mode), e.id, e.title, e.channel, e.aired, e.duration, e.image, e.url)
            tgtUrl = self.addon.generateUrl({
                'mode': (pmode or e.mode),
                'urlB64': pyUtils.b64encode(e.url)
            })
            self.addListItem(pTitle=e.title, pUrl=tgtUrl, pPlot=e.title, pDuration=e.duration, pAired=e.aired, pIcon=e.image)

    ######################################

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

            pPlayable(str, optional): 'True' or 'False'

            pFolder(bool, optional): the item is a folder
        """
        listItem = xbmcgui.ListItem(label=pTitle, path=pUrl, offscreen=True)
        #
        if pPlayable == 'True':
            sortTitle = pSortTitle if pSortTitle else pTitle.lower()
            plot = pPlot if pPlot else ''
            duration = _seconds(pDuration)
            aired = _aired(pAired)
            if aired is not None:
                airedstring = pyUtils.py2_decode(aired.strftime('%Y-%m-%d %H:%M:%S'))
                plot = self.addon.localizeString(30101).format(airedstring) + plot
            #
            if self.addon.getKodiVersion() < 20:
                info_labels = {
                    'title': pTitle,
                    'sorttitle': sortTitle,
                    'tvshowtitle': pTitle,
                    'plot': plot
                }
                if duration:
                    info_labels['duration'] = duration
                if aired is not None:
                    info_labels['date'] = pyUtils.py2_decode(aired.strftime('%d.%m.%Y'))
                    info_labels['aired'] = airedstring[:10]
                    info_labels['premiered'] = airedstring[:10]
                    info_labels['year'] = aired.year
                    info_labels['dateadded'] = airedstring
                # type is video to have plot and aired date etc.
                listItem.setInfo(type='video', infoLabels=info_labels)
            else:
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
        #
        listItem.setProperty('IsPlayable', pPlayable)
        #
        if pIcon:
            listItem.setArt({
                'thumb': pIcon,  # video 16:9 960w x 540h / Music 1:1 500w x 500h
                'icon': pIcon,  # 16:9 640w x 360h
                'banner': pIcon,  # 200:37 1000w x 185h
                'fanart': pIcon,  # 16:9 1920w x 1080h
                'clearart': pIcon,  # 16:9  1000w x 562h
                'clearlogo': pIcon  # 80:31 800w x 310h
            })
        # [('title1','action1'),('title2','action2'),...]
        if pContextMenu:
            listItem.addContextMenuItems(pContextMenu)
        #
        self.listItems.append((pUrl, listItem, pFolder))

    def render(self):
        """ Passes all items to Kodi in one go and ends the listing """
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
        xbmcplugin.endOfDirectory(handle, cacheToDisc=self.cacheToDisc)
        #
        self.logger.debug('generated {} item(s) in {} sec', len(self.listItems), round(time.time() - self.startTime, 4))
