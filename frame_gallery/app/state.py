"""What the gallery remembers, persisted in /data.

Four pieces of memory, all in ``/data/gallery-state.json``:

  * **recent** - the last N artwork keys (``source:id``); the picker skips
    anything still in the window, which is what stops the repeats the old
    art-changer was full of.
  * **hidden** - pieces you told the gallery never to show again. A curated
    public-domain collection still contains work you don't want on your living
    room wall for the next month, and the alternative was editing keyword
    filters until it went away. One button, gone for good.
  * **favorites** - the opposite: pieces you want to see again. Stored whole, so
    the "favorites" collection works without asking the source for them.
  * **settings** - the schedule as last set from Home Assistant, each with the app
    option it replaced (see `setting`).

The scheduler adds to ``recent`` while the panel and HA hide pieces from their
own threads, so every change and save happens under one lock.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import asdict, fields

from sources.base import Artwork

log = logging.getLogger("frame-gallery.state")

STATE_PATH = "/data/gallery-state.json"


def _list(data: dict, key: str) -> list:
    """`key` from a state file that may be damaged: a list, or nothing."""
    value = data.get(key)
    return value if isinstance(value, list) else []


def _artwork(raw) -> Artwork | None:
    """An Artwork from its saved form, or None if it isn't one."""
    if not isinstance(raw, dict) or not all(raw.get(k) for k in ("source", "id", "image_url")):
        return None
    known = {f.name for f in fields(Artwork)}
    try:
        return Artwork(**{k: v for k, v in raw.items() if k in known})
    except TypeError:
        return None


class History:
    def __init__(self, cap: int) -> None:
        self.cap = max(0, cap)
        self._lock = threading.Lock()
        data = self._load()
        self.recent: list = [str(k) for k in _list(data, "recent")]
        self.hidden: set[str] = {str(k) for k in _list(data, "hidden") if k}
        self.favorites: dict[str, Artwork] = {}      # in the order they were added
        for raw in _list(data, "favorites"):
            art = _artwork(raw)
            if art:
                self.favorites[art.key] = art
        saved = data.get("settings")
        self._settings: dict = saved if isinstance(saved, dict) else {}

    # -- persistence -------------------------------------------------------

    def _load(self) -> dict:
        if os.path.exists(STATE_PATH):
            try:
                with open(STATE_PATH, encoding="utf-8") as fh:
                    data = json.load(fh)
                return data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                pass
        return {}

    def _save(self) -> None:
        """Write everything atomically. Callers hold the lock."""
        tmp = STATE_PATH + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"recent": self.recent, "hidden": sorted(self.hidden),
                           "favorites": [asdict(a) for a in self.favorites.values()],
                           "settings": self._settings}, fh)
            os.replace(tmp, STATE_PATH)
        except OSError as exc:
            log.warning("could not persist history: %s", exc)

    # -- the no-repeat window ---------------------------------------------

    def seen(self, key: str) -> bool:
        return self.cap > 0 and key in self.recent

    def oldest_first(self, arts: list) -> list:
        """`arts` ordered by when each was last shown, longest ago first
        (anything never shown, or long forgotten, leads)."""
        with self._lock:
            rank = {k: i for i, k in enumerate(self.recent)}
        return sorted(arts, key=lambda a: rank.get(a.key, -1))

    def add(self, key: str) -> None:
        if self.cap <= 0:
            return
        with self._lock:
            if key in self.recent:
                self.recent.remove(key)
            self.recent.append(key)
            if len(self.recent) > self.cap:
                self.recent = self.recent[-self.cap:]
            self._save()

    # -- the hidden list ---------------------------------------------------

    def is_hidden(self, key: str) -> bool:
        return bool(key) and key in self.hidden

    def hide(self, key: str) -> bool:
        """Never show this piece again (so it is no favorite either). False if it
        was already hidden."""
        if not key:
            return False
        with self._lock:
            if key in self.hidden:
                return False
            self.hidden.add(key)
            self.favorites.pop(key, None)
            self._save()
        return True

    def unhide_all(self) -> int:
        """Forget every hidden piece. Returns how many came back."""
        with self._lock:
            count = len(self.hidden)
            if count:
                self.hidden.clear()
                self._save()
        return count

    # -- favorites ----------------------------------------------------------

    def is_favorite(self, key: str) -> bool:
        return bool(key) and key in self.favorites

    def set_favorite(self, art: Artwork, on: bool) -> bool:
        """Add `art` to the favorites or take it out. False if nothing changed."""
        with self._lock:
            if on == (art.key in self.favorites):
                return False
            if on:
                self.favorites[art.key] = art
                self.hidden.discard(art.key)
            else:
                del self.favorites[art.key]
            self._save()
        return True

    def favorite_arts(self) -> list[Artwork]:
        with self._lock:
            return list(self.favorites.values())

    # -- settings changed from Home Assistant -------------------------------

    def setting(self, name: str, option):
        """What `name` is set to: the value from Home Assistant, unless the app's
        own option has been changed since. Whichever was changed last wins, so
        an outdated value is dropped for good."""
        with self._lock:
            saved = self._settings.get(name)
            if isinstance(saved, dict) and "value" in saved and saved.get("option") == option:
                return saved["value"]
            if self._settings.pop(name, None) is not None:
                self._save()
        return option

    def set_setting(self, name: str, value, option) -> None:
        with self._lock:
            self._settings[name] = {"value": value, "option": option}
            self._save()
