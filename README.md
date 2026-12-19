<h1 style="display: inline-flex; align-items: center; gap: 8px; margin: 0;">
  <span>Lockly</span>
  <img src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-logo-keyhole-l-trust-blue.svg" alt="Lockly logo" width="32" height="32" />
</h1>

[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/bharat/homeassistant-lockly/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/bharat/homeassistant-lockly/actions/workflows/validate.yml?query=branch%3Amain)
[![Lint](https://github.com/bharat/homeassistant-lockly/actions/workflows/lint.yml/badge.svg?branch=main)](https://github.com/bharat/homeassistant-lockly/actions/workflows/lint.yml?query=branch%3Amain)
[![Release](https://img.shields.io/github/v/release/bharat/homeassistant-lockly?sort=semver)](https://github.com/bharat/homeassistant-lockly/releases)

Lockly is a Home Assistant integration and Lovelace card for managing PIN
slots on Zigbee2MQTT smart locks. Keep household access in one place: edit a
slot, push changes to one lock or many, and see who came in.

## Screenshots and Features

<table>
  <tr>
    <td width="40%">
      <strong>See slot status at a glance</strong><br />
      Color-coded rows show enabled vs. disabled slots plus queued/updating
      states during bulk operations.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-multi.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-multi.png"
          alt="Multiple Lockly cards"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>See who unlocked your doors</strong><br />
      The Lock Activity card shows recent lock events across all your managed
      locks — who unlocked, how, and when. Redundant events (firmware echoes,
      duplicate automation commands) are automatically collapsed. Toggle between
      a chronological feed and a per-lock summary that highlights the last
      identified user. Click any entry to jump to that lock's history.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-activity-card.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-activity-card.png"
          alt="Lockly activity card"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>Edit slots in a focused dialog</strong><br />
      Update a slot's name, PIN, or enabled state with inline validation as
      you type. The action button knows when a change is local only and when
      it needs to reach the lock, and labels itself accordingly.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-edit-slot-dialog.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-edit-slot-dialog.png"
          alt="Edit slot dialog"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>Pick the locks each card manages</strong><br />
      The card configuration dialog opens on a Locks tab where you select
      individual locks or whole groups directly from the Lovelace editor, with
      a live preview alongside.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-locks.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-locks.png"
          alt="Card configuration — Locks tab"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>Tweak behavior in Settings</strong><br />
      Make the card read-only for non-admins, run in simulation mode without
      touching MQTT, and toggle the Apply all button on or off.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-settings.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-settings.png"
          alt="Card configuration — Settings tab"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>Per-card exceptions</strong><br />
      The Admins tab lists people who may still edit on a card that is
      otherwise read-only for non-admins. It does not grant access to PINs;
      that is set in the integration options (see
      <a href="#security-who-can-see-and-change-pins">Security</a>).
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-admins.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-card-config-admins.png"
          alt="Card configuration — Admins tab"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
  <tr>
    <td width="40%">
      <strong>Manage multiple configurations</strong><br />
      Run separate Lockly entries for different homes, buildings, or lock groups,
      each with its own slots and MQTT settings.
    </td>
    <td width="60%">
      <a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-integration-entries.png">
        <img
          src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-integration-entries.png"
          alt="Lockly integration entries"
          width="480"
          style="max-width: 100%; height: auto; border: 2px solid #000;"
        />
      </a>
    </td>
  </tr>
</table>

## What you can do

- Run multiple Lockly configurations side by side for different lock groups.
- Add, edit, enable, or remove lock slots on demand.
- Update slot name and PIN with inline validation and clear error feedback.
- Apply a single slot to all selected locks.
- Apply all enabled slots in one action with queued/updating progress.
- Wipe slots from locks when you need a clean slate.
- Keep PINs on the server: only Home Assistant admins, plus the users you allow in the integration options, can see or change them.
- Simulate changes without sending MQTT commands.
- Choose a Lockly instance per card and preview the card live while configuring.
- Pick locks and lock groups directly from the visual editor.
- Track lock activity — see who unlocked each door, when, and how (keypad, RFID, manual, automation).
- Smart deduplication collapses firmware echoes and redundant automation locks while preserving the raw event log.
- Per-lock view shows the last identified user who unlocked each door, so you always know who came in.
- Activity data persists across restarts and integrates with HA's built-in logbook.
- Reconstruct activity history from Zigbee2MQTT logs with the included replay tool.

## Installation (HACS)

Lockly is in the HACS default store, so there is nothing to add by hand.
Requires Home Assistant 2026.4.0 or newer.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bharat&repository=homeassistant-lockly)

1. Open HACS, search for **Lockly** and download it (or use the button above).
2. Restart Home Assistant when prompted.
3. Add the integration under Settings > Devices & Services (see Configuration below).

## Manual install (without HACS)

1. Copy the `custom_components/lockly` folder from this repository into your
   Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Configuration

1. Go to Settings > Devices & Services and add the Lockly integration.
2. Set the first and last slot, MQTT base topic, and update endpoint.

## Lovelace Card

This integration ships with a bundled Lovelace card, so you can add it the
usual way from the dashboard UI.

<a href="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-add-to-dashboard.png">
  <img
    src="https://raw.githubusercontent.com/bharat/homeassistant-lockly/main/assets/lockly-add-to-dashboard.png"
    alt="Add Lockly card to dashboard"
    width="480"
    style="max-width: 100%; height: auto; border: 2px solid #000;"
  />
</a>

If you prefer YAML mode, add the card manually:

```
type: custom:lockly-card
entry_id: YOUR_ENTRY_ID
title: Lockly
lock_entities:
  - lock.front_door
  - group.downstairs_locks
admin_only: true
dry_run: true
admin_users:
  - person.alice
```

To find the entry ID, open the Lockly integration in Settings > Devices & Services
and copy the entry ID shown in the options dialog.

`admin_only` and `admin_users` only change what this card shows. They cannot
give anyone access to PINs; see
[Security](#security-who-can-see-and-change-pins).

### Activity Card

The Lock Activity card shows recent lock events — who unlocked, the method, and
when. It supports two views: **Recent** (chronological) and **Per Lock** (latest
event per lock with the last identified unlocker). Whichever view you pick from
the in-card toggle sticks per browser across reloads. Activity survives HA
restarts and also appears as rich entries in the built-in logbook.

Events are stored raw and deduplicated at display time, so no data is lost:

- **Firmware echoes** — `manual_lock` + `lock(rf)` pairs from a single Zigbee
  command are collapsed into one "Locked (AUTOMATION)" entry (5 s window).
- **Same-action repeats** — duplicate `lock` commands from overlapping
  automations are collapsed, keeping the first (5 s window).
- **Deliberate physical + redundant automation** — a `one_touch_lock` followed
  by a redundant automation `lock` keeps the physical action (60 s window).

```yaml
type: custom:lockly-activity-card
entry_id: YOUR_ENTRY_ID
title: Lock Activity
view: recent
max_events: 5
```

### Slot Management Card

The card editor opens on a Locks tab where you pick which locks or lock groups
this card manages. The Settings tab holds three toggles: make the card
read-only for non-admins, run in simulation mode (no MQTT), and show or hide
the Apply all button. The Admins tab lists exceptions to the read-only toggle
for this card. The in-card "All vs Enabled only" filter is remembered per
browser across reloads.

The card asks the server for the PINs, and receives them only if Home
Assistant allows your user to manage PINs. Everyone else sees the
slots (name, status, and whether a PIN is set) without the PINs and cannot
edit. If the server refuses a change, the card says so.

## Security: who can see and change PINs

PINs stay on the server. Home Assistant decides who may read or change them:

- **Home Assistant administrators** always can.
- **Other users** can only if you add them under Settings > Devices & Services >
  Lockly > Configure > "Users who can view and change PINs". The list is stored
  per Lockly entry.
- **Automations and scripts** can call the Lockly actions as before.

Everyone else gets slot names and status but no PINs, and the actions that
write or reveal a PIN (`add_slot`, `update_slot`, `apply_slot`, `push_slot`,
`apply_all`, `remove_slot`, `import_slots`, and `export_slots` with
`include_pins: true`) are refused for them.

What this means in practice:

- The slot sensors no longer have a `pin` attribute. They have `has_pin`
  (true or false) instead. Templates or automations that read the old
  attribute need updating.
- The card's `admin_only` and `admin_users` settings no longer control access.
  They only hide the edit controls on that one card, and can never grant more
  than the server allows. **If non-admin users in your home manage PINs today,
  add them to the list in the integration options after updating.**
- Earlier versions wrote PINs into the recorder history of the slot sensors.
  On the first start after updating, Lockly asks the recorder to purge the
  history of its slot sensors (only those sensors; nothing else is touched).
  If the PINs in use were ever visible to people who should not know them,
  change those PINs. Database backups made before the update still contain the
  old values.
- PINs are stored in Home Assistant's `.storage` directory in plain text, since
  they have to be sent to the locks. Anyone with access to the configuration
  files or to full backups can read them.

## How it works

- Each Lockly integration entry represents a group of slots you manage together.
- Slots are stored in Home Assistant and applied to one or more locks as needed.
- The card shows live state (queued, updating, timeout) and gives you a clear, consistent edit flow.

### Resource registration

- Storage mode (default): the integration registers the card automatically.
- YAML mode: add a resource pointing to `/lockly/lockly-card.js` (type `module`).

## Services

- `lockly.add_slot`
- `lockly.remove_slot`
- `lockly.apply_slot`
- `lockly.push_slot`
- `lockly.apply_all`
- `lockly.update_slot`
- `lockly.export_slots`
- `lockly.import_slots`

See `custom_components/lockly/services.yaml` for fields and descriptions.

## Rebuilding Activity from Z2M Logs

If you want to reconstruct your activity history from Zigbee2MQTT log files
(e.g. after a fresh install, or to iterate on dedup rules without losing data),
use the included replay script:

```bash
# Preview parsed events
python scripts/replay_z2m_log.py /path/to/z2m/log.log --tz-offset -8

# Write directly to the HA store, resolving slot names automatically
python scripts/replay_z2m_log.py /path/to/z2m/log.log \
    --tz-offset -8 \
    --slots-store /config/.storage/lockly_slots.YOUR_ENTRY_ID \
    --store-path /config/.storage/lockly_activity.YOUR_ENTRY_ID
```

Stop HA before writing and restart it afterward so the integration picks up the
new data. The `--slots-store` flag reads slot-to-name mappings from the existing
Lockly slots file; use `--slots '{"7": "Name"}'` for manual overrides.

## Export & Import

To move data between environments, export slots from one instance and import them into another:

1. In production, call `lockly.export_slots` with your `entry_id`.
2. Copy the returned JSON (the `slots` array).
3. In dev, call `lockly.import_slots` with the `entry_id` and a `payload` containing the JSON.

Use `include_pins: true` when exporting if you want PINs included (this needs
PIN access, see [Security](#security-who-can-see-and-change-pins)). The import
will overwrite slots by default; set `replace: false` to merge instead.

## Credits

- The per-browser persistence pattern used by the slot card's "All vs Enabled only" filter and the activity card's "Recent vs Per Lock" view follows the model established by [Alia5/lovelace-expander-card](https://github.com/Alia5/lovelace-expander-card), which uses `localStorage` to remember its expanded/collapsed state across reloads. Thanks to Alia5 for the clean pattern.
