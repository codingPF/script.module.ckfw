# -*- coding: utf-8 -*-
"""
The local SQlite database module

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
The database is a cache: journal and sync are off for speed, reset() deletes the file.
SPDX-License-Identifier: MIT
"""
import os
import threading
import time
import sqlite3
from . import utils as pyUtils
from .logger import getLogger


class SqliteDB(object):
    """
    The local SQlite database class
    """

    @staticmethod
    def _params(aParams):
        """ Python 2: utf-8 bytes as text, sqlite3 refuses 8-bit bytestrings """
        if not pyUtils.PY2 or aParams is None:
            return aParams
        if isinstance(aParams, dict):
            return dict((k, pyUtils.py2_decode(v) if isinstance(v, str) else v) for k, v in aParams.items())
        return [pyUtils.py2_decode(v) if isinstance(v, str) else v for v in aParams]

    def _run(self, aStmt, aParams, fetch, many=False):
        """
        Runs one statement with its own cursor; returns the rows (fetch) or the rowcount.
        many: aParams is a list of parameter sets, the statement runs for each.
        """
        with self._lock:
            cursor = self.getConnection().cursor()
            try:
                if many:
                    cursor.executemany(aStmt, [self._params(p) for p in aParams])
                elif aParams is None:
                    cursor.execute(aStmt)
                else:
                    cursor.execute(aStmt, self._params(aParams))
                return cursor.fetchall() if fetch else cursor.rowcount
            finally:
                cursor.close()

    def __init__(self, pAddon, databaseFilename, pTimeout=60, pFastMode=True, pLogger=None):
        """
        One connection, shared by all threads (calls are serialized by a lock).

        Args:
            pAddon(Kodi): the addon (for the logger only, may be None)

            databaseFilename(str): full pathname of the database file (created on first use)

            pTimeout(int, optional): seconds to wait for a locked database. Default 60

            pFastMode(bool, optional): journal and sync off (faster, a crash while writing
                can damage the file; fine for a cache). Default True

            pLogger(Logger, optional): Default: logger of the addon with topic 'SqliteDB'
        """
        self.addon = pAddon
        self._lock = threading.RLock()
        if pLogger is not None:
            self.logger = pLogger
        elif pAddon is not None:
            self.logger = pAddon.createLogger('SqliteDB')
        else:
            self.logger = getLogger('SqliteDB')
        self.databaseFilename = databaseFilename
        self.timeout = pTimeout
        self.fastMode = pFastMode
        self.logger.debug('DB File {}', self.databaseFilename)
        self.conn = None

    def reset(self):
        """
        Closes the connection and deletes the database file

        Returns:
            bool: True if the file is gone (deleted or not there), False if it could not be deleted (logged)
        """
        try:
            self.exit()
        except Exception as err:
            self.logger.error('DB Reset close {}', err)
        pyUtils.file_remove(self.databaseFilename)
        self.conn = None
        rt = not os.path.exists(self.databaseFilename)
        if rt:
            self.logger.debug('DB Reset {}', self.databaseFilename)
        else:
            self.logger.error('DB Reset: file not deleted {}', self.databaseFilename)
        return rt

    def getConnection(self):
        """ The open connection, opened on first use """
        with self._lock:
            if self.conn is None:
                self.conn = self._connect()
        return self.conn

    def _connect(self):
        """ Opens the connection (shared by all threads, calls are serialized by the lock) """
        conn = sqlite3.connect(self.databaseFilename, timeout=self.timeout, check_same_thread=False)
        if self.fastMode:
            conn.execute('pragma synchronous=off')
            conn.execute('pragma journal_mode=off')
        conn.execute('pragma page_size=65536')
        conn.execute('pragma encoding="UTF-8"')
        return conn

    def exit(self):
        """ Commits and closes the connection (closed also if the commit fails) """
        with self._lock:
            if self.conn is not None:
                conn = self.conn
                self.conn = None
                try:
                    conn.commit()
                finally:
                    conn.close()

    def execute(self, aStmt, aParams=None):
        """
        Executes a single sql statement and returns the result set (no commit, see exit)

        Args:
            aStmt(str): sql with ? or :name placeholders

            aParams(list|tuple|dict, optional): values for the placeholders

        Returns:
            list of tuples
        """
        start = time.time()
        self.logger.debug('query: {} params {}', aStmt, aParams)
        rs = self._run(aStmt, aParams, True)
        self.logger.debug('execute: {} rows in {} sec', len(rs), round(time.time() - start, 4))
        return rs

    def executeUpdate(self, aStmt, aParams=None, commit=True):
        """
        Executes a single update statement and commits

        Args:
            aStmt(str): sql with ? or :name placeholders

            aParams(list|tuple|dict, optional): values for the placeholders

            commit(bool, optional): commit at once. False: many updates in one
                transaction, committed by commit() or exit()

        Returns:
            int: number of rows changed
        """
        rs = self._run(aStmt, aParams, False)
        self.logger.debug('rowcount executeUpdate {}', rs)
        if commit:
            self.commit()
        return rs

    def executeMany(self, aStmt, aParamsList, commit=True):
        """
        Executes an update statement for each entry of aParamsList in one go

        Args:
            aStmt(str): sql with ? or :name placeholders

            aParamsList(list): one list, tuple or dict of values per execution

            commit(bool, optional): commit at once (default)

        Returns:
            int: number of rows changed
        """
        rs = self._run(aStmt, aParamsList, False, many=True)
        self.logger.debug('rowcount executeMany {}', rs)
        if commit:
            self.commit()
        return rs

    def commit(self):
        """ Commits the open transaction (nothing without connection) """
        with self._lock:
            if self.conn is not None:
                self.conn.commit()
