"""A module used only on particular paths. Import it on first attribute access."""
from importlib import import_module


class Module:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, key):
        return getattr(import_module(self._name), key)
