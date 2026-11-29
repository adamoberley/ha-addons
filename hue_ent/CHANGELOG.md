# Changelog

## 0.6.3 — 2026-11-28

- **Installs and updates now download a ready-made image** instead of building it on your
  Home Assistant box, so they take seconds instead of minutes. Home Assistant backups
  also get much smaller: a locally built app's backup carried its whole image, and now
  it holds only the app's own settings and data. Nothing else changes; options and saved
  state carry over.

## 0.6.2 — 2026-10-04

- **Fixed: a bulb could stay almost off after a session if the app had just
  started.** A bulb is restored to the state it was in before the session, but
  zigbee2mqtt doesn't keep that state on the broker. Right after this app starts,
  it knows nothing about a bulb until the bulb next reports. A zone armed in that
  window never restored those bulbs, and they kept the session's closing
  near-black frame (brightness 1). Arming now asks zigbee2mqtt to read any bulb
  whose state isn't known yet, and waits up to 2 s for the answer. It logs any
  bulb that doesn't answer. The same read also gives the offline-proxy failover
  the signal numbers it needs right after a restart.
- **Replaces 0.6.1's restore check**, which was built on a wrong diagnosis (it
  blamed message ordering, not the missing state). It never ran in the failing
  case and only made stopping a zone a second slower, so it's removed.

## 0.6.1 — 2026-10-04

- **Fixed: the relaying bulb could stay almost off after a session.** When a
  zone stops, its proxy gets the closing frame, the stop and its restore in
  quick succession, and those don't always arrive in order. Now and then the
  proxy kept the closing frame's near-black level (brightness 1) instead of its
  restored state. Seen on a real Hue Go relaying for its room. The app now reads
  the bulbs' reports back after restoring and sends the restore again to any bulb
  that didn't take it. It does this before turning the pause entities back on,
  so Adaptive Lighting's own adjustments aren't mistaken for a failure.
  Stopping a zone takes about a second longer as a result.

## 0.6.0 — 2026-10-04

- **Streams through an offline proxy's neighbours.** Every frame goes to the
  zone's proxy bulb, so a proxy on a wall switch that was off left the whole
  zone dark. The app now follows zigbee2mqtt's availability reports: when the
  proxy is offline, the zone streams through its strongest online bulb for that
  session, skips offline bulbs when arming and restoring, and refuses to arm
  (rather than pausing Adaptive Lighting for nothing) when every bulb is offline.
  The panel marks offline bulbs and shows which bulb is relaying.
- **Adaptive Lighting is found even when renamed.** Its master switch is now
  recognised from the entity registry (the integration and its unique id), not
  from the entity id. A renamed master switch was missed before, and renamed
  "adapt brightness" / "sleep mode" sub-switches could be picked by mistake.
  Disabled switches are skipped.
- **Pause entities no longer go stale.** Saving a room in the panel used to
  freeze the detected Adaptive Lighting switch into the saved settings, so once
  it was renamed the zone kept pausing an entity that no longer existed. The
  detected switch now stays live unless you change the field yourself, and saved
  entities that no longer exist in Home Assistant are dropped (with a log line).
  A room left with none goes back to the detected switch.
- **The panel says why a room isn't streaming.** A room receiving frames while
  another has the bulbs, or after you switched it off, used to read "arming…"
  indefinitely. It now names the room that has the bulbs, or says it's waiting
  for the stream to stop.

## 0.5.0 — 2026-10-02

- **Fixed: LedFX devices were recreated over and over, resetting their effects**
  ([#30](https://github.com/adamoberley/ha-addons/issues/30)). LedFX rounds a
  device's frame rate up to one its clock can hit, and nothing is slower than
  about 10 fps. So a 5 fps zone read back as 10, never looked "in sync", and
  every provisioning pass deleted and recreated its device. That also briefly
  left the LedFX virtual without a device, which is what set off the
  `publish_paused_state` error in LedFX's own MQTT integration. Rates are now
  compared the way LedFX stores them.
- **Changes are applied in place.** A new pixel count, port or frame rate
  updates the existing LedFX device and keeps its effect. Only a new
  `ledfx_ddp_target` still recreates it. Provisioning also runs only when
  something LedFX cares about changed (or on *Rescan rooms*), not after every
  save in the panel.
- **Fixed: a zone disarmed seconds after arming, reporting "no DDP for 183s".**
  The idle timer counted from the last frame the zone's port ever received,
  even one from a session minutes earlier. It now counts from the arm or the
  latest frame, whichever is later.
- **Fixed: zones knocked each other off when switching rooms.** LedFX feeds
  every zone that has an effect at the same time, and each stream could take
  the bulbs from the zone that was streaming. Two arms that overlapped could
  also both win and leave two zones streaming. Arms now run one at a time. A
  stream alone never takes over from an active zone: only the HA switch or the
  panel switches rooms, and the room you left stays off until its stream
  stops and starts again.
- **Saving one room no longer interrupts another.** A rebuild used to disarm
  every zone and rebind every port. Zones whose settings didn't change now keep
  their listener and, if they're streaming, their session.
- **Retained commands are ignored.** An "ON" published with retain set to a
  zone's command topic used to re-arm the zone on every reconnect (and, before
  this release, on every rebuild). It's now ignored, logged and cleared from
  the broker.

## 0.4.0 — 2026-09-09

- **The panel now shows what's actually happening.** Each zone card reports the
  DDP frames arriving from LedFX, the Zigbee frames going out, and how long since
  the last frame — the three numbers every "nothing moves" or "it stutters"
  question needs, and none of which were visible before. A zone nothing has ever
  streamed to says so by name: *no DDP yet on :4049 — point a LedFX device here*.
- **Per-bulb signal, with the strongest starred.** Each light shows the Zigbee
  link quality zigbee2mqtt last reported, so picking a proxy isn't guesswork.
  (It's measured to the coordinator, so it's a starting point rather than a
  verdict — the proxy's real job is reaching the other bulbs.)
- Live values are patched into the page in place, so a card you're editing keeps
  its unsaved changes while the numbers keep updating.

## 0.3.2 — 2026-09-09

- **Fixed: a zone armed with nothing streaming never let go.** Arming from the
  Home Assistant switch (or the panel's test button) when LedFX isn't sending
  anything left the zone armed indefinitely — switch stuck on, and the room's
  Adaptive Lighting switch held off, because the idle timeout only started
  counting from the *first* DDP frame. Idleness is now measured from the arm
  when no frame has arrived, so such a zone disarms after `idle_timeout_s`,
  restores the bulbs and hands Adaptive Lighting back.
- Added tests for the streaming ticker (arm-with-no-stream, a stream that stops,
  a live stream, and the static-frame keepalive).

## 0.3.1 — 2026-09-08

- **Fixed: auto zones found no rooms** — area discovery aborted with
  `too many values to unpack (expected 2)` on every attempt, so a correctly
  configured Hue setup ended up with no zones
  ([#12](https://github.com/adamoberley/ha-addons/issues/12)). The Home Assistant
  device registry is shared by every integration on the box and HA doesn't
  validate what each one stores in a device's `identifiers`, so a single odd
  entry — a flat list, a three-element tuple — killed the whole pass. Discovery
  now skips (and names) an entry it can't read and finds Zigbee addresses by
  pattern anywhere in the entry, so one integration's quirk can't hide your
  rooms.
- **Rooms assigned on the entity now work too.** A light whose *area* was set on
  the entity rather than the device was invisible to discovery; entity area
  overrides are now honored, and a bulb whose Home Assistant device carries no
  Zigbee address is matched by its `light.<name>` entity id instead.
- **The panel says what happened.** When no rooms come back it now shows the
  reason — lights not assigned to areas, a registry read that failed, auto zones
  switched off — instead of always claiming no color bulbs were found. The log
  gained the same summary (how many lights matched, how many areas exist).
- Adaptive Lighting master switches are also matched by the switch's own area,
  not just by name, while its `sleep_mode` / `adapt_brightness` / `adapt_color`
  sub-switches are never picked as the pause entity.
- Added tests for the registry parser (`python -m pytest hue_ent/tests`).

## 0.3.0 — 2026-07-02

- **Auto zones**: color-capable Hue bulbs are grouped by Home Assistant area —
  one zone per room, with the room's Adaptive Lighting switch auto-detected as
  a pause entity. Zero-config first run.
- **Sidebar zone editor** (ingress): reorder lights into pixel order with a
  per-bulb **Blink** identifier, pick the proxy, set fps/brightness, enable or
  disable rooms, and test-stream a zone — changes apply live, no restart.
- DDP ports are allocated once per zone and remembered, so LedFX devices never
  churn when rooms change. New option: `auto_zones` (default on); manual
  `zones:` still supported and win on name collision.

## 0.2.0 — 2026-07-02

- **LedFX auto-provisioning**: the app now creates one matching DDP device per
  zone in LedFX via its API (named `Hue <zone>`, right port/pixel count/fps) —
  configure zones once, pick effects in LedFX, done. Idempotent; devices that
  drift from their zone config are recreated. New options: `ledfx_url`
  (empty = off) and `ledfx_ddp_target` for remote setups.

## 0.1.0 — 2026-07-02

Initial release.

- Streams LedFX DDP output to Philips Hue bulbs on zigbee2mqtt at 20–25 fps via
  the reverse-engineered Hue Entertainment Zigbee protocol (cluster 0xFC01
  through Z2M's `zclcommand` passthrough — stock Z2M ≥ 2.1.1, no Hue Bridge).
- Per-zone configuration (up to 10 bulbs/zone), one DDP listener per zone,
  proxy-bulb fan-out, per-zone fps with matched smoothing.
- One `Entertainment: <zone>` switch per zone via MQTT discovery; arming
  captures bulb states and pauses configured entities (e.g. Adaptive
  Lighting), disarming restores everything.
- Auto-start on incoming DDP, idle auto-stop, automatic re-arm after gaps,
  keep-alive frames during static scenes.
