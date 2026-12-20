# -*- coding: utf-8 -*-
"""
The local SQlite database module

Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
The database is a cache: journal and sync are off for speed, reset() deletes the file.
SPDX-License-Identifier: MIT
"""
import time
import sqlite3
from . import utils as pyUtils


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

    def _run(self, aStmt, aParams, fetch):
        """ Runs one statement with its own cursor; returns the rows (fetch) or the rowcount """
        cursor = self.getConnection().cursor()
        try:
            if aParams is None:
                cursor.execute(aStmt)
            else:
                cursor.execute(aStmt, self._params(aParams))
            return cursor.fetchall() if fetch else cursor.rowcount
        finally:
            cursor.close()

    def __init__(self, pAddon, databaseFilename):
        """
        Args:
            pAddon(Kodi): the addon

            databaseFilename(str): full pathname of the database file (created on first use)
        """
        self.addon = pAddon
        self.logger = self.addon.createLogger('SqliteDB')
        self.databaseFilename = databaseFilename
        self.logger.debug('DB File {}', self.databaseFilename)
        self.conn = None

    def reset(self):
        """ Closes the connection and deletes the database file """
        try:
            self.exit()
        except Exception as err:
            self.logger.error('DB Reset close {}', err)
        rt = pyUtils.file_remove(self.databaseFilename)
        self.conn = None
        self.logger.debug('DB Reset {}', rt)

    def getConnection(self):
        """ The open connection, opened on first use """
        if self.conn is None:
            self.conn = sqlite3.connect(self.databaseFilename, timeout=60)
            self.conn.execute('pragma synchronous=off')
            self.conn.execute('pragma journal_mode=off')
            self.conn.execute('pragma page_size=65536')
            self.conn.execute('pragma encoding="UTF-8"')
        return self.conn

    def exit(self):
        """ Commits and closes the connection (closed also if the commit fails) """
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
        cursor = self.getConnection().cursor()
        try:
            cursor.executemany(aStmt, [self._params(p) for p in aParamsList])
            rs = cursor.rowcount
        finally:
            cursor.close()
        self.logger.debug('rowcount executeMany {}', rs)
        if commit:
            self.commit()
        return rs

    def commit(self):
        """ Commits the open transaction (nothing without connection) """
        if self.conn is not None:
            self.conn.commit()
