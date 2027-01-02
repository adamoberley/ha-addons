"""The gallery itself: what's showing, what's been asked for, and the loop.

Three threads touch it - the scheduler loop (run()), the ingress panel and the
MQTT client - so the split is deliberate:

  * The panel and HA only *ask*. Their methods validate, record an intent and
    wake the loop; they answer the click at once and never fetch or push.
  * The loop does all the slow work (sources, downloads, TV pushes), one thing
    at a time, so two pushes can never race on a TV.
  * Status is a locked dict the loop writes and everyone else reads.

Intents, highest priority first, when several arrive at once:
  LINK    show the queued reframed.gallery link (the URL rides with the intent)
  NEXT    pick a fresh piece (also what "Never show this" asks for)
  CHOICE  a collection or color was chosen: pick a fresh piece once the choices
          settle, so one right after the other changes the art once
  REMAT   re-render the current piece with the new TV matte
  REPUSH  re-send the current image as-is
  RESCHEDULE  only the schedule changed: work out the next slot again
With no intent, a timeout changes the art only inside active_hours.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime

import gallery
from imaging import fit_to_panel
from schedule import parse_daily_time, parse_interval, seconds_until, within_active_hours
from sources.favorites import FavoritesSource
from sources.reframed import ANY_COLOR, COLORS, ReframedSource, normalize_artwork_url

log = logging.getLogger("frame-gallery")

LINK, NEXT, CHOICE, REMAT, REPUSH = "link", "next", "choice", "remat", "repush"
RESCHEDULE = "reschedule"
FAVORITES = "favorites"             # the collection made of your own favorites
# A scheduled change that found nothing (source down, every image damaged) is
# tried again this soon instead of waiting a whole day for the next slot.
RETRY_SECONDS = 15 * 60
# How long after the last collection or color choice the art changes: time to open
# the other list and scroll to something.
SETTLE_SECONDS = 10.0


class Status:
    """The panel's and healthz's view of the gallery. Thread-safe."""

    def __init__(self, **initial) -> None:
        self._lock = threading.Lock()
        self._data = dict(initial)

    def update(self, **fields) -> None:
        with self._lock:
            self._data.update(fields)

    def get(self, key, default=None):
        with self._lock:
            return self._data.get(key, default)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)


class Intents:
    """Requests from the panel/HA for the loop, plus the event that wakes it.
    Each intent carries an optional payload (the link's URL), stored and taken
    under the same lock so a request and its data can't land in different
    passes of the loop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, object] = {}
        self._wake = threading.Event()
        self._interrupted = False

    def request(self, intent: str, payload=None) -> None:
        with self._lock:
            self._pending[intent] = payload     # a newer request replaces an older one
            self._wake.set()

    def take(self) -> dict[str, object]:
        with self._lock:
            pending, self._pending = self._pending, {}
            self._wake.clear()
            return pending

    def choose(self) -> None:
        """Ask for a fresh piece once the choices settle; each one starts the
        wait again."""
        self.request(CHOICE, time.monotonic() + SETTLE_SECONDS)

    def wait(self, timeout: float) -> None:
        """Sleep until something is asked for or the timeout, then let a choice
        settle. A matte or schedule set meanwhile waits along with it."""
        self._wake.wait(timeout)
        while (left := self._settling()) > 0:
            self._wake.wait(left)

    def _settling(self) -> float:
        """Seconds the loop should still hold off for a choice. Zero when Next or
        a link was asked for as well: those act right away."""
        with self._lock:
            if self._interrupted or CHOICE not in self._pending \
                    or NEXT in self._pending or LINK in self._pending:
                return 0.0
            left = self._pending[CHOICE] - time.monotonic()
            if left > 0:
                self._wake.clear()          # under the lock: no request is missed
                if self._interrupted:       # a shutdown that landed just before it
                    return 0.0
            return left

    def interrupt(self) -> None:
        """Wake the loop without asking for anything (shutdown). No lock: the
        signal handler runs on the loop's own thread, which may be holding it."""
        self._interrupted = True
        self._wake.set()


class Gallery:
    def __init__(self, opts, tvs, history, source, *, preview_path: str) -> None:
        self.opts = opts
        self.tvs = tvs
        self.history = history
        self.source = source
        self.preview_path = preview_path
        self.intents = Intents()
        self.stop = threading.Event()
        self.listeners: list = []           # callables(art, status_snapshot) after a show
        self.image_listeners: list = []     # callables() when the same piece is re-framed
        self.state_listeners: list = []     # callables() when a setting or favorite changes
        # Whole pieces, so they can be kept as favorites: the one the panel shows,
        # and the one Home Assistant shows (the last a TV really took).
        self._current = self._on_tv = None
        # monotonic time the next change is due; 0 = right away, at the start
        self._deadline = 0.0
        # monotonic time a failed scheduled change is due to be tried again
        self._retry_at: float | None = None
        # A piece rendered and pushed but taken by no TV: published (history,
        # HA) only once a re-push or re-matte gets it onto one.
        self._unpublished = None
        # The source bytes + matte the preview was rendered from, so a matte
        # change re-renders the same piece and a re-push uses the right matte.
        self._rendered_from: bytes | None = None
        self._rendered_matte = opts.tv_matte
        self.status = Status(
            busy=False, last_ts=0, last_error=None, note=None,
            title="", artist="", year="", medium="", movement="", credit="",
            source=opts.source, link="", key="",
            collection=opts.collection, showing_collection="", matte=opts.tv_matte,
            color=opts.color if opts.color in COLORS else ANY_COLOR, showing_color="",
            tv_count=len(tvs), tv_ok=0,
            interval_minutes=(parse_interval(history.setting(
                "interval_minutes", opts.interval_minutes)) or opts.interval_minutes),
            daily_time=str(history.setting("daily_time", opts.daily_time)),
            library_size=opts.library_size,
        )

    @property
    def reframed(self) -> ReframedSource | None:
        return self.source if isinstance(self.source, ReframedSource) else None

    def snapshot(self) -> dict:
        """Status for the panel. The counts are read from the history itself, so
        changes racing from two threads can't leave them stale."""
        status = self.status.snapshot()
        return {**status, "hidden_count": len(self.history.hidden),
                "favorite": self.history.is_favorite(status.get("key")),
                "favorite_count": len(self.history.favorites)}

    def _changed(self) -> None:
        """A setting or a favorite changed: let Home Assistant know."""
        for listener in self.state_listeners:
            try:
                listener()
            except Exception:
                log.exception("publishing a changed setting failed")

    # -- requests from the panel and HA (any thread; never block) -----------

    def show_next(self) -> None:
        self.intents.request(NEXT)

    def repush(self) -> None:
        self.intents.request(REPUSH)

    def hide_current(self) -> tuple[bool, str]:
        """Never show the current piece again, then pick a replacement."""
        now = self.status.snapshot()           # key and title from the same piece
        key, title = now.get("key"), now.get("title") or "this piece"
        if not key:
            return False, "Nothing is showing yet"
        if not self.history.hide(key):
            return False, f"'{title}' is already hidden"
        log.info("hiding '%s' (%s) - %d hidden in total",
                 title, key, len(self.history.hidden))
        self.intents.request(NEXT)
        self._changed()                        # a hidden piece is no longer a favorite
        return True, f"Hidden '{title}' - picking another"

    def on_tv_is_favorite(self) -> bool:
        """The state of Home Assistant's switch."""
        art = self._on_tv
        return art is not None and self.history.is_favorite(art.key)

    def set_favorite(self, on: bool | None = None, *, on_tv: bool = False) -> tuple[bool, str]:
        """Keep the current piece as a favorite, or stop (None = the other way).
        `on_tv` means the piece Home Assistant shows, not the panel's: they differ
        while no TV has taken the newest one."""
        art = self._on_tv if on_tv else self._current
        if art is None:
            self._changed()                    # nothing to keep: put HA's switch back
            return False, "Nothing is showing yet"
        if on is None:
            on = not self.history.is_favorite(art.key)
        self.history.set_favorite(art, on)
        log.info("'%s' (%s) is %s favorite - %d in total", art.title, art.key,
                 "a" if on else "no longer a", len(self.history.favorites))
        self._changed()
        return True, (f"'{art.title}' is a favorite" if on
                      else f"'{art.title}' is no longer a favorite")

    def unhide_all(self) -> tuple[bool, str]:
        count = self.history.unhide_all()
        log.info("un-hid %d piece(s)", count)
        return True, (f"{count} piece(s) can appear again" if count
                      else "Nothing was hidden")

    def queue_link(self, raw: str) -> tuple[bool, str]:
        """Validate a pasted reframed.gallery link and queue it."""
        page_url = normalize_artwork_url(raw)
        if not page_url:
            return False, "Not a reframed.gallery artwork link"
        if self.reframed is None:
            return False, 'Set Art source to "reframed" to show links'
        self.intents.request(LINK, page_url)   # a second paste before the loop runs wins
        return True, "Fetching your piece…"

    def set_collection(self, slug: str) -> None:
        if self.reframed is not None:
            self.reframed.override = slug
        self.status.update(collection=slug)
        self.intents.choose()

    def set_color(self, name: str) -> bool:
        """Narrow the collection to a colour ("any" = don't), and pick again."""
        color = name.strip().lower()
        if color != ANY_COLOR and color not in COLORS:
            return False
        if self.reframed is not None:
            self.reframed.color_override = color
        self.status.update(color=color)
        self.intents.choose()
        self._changed()
        return True

    def set_interval(self, raw) -> bool:
        """Minutes between changes. Used while there is no daily time."""
        minutes = parse_interval(raw)
        if minutes is not None:
            self.history.set_setting("interval_minutes", minutes, self.opts.interval_minutes)
            self.status.update(interval_minutes=minutes)
            self.intents.request(RESCHEDULE)
        self._changed()
        return minutes is not None

    def set_daily_time(self, raw) -> bool:
        """The daily switch time as HH:MM; "off" goes by the interval instead."""
        at = parse_daily_time(raw)
        if at is not None:
            self.history.set_setting("daily_time", at, self.opts.daily_time)
            self.status.update(daily_time=at)
            self.intents.request(RESCHEDULE)
        self._changed()
        return at is not None

    def set_matte(self, matte_id: str) -> None:
        matte = matte_id or "none"
        for tv in self.tvs:
            tv.matte = matte
        self.status.update(matte=matte)
        self.intents.request(REMAT)

    # -- the loop -----------------------------------------------------------

    def run(self) -> None:
        """Change the art on schedule and act on requests until stop is set.
        The first pass runs at once, so a restart doubles as "show now"
        (inside active_hours)."""
        while not self.stop.is_set():
            wanted = self.intents.take()
            if self.stop.is_set():           # shutdown raced the take(); don't start work
                break
            # Fix the next slot BEFORE doing work and sleep only what's left of it
            # afterwards, so a long push can neither roll the daily target a day
            # forward nor push the scheduled change past its time. It is read after
            # the take(), so a schedule set since then wakes the loop once more.
            replan = set(wanted) == {RESCHEDULE} and time.monotonic() < self._deadline
            slot_wait = (seconds_until(self.status.get("daily_time"), datetime.now(),
                                       **({"grace": 0} if replan else {}))
                         or max(60, self.status.get("interval_minutes") * 60))
            self._deadline = time.monotonic() + slot_wait
            if LINK in wanted:
                if self._show_link(str(wanted[LINK] or "")):
                    self._retry_at = None        # a pending retry would replace it
            elif NEXT in wanted or CHOICE in wanted:
                if self._cycle():
                    self._retry_at = None
            elif REMAT in wanted:
                self._remat()
            elif REPUSH in wanted:
                self._repush()
            elif replan:                     # else a change was due as well: make it
                log.info("next change in %d min", round(slot_wait / 60))
            else:
                self._scheduled_change()
            if self.retry_pending:
                self._deadline = min(self._deadline, self._retry_at)
            if self.stop.is_set():
                break
            self.intents.wait(max(0.0, self._deadline - time.monotonic()))

    @property
    def retry_pending(self) -> bool:
        return self._retry_at is not None

    def _scheduled_change(self) -> None:
        """A timeout: the daily slot, the interval, or a retry came due."""
        self._retry_at = None
        if not within_active_hours(self.opts.active_hours, datetime.now()):
            log.info("outside active_hours %s - idling", self.opts.active_hours)
            return
        if not self._cycle():
            self._retry_at = time.monotonic() + RETRY_SECONDS
            log.info("will try again in %d min", RETRY_SECONDS // 60)

    def shutdown(self) -> None:
        self.stop.set()
        self.intents.interrupt()

    # -- the work (loop thread only) ----------------------------------------

    def _busy(self, what: str, fn, *args) -> bool:
        """Run one unit of work with the busy flag up; a failure lands in the
        status instead of killing the loop."""
        self.status.update(busy=True)
        try:
            return bool(fn(*args))
        except Exception as exc:
            self.status.update(last_error=str(exc), note=None)
            log.exception("%s failed", what)
            return False
        finally:
            self.status.update(busy=False)

    def _fail(self, message: str) -> bool:
        self.status.update(last_error=message, note=None)
        log.error("%s", message)
        return False

    def _cycle(self) -> bool:
        return self._busy("changing the art", self._do_cycle)

    def _do_cycle(self) -> bool:
        source = self.source
        if str(self.status.get("collection")).strip().lower() == FAVORITES:
            if self.history.favorites:
                source = FavoritesSource(self.history)
            else:
                log.warning("no favorites yet - showing something else until there are")
        art, data = gallery.pick(self.opts, self.history, source)
        if not art:
            return self._fail("no artwork found (try a broader query or collection)")
        # The pool this piece came from, not whatever the collection is by now.
        # A change no TV took is a failed change: a scheduled one is retried.
        return self._show(art, data, collection=getattr(source, "last_pool", ""),
                          color=getattr(source, "last_color", ""))

    def _show_link(self, page_url: str) -> bool:
        """Show one specific reframed.gallery piece. You asked for it by name, so
        it skips the collection, the keyword filter and the no-repeat window -
        but joins the history so the random picker won't come straight back."""
        if not page_url or self.reframed is None:
            return False
        return self._busy("showing the link", self._do_show_link, page_url)

    def _do_show_link(self, page_url: str) -> bool:
        art = self.reframed.artwork_from_url(page_url)
        if art is None:
            return self._fail(f"couldn't read {page_url}")
        data = gallery.fetch_image(art)
        if not data:
            return self._fail(f"couldn't get a usable image of '{art.title}' "
                              "(download failed or the file is damaged)")
        return self._show(art, data, link=page_url)

    def _remat(self) -> bool:
        """Re-frame the current piece with the live matte (no new pick)."""
        if self._rendered_from is None:
            return self._cycle()             # nothing cached yet - just show something
        return self._busy("re-matting", self._do_remat)

    def _do_remat(self) -> bool:
        ok = self._render_and_push(self._rendered_from)
        log.info("re-matted current piece (%s) -> %d/%d TV(s)",
                 self._rendered_matte, ok, len(self.tvs))
        self._landed(ok)
        if ok or not self.tvs:               # same piece, but its crop may differ
            for listener in self.image_listeners:
                try:
                    listener()
                except Exception:
                    log.exception("publishing the re-framed image failed")
        return True

    def _repush(self) -> bool:
        """Re-send the current image (a TV was off or got switched away)."""
        if not os.path.exists(self.preview_path):
            log.info("re-push requested but nothing has been shown yet")
            return False
        return self._busy("re-pushing", self._do_repush)

    def _do_repush(self) -> bool:
        with open(self.preview_path, "rb") as fh:
            jpeg = fh.read()
        ok = self._push_all(jpeg, self._rendered_matte)
        log.info("re-pushed current image -> %d/%d TV(s)", ok, len(self.tvs))
        self._landed(ok)
        return True

    def _landed(self, ok: int) -> None:
        """A re-push or re-matte reached a TV. If it carried a piece no TV had
        taken yet, that piece is now really showing: publish it, and drop the
        retry that was going to replace it."""
        if ok and self._unpublished is not None:
            art, self._unpublished = self._unpublished, None
            self._publish(art)
            self._retry_at = None

    def _show(self, art, data: bytes, link: str = "", collection: str = "",
              color: str = "") -> bool:
        """Render + push one resolved artwork and publish it everywhere. False
        when there are TVs and none took it: the piece then stays out of the
        no-repeat history (nobody saw it) and Home Assistant keeps showing what
        is really on the TV."""
        ok = self._render_and_push(data)
        self._current = art
        self.status.update(title=art.title, artist=art.artist, credit=art.credit,
                           year=art.year, medium=art.medium, movement=art.movement,
                           source=art.source, link=link, key=art.key,
                           showing_collection=collection, showing_color=color)
        log.info("showing '%s' by %s (%s) -> %d/%d TV(s)",
                 art.title, art.artist, art.credit, ok, len(self.tvs))
        if self.tvs and not ok:
            self._unpublished = art
            return False
        self._unpublished = None
        self._publish(art)
        return True

    def _publish(self, art) -> None:
        """A piece is on a TV: record it as seen and tell the listeners (HA)."""
        self._on_tv = art
        self.history.add(art.key)
        snapshot = self.snapshot()
        for listener in self.listeners:
            try:
                listener(art, snapshot)
            except Exception:
                log.exception("publishing the new piece failed")

    def _render_and_push(self, data: bytes) -> int:
        """Fit the source bytes to the panel using the live matte, save the
        preview, push to every TV and record the result. Returns TVs reached.

        With a TV-rendered matte we send full-bleed 16:9 so the TV draws the mat
        (no in-image bars to double-frame); otherwise the configured fit applies."""
        matte = self.status.get("matte") or "none"
        fit = "crop" if matte != "none" else self.opts.fit
        jpeg = fit_to_panel(data, self.opts.width, self.opts.height, fit, self.opts.mat_color)
        self._write_preview(jpeg)
        self._rendered_from, self._rendered_matte = data, matte
        return self._push_all(jpeg, matte)

    def _write_preview(self, jpeg: bytes) -> None:
        tmp = self.preview_path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(jpeg)
        os.replace(tmp, self.preview_path)

    def _push_all(self, jpeg: bytes, matte: str) -> int:
        """Push to every Frame with one matte snapshot and record how many took
        it. A TV without Art Mode doesn't count as reached."""
        ok, errors = 0, []
        for tv in self.tvs:
            if self.stop.is_set():
                break
            try:
                if tv.push(jpeg, matte=matte):
                    ok += 1
            except Exception as exc:
                log.error("%s: push failed: %s", tv.host, exc)
                errors.append(f"{tv.host}: {exc}")
        total = len(self.tvs)
        # A partial push is only a note; reaching no TV at all is an error, and
        # the panel shows the TV's reason.
        self.status.update(tv_ok=ok, last_ts=time.time(),
                           last_error=errors[0] if total and not ok and errors else None,
                           note=None if ok == total else f"reached {ok}/{total} TV(s)")
        return ok
