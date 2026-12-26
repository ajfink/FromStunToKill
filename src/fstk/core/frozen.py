"""Every part of the app comes from the version that started (Legion 2026-12-22: the app's folder was updated while a
window ran; opening Remove episode loaded the new ``remove.py`` beside the old ``colours.py`` and failed with an
ImportError).

Parts load when they are first needed. ``freeze`` reads all of the app's Python files into memory soon after the start,
and parts loaded later come from there, not from the folder. It installs nothing when the files changed since the start
or cannot all be read: loading then works as before.
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import logging
import sys
from pathlib import Path

LOG = logging.getLogger("fstk.frozen")


class _Loader(importlib.machinery.SourceFileLoader):
    def __init__(self, name: str, path: str, source: bytes):
        super().__init__(name, path)
        self._source = source

    def get_code(self, fullname: str):
        return compile(self._source, self.path, "exec", dont_inherit=True)


class Frozen(importlib.abc.MetaPathFinder):
    def __init__(self, sources: dict[str, tuple[Path, bytes]]):
        self.sources = sources

    def find_spec(self, fullname, path=None, target=None):
        found = self.sources.get(fullname)
        if found is None:
            return None
        file, source = found
        return importlib.util.spec_from_file_location(
            fullname, file, loader=_Loader(fullname, str(file), source),
            submodule_search_locations=[str(file.parent)] if file.name == "__init__.py" else None)


def read(package: Path) -> dict[str, tuple[Path, bytes]]:
    """{module name: (file, its bytes)} of a package folder."""
    out = {}
    for file in sorted(package.rglob("*.py")):
        parts = (package.name, *file.relative_to(package).with_suffix("").parts)
        out[".".join(parts[:-1] if parts[-1] == "__init__" else parts)] = (file, file.read_bytes())
    return out


def freeze(package: Path, stamp_at_start, stamp) -> Frozen | None:
    """Serve ``package`` from memory from now on. ``stamp()`` is compared with the start's before and after reading."""
    try:
        if stamp() != stamp_at_start:
            return None
        sources = read(package)
        if stamp() != stamp_at_start:
            return None
    except OSError as exc:
        LOG.info("the app's files could not all be read (%s): parts load from the folder", exc)
        return None
    finder = Frozen(sources)
    sys.meta_path.insert(0, finder)
    LOG.debug("%d parts of the app are kept in memory (%.1f MB)", len(sources),
              sum(len(s) for _, s in sources.values()) / 1e6)
    return finder


def load_ahead(finder: Frozen | None, first: tuple[str, ...] = (), skip: tuple[str, ...] = ()) -> int:
    """Load every part of the app now, on the thread this is called on, instead of when it is first clicked: PySide looks
    into the source file of each part as it loads, and with the app's folder on a busy network share the first click on
    Settings took 46 s (Legion 2026-12-25). ``first``: parts to begin with. How many were loaded.

    PySide looks when an ``import`` statement names a part for the first time, not when ``importlib`` loads it: with
    ``import_module`` the first click still read the file (Legion 2026-12-26, "Find or add episode"). So each is named here
    the way a statement does, also those that are loaded already."""
    names = [n for n in first if finder is not None and n in finder.sources]
    names += [n for n in sorted(finder.sources if finder is not None else ()) if n not in names]
    count = 0
    for name in names:
        if name.endswith("__main__") or name.startswith(skip or ("\0",)):
            continue
        new = name not in sys.modules
        try:
            __import__(name, fromlist=("__name__",))
            count += new
        except Exception as exc:                 # it is loaded, and any problem shown, when it is needed
            LOG.debug("%s was not loaded ahead: %r", name, exc)
    LOG.debug("%d parts of the app were loaded ahead", count)
    return count
