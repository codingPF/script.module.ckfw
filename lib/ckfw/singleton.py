# -*- coding: utf-8 -*-
"""
Singleton base class: one instance per class, __init__ runs only once.

    class Kodi(Singleton):
        ...
    Kodi() is Kodi()    # True

Every subclass has its own instance. Creation is thread safe.
Runs on Python 2.7 (Kodi 18) and Python 3 (Kodi 19+).
SPDX-License-Identifier: MIT
"""
import threading


class _Singleton(type):
    """ A metaclass that creates a Singleton base class when called. """
    _instances = {}
    # RLock: the __init__ of a singleton may create another singleton
    # (a plain Lock would deadlock there)
    _lock = threading.RLock()

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            with cls._lock:
                if cls not in cls._instances:
                    cls._instances[cls] = super(_Singleton, cls).__call__(*args, **kwargs)
        elif args or kwargs:
            _warnIgnoredArguments(cls)
        return cls._instances[cls]


_warned = set()


def _warnIgnoredArguments(cls):
    """ Arguments of a second call are not used: say so in the log, once per class (never raises) """
    if cls in _warned:
        return
    _warned.add(cls)
    try:
        from .logger import getLogger  # lazy: the logger needs the Kodi modules
        getLogger('Singleton').warning('{} exists already, the arguments of this call are ignored', cls.__name__)
    except Exception:  # pylint: disable=broad-except
        pass


# Python 2 and 3 compatible way to use a metaclass
class Singleton(_Singleton('SingletonMeta', (object,), {})):

    @staticmethod
    def clear_instances(cls=None):
        """
        Forget the instance of a class (or of all classes without argument).
        The next call creates a new instance. Meant for tests.
        """
        with _Singleton._lock:
            if cls is None:
                _Singleton._instances.clear()
                _warned.clear()
            else:
                _Singleton._instances.pop(cls, None)
                _warned.discard(cls)


# module level name kept for existing code
clear_instances = Singleton.clear_instances
