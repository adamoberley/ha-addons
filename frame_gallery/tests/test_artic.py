"""The Art Institute source only asks for image widths the museum serves.

Its IIIF server answers 403 to any other width, and keeps the two largest for
public-domain works (https://api.artic.edu/docs/#image-sizes). The fake museum
below applies the same rule. No network is touched.

Run from the repo root: ``python -m pytest frame_gallery/tests``
"""

from __future__ import annotations

import io
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import gallery
import net
import options as options_mod
import state as state_mod
from sources.artic import ArticSource
from sources.base import Artwork
from sources.favorites import FavoritesSource

IIIF = "https://www.artic.edu/iiif/2"
ANY_WORK = {112, 200, 400, 600, 800, 843}
PUBLIC_DOMAIN = ANY_WORK | {1200, 1686}
MISSING = object()


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (90, 120, 150)).save(buf, "JPEG")
    return buf.getvalue()


class Museum:
    """The API and the image server, as net.get sees them (None = refused)."""

    def __init__(self) -> None:
        self.works: list[dict] = []
        self.images: list[str] = []          # every image address asked for

    def add(self, n: int, public_domain=MISSING) -> None:
        work = {"id": n, "title": f"Work {n}", "image_id": f"img-{n}"}
        if public_domain is not MISSING:
            work["is_public_domain"] = public_domain
        self.works.append(work)

    def get(self, url, **kw):
        if "/iiif/" not in url:
            body = {"data": self.works, "pagination": {"total_pages": 1},
                    "config": {"iiif_url": IIIF}}
            return SimpleNamespace(json=lambda: body)
        self.images.append(url)
        image_id, width = re.fullmatch(
            re.escape(IIIF) + r"/([^/]+)/full/(\d+),/0/default\.jpg", url).groups()
        free = any(w["image_id"] == image_id and w.get("is_public_domain") is True
                   for w in self.works)
        allowed = PUBLIC_DOMAIN if free else ANY_WORK
        return SimpleNamespace(content=jpeg()) if int(width) in allowed else None


@pytest.fixture
def museum(monkeypatch, tmp_path):
    fake = Museum()
    monkeypatch.setattr(net, "get", fake.get)
    monkeypatch.setattr(state_mod, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(gallery, "_broken", set())
    return fake


def options(monkeypatch, **raw):
    monkeypatch.setattr(options_mod, "_load_raw", lambda: {"source": "artic", **raw})
    return options_mod.load()


def saved(n: int, width: int = 1920, **kw) -> Artwork:
    """A favorite as an earlier version stored it."""
    fields = {"source": "artic", "id": str(n), "title": f"Work {n}", "artist": "A",
              "image_url": f"{IIIF}/img-{n}/full/{width},/0/default.jpg", **kw}
    return Artwork(**fields)


@pytest.mark.parametrize("resolution", ["3840x2160", "1920x1080"])
@pytest.mark.parametrize(("public_domain", "width"),
                         [(True, 1686), (False, 843), (None, 843), (MISSING, 843)])
def test_a_work_downloads_at_a_width_the_museum_serves(
        museum, monkeypatch, resolution, public_domain, width):
    museum.add(1, public_domain)
    opts = options(monkeypatch, resolution=resolution, public_domain_only=False)
    art, data = gallery.pick(opts, state_mod.History(10), ArticSource())
    assert art is not None and data
    assert museum.images == [f"{IIIF}/img-1/full/{width},/0/default.jpg"]


@pytest.mark.parametrize(("public_domain", "width"), [(True, 1686), (False, 843)])
def test_a_favorite_saved_with_a_refused_width_still_downloads(
        museum, monkeypatch, public_domain, width):
    museum.add(1, public_domain)
    Path(state_mod.STATE_PATH).write_text(
        json.dumps({"favorites": [asdict(saved(1, public_domain=public_domain))]}))
    history = state_mod.History(10)
    opts = options(monkeypatch, public_domain_only=False)
    art, data = gallery.pick(opts, history, FavoritesSource(history))
    assert art is not None and data
    assert museum.images == [f"{IIIF}/img-1/full/{width},/0/default.jpg"]
    assert art.key == "artic:1" and history.is_favorite(art.key)


def test_favorites_from_reframed_keep_their_address(museum):
    url = "https://cdn.reframed.gallery/full/1920,/0/default.jpg"
    history = state_mod.History(10)
    history.set_favorite(saved(1, source="reframed", image_url=url), True)
    assert [a.image_url for a in FavoritesSource(history).candidates(None)] == [url]
