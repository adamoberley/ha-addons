# ruff: noqa: E501  (the page fixture is verbatim markup)
"""Reading a reframed.gallery artwork page into an Artwork.

The page markup below is trimmed from the live site (October 2026): a schema.org
VisualArtwork block, plus Next.js page data (JSON inside a JS string) that
carries each original's Cloudflare image id. No network is touched.

Run from the repo root: ``python -m pytest frame_gallery/tests``
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from sources import reframed as reframed_mod

ORIGINAL = ("https://cdn.reframed.gallery/originals/"
            "George%20Inness%20-%20Autumn%20Meadows%20-%20reframed.jpg")

PAGE = """<html><head>
<meta property="og:image" content="https://cdn.reframed.gallery/cdn-cgi/image/width=700,quality=80,format=auto/originals/George%20Inness%20-%20Autumn%20Meadows%20-%20reframed.jpg"/>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"VisualArtwork",
"name":"Autumn Meadows","artist":{"@type":"Person","name":"George Inness"},
"image":"https://cdn.reframed.gallery/cdn-cgi/image/width=1400,quality=85,format=auto/originals/George%20Inness%20-%20Autumn%20Meadows%20-%20reframed.jpg",
"contentUrl":"__ORIGINAL__",
"description":"Golden light spreads across this autumn evening."}</script>
</head><body>
<a href="/collections/fall">Fall</a><a href="/collections/golden-hour">Golden Hour</a>
<script>self.__next_f.push([1,"27:[\\"$\\",\\"$L24\\",\\"abf0\\",{\\"id\\":\\"abf0\\",\\"r2Key\\":\\"originals/Walter Moras - Autumnal Woodland - reframed.jpg\\",\\"cfImageId\\":\\"7e931dc2-8142-4111-2367-7e3a116edd00\\",\\"href\\":\\"/walter-moras/autumnal-woodland\\"}]\\n"])</script>
<script>self.__next_f.push([1,"{\\"r2Key\\":\\"originals/George Inness - Autumn Meadows - reframed.jpg\\",\\"cfImageId\\":\\"d99212ba-b039-432d-7d7d-9f7ba31e7900\\",\\"title\\":\\"Autumn Meadows\\"}"])</script>
</body></html>""".replace("__ORIGINAL__", ORIGINAL)


class _Resp:
    def __init__(self, text: str) -> None:
        self.text = text


@pytest.fixture
def src(monkeypatch):
    s = reframed_mod.ReframedSource()
    pages = {"https://www.reframed.gallery/george-inness/autumn-meadows": PAGE}
    monkeypatch.setattr(reframed_mod.net, "get",
                        lambda url, **kw: _Resp(pages[url]) if url in pages else None)
    return s


def test_a_page_resolves_to_its_full_resolution_original(src):
    art = src.artwork_from_url("reframed.gallery/george-inness/autumn-meadows")
    assert art is not None
    assert art.image_url == ORIGINAL
    assert art.title == "Autumn Meadows"
    assert art.artist == "George Inness"
    assert art.description.startswith("Golden light")


def test_the_id_is_this_works_cloudflare_id_not_a_related_pieces(src):
    # Earlier versions keyed history on this id; keeping it keeps the no-repeat
    # window and the hidden list meaningful across the upgrade.
    art = src.artwork_from_url("/george-inness/autumn-meadows")
    assert art.key == "reframed:d99212ba-b039-432d-7d7d-9f7ba31e7900"


def test_collection_memberships_feed_the_keyword_filter(src):
    art = src.artwork_from_url("/george-inness/autumn-meadows")
    assert "golden hour" in art.tags and "fall" in art.tags


def test_without_a_cloudflare_id_the_file_name_is_the_id(monkeypatch):
    s = reframed_mod.ReframedSource()
    page = PAGE.replace("d99212ba-b039-432d-7d7d-9f7ba31e7900", "")
    monkeypatch.setattr(reframed_mod.net, "get", lambda url, **kw: _Resp(page))
    art = s.artwork_from_url("/george-inness/autumn-meadows")
    assert art.id == "George Inness - Autumn Meadows - reframed.jpg"


def test_a_page_without_artwork_data_resolves_to_nothing(monkeypatch):
    s = reframed_mod.ReframedSource()
    monkeypatch.setattr(reframed_mod.net, "get",
                        lambda url, **kw: _Resp("<html>Just a moment...</html>"))
    assert s.artwork_from_url("/george-inness/autumn-meadows") is None


# --- colours ---------------------------------------------------------------

SITE = "https://www.reframed.gallery"


@pytest.fixture
def site(monkeypatch):
    """A site with a 3-page blue, a 1-page red and one collection. `gone` pages
    fail; `asked` is every page requested."""
    def page(*works, pages=0):
        links = "".join(f'<a href="{w}">x</a>' for w in works)
        links += "".join(f'<a href="/colors/blue/page/{n}">{n}</a>' for n in range(2, pages + 1))
        return '<a href="/colors/red">Red</a><a href="/colors/blue">Blue</a>' + links

    pages = {
        f"{SITE}/colors/blue": page("/a/one", "/a/two", pages=3),
        f"{SITE}/colors/blue/page/2": page("/a/three", pages=3),
        f"{SITE}/colors/blue/page/3": page("/a/four", "/a/five", pages=3),
        f"{SITE}/colors/red": page("/b/six"),
        f"{SITE}/collections/by-the-sea": page("/a/two", "/a/five", "/b/seven"),
        reframed_mod.SITEMAP: f"<loc>{SITE}/a/one</loc><loc>{SITE}/b/six</loc>",
    }
    state = SimpleNamespace(pages=pages, gone=set(), asked=[])

    def get(url, **kw):
        state.asked.append(url)
        return _Resp(pages[url]) if url in pages and url not in state.gone else None

    monkeypatch.setattr(reframed_mod.net, "get", get)
    monkeypatch.setattr(reframed_mod.time, "sleep", lambda s: None)
    return state


def works(*paths):
    return {SITE + p for p in paths}


def pool_for(collection, color, query="", source=None):
    """The pages candidates() would pick from."""
    s = source or reframed_mod.ReframedSource()
    chosen = []
    s._resolve = chosen.append
    s.candidates(SimpleNamespace(collection=collection, color=color, query=query,
                                 hemisphere="north", weather_entity=""))
    return s, set(chosen)


def test_a_color_narrows_a_collection_using_every_page_of_the_color(site):
    s, pool = pool_for("by-the-sea", "blue")
    assert pool == works("/a/two", "/a/five")
    assert (s.last_pool, s.last_color) == ("by-the-sea", "blue")


def test_any_color_reads_no_color_page(site):
    s, pool = pool_for("by-the-sea", "any")
    assert pool == works("/a/two", "/a/five", "/b/seven") and s.last_color == ""
    assert not [u for u in site.asked if "/colors/" in u]


def test_a_collection_with_nothing_in_the_color_is_shown_in_any(site):
    s, pool = pool_for("by-the-sea", "red")
    assert pool == works("/a/two", "/a/five", "/b/seven") and s.last_color == ""


def test_the_whole_catalogue_in_a_color_needs_no_sitemap(site):
    s, pool = pool_for("all", "blue")
    assert pool == works("/a/one", "/a/two", "/a/three", "/a/four", "/a/five")
    assert s.last_pool == "all" and reframed_mod.SITEMAP not in site.asked


def test_a_big_color_is_sampled_unless_there_is_a_search(site, monkeypatch):
    monkeypatch.setattr(reframed_mod, "COLOR_SAMPLE", 1)
    pool_for("all", "blue")
    assert len(site.asked) <= 2                       # page 1 for the count, one of three
    assert pool_for("all", "blue", query="four")[1] == works("/a/four")


def test_color_pages_are_kept_and_a_missing_one_is_not_fatal(site):
    site.gone.add(f"{SITE}/colors/blue/page/3")
    s, pool = pool_for("by-the-sea", "blue")
    assert pool == works("/a/two")
    site.gone.clear()
    site.asked.clear()
    assert pool_for("by-the-sea", "blue", source=s)[1] == works("/a/two", "/a/five")
    assert site.asked == [f"{SITE}/colors/blue/page/3"]    # the rest were remembered


def test_favorites_with_none_kept_falls_back_to_the_season(site):
    s = reframed_mod.ReframedSource()
    opts = SimpleNamespace(collection="favorites", hemisphere="north")
    assert s.active_collection(opts) == reframed_mod._seasonal_slug(
        reframed_mod.datetime.now(), "north")
