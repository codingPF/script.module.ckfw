# -*- coding: utf-8 -*-
"""
Download a url (gzip and deflate are decompressed)

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import time
import zlib
from contextlib import closing

# HTTPError and URLError are imported by the addons from here (no Python 2 switch there)
try:
    from urllib.request import urlopen, Request
    from urllib.error import HTTPError, URLError  # noqa: F401  pylint: disable=unused-import
except ImportError:  # Python 2
    from urllib2 import urlopen, Request, HTTPError, URLError  # noqa: F401

from . import utils as pyUtils


class CachedHttpError(Exception):
    """ A url that failed with a 4xx http error before (Loader with pCacheHttpError) """


class WebResource(object):
    """
    Download url

    to (de-)compress deflate format, use wbits = -zlib.MAX_WBITS
    to (de-)compress zlib format, use wbits = zlib.MAX_WBITS
    to (de-)compress gzip format, use wbits = zlib.MAX_WBITS | 16
    """

    DEFAULT_HEADER = {
        'Accept-Encoding': 'gzip, deflate',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:98.0) Gecko/20100101 Firefox/98.0'
    }

    def __init__(self, pAddon, pUrl, pHeader=None, pAbortHook=None, pProgressListener=None, pChunkSize=65536, pTimeout=10, pLogger=None):
        """
        Args:
            pAddon(Kodi, optional): the addon. Needed only if pLogger, pAbortHook or
                pProgressListener are missing

            pUrl(str): the url

            pHeader(dict, optional): request headers, added to (or replacing) DEFAULT_HEADER

            pAbortHook(function, optional): returns True to stop the download.
                Default: Kodi's abortRequested

            pProgressListener(function, optional): called with (bytes received, total bytes);
                total is 0 without Content-Length. Default: updateProgress of the addon's progress dialog

            pChunkSize(int, optional): bytes per read

            pTimeout(int, optional): connection timeout in seconds

            pLogger(Logger, optional): Default: logger of the addon with topic 'WebResource'
        """
        self.addon = pAddon
        self.logger = pLogger if pLogger is not None else pAddon.createLogger('WebResource')
        self.abortHook = pAbortHook if pAbortHook is not None else pAddon.getAbortHook()
        self.progressListener = pProgressListener if pProgressListener is not None \
            else pAddon.getProgressDialog().updateProgress
        #
        self.connectionTimeout = pTimeout
        self.chunkSize = pChunkSize
        self.header = dict(self.DEFAULT_HEADER)
        if pHeader:
            self.header.update(pHeader)
        #
        self.url = pUrl
        #
        self.startTime = 0

    def retrieveAsString(self):
        """
        Downloads the url.

        Returns:
            bytes: the (decompressed) content

        Raises:
            Exception: on abort (abortHook), HTTPError/URLError on network errors
        """
        self.startTime = time.time()
        request = Request(self.url)
        self.logger.debug('url {}', self.url)
        #
        for kkey, vvalue in list(self.header.items()):
            request.add_header(kkey, vvalue)
        self.logger.debug('header {}', self.header)
        #
        rsArrayBuffer = []
        received = 0
        #
        with closing(urlopen(request, timeout=self.connectionTimeout)) as response:
            #
            content_encoding = (response.info().get('Content-Encoding') or '').strip().lower()
            self.logger.debug('content_encoding {}', content_encoding)
            #
            content_length = pyUtils.content_length(response)
            self.logger.debug('content_length {}', content_length)
            #
            decomp = None
            if content_encoding in ('gzip', 'x-gzip'):
                decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
            # deflate: the first 2 bytes decide between zlib header and raw deflate
            pending = b'' if content_encoding == 'deflate' else None
            #
            for buffer in pyUtils.read_chunks(response, self.chunkSize, self._aborted):
                received += len(buffer)
                if pending is not None:
                    pending += buffer
                    if len(pending) < 2:
                        continue
                    decomp = self._deflateDecompressor(pending)
                    buffer, pending = pending, None
                rsArrayBuffer.append(decomp.decompress(buffer) if decomp else buffer)
                self.progressListener(received, content_length)
            #
            if pending:
                decomp = self._deflateDecompressor(pending)
                rsArrayBuffer.append(decomp.decompress(pending))
            if decomp:
                rsArrayBuffer.append(decomp.flush())
            #
            outputString = b''.join(rsArrayBuffer)
            #
        self.logger.debug('retrieveAsString {} byte(s) ({} received) in {} sec for {}', len(outputString), received, round(time.time() - self.startTime, 4), self.url)
        return outputString

    def retrieveAsText(self, pEncoding='utf-8'):
        """ Downloads the url as text (see retrieveAsString) """
        return self.retrieveAsString().decode(pEncoding)

    def retrieveAsJson(self):
        """
        Downloads the url as json, objects in the order of the text (utils.json_loads)

        Raises:
            ValueError: no json; see retrieveAsString
        """
        return pyUtils.json_loads(self.retrieveAsString())

    def _aborted(self):
        """ abortHook for the chunk reader: logs the abort """
        if self.abortHook():
            self.logger.info('aborted for {}', self.url)
            return True
        return False

    @staticmethod
    def _deflateDecompressor(head):
        """ 'deflate' is sent with zlib header (RFC 1950) or raw (RFC 1951): decide by the first 2 bytes """
        zlib_header = len(head) > 1 and (ord(head[0:1]) * 256 + ord(head[1:2])) % 31 == 0 \
            and ord(head[0:1]) & 0x0F == 8
        return zlib.decompressobj(zlib.MAX_WBITS if zlib_header else -zlib.MAX_WBITS)


class Loader(object):
    """
    Downloads urls as text or json (utf-8), optional with a cache (ckfw.cache.Cache).
    A cache entry is {'data': text} or {'httpError': code}; anything else counts as missing.
    Errors are not cached, except 4xx http errors on request (pCacheHttpError).
    """

    def __init__(self, pAddon, pCache=None, pAge=None, pProgressListener=None, pLogger=None):
        """
        Args:
            pAddon(Kodi): the addon (logger, abort hook, progress dialog of WebResource)

            pCache(Cache, optional): the cache, None: load always and keep nothing

            pAge(int, optional): default maximum age of a cached answer in seconds.
                Default: the cache time of pCache

            pProgressListener(function, optional): see WebResource

            pLogger(Logger, optional): Default: logger of the addon with topic 'Loader'
        """
        self.addon = pAddon
        self.cache = pCache
        self.age = pAge if pAge is not None else (pCache.cacheTime if pCache is not None else 0)
        self.progressListener = pProgressListener
        self.logger = pLogger if pLogger is not None else pAddon.createLogger('Loader')

    def loadText(self, pUrl, pHeader=None, pAge=None, pStore=True, pCacheHttpError=False):
        """
        The content of an url as text, from the cache if it is younger than pAge seconds

        Args:
            pUrl(str): the url

            pHeader(dict, optional): http headers (added to WebResource.DEFAULT_HEADER)

            pAge(int, optional): maximum age of a cached answer; 0 loads always. Default: the age of the loader

            pStore(bool, optional): keep the answer in the cache. Default True

            pCacheHttpError(bool, optional): remember a 4xx http error (CachedHttpError instead of a new request)

        Raises:
            CachedHttpError: the url failed before (pCacheHttpError)

            HTTPError, URLError: network errors; Exception: abort
        """
        age = self.age if pAge is None else pAge
        if self.cache is not None and age > 0:
            cached = self.cache.get(pUrl, age)
            if isinstance(cached, dict) and 'httpError' in cached:
                raise CachedHttpError('HTTP Error {} (cached) for {}'.format(cached['httpError'], pUrl))
            if isinstance(cached, dict) and 'data' in cached:
                self.logger.debug('from cache {}', pUrl)
                return cached['data']
        try:
            text = WebResource(self.addon, pUrl, pHeader, pProgressListener=self.progressListener).retrieveAsText()
        except HTTPError as err:
            if pCacheHttpError and self.cache is not None and 400 <= err.code < 500:
                self.cache.set(pUrl, {'httpError': err.code})
            raise
        if self.cache is not None and pStore:
            self.cache.set(pUrl, {'data': text})
        return text

    def loadJson(self, pUrl, pHeader=None, pAge=None, pStore=True, pCacheHttpError=False):
        """
        The content of an url as json (utils.json_loads); arguments as loadText

        Raises:
            ValueError: no json; see loadText
        """
        return pyUtils.json_loads(self.loadText(pUrl, pHeader, pAge, pStore, pCacheHttpError))
