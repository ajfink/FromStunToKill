"""Which pressing of a disc a capture is of: English, or another language (named) (ADR 0027).

A LaserDisc made for another country is a different disc: DS9 S02E02's Japanese one runs 1,000 frames shorter than
the US one, and the same picture is 958 frames later on the US disc near the start and 876 near the end (measured
2026-12-23), so no single offset lines the two up and Orc cannot combine them. An episode therefore uses the captures
of one pressing. English unless the person picks another; when there is no English one, the one with most captures.

The language is read from the file name, where the uploader marks it before the capture's own label
(``DS9-S02E02-The Circle-JP-P1``). A name that says nothing is taken as English. The person can correct any capture:
``mode.pressing_marks`` ({file name without its ending: code}) wins over the name.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

FIELD, MARKS = "mode.pressing", "mode.pressing_marks"
ENGLISH = "en"
#: beside the reports: the person's choice, which "List the captures" compares with the captures it recorded
CHOICE_FILE = "pressing-choice.json"
#: beside the reports: every capture the Archive item holds, also those that were not downloaded
ITEM_FILE = "archive-captures.json"

LANGUAGES = {"en": "English", "ja": "Japanese", "de": "German", "fr": "French", "it": "Italian", "es": "Spanish",
             "nl": "Dutch", "sv": "Swedish", "ko": "Korean", "zh": "Chinese", "pt": "Portuguese", "other": "Other"}
_TOKENS = {"en": "US USA UK GB EN ENG ENGLISH", "ja": "JP JPN JAP JA JAPAN JAPANESE", "de": "DE GER DEU GERMAN GERMANY",
           "fr": "FR FRA FRE FRENCH FRANCE", "it": "IT ITA ITALIAN ITALY", "es": "ES ESP SPA SPANISH SPAIN",
           "nl": "NL NLD DUTCH", "sv": "SE SWE SWEDISH", "ko": "KR KOR KOREAN KOREA", "zh": "CN CHN TW HK CHINESE",
           "pt": "PT POR BR PORTUGUESE"}
_CODE_OF = {token: code for code, tokens in _TOKENS.items() for token in tokens.split()}
_SUFFIXES = (".tbc.json", ".tbc", ".efm.7z", ".efm", ".pcm", ".wav", ".flac", ".log")
#: "-JP-P1", "-L3-BAD", "-P1B": the marker, the capture's own label, and the uploader's warning. The marker needs a
#: dash before it, so a film called "IT" (``IT-L1``) is not an Italian disc.
_TAIL = re.compile(r"(?:-(?P<mark>" + "|".join(sorted(_CODE_OF, key=len, reverse=True))
                   + r"))?-(?P<label>[A-Za-z]{1,3}\d+[A-Za-z]?)(?P<bad>-(?i:bad))?$")


def name_of(code: str) -> str:
    return LANGUAGES.get(code, code)


def stem(name: str) -> str:
    """The capture's file name without its folder and ending: one capture's TBC, sidecar and EFM share it."""
    base = PurePosixPath(str(name).replace("\\", "/")).name
    for suffix in _SUFFIXES:
        if base.casefold().endswith(suffix):
            return base[: -len(suffix)]
    return base


def label_of(name: str) -> str | None:
    """``…-The Circle-JP-P1.tbc`` → ``JP-P1``; ``…-L3-BAD.efm`` → ``L3-BAD``; None when it ends in no such label."""
    m = _TAIL.search(stem(name))
    if m is None:
        return None
    return (f"{m['mark']}-" if m["mark"] else "") + m["label"] + (m["bad"] or "")


def marked_bad(name: str) -> bool:
    """The uploader wrote BAD after the capture's label."""
    m = _TAIL.search(stem(name))
    return bool(m and m["bad"])


def named_language(name: str) -> str | None:
    """The language the file name states, or None when it states none."""
    m = _TAIL.search(stem(name))
    return _CODE_OF[m["mark"]] if m and m["mark"] else None


def strip_marker(title: str) -> str:
    """A title read from a file name, without the pressing marker left at its end (``The Homecoming-JP``)."""
    head, dash, tail = title.rpartition("-")
    return head if dash and tail in _CODE_OF else title


def language_of(name: str, marks: Mapping[str, str] | None = None) -> str:
    said = {k.casefold(): v for k, v in (marks or {}).items()}.get(stem(name).casefold())
    return said or named_language(name) or ENGLISH


def groups(names: Iterable[str], marks: Mapping[str, str] | None = None) -> dict[str, list[str]]:
    """The captures by language, English first, then the most captures."""
    found: dict[str, list[str]] = {}
    for n in names:
        found.setdefault(language_of(n, marks), []).append(n)
    return dict(sorted(found.items(), key=lambda kv: (kv[0] != ENGLISH, -len(kv[1]), kv[0])))


def in_use(names: Iterable[str], chosen: str | None = None, marks: Mapping[str, str] | None = None) -> str:
    """The language to use out of these captures: the person's choice when there is a capture of it, else the first
    of ``groups``."""
    found = groups(names, marks)
    return chosen if chosen in found else next(iter(found), ENGLISH)


def choice(manifest) -> tuple[str | None, dict[str, str]]:
    """(the language the person picked or None, their corrections)."""
    return manifest.get(FIELD), dict(manifest.get(MARKS) or {})


def counts_text(names: Iterable[str], marks: Mapping[str, str] | None = None) -> str:
    """"English (6), Japanese (5)"."""
    return ", ".join(f"{name_of(code)} ({len(rows)})" for code, rows in groups(names, marks).items())


def outdated(report: Path) -> str | None:
    """Why a recorded capture inventory no longer fits (None: it does). With a choice made: a capture of another
    pressing is in it. Without one: it mixes pressings and nothing was combined from it yet (a stack that worked is
    never put out of date by this rule)."""
    from fstk.core.errors import FstkError
    from fstk.core.fsio import read_json

    try:
        doc: dict[str, Any] = read_json(report)
        used = [c["files"]["tbc"]["name"] for c in doc.get("captures") or []]
    except (OSError, ValueError, KeyError, TypeError, FstkError):
        return None
    picked: dict[str, Any] = {}
    path = Path(report).parent / CHOICE_FILE
    if path.is_file():
        try:
            picked = read_json(path)
        except (OSError, ValueError, FstkError):
            picked = {}
    here = groups(used, picked.get("marks"))
    if picked.get("language"):
        want = picked["language"]
        return f"the episode now uses the {name_of(want)} pressing" if set(here) - {want} else None
    if len(here) > 1 and not (Path(report).parent / "stack-reference.json").is_file():
        return (f"it lists captures of different pressings ({counts_text(used, picked.get('marks'))}), which cannot "
                "be combined")
    return None
