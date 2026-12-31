"""reframed.gallery source - curated public-domain art crafted for the Frame.

reframed.gallery has no API, but publishes a sitemap (~2,300 artwork pages) and
collection pages (/collections/<slug>). We pick a pool of artwork pages - the
whole catalogue, a chosen collection, or the season's collection - then resolve a
few random ones per cycle to their Cloudflare image, growing an in-memory
catalogue (steady-state ~one image fetch per change). Each artwork page also
lists its genre + collection memberships, which we fold into the work's tags so
the family-safe keyword filter has subject/theme to match, not just the title.

The site also sorts its works by colour (/colors/<name>, in numbered pages). A
colour narrows whatever collection is chosen to the works on those pages.

A single artwork page URL can also be resolved directly (normalize_artwork_url +
artwork_from_url), which is what the panel's "Show this link" box uses.

Each artwork page carries a schema.org VisualArtwork block whose contentUrl is
the full-resolution original on cdn.reframed.gallery (3840x2160 for the Frame
set). The gallery used to serve 1400px Cloudflare Images variants instead; we
still key works by their Cloudflare image id (cfImageId, embedded in the page's
data) so the no-repeat and hidden lists recorded under that scheme stay valid.
Art is public domain (Wikimedia-sourced), free for personal use per the
gallery's FAQ - so we identify ourselves, fetch gently, and credit
reframed.gallery on screen.
"""
from __future__ import annotations

import json
import logging
import random
import re
import time
from datetime import datetime
from urllib.parse import unquote, urlparse

import net
import weather

from sources.base import ArtSource, Artwork

log = logging.getLogger("frame-gallery.reframed")

SITEMAP = "https://www.reframed.gallery/sitemap.xml"
COLLECTION = "https://www.reframed.gallery/collections/{}"
COLOR = "https://www.reframed.gallery/colors/{}"
BASE = "https://www.reframed.gallery"
CDN = "https://cdn.reframed.gallery"
POOL_TTL = 24 * 3600              # re-read sitemap/collection at most once a day
RESOLVE_PER_CYCLE = 8             # new artwork pages resolved per candidates() call
RESOLVE_DELAY = 2.0               # seconds between fetches (under Cloudflare's bot limit)
COLOR_PAGE_DELAY = 1.0            # the same between colour pages (up to ~43 for "earth")
COLOR_SAMPLE = 3                  # colour pages read per change from the whole catalogue
# The site's colours. "any" means no colour filter.
ANY_COLOR = "any"
COLORS = ("red", "orange", "gold", "yellow", "green", "teal", "blue", "navy",
          "purple", "pink", "earth", "black", "white", "neutral")
# Path first-segments that are navigation/category pages, not individual artworks.
NONART = frozenset({"collections", "verticals", "colors", "cartographers",
                    "wheres-wally", "page", "artists", "recent", "chrome-extension",
                    "faq", "contact", "about", "_next"})

_LDJSON_RE = re.compile(
    r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)
_CFID_RE = re.compile(
    r'"cfImageId":"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"')
_LOC_RE = re.compile(r"<loc>\s*([^<]+?)\s*</loc>", re.I)
_LINK_RE = re.compile(r'href="(/[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*)"')
_COLL_RE = re.compile(r"/collections/([a-z0-9-]+)")
_PAGE_RE = re.compile(r"/page/(\d{1,3})\b")
_SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]*", re.I)
_HOSTS = ("www.reframed.gallery", "reframed.gallery")


def _deslug(seg: str) -> str:
    return seg.replace("-", " ").strip().title() or "Unknown"


def normalize_artwork_url(raw: str) -> str | None:
    """Canonical page URL for a pasted reframed.gallery artwork link, or None.

    Every artwork lives at /<artist-slug>/<title-slug>, so we accept anything that
    resolves to that shape - a full URL, a bare host path, or just the path -
    and reject other sites and the nav/collection pages (which have no image).
    """
    text = (raw or "").strip().strip("<>\"'")
    if not text:
        return None
    if "://" in text:
        parsed = urlparse(text)
        if parsed.netloc.lower().split(":")[0] not in _HOSTS:
            return None
        path = parsed.path
    else:
        path = text.split("?", 1)[0].split("#", 1)[0].lstrip("/")
        host = next((h for h in _HOSTS if path.lower().startswith(h)), None)
        if host:
            path = path[len(host):]
        elif "." in path.split("/", 1)[0]:
            return None                     # some other host, pasted scheme-less
    segs = [s for s in path.strip("/").split("/") if s]
    if len(segs) != 2 or segs[0].lower() in NONART:
        return None
    if not all(_SLUG_RE.fullmatch(s) for s in segs):
        return None
    return f"{BASE}/{segs[0].lower()}/{segs[1].lower()}"


# HA weather conditions -> a reframed collection slug that matches the mood.
# Anything not listed (or an unknown condition) falls back to the season.
_WEATHER_SLUGS = {
    "sunny": "here-comes-the-sun",
    "clear-night": "nocturnes-moonlight",
    "partlycloudy": "golden-hour",
    "cloudy": "into-the-woods",
    "fog": "mountains-valleys",
    "rainy": "nocturnes-moonlight",
    "pouring": "nocturnes-moonlight",
    "lightning": "wild-seas",
    "lightning-rainy": "wild-seas",
    "snowy": "winter",
    "snowy-rainy": "winter",
    "hail": "winter",
    "windy": "wild-seas",
    "windy-variant": "wild-seas",
}


def _weather_slug(condition: str | None, now: datetime, hemisphere: str) -> str:
    """Map an HA weather condition to a collection slug, or fall back to the season."""
    slug = _WEATHER_SLUGS.get((condition or "").strip().lower())
    return slug or _seasonal_slug(now, hemisphere)


def _seasonal_slug(now: datetime, hemisphere: str) -> str:
    """Current season's reframed collection. December -> Christmas (the holiday, both
    hemispheres); otherwise map by season, shifting 6 months south of the equator."""
    month = now.month
    if month == 12:
        return "christmas"
    m = month
    if str(hemisphere).lower().startswith("s"):
        m = (month + 5) % 12 + 1   # +6 months for the Southern hemisphere
    if m in (1, 2, 12):
        return "winter"
    if m in (3, 4, 5):
        return "spring-blossoms"
    if m in (6, 7, 8):
        return "here-comes-the-sun"
    return "fall"   # 9, 10, 11


class ReframedSource(ArtSource):
    name = "reframed"

    def __init__(self) -> None:
        self.override: str | None = None        # live collection switch (HA select)
        self.weather_condition: str | None = None  # last good read of weather_entity
        self._pools: dict[str, list[str]] = {}   # pool key -> artwork page URLs
        self._pool_ts: dict[str, float] = {}
        self._resolved: dict[str, Artwork] = {}  # page URL -> Artwork
        self.last_pool = ""                      # collection the last batch came from
        self.color_override: str | None = None   # live colour switch (HA select)
        self.last_color = ""                     # colour the last batch was narrowed to
        self._color_pages: dict[tuple[str, int], tuple[float, list[str]]] = {}
        self._color_count: dict[str, int] = {}   # colour -> how many pages it has
        self._color_fetched = False              # a page was fetched just now: pause first

    def choice(self, opts) -> str:
        """What the user picked: the live HA override, else the option."""
        return (self.override or opts.collection or "").strip().lower()

    def active_collection(self, opts) -> str:
        """Effective collection slug for the choice; '' = the whole catalogue."""
        choice, hemi = self.choice(opts), opts.hemisphere
        if choice in ("", "all"):
            return ""
        if choice in ("seasonal", "favorites"):  # favorites get here only while there are none
            return _seasonal_slug(datetime.now(), hemi)
        if choice == "weather":
            return _weather_slug(self.weather_condition, datetime.now(), hemi)
        return choice

    def _refresh_weather(self, opts) -> None:
        """In "weather" mode, read the HA weather entity before choosing. A
        failed read keeps the last good condition."""
        if self.choice(opts) != "weather":
            return
        if not opts.weather_entity:
            log.warning("collection 'weather' selected but no weather_entity set - "
                        "using seasonal art")
            return
        cond = weather.current_condition(opts.weather_entity)
        if cond:
            self.weather_condition = cond

    def _artwork_paths(self, html: str) -> list[str]:
        """Unique /artist/title links on a collection page, in document order, minus nav."""
        seen, out = set(), []
        for path in _LINK_RE.findall(html):
            if path.strip("/").split("/", 1)[0] in NONART or path in seen:
                continue
            seen.add(path)
            out.append(BASE + path)
        return out

    def _load_pool(self, key: str) -> list[str]:
        if self._pools.get(key) and (time.time() - self._pool_ts.get(key, 0)) < POOL_TTL:
            return self._pools[key]
        if key == "__all__":
            r = net.get(SITEMAP)
            urls = []
            if r is not None:
                for loc in _LOC_RE.findall(r.text):
                    p = urlparse(loc).path.strip("/")
                    if p.count("/") == 1 and p.split("/", 1)[0] not in NONART:
                        urls.append(loc)
        else:
            r = net.get(COLLECTION.format(key))
            urls = self._artwork_paths(r.text) if r is not None else []
        if urls:
            self._pools[key] = urls
            self._pool_ts[key] = time.time()
            log.info("reframed pool '%s': %d artworks", key, len(urls))
        return self._pools.get(key, [])

    # -- colours -------------------------------------------------------------

    def color(self, opts) -> str:
        """The chosen colour, or "" for any."""
        choice = (self.color_override or getattr(opts, "color", "") or "").strip().lower()
        return choice if choice in COLORS else ""

    def _color_page(self, color: str, number: int) -> list[str] | None:
        """The works on one page of a colour (kept for a day); None if the site
        wouldn't give it."""
        ts, urls = self._color_pages.get((color, number), (0.0, []))
        if urls and time.time() - ts < POOL_TTL:
            return urls
        if self._color_fetched:
            time.sleep(COLOR_PAGE_DELAY)
        self._color_fetched = True
        url = COLOR.format(color) + (f"/page/{number}" if number > 1 else "")
        r = net.get(url)
        if r is None:
            return urls or None                  # yesterday's page beats none
        if number == 1:
            self._color_count[color] = max([1, *map(int, _PAGE_RE.findall(r.text))])
        urls = self._artwork_paths(r.text)
        self._color_pages[color, number] = (time.time(), urls)
        return urls

    def _color_works(self, color: str, sample: int = 0) -> list[str]:
        """Works of a colour: all of them, or those on `sample` random pages.
        Stops at a page the site won't give and uses what it has."""
        self._color_fetched = False
        first = self._color_page(color, 1)
        if first is None:
            return []
        numbers = list(range(2, self._color_count.get(color, 1) + 1))
        if sample:                               # page 1 only told us how many there are
            picked = random.sample([1, *numbers], min(sample, len(numbers) + 1))
            numbers, first = [n for n in picked if n > 1], first if 1 in picked else []
        works = list(first)
        for number in numbers:
            page = self._color_page(color, number)
            if page is None:
                log.warning("reframed colour '%s': page %d unavailable - using %d works",
                            color, number, len(works))
                break
            works += page
        return list(dict.fromkeys(works))

    def _load_colored(self, key: str, color: str, query: str) -> list[str]:
        """The works of collection `key` that are also in `color`. From the whole
        catalogue a few pages of the colour are enough, unless a search has to
        find its matches among all of them."""
        if key == "__all__":
            return self._color_works(color, 0 if query else COLOR_SAMPLE)
        pool = self._load_pool(key)
        if not pool:
            return []
        colored = set(self._color_works(color))
        return [u for u in pool if u in colored]

    @staticmethod
    def _ld_artwork(html: str) -> dict:
        """The page's schema.org VisualArtwork block ({} if there isn't one)."""
        for blob in _LDJSON_RE.findall(html):
            try:
                data = json.loads(blob)
            except ValueError:
                continue
            for item in data if isinstance(data, list) else [data]:
                if isinstance(item, dict) and item.get("@type") == "VisualArtwork":
                    return item
        return {}

    @staticmethod
    def _image_id(html: str, image_url: str) -> str:
        """Stable id for a work: its Cloudflare image id (what earlier versions keyed
        history on), from the page-data record for this original; else the
        original's file name."""
        r2_key = unquote(urlparse(image_url).path).lstrip("/")
        flat = html.replace('\\"', '"')   # page data is JSON inside a JS string
        for m in re.finditer(r'\{[^{}]*"r2Key":"' + re.escape(r2_key) + r'"[^{}]*\}', flat):
            cf = _CFID_RE.search(m.group(0))
            if cf:
                return cf.group(1)
        return r2_key.rsplit("/", 1)[-1]

    def _resolve(self, page_url: str) -> Artwork | None:
        if page_url in self._resolved:
            return self._resolved[page_url]
        r = net.get(page_url)
        if r is None:
            return None
        ld = self._ld_artwork(r.text)
        image_url = ld.get("contentUrl") or ""
        if not image_url.startswith(CDN + "/"):
            log.warning("no image found on %s (page layout changed?)", page_url)
            return None
        path = urlparse(page_url).path.rstrip("/")
        segs = path.strip("/").split("/")
        artist_ld = ld.get("artist")
        artist = (artist_ld.get("name") if isinstance(artist_ld, dict) else artist_ld) \
            or _deslug(segs[0])
        title = ld.get("name") or (_deslug(segs[1]) if len(segs) > 1 else "Untitled")
        # Fold collection memberships into tags so exclude_keywords matches subject/theme.
        memberships = {s for s in _COLL_RE.findall(r.text) if s != "all"}
        tags = " ".join([artist, title, *segs, *(_deslug(s) for s in memberships)]).lower()
        art = Artwork(
            source=self.name,
            id=self._image_id(r.text, image_url),
            title=str(title),
            artist=str(artist),
            image_url=image_url,
            public_domain=True,
            tags=tags,
            credit="reframed.gallery",
            description=str(ld.get("description") or ""),
        )
        self._resolved[page_url] = art
        return art

    def artwork_from_url(self, url: str) -> Artwork | None:
        """Resolve one specific artwork page to an Artwork - the "show this link"
        path. Shares _resolve()'s cache, so re-showing a link costs no fetch."""
        page_url = normalize_artwork_url(url)
        if not page_url:
            return None
        return self._resolve(page_url)

    def candidates(self, opts, count: int = 100) -> list[Artwork]:
        self._refresh_weather(opts)
        key, color = self.active_collection(opts) or "__all__", self.color(opts)
        pool = self._load_colored(key, color, opts.query) if color else []
        if color and not pool:
            log.warning("nothing %s in collection '%s' - showing it in any colour", color,
                        "all" if key == "__all__" else key)
            color = ""
        self.last_color = color
        pool = pool or self._load_pool(key)
        if not pool and key != "__all__":
            log.warning("collection '%s' empty - falling back to the whole catalogue", key)
            key, pool = "__all__", self._load_pool("__all__")
        self.last_pool = "all" if key == "__all__" else key
        if not pool:
            return []

        if opts.query:
            terms = opts.query.lower().split()
            matched = [u for u in pool if all(t in urlparse(u).path.lower() for t in terms)]
            pool = matched or pool   # a query that matches nothing falls back to the pool

        unresolved = [u for u in pool if u not in self._resolved]
        random.shuffle(unresolved)
        for n, page_url in enumerate(unresolved[:RESOLVE_PER_CYCLE]):
            if n:
                time.sleep(RESOLVE_DELAY)   # space out fetches to stay polite
            self._resolve(page_url)

        ready = [self._resolved[u] for u in pool if u in self._resolved]
        random.shuffle(ready)
        return ready[:count]
