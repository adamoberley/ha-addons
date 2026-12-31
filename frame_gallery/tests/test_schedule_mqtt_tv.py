"""Schedule arithmetic, the MQTT entity contract, and the TV art library.

Run from the repo root: ``python -m pytest frame_gallery/tests``
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import mqtt_ctl
import schedule
import tv as tv_mod
from controller import Status

# --- schedule ---------------------------------------------------------------

AT = datetime(2026, 11, 27, 3, 30)


@pytest.mark.parametrize(("spec", "now", "inside"), [
    ("", AT, True),
    ("07:00-23:00", AT, False),
    ("07:00-23:00", AT.replace(hour=12), True),
    ("22:00-06:00", AT, True),                    # crosses midnight
    ("22:00-06:00", AT.replace(hour=12), False),
    ("08:00-08:00", AT, True),                    # zero-length = always
    ("nonsense", AT, True),
    ("25:00-26:00", AT, True),                    # out of range = always
])
def test_active_hours(spec, now, inside):
    assert schedule.within_active_hours(spec, now) is inside


def test_seconds_until_today_and_tomorrow():
    assert schedule.seconds_until("04:00", AT) == 30 * 60
    assert schedule.seconds_until("03:00", AT) == 23 * 3600 + 30 * 60
    assert schedule.seconds_until("03:30", AT) == 24 * 3600    # exactly now = tomorrow
    just_before = AT.replace(hour=3, minute=59, second=59)
    assert schedule.seconds_until("04:00", just_before) == 24 * 3600 + 1   # jitter = the slot


@pytest.mark.parametrize("bad", ["", "4", "24:00", "ab:cd"])
def test_seconds_until_without_a_usable_time(bad):
    assert schedule.seconds_until(bad, AT) is None


# --- MQTT ------------------------------------------------------------------

def test_discovery_keeps_the_entity_ids_existing_installs_have():
    configs = dict(mqtt_ctl.discovery_messages())
    assert {topic: c["unique_id"] for topic, c in configs.items()} == {
        "homeassistant/sensor/reframed_gallery/source/config": "reframed_gallery_art_source",
        "homeassistant/sensor/reframed_gallery/current/config": "reframed_gallery_current_art",
        "homeassistant/image/reframed_gallery/image/config": "reframed_gallery_current_image",
        "homeassistant/button/reframed_gallery/next/config": "reframed_gallery_next",
        "homeassistant/select/reframed_gallery/collection/config": "reframed_gallery_collection",
        "homeassistant/select/reframed_gallery/matte/config": "reframed_gallery_matte",
        "homeassistant/text/reframed_gallery/link/config": "reframed_gallery_show_link",
        "homeassistant/button/reframed_gallery/hide/config": "reframed_gallery_hide",
        "homeassistant/switch/reframed_gallery/favorite/config": "reframed_gallery_favorite",
        "homeassistant/select/reframed_gallery/color/config": "reframed_gallery_color",
        "homeassistant/number/reframed_gallery/interval/config": "reframed_gallery_interval",
        "homeassistant/text/reframed_gallery/daily_time/config": "reframed_gallery_daily_time",
    }
    for c in configs.values():
        assert c["object_id"] == c["unique_id"]
        assert c["availability_topic"] == mqtt_ctl.AVAIL


def test_no_matte_is_never_offered_to_ha_as_none():
    """HA's MQTT select treats the payload "none" as no option selected."""
    assert "none" not in mqtt_ctl.MATTE_OPTIONS
    assert mqtt_ctl._matte_to_ha("none") == "off"
    assert mqtt_ctl._matte_from_ha("off") == "none"
    assert mqtt_ctl._matte_from_ha("modern_polar") == "modern_polar"


class FakeApp:
    def __init__(self):
        self.calls = []
        self.status = Status(collection="seasonal", matte="none", color="any",
                             interval_minutes=1440, daily_time="04:00", favorite=False)
        self.preview_path = "/nonexistent/last.jpg"

    def show_next(self):
        self.calls.append("next")

    def hide_current(self):
        self.calls.append("hide")
        return True, "hidden"

    def snapshot(self):
        return self.status.snapshot()

    def on_tv_is_favorite(self):
        return self.status.get("favorite")

    def set_favorite(self, on, *, on_tv):
        assert on_tv                             # HA means the piece HA shows
        self.calls.append(("favorite", on))
        return True, "kept"

    def set_color(self, color):
        self.calls.append(("color", color))
        return True

    def set_interval(self, minutes):
        self.calls.append(("interval", minutes))
        return True

    def set_daily_time(self, at):
        self.calls.append(("daily", at))
        return True

    def set_collection(self, slug):
        self.calls.append(("collection", slug))

    def set_matte(self, matte):
        self.calls.append(("matte", matte))

    def queue_link(self, url):
        self.calls.append(("link", url))
        return url.startswith("https://www.reframed.gallery/"), "msg"


class FakeClient:
    def __init__(self):
        self.published = []
        self.retained = {}

    def publish(self, topic, payload, retain=False):
        self.published.append((topic, payload))
        if retain:
            self.retained[topic] = payload


def message(topic, payload):
    return SimpleNamespace(topic=topic, payload=payload.encode())


@pytest.fixture
def ctl():
    c = mqtt_ctl.MqttCtl(SimpleNamespace(collection="seasonal", source="reframed"), FakeApp())
    c.client = FakeClient()
    return c


def test_commands_reach_the_gallery_and_echo_state(ctl):
    ctl._on_message(None, None, message(mqtt_ctl.NEXT_CMD, "PRESS"))
    ctl._on_message(None, None, message(mqtt_ctl.HIDE_CMD, "PRESS"))
    ctl._on_message(None, None, message(mqtt_ctl.SEL_CMD, "fall"))
    ctl._on_message(None, None, message(mqtt_ctl.MATTE_CMD, "off"))
    assert ctl.app.calls == ["next", "hide", ("collection", "fall"), ("matte", "none")]
    assert (mqtt_ctl.SEL_STATE, "fall") in ctl.client.published
    assert (mqtt_ctl.MATTE_STATE, "off") in ctl.client.published


def test_an_old_none_matte_command_still_turns_the_matte_off(ctl):
    ctl._on_message(None, None, message(mqtt_ctl.MATTE_CMD, "none"))
    assert ctl.app.calls == [("matte", "none")]
    assert ctl.client.published[-1] == (mqtt_ctl.MATTE_STATE, "off")


def test_only_accepted_links_are_echoed(ctl):
    ctl._on_message(None, None, message(mqtt_ctl.LINK_CMD, "https://example.com/"))
    ctl._on_message(None, None, message(mqtt_ctl.LINK_CMD,
                                        "https://www.reframed.gallery/a/b"))
    echoed = [p for t, p in ctl.client.published if t == mqtt_ctl.LINK_STATE]
    assert echoed == ["https://www.reframed.gallery/a/b"]


def test_connect_announces_everything_and_publishes_current_selects(ctl):
    client = FakeClient()
    client.subscribe = lambda topics: setattr(client, "subscribed", topics)
    ctl._on_connect(client, None, None, 0)
    topics = [t for t, _ in client.published]
    assert sum(t.endswith("/config") for t in topics) == len(mqtt_ctl.ENTITIES)
    assert (mqtt_ctl.MATTE_STATE, "off") in client.published
    assert (mqtt_ctl.SEL_STATE, "seasonal") in client.published
    assert {t for t, _ in client.subscribed} == {
        c["command_topic"] for _, c in mqtt_ctl.discovery_messages() if "command_topic" in c}


def test_the_new_controls_reach_the_gallery(ctl):
    for topic, payload in ((mqtt_ctl.FAV_CMD, "ON"), (mqtt_ctl.FAV_CMD, "OFF"),
                           (mqtt_ctl.FAV_CMD, "maybe"), (mqtt_ctl.COLOR_CMD, "blue"),
                           (mqtt_ctl.INTERVAL_CMD, "90"), (mqtt_ctl.DAILY_CMD, "off")):
        ctl._on_message(None, None, message(topic, payload))
    assert ctl.app.calls == [("favorite", True), ("favorite", False), ("color", "blue"),
                             ("interval", "90"), ("daily", "off")]


def test_every_published_state_is_one_ha_accepts(ctl):
    """HA drops a state that isn't among a select's options or doesn't match a
    text's pattern, and an empty retained payload only clears the topic."""
    configs = {c["state_topic"]: c for _, c in mqtt_ctl.discovery_messages()
               if "state_topic" in c}
    for daily in ("04:00", "4:00", "", "4am"):        # as typed into the app's option
        ctl.app.status.update(daily_time=daily, favorite=True)
        ctl.client.published.clear()
        ctl.publish_states()
        sent = dict(ctl.client.published)
        assert sent[mqtt_ctl.FAV_STATE] == "ON"
        assert sent[mqtt_ctl.COLOR_STATE] in configs[mqtt_ctl.COLOR_STATE]["options"]
        assert 1 <= int(sent[mqtt_ctl.INTERVAL_STATE]) <= 1440
        assert re.match(configs[mqtt_ctl.DAILY_STATE]["pattern"], sent[mqtt_ctl.DAILY_STATE])
    assert sent[mqtt_ctl.DAILY_STATE] == "off"


def test_the_color_choices_match_the_app_option():
    from sources.reframed import COLORS
    config = (Path(__file__).resolve().parents[1] / "config.yaml").read_text(encoding="utf-8")
    assert f'color: "list({"|".join(["any", *COLORS])})"' in config


def test_every_collection_the_app_picks_by_itself_is_offered():
    from sources import reframed
    slugs = set(reframed._WEATHER_SLUGS.values()) | {
        reframed._seasonal_slug(datetime(2026, m, 1), "north") for m in range(1, 13)}
    assert slugs <= set(mqtt_ctl.SELECT_OPTIONS)
    assert len(mqtt_ctl.SELECT_OPTIONS) == len(set(mqtt_ctl.SELECT_OPTIONS))
    assert "unveiled" not in mqtt_ctl.SELECT_OPTIONS      # the site's nudes


def test_a_collection_we_do_not_list_is_still_a_valid_option(ctl):
    """HA shows a select as unknown when its state isn't one of the options."""
    ctl.app.status.update(collection="brand-new-collection")
    client = FakeClient()
    client.subscribe = lambda topics: None
    ctl._on_connect(client, None, None, 0)
    sent = dict(client.published)
    config = json.loads(sent["homeassistant/select/reframed_gallery/collection/config"])
    assert sent[mqtt_ctl.SEL_STATE] in config["options"]


def test_the_configured_collection_stays_offered_after_switching_away(ctl):
    ctl.opts.collection = "brand-new-collection"
    ctl.app.status.update(collection="fall")
    client = FakeClient()
    client.subscribe = lambda topics: None
    ctl._on_connect(client, None, None, 0)
    sent = dict(client.published)
    config = json.loads(sent["homeassistant/select/reframed_gallery/collection/config"])
    assert "brand-new-collection" in config["options"]
    assert config["options"].count("fall") == 1
    assert sent[mqtt_ctl.SEL_STATE] == "fall"


def test_the_artwork_image_is_published_dashboard_sized(ctl, tmp_path):
    ctl.app.preview_path = str(tmp_path / "last.jpg")
    Image.effect_noise((3840, 2160), 60).convert("RGB").save(ctl.app.preview_path)
    ctl.publish_current(ART, {})
    data = dict(ctl.client.published)[mqtt_ctl.CUR_IMAGE]
    with Image.open(BytesIO(data)) as img:
        assert (img.format, img.size) == ("JPEG", (1280, 720))


def test_a_missing_preview_still_publishes_the_title(ctl, tmp_path):
    ctl.app.preview_path = str(tmp_path / "nothing.jpg")
    ctl.publish_current(ART, {})
    sent = dict(ctl.client.published)
    assert sent[mqtt_ctl.CUR_STATE] == "T" and mqtt_ctl.CUR_IMAGE not in sent


ART = SimpleNamespace(title="T", artist="A", year="1", medium="m", movement="v",
                      description="d", credit="c", source="s")


def test_art_source_is_a_read_only_sensor():
    config = dict(mqtt_ctl.discovery_messages())[
        "homeassistant/sensor/reframed_gallery/source/config"]
    assert config["state_topic"] == mqtt_ctl.SOURCE_STATE
    assert "command_topic" not in config
    assert mqtt_ctl.SOURCE_STATE not in mqtt_ctl.COMMANDS


@pytest.mark.parametrize("configured_source", ["reframed", "artic"])
def test_art_source_is_retained_and_republished_on_connect(ctl, configured_source):
    ctl.opts.source = configured_source

    for _ in range(2):
        client = FakeClient()
        client.subscribe = lambda topics: None
        ctl._on_connect(client, None, None, 0)
        assert client.retained[mqtt_ctl.SOURCE_STATE] == configured_source


@pytest.mark.parametrize("configured_source", ["reframed", "artic"])
def test_art_source_does_not_follow_the_current_favorite(ctl, configured_source):
    ctl.opts.source = configured_source
    ctl.client.subscribe = lambda topics: None
    ctl._on_connect(ctl.client, None, None, 0)

    other_source = "artic" if configured_source == "reframed" else "reframed"
    favorite = SimpleNamespace(**{**vars(ART), "source": other_source})
    ctl.app.status.update(collection="favorites")
    ctl.publish_current(favorite, {"collection": "favorites"})

    attrs = json.loads(dict(ctl.client.published)[mqtt_ctl.CUR_ATTR])
    assert attrs["source"] == other_source
    assert ctl.client.retained[mqtt_ctl.SOURCE_STATE] == configured_source


def test_current_art_attributes(ctl):
    ctl.publish_current(ART, {"collection": "fall", "matte": "none"})
    attrs = json.loads(dict(ctl.client.published)[mqtt_ctl.CUR_ATTR])
    assert attrs["collection"] == "fall" and attrs["year"] == "1"


# --- the TV art library -----------------------------------------------------

class FakeArt:
    def __init__(self, fail_delete=(), unconfirmed=()):
        self.n = 0
        self.deleted: list[str] = []
        self.fail_delete = set(fail_delete)
        self.unconfirmed = set(unconfirmed)     # delete() answers False for these

    def upload(self, data, **kw):
        self.n += 1
        return f"MY_F{self.n:04d}"

    def get_artmode(self):
        return "on"

    def select_image(self, cid, show=True):
        pass

    def delete(self, cid):
        if cid in self.fail_delete:
            raise OSError("busy")
        if cid in self.unconfirmed:
            return False
        self.deleted.append(cid)
        return True


@pytest.fixture
def frame(tmp_path, monkeypatch):
    def build(size):
        t = tv_mod.FrameTV("10.0.0.5", library_size=size)
        t.state_file = str(tmp_path / f"state-{size}.json")
        t.state = t._load_state()
        return t
    return build


def test_size_one_replaces_yesterdays_art(frame):
    t, art = frame(1), FakeArt()
    for _ in range(3):
        t._upload_and_select(art, b"x", "none")
    assert art.deleted == ["MY_F0001", "MY_F0002"]
    assert t.state["library"] == ["MY_F0003"]


def test_size_n_keeps_the_last_n(frame):
    t, art = frame(3), FakeArt()
    for _ in range(5):
        t._upload_and_select(art, b"x", "none")
    assert art.deleted == ["MY_F0001", "MY_F0002"]
    assert t.state["library"] == ["MY_F0003", "MY_F0004", "MY_F0005"]


def test_size_zero_keeps_every_piece(frame):
    t, art = frame(0), FakeArt()
    for _ in range(5):
        t._upload_and_select(art, b"x", "none")
    assert art.deleted == []
    assert len(t.state["library"]) == 5


def test_a_failed_delete_is_retried_on_the_next_push(frame):
    t, art = frame(1), FakeArt(fail_delete={"MY_F0001"})
    t._upload_and_select(art, b"x", "none")
    t._upload_and_select(art, b"x", "none")
    assert t.state["pending_deletes"] == ["MY_F0001"]
    art.fail_delete.clear()
    t._upload_and_select(art, b"x", "none")
    assert art.deleted == ["MY_F0001", "MY_F0002"]
    assert t.state["pending_deletes"] == []


def test_keep_all_does_not_drain_deletes_queued_under_an_earlier_limit(frame):
    t, art = frame(1), FakeArt(fail_delete={"MY_F0001"})
    t._upload_and_select(art, b"x", "none")
    t._upload_and_select(art, b"x", "none")           # MY_F0001's delete fails
    assert t.state["pending_deletes"] == ["MY_F0001"]
    t.library_size = 0                                  # restarted with keep-all
    art.fail_delete.clear()
    t._upload_and_select(art, b"x", "none")
    assert art.deleted == []
    assert t.state["pending_deletes"] == ["MY_F0001"]   # kept for a later limit


def test_an_unconfirmed_delete_is_retried_then_given_up(frame):
    t, art = frame(1), FakeArt(unconfirmed={"MY_F0001"})
    t._upload_and_select(art, b"x", "none")
    for _ in range(tv_mod.MAX_DELETE_ATTEMPTS - 1):
        t._upload_and_select(art, b"x", "none")
        assert "MY_F0001" in t.state["pending_deletes"]
    t._upload_and_select(art, b"x", "none")
    assert "MY_F0001" not in t.state["pending_deletes"]
    assert "MY_F0001" not in t.state["delete_attempts"]
