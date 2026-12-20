# -*- coding: utf-8 -*-
"""
Cache and permanent store for picklable data.

    cache = Cache(cacheTime=6 * 3600)              # files in <profile>/cache
    data = cache.get(url)
    if data is None:
        data = load(url)
        cache.set(url, data)

    cache = Cache(useMemory=True)                  # window properties, lost on Kodi restart
    store = Store()                                # files in <profile>/data, no expiry
    store.set('watched', ids)

Keys are any text (hashed with md5). Entries keep the time they were written;
``get`` returns None if the entry is missing, older than the cache time or unreadable.
Files are written to a temporary file first and then replaced, so a reader in
another plugin call never sees half a file.
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import base64
import hashlib
import io
import os
import pickle
import time
import uuid

import xbmcgui

from . import utils as pyUtils
from .addon import getAddon, getProfilePath
from .logger import getLogger


class _CacheStrategy(object):
    """ Base of the storages. cacheTime in seconds, < 0 or None: no expiry """
    # Protocol 2 can be read by Python 2 and 3
    PICKLE_PROTOCOL = 2

    @staticmethod
    def _keyHash(key):
        """ md5 of the key as hex text; '' and None are the same key """
        if key is None:
            key = ''
        if not isinstance(key, (bytes, pyUtils.TEXT_TYPE)):
            key = u'{}'.format(key)
        if isinstance(key, pyUtils.TEXT_TYPE):
            key = key.encode('utf-8')
        return hashlib.md5(key).hexdigest()

    @staticmethod
    def _keyText(key):
        """ The key as short text for a log line (never raises, Python 2 bytes included) """
        if isinstance(key, bytes):
            return key.decode('utf-8', 'replace')[:80]
        return u'{}'.format(key)[:80]

    @staticmethod
    def _isValid(cachedTime, cacheTime):
        return cacheTime is None or cacheTime < 0 or (time.time() - cachedTime) < cacheTime

    def get(self, key, cacheTime=-1):
        raise NotImplementedError

    def set(self, key, content):
        raise NotImplementedError

    def clear(self, key):
        raise NotImplementedError

    def clearAll(self):
        raise NotImplementedError


class MemoryCacheStrategy(_CacheStrategy):
    """
    Entries as properties of the home window (10000): shared by all plugin calls,
    lost on Kodi restart. clearAll removes only the entries of this addon
    (list of keys in its own property), never other properties of the window.

    The keys contain a generation number that clearAll increases: entries that
    are missing in the list (two plugin calls writing it at the same time) are
    unreachable after clearAll as well.
    """
    HOME_WINDOW = 10000

    def __init__(self, prefix=None, windowId=None):
        """
        Args:
            prefix(str, optional): start of all property names. Default: '<addon id>.cache.'

            windowId(int, optional): window that holds the properties. Default: home window
        """
        self.logger = getLogger(__name__)
        self._win = xbmcgui.Window(windowId if windowId is not None else self.HOME_WINDOW)
        self.prefix = pyUtils.py2_decode(prefix) if prefix is not None \
            else pyUtils.py2_decode(getAddon().getAddonInfo('id')) + u'.cache.'
        self._indexKey = self.prefix + u'keys'
        self._genKey = self.prefix + u'gen'

    def _generation(self):
        try:
            return int(self._win.getProperty(self._genKey) or 0)
        except ValueError:
            return 0

    def _fullKey(self, key):
        return u'{}{}.{}'.format(self.prefix, self._generation(), self._keyHash(key))

    def _index(self):
        value = pyUtils.py2_decode(self._win.getProperty(self._indexKey))
        return [k for k in value.split(u',') if k] if value else []

    def _remove(self, fullKey):
        """ Delete an entry and its key in the list """
        if not self._win.getProperty(fullKey):
            return  # no entry, so no key in the list either
        self._win.clearProperty(fullKey)
        index = self._index()
        if fullKey in index:
            index.remove(fullKey)
            self._win.setProperty(self._indexKey, u','.join(index))

    def get(self, key, cacheTime=-1):
        fullKey = self._fullKey(key)
        try:
            data = self._win.getProperty(fullKey)
            if not data:
                return None
            cachedTime, content = pickle.loads(base64.b64decode(data.strip()))
            if self._isValid(cachedTime, cacheTime):
                return content
            self.logger.debug('expired: {}', key)
        except Exception as e:  # pylint: disable=broad-except
            self.logger.error('read cache error {}', e)
        self._remove(fullKey)
        return None

    def set(self, key, content):
        fullKey = self._fullKey(key)
        try:
            entry = base64.b64encode(pickle.dumps((time.time(), content), self.PICKLE_PROTOCOL))
            isNew = not self._win.getProperty(fullKey)
            self._win.setProperty(fullKey, entry.decode('ascii'))
            if isNew:
                # the list is read and written only for a new entry, not for an overwrite
                index = self._index()
                if fullKey not in index:
                    index.append(fullKey)
                    self._win.setProperty(self._indexKey, u','.join(index))
        except Exception as e:  # pylint: disable=broad-except
            self.logger.error('write cache error {}', e)

    def clear(self, key):
        self._remove(self._fullKey(key))

    def clearAll(self):
        for fullKey in self._index():
            self._win.clearProperty(fullKey)
        self._win.clearProperty(self._indexKey)
        self._win.setProperty(self._genKey, u'{}'.format(self._generation() + 1))


class FileCacheStrategy(_CacheStrategy):
    """
    One file per entry in <profile>/<subdir>, name = md5 of the key.

    Args:
        subdir(str): folder in baseDir

        deleteOnError(bool): delete unreadable files (cache: yes; permanent store: no,
            otherwise one bad read would lose the data)

        baseDir(str, optional): folder that holds subdir. Default: the addon profile
    """
    FILE_EXT = '.cache'
    TMP_EXT = '.tmp'

    def __init__(self, subdir='cache', deleteOnError=True, baseDir=None):
        self.logger = getLogger(__name__)
        self.deleteOnError = deleteOnError
        self.cacheDir = os.path.join(baseDir if baseDir is not None else getProfilePath(create=False), subdir)
        if not os.path.isdir(self.cacheDir):
            try:
                os.makedirs(self.cacheDir)
            except OSError:
                if not os.path.isdir(self.cacheDir):  # another plugin call may have created it
                    raise

    def _filename(self, key):
        return os.path.join(self.cacheDir, self._keyHash(key) + self.FILE_EXT)

    @staticmethod
    def _read(filename):
        with io.open(filename, 'rb') as f:
            return pickle.loads(f.read())

    def _age(self, filename):
        """ Seconds since the file was written, None if it is missing """
        try:
            return time.time() - os.path.getmtime(filename)
        except OSError:
            return None

    def get(self, key, cacheTime=-1):
        filename = self._filename(key)
        age = self._age(filename)
        if age is None:
            return None
        if not self._isValid(time.time() - age, cacheTime):
            # expired by the file time: no need to read it
            self.logger.debug('expired: {}', key)
            pyUtils.file_remove(filename)
            return None
        try:
            cachedTime, content = self._read(filename)
        except Exception as e:  # pylint: disable=broad-except
            self.logger.error('read cache error {} in {}', e, filename)
            if self.deleteOnError:
                pyUtils.file_remove(filename)
            return None
        if self._isValid(cachedTime, cacheTime):
            return content
        self.logger.debug('expired: {}', key)
        pyUtils.file_remove(filename)
        return None

    def set(self, key, content):
        filename = self._filename(key)
        # own temp name per write: plugin calls run in the same Kodi process
        tmp = u'{}.{}{}'.format(filename, uuid.uuid4().hex, self.TMP_EXT)
        try:
            now = time.time()
            data = pickle.dumps((now, content), self.PICKLE_PROTOCOL)
            with io.open(tmp, 'wb') as f:
                f.write(data)
            # file time = entry time: expiry is checked without reading the file
            os.utime(tmp, (now, now))
            if not pyUtils.file_rename(tmp, filename):
                raise OSError('rename failed: {}'.format(filename))
        except Exception as e:  # pylint: disable=broad-except
            self.logger.error('write cache error {} for {}', e, self._keyText(key))
            pyUtils.file_remove(tmp)

    def clear(self, key):
        pyUtils.file_remove(self._filename(key))

    def _files(self):
        """ Names in the cache folder (folders too: file_remove skips them) """
        try:
            return os.listdir(self.cacheDir)
        except OSError as e:
            self.logger.error('list cache error {}', e)
            return []

    def clearExpired(self, maxAge):
        """
        Delete entries and temporary files older than maxAge (seconds),
        judged by the file time (the files are not read).
        Returns the number of deleted files.
        """
        removed = 0
        for name in self._files():
            if not name.endswith((self.FILE_EXT, self.TMP_EXT)):
                continue
            filename = os.path.join(self.cacheDir, name)
            age = self._age(filename)
            if age is not None and age >= maxAge and pyUtils.file_remove(filename):
                removed += 1
        return removed

    def clearAll(self):
        for name in self._files():
            pyUtils.file_remove(os.path.join(self.cacheDir, name))


class Store(object):
    """
    Data that should stay (e.g. watched state): files in <profile>/data without expiry.
    Separate from the cache, so clearAll/clearExpired of the cache never touch it.
    Empty contents are stored as well; unreadable files are kept.
    """
    SUBDIR = 'data'

    def __init__(self, subdir=None, baseDir=None):
        """
        Args:
            subdir(str, optional): folder in baseDir. Default 'data'

            baseDir(str, optional): folder that holds subdir. Default: the addon profile
        """
        self._strategy = FileCacheStrategy(subdir or self.SUBDIR, deleteOnError=False, baseDir=baseDir)

    def get(self, key, default=None):
        content = self._strategy.get(key, -1)
        return default if content is None else content

    def set(self, key, content):
        self._strategy.set(key, content)

    def clear(self, key):
        self._strategy.clear(key)


class Cache(object):
    """
    The cache for an addon.

    Args:
        useMemory(bool): window properties instead of files

        cacheTime(int): default lifetime of an entry in seconds (< 0: no expiry)

        subdir(str): folder in baseDir for the file cache

        baseDir(str): folder that holds subdir. Default: the addon profile

        autoCleanup(bool): file cache: delete expired entries when the cache is created,
            at most once per CLEANUP_INTERVAL (needs cacheTime >= 0)

        memoryPrefix(str): memory cache: start of the property names. Default: '<addon id>.cache.'

        memoryWindowId(int): memory cache: window that holds the properties. Default: home window
    """
    CLEANUP_INTERVAL = 24 * 3600
    CLEANUP_MARKER = '.cleanup'  # <folder>.cleanup

    def __init__(self, useMemory=False, cacheTime=6 * 3600, subdir='cache', baseDir=None,
                 autoCleanup=True, memoryPrefix=None, memoryWindowId=None):
        self.cacheTime = int(cacheTime)
        if useMemory:
            self._strategy = MemoryCacheStrategy(memoryPrefix, memoryWindowId)
        else:
            self._strategy = FileCacheStrategy(subdir, baseDir=baseDir)
            if autoCleanup and self.cacheTime >= 0:
                self._cleanupIfDue()

    def _cleanupIfDue(self):
        """ Delete the expired files once per CLEANUP_INTERVAL (the time of a marker file) """
        marker = self._strategy.cacheDir.rstrip('/\\') + self.CLEANUP_MARKER  # next to the folder, not in it
        try:
            if time.time() - os.path.getmtime(marker) < self.CLEANUP_INTERVAL:
                return
        except OSError:
            pass
        self._strategy.clearExpired(self.cacheTime)
        try:
            with io.open(marker, 'wb'):
                pass
            os.utime(marker, None)
        except (IOError, OSError):
            pass

    @staticmethod
    def _isEmpty(content):
        if content is None:
            return True
        try:
            return len(content) == 0
        except TypeError:
            return False

    def get(self, key, cacheTime=None):
        """ The entry or None; cacheTime overrides the default lifetime """
        return self._strategy.get(key, self.cacheTime if cacheTime is None else cacheTime)

    def set(self, key, content):
        """ Store the content; None and empty texts, lists or dicts are not stored """
        if self._isEmpty(content):
            return
        self._strategy.set(key, content)

    def clear(self, key):
        self._strategy.clear(key)

    def clearExpired(self):
        """ Delete expired entries of the file cache; returns the number (memory cache: 0) """
        if isinstance(self._strategy, FileCacheStrategy) and self.cacheTime >= 0:
            return self._strategy.clearExpired(self.cacheTime)
        return 0

    def clearAll(self):
        self._strategy.clearAll()
