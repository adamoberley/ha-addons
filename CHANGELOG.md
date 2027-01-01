# Changelog

## REFRAMED Gallery 0.11.0 — 2027-01-01

- **New Art source sensor**: whether the app is set to `reframed` or `artic`, so a
  dashboard can show only the controls that source uses. It follows the app's setting,
  not the piece that's showing, so a favorite from the other source doesn't change it.

Contributed by @Interstellar0verdrive
([#44](https://github.com/adamoberley/ha-addons/pull/44)).

## REFRAMED Gallery 0.10.0 — 2026-12-30

- **Favorites.** Press the heart on the panel, or turn on the new Favorite switch in
  Home Assistant, to keep the piece that's showing. Pick the new `favorites`
  collection to see only those, with either art source. Hiding a piece takes it out.
- **Color.** A new Color select (and app option) narrows the collection to one of the
  site's 14 colors, to match a room. If a collection has nothing in that color, it is
  shown in any color. A big color takes up to a minute to look up the first time.
- **Set the schedule from Home Assistant**: a Change interval number and a Daily switch
  time (`off` goes by the interval). They survive restarts and updates. If you change
  the same setting in the app's own options later, that wins.

All suggested by @Interstellar0verdrive
([#41](https://github.com/adamoberley/ha-addons/issues/41)).

## REFRAMED Gallery 0.9.0 — 2026-12-30

- **The reframed.gallery collections are all in the Home Assistant Collection select.**
  It offered 12 of them; it now has 84, from `abstract-expressionism` to
  `witness`. Left out is `unveiled`, the site's nudes. That one, or a collection
  added to the site later, still works when typed into the app's Collection option.
- **New Current Art image entity**: the piece on your TV, for a dashboard picture
  card. Home Assistant gets the picture from the app itself, so it works offline.

Both suggested by @Interstellar0verdrive
([#41](https://github.com/adamoberley/ha-addons/issues/41)).

## REFRAMED Gallery 0.8.2 — 2026-11-28

**Ships as a prebuilt image**: installs and updates download a ready-made image
instead of building it on your Home Assistant box, and backups no longer include the
image, only the app's own settings and data. Options and saved state carry over.

## Local Faces 0.10.1 — 2026-11-28

**Ships as a prebuilt image**: installs and updates download a ready-made image
instead of building it on your Home Assistant box, and backups no longer include the
image, only the app's own settings and data. Options and saved state carry over.

## LedFX 1.7.4 — 2026-11-28

**Ships as a prebuilt image**: installs and updates download a ready-made image
instead of building it on your Home Assistant box, and backups no longer include the
image, only the app's own settings and data. Options and saved state carry over.

## Hue Entertainment 0.6.3 — 2026-11-28

**Ships as a prebuilt image**: installs and updates download a ready-made image
instead of building it on your Home Assistant box, and backups no longer include the
image, only the app's own settings and data. Options and saved state carry over.

## REFRAMED Gallery 0.8.1 — 2026-11-28

**Art reaches the TV again, and a silent TV can't freeze the app**: when the
Frame's Art app stopped answering (Vetro's "MultiScreen" quick win had turned off
a Samsung service it needs), changes hung for hours and blocked everything else.
Every wait on the TV now ends on time, a change no TV took is retried in 15
minutes, and the log says in words what the TV did.

## REFRAMED Gallery 0.8.0 — 2026-11-27

**Keep every piece on the TV**: `library_size` `0` keeps all past art on the
Frame (1 = replace yesterday's, N = keep the last N). A failed change is retried
in 15 minutes instead of a day, and the HA Matte select shows `off` instead of
*unknown*. The app's code was restructured and its tests doubled; entities,
options and saved state carry over unchanged.

## REFRAMED Gallery 0.7.2 — 2026-11-27

**Art changes again**: a damaged image on reframed.gallery stopped every change
with "image file is truncated". Images are now checked before use and a damaged
one is skipped, and a collection that has shown everything repeats its
longest-ago piece instead of going blank.

## REFRAMED Gallery 0.7.1 — 2026-10-08

**Art shows up again**: reframed.gallery moved its images to a new CDN and the
app stopped finding any. It now reads each page's artwork data and pulls the
full-resolution 4K original. No-repeat history and the hidden list carry over.

## Hue Entertainment 0.6.2 — 2026-10-04

**Bulbs come back properly even right after the app starts**: a zone armed
before its bulbs had reported never restored them, leaving them almost off.
Arming now reads any bulb whose state isn't known yet. This replaces 0.6.1's
restore check, which addressed the wrong cause.

## Hue Entertainment 0.6.1 — 2026-10-04

**Bulbs come back properly after a session**: the relaying bulb could
occasionally keep the closing frame's near-black level. Restores are now read
back and resent to any bulb that didn't take them.

## Hue Entertainment 0.6.0 — 2026-10-04

**Zones keep working when a proxy bulb is powered off**: the app follows
zigbee2mqtt's availability reports and relays through the strongest online bulb
instead of leaving the zone dark. Adaptive Lighting is detected from the entity
registry, so renamed switches are found, and a switch saved in the panel no
longer goes stale when it's renamed. The panel also says why a room that's
receiving frames isn't streaming.

## Hue Entertainment 0.5.0 — 2026-10-02

**LedFX devices stay put, and zones stop fighting** (#30): a zone under 10 fps
no longer gets its LedFX device recreated (and its effect reset) on every pass,
because LedFX rounds rates up and the app now allows for that. Real changes are
applied in place. A freshly armed zone gets its full idle timeout instead of
inheriting a minutes-old frame, a LedFX stream can no longer take the bulbs
from the zone that's streaming, and saving one room leaves the others running.

## Local Faces 0.10.0 — 2026-09-30

**Faces are confirmed across frames before they're reported**, Frigate-style:
someone must match in two of a camera's last three frames, with the score
averaged across them, before they're logged, notified or marked present — so a
single bad frame can't put the wrong name on someone.

## Local Faces 0.9.0 — 2026-09-30

**A face library for every person** (#24): see each saved face, with the blurry
ones and the ones that don't match flagged, and remove or reassign a single
sample instead of deleting the person. Blurry captures are caught by a small
face-quality model before they're enrolled, and presence sensors gain a plain
`person` attribute and timezone-aware timestamps.

## Local Faces 0.8.0 — 2026-09-30

**Use your Home Assistant cameras, and only look when something happens.** A
camera can be an HA camera entity (no RTSP URL or password in the options), and
with `trigger_entities` — the doorbell's person sensor, a motion sensor — it's
only analyzed while one is on, starting within milliseconds and costing nothing
the rest of the time. Every sighting also fires a `local_faces_recognized` event
for automations.

## LedFX 1.7.3 — 2026-09-30

**Audio-reactive effects work over Sendspin again** (#23): audio connected and
decoded, but was discarded as "late" because LedFX compared times from two
different clocks. The image now patches both comparisons to the Sendspin
client's clock, and logs if audio is ever dropped for being seconds late.

## Local Faces 0.7.1 — 2026-09-30

**Fixes the crash on start in 0.7.0** (#21): with *One sensor per person* on,
the app exited before the dashboard came up. Person sensors also now reliably
appear after a restart or broker reconnect, and nobody is left stuck "present"
from before the app stopped.

## Hue Entertainment 0.4.0 — 2026-09-09

**The panel now shows what's actually happening.** Every zone card carries one
line of live state — the DDP frames arriving from LedFX, the Zigbee frames going
out, how long since the last frame — plus each bulb's Zigbee **signal** with a ★
on the strongest in the room. Those are the numbers every "nothing moves" or "it
stutters" question needs, and none of them were visible before: a zone nothing
has ever streamed to now says *no DDP yet on :4049 — point a LedFX device here*
instead of just sitting there. Values are patched in place, so a card you're
editing keeps its unsaved changes.

## Local Faces 0.7.0 — 2026-09-09

**A presence sensor for every person, and the app finds the posters for you.**

- `binary_sensor.local_faces_<name>` is on while that person has been seen
  recently (`last_seen`, `camera`, `score` attributes), so "when Alex gets home"
  is a plain state trigger. Entities appear as you enroll and are deleted from
  Home Assistant when you remove someone — no restart either way. New options:
  **One sensor per person** and **Presence timeout**.
- **"Probably not a person"** — a face that keeps appearing in the same spot with
  the same embedding for half an hour or more is a picture, not an arrival. The
  dashboard offers it up with its thumbnail and how long it's been sitting there:
  one click ignores it (and clears its past sightings), one click keeps it for
  good. You no longer have to notice the problem first.
- Ignoring a face that matches an **enrolled person** is now refused, and such
  faces are never suggested — the embeddings are the same face, so it would have
  stopped the real person being recognized.

## REFRAMED Gallery 0.7.0 — 2026-09-09

**"Never show this."** Curated doesn't mean *to your taste*, and until now the
only way to get rid of one particular piece was to guess a keyword filter that
excluded it. One press on the panel now retires the piece for good and picks a
replacement immediately; the hidden list is kept in `/data` beside the no-repeat
history, and the panel shows the count with an **Un-hide all** beside it. A new
**Hide current art** button entity does the same from Home Assistant, for a
dashboard tile or a voice assistant.


## Local Faces 0.6.1 — 2026-09-09

**Notifications no longer hold up recognition.** The push was sent inline, so a
notify service that answered slowly (or timed out) stalled the recognition loop
— every camera waited behind it. Sending now happens on a background worker with
a bounded queue: if a service is wedged, alerts are dropped rather than cameras
going blind. The MQTT client also declares its callback API version, so the app
runs on paho-mqtt 2.x as well as 1.x.

## Hue Entertainment 0.3.2 — 2026-09-09

**A zone armed with nothing streaming never let go.** Arming from the Home
Assistant switch (or the panel's test button) while LedFX was sending nothing
left the zone armed indefinitely — switch stuck on, and the room's Adaptive
Lighting switch held off — because the idle timeout only started counting at the
*first* DDP frame. Idleness is now measured from the arm when no frame has
arrived, so the zone disarms after `idle_timeout_s`, restores the bulbs and hands
Adaptive Lighting back.

## REFRAMED Gallery 0.6.1 — 2026-09-09

Housekeeping: the MQTT client declares its callback API version, so the app runs
on paho-mqtt 2.x as well as 1.x, and the app now ships its own `CHANGELOG.md` so
Home Assistant shows release notes in the store. No change to the entities or the
art.

## Repo-wide — 2026-09-09

Not a release of its own; the pass that produced the three above.

- **Every app ships a `CHANGELOG.md`**, back-filled from this file, so all four
  show release notes in the Home Assistant store.
- **CI + tests.** GitHub Actions now runs ruff, the test suite, and a manifest
  parse on every push and PR. `tests/test_repo_consistency.py` checks that each
  app's manifest version, README row and both changelogs agree, that every option
  has a schema entry *and* a translated label, and that `build.yaml` arches match
  the manifest — the README version table had silently drifted three LedFX
  releases behind, and LedFX's *Sendspin audio delay* option had no label in the
  config UI (both fixed). The repo is ruff-clean.

## Local Faces 0.6.0 — 2026-09-08

**Ignore the faces that aren't people.** A poster, a photo frame, a paused TV, the
artwork on an arcade cabinet: real faces that never move, and every one of them
kept filling *Recent sightings* with unknown arrivals
([#13](https://github.com/adamoberley/ha-addons/issues/13)). Hit **Ignore** on
such a sighting (or on a deliberate capture) and it's matched and then dropped —
out of the log, the sensors and the notifications — plus its existing sightings
are cleared, so the history you were trying to clean up goes too. The list holds
as many entries as you like, each with as many patterns as you care to add, and
an enrolled person can never be ignored by mistake. Ignored faces show as grey
*ignored* boxes in the live view, and cameras report an `ignored_faces` attribute.

## Hue Entertainment 0.3.1 — 2026-09-08

**Auto zones found no rooms.** Area discovery aborted with `too many values to
unpack (expected 2)` on every attempt — including *Rescan rooms* — leaving a
correctly configured Hue setup with no zones
([#12](https://github.com/adamoberley/ha-addons/issues/12)). Home Assistant's
device registry is shared by every integration on the box, and one entry that
didn't match the documented shape took the whole pass down with it. Discovery is
now shape-tolerant (unreadable entries are skipped and named, Zigbee addresses
found by pattern), also honors rooms assigned on the *entity* instead of the
device, and the sidebar panel now shows *why* no rooms came back rather than
always blaming missing color bulbs.

## LedFX 1.7.2 — 2026-09-08

**Sendspin audio couldn't connect at all.** Every attempt failed before it reached
the network with `SendspinClient.__init__() got an unexpected keyword argument
'client_id'`, so the lights never heard Music Assistant
([#11](https://github.com/adamoberley/ha-addons/issues/11)). `aiosendspin` 7.0
replaced the client's `client_id` with an X25519 identity plus a pairing store, and
LedFX still asks for a bare `aiosendspin>=4.0.0` — so any image built after 7.0
shipped got an incompatible library. Now pinned to `aiosendspin==6.1.1` (the range
upstream LedFX itself caps to), and the build *verifies* the client API so a future
dependency drift fails loudly instead of shipping silent-audio lights. **Rebuild
the app** after updating so the image picks up the pin.

Also: the *Sendspin audio delay* option finally has a name and a description in
the Home Assistant config UI instead of showing as a bare key.


## REFRAMED Gallery 0.6.0 — 2026-08-01

Two things you asked the gallery for: show *this* piece, and stop throwing the old
ones away.

- **Show a specific piece by link** — paste a
  [reframed.gallery](https://www.reframed.gallery) artwork URL into the new **Show
  a specific piece** box on the panel and that exact piece goes up now. Any form of
  the link works (with or without `https://`/`www.`, or just `/artist/artwork`), and
  a link that isn't an artwork page is refused immediately instead of blanking the
  TV. An explicit request skips the collection, the keyword filter and the
  no-repeat window — but still joins the history, so the random picker won't come
  straight back to it. The piece holds until the next scheduled change.
- **New `text.reframed_gallery_show_link` entity** — the same thing from Home
  Assistant, so an automation can put a favourite piece up for a birthday or a
  holiday (`text.set_value` with the URL). Only accepted links are echoed back, so
  the entity never shows a URL the app refused.
- **`library_size` option — keep past days on the TV** — how many pieces stay in
  the Frame's own art library. `1` (the default) keeps the original
  replace-in-place behaviour; `7` keeps a week you can browse back through with the
  remote, deleting the oldest as each new one arrives. Shrinking the number evicts
  the surplus on the next push, a failed delete is still retried, and the app only
  ever deletes images it uploaded itself — your own art and Art Store pieces are
  untouched.
- **Panel chips for both** — a *Your link* chip when the current piece came from a
  link, and *Keeps N on TV* when the library is bigger than one.

## Hue Entertainment 0.3.0 — 2026-07-02

Zero-config setup: zones now build themselves from your Home Assistant rooms
(color Hue bulbs grouped by area, Adaptive Lighting switch auto-detected), and
a new sidebar panel handles the human parts — pixel order with a per-bulb
Blink identifier, proxy choice, fps/brightness, enable toggles, and a
test-stream button. Edits apply live.

## Hue Entertainment 0.2.0 — 2026-07-02

LedFX auto-provisioning: the app now creates one matching DDP device per zone
in LedFX through its API — configure zones once, pick effects in LedFX, done.
New `ledfx_url` / `ledfx_ddp_target` options (empty URL disables it).

## Hue Entertainment 0.1.0 — 2026-07-02

New app: stream LedFX effects to Philips Hue Zigbee bulbs on zigbee2mqtt at
20–25 fps — no Hue Bridge — via the reverse-engineered Hue Entertainment
protocol (one Zigbee frame per zone per tick through Z2M's `zclcommand`
passthrough, re-broadcast by a proxy bulb). Per-room zones (up to 10 bulbs),
one `Hue Entertainment <zone>` switch each, automatic start/stop around the DDP
stream, Adaptive Lighting pause/resume, and full bulb-state restore.

## REFRAMED Gallery 0.5.0 — 2026-06-25

A feature pass inspired by [Docent](https://github.com/danmunz/docent) — richer
art info, a reworked panel, sturdier TV pushing, TV-rendered mattes, and
weather-aware art. No LLMs, no API keys, no captions burned into the image.

- **Richer artwork details** — the Art Institute source now also pulls **year,
  medium, and movement**, surfaced on the panel and in the *Current Art* sensor's
  attributes. Title / artist / year become quiet **Wikipedia "learn more" links**
  on the panel (hover to reveal) — context without altering the artwork.
- **Reworked control panel** — a larger hero preview; a full caption
  (title · artist · year · medium · movement · source); a status pill showing
  **how many TVs were reached** and a relative "changed N min ago"; collection and
  matte chips; and the browser-tab favicon tints to the current piece.
- **Re-push button** — re-send the current image to the TV(s) without picking a new
  piece (handy when a TV was off or got switched away). Replaces in place.
- **Sturdier TV pushing** — the connect step now **retries with backoff** and,
  given a TV MAC, sends a **Wake-on-LAN** nudge before retrying; the upload itself
  runs exactly once on a verified-live connection, so a lost ack can't duplicate
  art. A definitive TV rejection isn't retried. New **`tv_mac`** option.
- **TV-rendered mattes** — new **`tv_matte`** option (and a **Matte** select in HA)
  to have the Frame draw a real museum mat (e.g. `modern_apricot`,
  `shadowbox_polar`); art is sent full-bleed so it isn't double-framed, and an
  unsupported matte id falls back to none.
- **Weather-aware art** — set Collection to **`weather`** with a **`weather_entity`**
  to map the current HA condition to a fitting collection (rain → nocturnes,
  snow → winter, sun → summer…), falling back to the season.
- **`/healthz` endpoint** — JSON health (status, last change, TVs reached) for
  container/uptime monitoring.

## LedFX 1.1.0–1.1.2 — 2026-06-25

A polish pass — see [`ledfx/CHANGELOG.md`](ledfx/CHANGELOG.md) for the per-release
detail.

- **Home Assistant MQTT integration on by default**, auto-configured from your
  Mosquitto broker (no credentials to enter) via `services: mqtt:want`. Exposes
  the standard LedFX entities (a light per virtual, scene/audio/transition
  selects, play/pause, pixel sensor) — that set is an upstream limit.
- **No onboarding wizard** — auto-scans for WLED on start (`scan_on_startup`);
  re-scan from Settings.
- **De-Blade** — removed the "BLADE MOD" sidebar badge and the "Blade Scene"
  onboarding step/strings.
- **Ingress stability** — the UI always points at the live origin, fixing the host
  404s and a reload loop caused by the rotating ingress token.
- **`sendspin_delay_ms` option** — delay the Sendspin audio to line the lights up
  with your speakers (the in-UI delay control is buggy for Sendspin).

## LedFX 1.0.2 — 2026-06-25

- Fix the blank/black web UI: the HASS frontend set the React Router `basename`
  to `"."` (normalised to `"/."`, which matches no URL), so it rendered nothing.
  Set it to the actual mount path so the UI renders at the LAN root and under the
  ingress sub-path.

## Local Faces 0.5.0 — 2026-06-25

- **Desktop split layout** — on wider screens the live camera preview now sits in
  a left column with Enroll, Known people, and Recent sightings stacked to its
  right (instead of below it), and the preview stays in view while you scroll the
  list. Narrow screens keep the single-column layout with the preview on top.
- **Click a sighting to name it** — every recent sighting opens a lightbox with a
  blown-up face and a name field right underneath. It works on recognized faces
  too, not just unknowns: confirming more shots of the same person enrolls them as
  extra samples, sharpening that face's recognition over time.
- **Name autocomplete** — already-enrolled names are suggested as you type, in both
  the enroll field and the sighting lightbox, so adding several photos to one
  person stays quick and consistent.

## LedFX 1.0.1 — 2026-06-25

- Fix a startup crash on boxes with no sound card ("tuple index out of range" in
  audio-device enumeration) by shipping a null ALSA default device. Audio still
  arrives over the network via Sendspin.
- Ensure the git-pinned engine (past 2.1.9) is in the image, so the Sendspin
  watchdog fix and now-playing metadata are present.

## LedFX 1.0.0 — 2026-06-25

First release of a third app in this repository: **LedFX**, the real-time,
audio-reactive LED controller, running natively on Home Assistant OS.

- Ships the **LedFX engine pinned just past 2.1.9** (upstream commit `90bebef8`)
  with the ingress-ready LedFX web UI — the post-release pin brings the **Sendspin
  watchdog fix** (no more idle "no audio → reconnect" churn) and **Sendspin
  now-playing metadata**.
- **Ingress fixed** — the UI works through Home Assistant ingress (sidebar +
  Nabu Casa), not just on `localhost`. The frontend was patched to use its own
  origin instead of a hard-coded `localhost:8888`, with a stale-host auto-clear.
- **Reachable on the LAN** — the engine binds `0.0.0.0`, so `http://<ha-ip>:8888`
  works directly (the community app bound `127.0.0.1` and couldn't be reached).
- **Audio via Sendspin** — takes its audio from **Music Assistant** over the
  Sendspin protocol: no sound card, no second machine, no VBAN-from-a-PC.
- **De-branded** packaging (clean name, icon, logo, panel; no devil-emoji icon or
  "Blade" app branding) and a single `log_level` option; the rest lives in the
  LedFX UI and persists in `/data`.

## Local Faces 0.3.0 — 2026-06-21

- **Redesigned dashboard** — a "porch-lantern" console: a live MJPEG viewport as
  the centerpiece that glows amber when a known face is present and coral for an
  unknown one, with a monospace-label instrument styling, light/dark themes, and
  a responsive layout that works on the HA mobile app.
- **Smooth live view** — replaced the polled still image with an MJPEG stream.
- **Capture → confirm → save enrollment** — you now see the captured face before
  naming it, with proper busy states (no accidental double-enrollments).
- **Name from the log** — tap an unknown face in the sightings list and name it to
  enroll it on the spot; the log now stores each sighting's embedding for this.
- **Security fix** — enrolled names are rendered as text (no longer interpolated
  into HTML), closing a stored-XSS vector via a crafted name.

## Local Faces 0.2.0 — 2026-06-21

- **Pluggable recognition model.** New `recognition_model` option: keep the
  bundled, Apache-2.0 **SFace** (default), or switch to a stronger small embedder
  such as InsightFace's **`mobilefacenet_w600k`** (smaller and more accurate, but
  non-commercial license — you supply the `.onnx` via `recognition_model_url` or
  `/data/models`, accepting its license).
- ArcFace-style ONNX models run via `onnxruntime` with standard 5-point alignment
  (new `align.py`); SFace keeps using OpenCV's built-in alignment. A shared
  embedder interface (`embedders.py`) hides the difference from the rest of the app.
- Enrollments are now **namespaced by model** in `faces.json`, so switching models
  doesn't mix incompatible embeddings; v1 (SFace-only) files migrate automatically.
- Dashboard status line shows the active recognition model.

## Local Faces 0.1.0 — 2026-06-21

First release of a second app in this repository.

- **On-device, open-source face recognition** for Home Assistant: pulls frames
  from an RTSP/HTTP stream (or polled snapshot URL), detects faces, and matches
  them against people you enroll — all on the CPU, light enough for a Pi 4/5.
- **Open models:** YuNet detector + SFace embedder (Apache-2.0, OpenCV Zoo) via
  OpenCV's bundled DNN — the open counterpart to UltraFace + MobileFaceNet.
  Downloaded once to `/data/models` on first start.
- **Enrollment dashboard (ingress):** add people by capturing from the live
  camera or uploading a photo; live annotated view; a recognition log with
  snapshot thumbnails.
- **HA integration:** publishes a `Recognized Name` sensor via MQTT discovery
  (auto-detects the Mosquitto broker app); optional push notification via any
  HA notify service, with a per-identity cooldown.
- **Local by default:** recognition, enrollment, and the log never leave the box;
  only a notification can.
- Tunable: Fast/Balanced/Accurate processing size, match threshold, minimum face
  size, and detection interval.

## Frame Gallery 0.1.0 — 2026-06-14

First release.

- Self-running Home Assistant app: pushes curated art to a Samsung Frame TV's
  Art Mode on an interval — no automation required.
- **Art Institute of Chicago** source (no API key; CC0 public-domain works via
  high-resolution IIIF images), behind a small plug-in `ArtSource` interface so
  more museums can be added.
- **Content control:** public-domain-only by default, a keyword blocklist
  (family-safe), and a free-text search to shape the collection.
- **No repeats:** remembers the last *N* pieces and cycles instead of
  re-rolling at random.
- **No pile-up:** uploads replace in place (upload → select → delete previous),
  so the TV's art library stays at one image per TV.
- **Auto-discovery:** reads the Frame's IP from the Samsung TV integration; the
  push is Art-Mode-aware (won't interrupt live TV).
- **Fit:** any aspect ratio matted like a framed print, or cropped to fill 16:9.
- **Ingress panel:** shows the current piece with a "Show next now" button.
