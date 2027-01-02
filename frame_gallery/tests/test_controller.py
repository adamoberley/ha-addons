"""The gallery controller: requests, the loop's choices, and what it records.

No TV, network or clock: TVs and sources are fakes, and the loop is run one
pass at a time. Run from the repo root: ``python -m pytest frame_gallery/tests``
"""

from __future__ import annotations

import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import controller as controller_mod
import gallery as gallery_mod
import state as state_mod
from sources.base import Artwork
from sources.reframed import ReframedSource


def jpeg(color=(10, 120, 200)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (40, 30), color).save(buf, format="JPEG")
    return buf.getvalue()


def options(**overrides):
    base = dict(
        tv_matte="none", source="artic", collection="seasonal", hemisphere="north",
        weather_entity="", query="", interval_minutes=1440, color="any",
        daily_time="04:00", library_size=1, active_hours="", fit="crop",
        width=32, height=18, mat_color="#141414", public_domain_only=True,
        exclude_keywords=())
    base.update(overrides)
    return SimpleNamespace(**base)


class FakeTV:
    def __init__(self, host="tv1", art_mode=True, fails=False):
        self.host, self.matte, self.art_mode, self.fails = host, "none", art_mode, fails
        self.pushes: list[tuple[bytes, str]] = []

    def push(self, data, matte=None):
        if self.fails:
            raise OSError("TV unreachable")
        self.pushes.append((data, matte))
        return "MY_F0001" if self.art_mode else None


class FakeSource:
    name = "artic"

    def __init__(self, arts=()):
        self.arts = list(arts)

    def candidates(self, opts, count=100):
        return list(self.arts)


def art(n: int) -> Artwork:
    return Artwork(source="artic", id=str(n), title=f"Piece {n}", artist="A",
                   image_url=f"https://img/{n}.jpg", year="1889")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_mod, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(gallery_mod, "download", lambda url: jpeg())
    monkeypatch.setattr(gallery_mod, "_broken", set())


def make(tmp_path, *, arts=(art(1), art(2)), tvs=None, source=None, **opts):
    tvs = tvs if tvs is not None else [FakeTV()]
    app = controller_mod.Gallery(options(**opts), tvs, state_mod.History(100),
                                 source or FakeSource(arts),
                                 preview_path=str(tmp_path / "last.jpg"))
    return app


def one_pass(app) -> list:
    """Run the loop once; returns the wait it chose."""
    waits = []

    def wait(timeout):
        waits.append(timeout)
        app.stop.set()

    app.intents.wait = wait
    app.run()
    app.stop.clear()
    return waits


# --- the loop --------------------------------------------------------------

def test_the_first_pass_shows_a_piece_and_records_it(tmp_path):
    app = make(tmp_path)
    shown = []
    app.listeners.append(lambda a, status: shown.append((a.key, status["title"])))
    one_pass(app)

    status = app.status.snapshot()
    assert status["key"] in ("artic:1", "artic:2")
    assert (status["tv_ok"], status["last_error"], status["busy"]) == (1, None, False)
    assert status["year"] == "1889"
    assert app.history.seen(status["key"])
    assert shown == [(status["key"], status["title"])]
    assert Path(app.preview_path).read_bytes()[:2] == b"\xff\xd8"


def test_a_failed_scheduled_change_retries_soon(tmp_path):
    app = make(tmp_path, arts=(), daily_time="")         # interval 24 h, no clock edge
    (wait,) = one_pass(app)
    assert controller_mod.RETRY_SECONDS - 5 < wait <= controller_mod.RETRY_SECONDS
    assert app.status.get("last_error").startswith("no artwork found")


def test_a_manual_action_does_not_cancel_a_pending_retry(tmp_path):
    app = make(tmp_path, arts=(), daily_time="")
    one_pass(app)                                       # scheduled change fails
    app.repush()
    (wait,) = one_pass(app)                             # a re-push wakes the loop
    assert wait <= controller_mod.RETRY_SECONDS         # still due in <= 15 min
    assert app.retry_pending


def test_the_retry_is_cleared_once_it_runs(tmp_path):
    app = make(tmp_path, arts=(), daily_time="", interval_minutes=6 * 60)
    one_pass(app)
    app.source.arts = [art(1)]
    assert one_pass(app) == [pytest.approx(6 * 3600, abs=5)]   # retry ran and worked
    assert not app.retry_pending


def test_time_spent_working_comes_off_the_wait(tmp_path, monkeypatch):
    clock = iter([1000.0, 1400.0])                      # before work, after work
    monkeypatch.setattr(controller_mod.time, "monotonic", lambda: next(clock))
    app = make(tmp_path, daily_time="", interval_minutes=60)
    app.status.update = lambda **kw: None               # keep time.time() out of it
    assert one_pass(app) == [3200.0]


def test_shutdown_after_taking_requests_starts_no_work(tmp_path):
    app = make(tmp_path)
    take = app.intents.take

    def take_then_stop():
        got = take()
        app.shutdown()                                  # SIGTERM lands right here
        return got

    app.intents.take = take_then_stop
    app.run()
    assert app.status.get("last_ts") == 0


def test_a_good_scheduled_change_waits_for_the_next_slot(tmp_path):
    app = make(tmp_path, daily_time="", interval_minutes=6 * 60)
    assert one_pass(app) == [pytest.approx(6 * 3600, abs=5)]


def test_outside_active_hours_a_timeout_does_nothing(tmp_path, monkeypatch):
    app = make(tmp_path, active_hours="07:00-07:01")
    monkeypatch.setattr(controller_mod, "within_active_hours", lambda spec, now: False)
    one_pass(app)
    assert app.status.get("last_ts") == 0


def test_a_request_ignores_active_hours(tmp_path, monkeypatch):
    app = make(tmp_path)
    monkeypatch.setattr(controller_mod, "within_active_hours", lambda spec, now: False)
    app.show_next()
    one_pass(app)
    assert app.status.get("key")


def test_a_link_beats_a_fresh_pick_and_requests_are_consumed(tmp_path):
    app = make(tmp_path)
    order = []
    app._show_link = lambda url: order.append(("link", url))
    app._cycle = lambda: order.append("cycle") or True
    app.intents.request(controller_mod.NEXT)
    app.intents.request(controller_mod.REPUSH)
    app.intents.request(controller_mod.LINK, "https://www.reframed.gallery/a/b")
    one_pass(app)
    assert order == [("link", "https://www.reframed.gallery/a/b")]
    assert app.intents.take() == {}              # the rest were dropped, not left over


def test_a_tv_without_art_mode_is_not_counted_as_reached(tmp_path):
    app = make(tmp_path, tvs=[FakeTV("a"), FakeTV("b", art_mode=False)])
    one_pass(app)
    assert (app.status.get("tv_ok"), app.status.get("note")) == (1, "reached 1/2 TV(s)")


def test_an_unreachable_tv_is_a_note_not_a_crash(tmp_path):
    app = make(tmp_path, tvs=[FakeTV("a", fails=True)])
    one_pass(app)
    status = app.status.snapshot()
    assert status["key"] and status["tv_ok"] == 0
    assert status["note"] == "reached 0/1 TV(s)"
    assert status["last_error"] == "a: TV unreachable"


def test_a_change_no_tv_took_is_retried_and_not_counted_as_seen(tmp_path):
    tv = FakeTV("a", fails=True)
    app = make(tmp_path, tvs=[tv], daily_time="")
    shown = []
    app.listeners.append(lambda a, status: shown.append(a.key))
    (wait,) = one_pass(app)
    assert wait <= controller_mod.RETRY_SECONDS and app.retry_pending
    tried = app.status.get("key")
    assert not app.history.seen(tried)       # nobody saw it, so it can come round again
    assert shown == []                       # HA keeps showing what is really on the TV

    tv.fails = False                         # the TV is back by the retry
    one_pass(app)
    assert not app.retry_pending and len(tv.pushes) == 1
    assert app.history.seen(app.status.get("key")) and len(shown) == 1


def test_a_repush_that_lands_the_untaken_piece_publishes_it(tmp_path):
    tv = FakeTV("a", fails=True)
    app = make(tmp_path, tvs=[tv], daily_time="")
    shown = []
    app.listeners.append(lambda a, status: shown.append(a.key))
    one_pass(app)                                # scheduled change: no TV took it
    piece = app.status.get("key")
    assert app.retry_pending and shown == []

    tv.fails = False
    app.repush()
    one_pass(app)
    assert shown == [piece] and app.history.seen(piece)
    assert not app.retry_pending                 # it's up; nothing to retry


def test_a_shown_link_cancels_a_pending_retry(tmp_path, monkeypatch):
    tv = FakeTV("a", fails=True)
    app = make(tmp_path, tvs=[tv], daily_time="")
    one_pass(app)
    assert app.retry_pending
    tv.fails = False
    monkeypatch.setattr(app, "_show_link", lambda url: True)
    app.intents.request(controller_mod.LINK, "https://reframed.gallery/x/y")
    one_pass(app)
    assert not app.retry_pending


def test_a_partial_push_still_counts_as_shown(tmp_path):
    app = make(tmp_path, tvs=[FakeTV("a"), FakeTV("b", fails=True)], daily_time="")
    one_pass(app)
    assert not app.retry_pending
    assert app.history.seen(app.status.get("key"))
    assert app.status.get("last_error") is None


def test_an_exception_lands_in_the_status_and_the_loop_survives(tmp_path, monkeypatch):
    app = make(tmp_path)
    monkeypatch.setattr(controller_mod, "fit_to_panel",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("bad pixels")))
    one_pass(app)
    assert app.status.get("last_error") == "bad pixels"
    assert app.status.get("busy") is False


# --- requests from the panel / HA -----------------------------------------

def test_hide_needs_something_showing(tmp_path):
    app = make(tmp_path)
    assert app.hide_current() == (False, "Nothing is showing yet")


def test_hide_retires_the_piece_and_asks_for_another(tmp_path):
    app = make(tmp_path)
    one_pass(app)
    key = app.status.get("key")
    ok, message = app.hide_current()
    assert ok and message.startswith("Hidden '")
    assert app.history.is_hidden(key)
    assert app.snapshot()["hidden_count"] == 1
    assert app.intents.take() == {controller_mod.NEXT: None}
    assert app.hide_current()[0] is False        # already hidden


def test_unhide_all_resets_the_count(tmp_path):
    app = make(tmp_path)
    app.history.hide("artic:9")
    assert app.snapshot()["hidden_count"] == 1
    assert app.unhide_all() == (True, "1 piece(s) can appear again")
    assert app.snapshot()["hidden_count"] == 0


def test_links_are_validated_and_need_the_reframed_source(tmp_path):
    app = make(tmp_path)
    assert app.queue_link("https://example.com/x/y") == \
        (False, "Not a reframed.gallery artwork link")
    assert app.queue_link("reframed.gallery/a/b")[0] is False    # artic source
    reframed = make(tmp_path, source=ReframedSource())
    assert reframed.queue_link("reframed.gallery/A/B")[0] is True
    assert reframed.queue_link("reframed.gallery/C/D")[0] is True   # the later paste wins
    assert reframed.intents.take() == {
        controller_mod.LINK: "https://www.reframed.gallery/c/d"}


def test_a_matte_change_re_frames_the_same_piece(tmp_path):
    tv = FakeTV()
    app = make(tmp_path, tvs=[tv], fit="matte")
    images = []                                   # what Home Assistant is sent
    app.image_listeners.append(lambda: images.append(Path(app.preview_path).read_bytes()))
    one_pass(app)
    key = app.status.get("key")
    app.set_matte("shadowbox_polar")
    assert tv.matte == "shadowbox_polar"
    one_pass(app)
    assert app.status.get("key") == key           # not a new pick
    assert tv.pushes[-1][1] == "shadowbox_polar"
    assert len(tv.pushes) == 2
    assert images == [tv.pushes[-1][0]]           # the new framing, once
    assert images[0] != tv.pushes[0][0]


def test_repush_sends_the_preview_with_the_matte_it_was_rendered_with(tmp_path):
    tv = FakeTV()
    app = make(tmp_path, tvs=[tv])
    app.repush()
    one_pass(app)
    assert tv.pushes == []                        # nothing shown yet
    one_pass(app)                                 # a scheduled change
    assert len(tv.pushes) == 1
    app.status.update(matte="modern_polar")       # the live matte moves on...
    app.repush()
    one_pass(app)
    assert len(tv.pushes) == 2                    # ...the re-push really happened,
    assert tv.pushes[-1] == (Path(app.preview_path).read_bytes(), "none")   # as rendered


def test_a_collection_change_switches_the_source_and_picks_again(tmp_path):
    src = ReframedSource()
    app = make(tmp_path, source=src)
    app.set_collection("by-the-sea")
    assert src.override == "by-the-sea"
    assert app.status.get("collection") == "by-the-sea"
    assert list(app.intents.take()) == [controller_mod.CHOICE]


def test_the_collection_shown_is_the_pool_the_piece_came_from(tmp_path):
    src = FakeSource([art(1)])
    src.last_pool = "fall"
    app = make(tmp_path, source=src)
    one_pass(app)
    assert app.status.get("showing_collection") == "fall"


# --- favorites -------------------------------------------------------------

def test_a_favorite_needs_something_showing(tmp_path):
    app = make(tmp_path)
    assert app.set_favorite(True) == (False, "Nothing is showing yet")


def test_favoriting_toggles_tells_ha_and_survives_a_restart(tmp_path):
    app = make(tmp_path, arts=[art(1)])
    told = []
    app.state_listeners.append(lambda: told.append(app.snapshot()["favorite"]))
    one_pass(app)
    assert app.set_favorite()[0] and app.snapshot()["favorite_count"] == 1
    assert state_mod.History(100).favorite_arts() == [art(1)]
    assert app.set_favorite()[0] and app.snapshot()["favorite_count"] == 0
    assert told == [True, False]
    assert state_mod.History(100).favorite_arts() == []


def test_the_favorites_collection_shows_only_favorites_and_keeps_going(tmp_path):
    app = make(tmp_path, arts=[art(n) for n in range(1, 9)])
    for n in (3, 5):
        app.history.set_favorite(art(n), True)
    app.set_collection("favorites")
    shown = []
    for _ in range(4):                       # more changes than there are favorites
        app.show_next()
        one_pass(app)
        shown.append(app.status.get("key"))
    assert set(shown[:2]) == {"artic:3", "artic:5"}
    assert shown[2:] == shown[:2]            # then the longest-ago one again
    assert app.status.get("showing_collection") == "favorites"


def test_a_favorite_passes_the_keyword_filter(tmp_path):
    piece = art(1)
    piece.tags = "a storm at sea"
    app = make(tmp_path, arts=[piece], exclude_keywords=("storm",), collection="favorites")
    app.history.set_favorite(piece, True)
    one_pass(app)
    assert app.status.get("key") == "artic:1"


def test_public_domain_only_still_applies_to_favorites(tmp_path):
    piece = art(1)
    piece.public_domain = False
    app = make(tmp_path, arts=[art(2)], collection="favorites")
    app.history.set_favorite(piece, True)
    app.history.set_favorite(art(2), True)
    for _ in range(2):
        app.show_next()
        one_pass(app)
        assert app.status.get("key") == "artic:2"


def test_ha_keeps_the_piece_it_shows_not_one_no_tv_took(tmp_path):
    tv = FakeTV()
    src = FakeSource([art(1)])
    app = make(tmp_path, tvs=[tv], source=src)
    one_pass(app)
    tv.fails, src.arts = True, [art(2)]
    app.show_next()
    one_pass(app)                            # piece 2 reaches no TV; HA still shows 1
    app.set_favorite(True, on_tv=True)
    assert list(app.history.favorites) == ["artic:1"] and app.on_tv_is_favorite()
    tv.fails = False
    app.repush()
    one_pass(app)                            # now it is up
    assert not app.on_tv_is_favorite()
    app.set_favorite(True, on_tv=True)
    assert list(app.history.favorites) == ["artic:1", "artic:2"]


def test_no_favorites_yet_still_changes_the_art(tmp_path):
    app = make(tmp_path, arts=[art(1)], collection="favorites")
    one_pass(app)
    assert app.status.get("key") == "artic:1" and not app.retry_pending


def test_hiding_a_favorite_takes_it_out(tmp_path):
    app = make(tmp_path, arts=[art(1), art(2)])
    one_pass(app)
    key = app.status.get("key")
    app.set_favorite(True)
    app.hide_current()
    assert not app.history.is_favorite(key) and app.history.is_hidden(key)


# --- the schedule from Home Assistant --------------------------------------

def test_a_new_schedule_moves_the_next_change_without_changing_the_art(tmp_path):
    app = make(tmp_path)
    one_pass(app)
    shown = list(app.tvs[0].pushes)
    assert app.set_daily_time("off") and app.set_interval("90")
    [wait] = one_pass(app)
    assert 90 * 60 - 5 <= wait <= 90 * 60
    assert app.tvs[0].pushes == shown


def test_a_schedule_set_while_the_loop_reads_it_is_not_missed(tmp_path):
    """The new time must be used even if it lands between the loop's steps."""
    app = make(tmp_path, daily_time="", interval_minutes=1440)
    one_pass(app)
    take = app.intents.take

    def take_then_set():
        wanted = take()
        app.intents.take = take
        app.set_interval(30)
        return wanted

    app.intents.take = take_then_set
    app.show_next()
    waits = []

    def wait(timeout):
        waits.append(timeout)
        if len(waits) == 1 and app.intents._wake.is_set():
            return                          # woken at once: go round again
        app.stop.set()

    app.intents.wait = wait
    app.run()
    assert waits[-1] <= 30 * 60


@pytest.mark.parametrize("bad", ["0", "1441", "12.5", "soon", ""])
def test_a_bad_interval_is_refused(tmp_path, bad):
    app = make(tmp_path)
    assert not app.set_interval(bad)
    assert app.status.get("interval_minutes") == 1440 and app.intents.take() == {}


@pytest.mark.parametrize("bad", ["24:00", "4pm", "12:60", "1200"])
def test_a_bad_daily_time_is_refused(tmp_path, bad):
    app = make(tmp_path)
    assert not app.set_daily_time(bad)
    assert app.status.get("daily_time") == "04:00" and app.intents.take() == {}


def test_the_schedule_survives_a_restart_until_the_option_changes(tmp_path):
    app = make(tmp_path)
    app.set_daily_time("7:30")
    app.set_interval(45)
    again = make(tmp_path)
    assert (again.status.get("daily_time"), again.status.get("interval_minutes")) == ("07:30", 45)
    changed = make(tmp_path, daily_time="06:00")      # edited in the app's options since
    assert (changed.status.get("daily_time"), changed.status.get("interval_minutes")) \
        == ("06:00", 45)
    back = make(tmp_path)                             # and back: the old one stays gone
    assert back.status.get("daily_time") == "04:00"


class Clock(datetime):
    at = datetime(2026, 12, 30, 3, 59, 59)

    @classmethod
    def now(cls, tz=None):
        return cls.at


def test_an_interval_set_just_before_the_daily_slot_does_not_skip_it(tmp_path, monkeypatch):
    app = make(tmp_path)
    one_pass(app)
    monkeypatch.setattr(controller_mod, "datetime", Clock)
    waits = []

    def wait(timeout):
        waits.append(timeout)
        if len(waits) == 1:
            app.set_interval(90)
        else:
            app.stop.set()

    app.intents.wait = wait
    app.show_next()
    app.run()
    assert waits[1] <= 1


def test_a_schedule_set_as_a_change_comes_due_does_not_swallow_it(tmp_path):
    app = make(tmp_path)
    app.set_interval(90)                              # before the first pass even ran
    one_pass(app)
    assert len(app.tvs[0].pushes) == 1


@pytest.mark.parametrize("damaged", [
    '{"favorites": 1, "recent": 2, "hidden": 3, "settings": 4}',
    '{"favorites": [5, {"source": "a"}, {"source": 1, "id": 2, "image_url": 3}]}',
    '{"settings": {"daily_time": {"value": 42, "option": "04:00"},'
    ' "interval_minutes": {"value": "x", "option": 1440}}}',
    '[]', 'null', '{',
])
def test_a_damaged_state_file_never_stops_the_app(tmp_path, damaged):
    (tmp_path / "state.json").write_text(damaged, encoding="utf-8")
    app = make(tmp_path)
    one_pass(app)
    assert app.tvs[0].pushes and app.status.get("interval_minutes") == 1440
    app.set_favorite(True)
    assert app.snapshot()["favorite_count"] >= 1


# --- colour ----------------------------------------------------------------

def test_a_color_change_switches_the_source_and_picks_again(tmp_path):
    src = ReframedSource()
    app = make(tmp_path, source=src)
    assert app.set_color("Blue") and src.color_override == "blue"
    assert app.status.get("color") == "blue"
    assert list(app.intents.take()) == [controller_mod.CHOICE]
    assert not app.set_color("mauve") and app.status.get("color") == "blue"
    assert app.intents.take() == {}


# --- a collection and a color, one change ----------------------------------

class Timeline:
    """Runs the loop on a fake clock. Each step is (seconds, action), and the
    loop's own sleeps are what moves the clock and plays the steps. The loop stops
    when it would sleep past `until`."""

    def __init__(self, app, monkeypatch, steps, until=60.0, work=0.0):
        self.app, self.now, self.until, self.work = app, 0.0, until, work
        self.steps = sorted(steps, key=lambda step: step[0])
        self.changes: list[tuple[float, str]] = []
        monkeypatch.setattr(controller_mod.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(app.intents._wake, "wait", self._sleep)
        for name in ("_cycle", "_show_link", "_remat", "_repush"):
            monkeypatch.setattr(app, name, self._record(name))

    def _record(self, name):
        def act(*_args):
            self.changes.append((self.now, name))
            self._advance(self.now + self.work)
            return True
        return act

    def _advance(self, to):
        while self.steps and self.steps[0][0] <= to:
            at, action = self.steps.pop(0)
            self.now = max(self.now, at)
            action()
        self.now = to

    def _sleep(self, timeout):
        wake, end = self.app.intents._wake, self.now + timeout
        while not wake.is_set():
            if self.steps and self.steps[0][0] <= end:
                self._advance(self.steps[0][0])
            elif end > self.until:
                self.app.stop.set()
                return
            else:
                self.now = end
                return

    def run(self):
        self.app.run()
        assert self.changes.pop(0) == (0.0, "_cycle")        # the first pass
        return self.changes


SETTLE = controller_mod.SETTLE_SECONDS


@pytest.fixture
def play(tmp_path, monkeypatch):
    def run(steps, **kw):
        app = make(tmp_path, source=ReframedSource(), daily_time="",
                   interval_minutes=kw.pop("interval_minutes", 1440))
        steps = [(at, lambda name=name, args=args: getattr(app, name)(*args))
                 for at, name, *args in steps]
        return Timeline(app, monkeypatch, steps, **kw).run()
    return run


def test_one_choice_changes_the_art_once_it_settles(play):
    assert play([(10, "set_color", "blue")]) == [(10 + SETTLE, "_cycle")]


@pytest.mark.parametrize("first, second", [
    (("set_collection", "nocturnes-moonlight"), ("set_color", "blue")),
    (("set_color", "blue"), ("set_collection", "nocturnes-moonlight")),
])
def test_a_collection_and_a_color_change_the_art_once(play, first, second):
    """Counted from the last choice, in either order."""
    assert play([(10, *first), (16, *second)]) == [(16 + SETTLE, "_cycle")]


def test_choices_far_apart_change_the_art_twice(play):
    assert play([(10, "set_collection", "by-the-sea"), (30, "set_color", "blue")]) == [
        (10 + SETTLE, "_cycle"), (30 + SETTLE, "_cycle")]


@pytest.mark.parametrize("action, change", [
    (("show_next",), "_cycle"),
    (("queue_link", "https://www.reframed.gallery/a/b"), "_show_link"),
])
def test_next_and_a_link_do_not_wait_and_take_the_choice_with_them(play, action, change):
    assert play([(10, "set_color", "blue"), (11, *action)]) == [(11, change)]
    assert play([(10, *action)]) == [(10, change)]


@pytest.mark.parametrize("action", [
    ("set_matte", "modern_polar"), ("set_interval", 90), ("repush",)])
def test_other_requests_do_not_cut_a_choice_short(play, action):
    assert play([(10, "set_collection", "by-the-sea"), (11, *action),
                 (12, "set_color", "blue")]) == [(12 + SETTLE, "_cycle")]


def test_a_refused_color_does_not_make_a_choice_wait_longer(play):
    assert play([(10, "set_color", "blue"), (12, "set_color", "mauve")]) == [
        (10 + SETTLE, "_cycle")]


def test_choices_made_while_the_art_is_changing_make_one_more_change(play):
    """Each change takes 20 s here; the first pass is over at 20."""
    assert play([(30, "show_next"), (32, "set_collection", "by-the-sea"),
                 (49, "set_color", "blue")], work=20, until=120) == [
        (30, "_cycle"), (49 + SETTLE, "_cycle")]


def test_a_choice_just_before_a_scheduled_change_makes_one_change(play):
    assert play([(3599, "set_color", "blue")], interval_minutes=60, until=3700) == [
        (3599 + SETTLE, "_cycle")]


def test_shutdown_does_not_wait_for_a_choice_or_act_on_it(play):
    assert play([(10, "set_color", "blue"), (11, "shutdown")]) == []


def test_shutdown_can_interrupt_the_loop_while_it_holds_the_lock(tmp_path):
    """SIGTERM is handled on the loop's own thread, wherever it happens to be."""
    app = make(tmp_path)
    app.set_color("blue")
    clear = app.intents._wake.clear

    def shutdown_then_clear():
        app.shutdown()
        clear()

    app.intents._wake.clear = shutdown_then_clear
    assert app.intents._settling() == 0.0
