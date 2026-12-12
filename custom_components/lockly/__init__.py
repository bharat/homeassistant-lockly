"""Lockly lock slot manager integration."""

from __future__ import annotations

import json
from functools import partial
from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant.components import mqtt, websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import CoreState, Event, SupportsResponse
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_loaded_integration

from .activity import ActivityBuffer
from .const import (
    ACTIVITY_STORAGE_KEY,
    CONF_FIRST_SLOT,
    CONF_LAST_SLOT,
    CONF_MAX_SLOTS,
    CONF_PIN_USERS,
    DEFAULT_FIRST_SLOT,
    DEFAULT_MAX_SLOTS,
    DOMAIN,
    INTEGRATION_VERSION,
    LOGGER,
    SERVICE_ADD_SLOT,
    SERVICE_APPLY_ALL,
    SERVICE_APPLY_SLOT,
    SERVICE_EXPORT_SLOTS,
    SERVICE_GET_SLOT,
    SERVICE_IMPORT_SLOTS,
    SERVICE_PUSH_SLOT,
    SERVICE_REMOVE_SLOT,
    SERVICE_UPDATE_SLOT,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .coordinator import LocklySlotCoordinator
from .data import LocklyData
from .frontend import JSModuleRegistration
from .manager import ApplySlotOptions, LocklyManager

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.auth.models import User
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant, ServiceCall

    from .data import LocklyConfigEntry

PLATFORMS: list[Platform] = [
    Platform.EVENT,
    Platform.SENSOR,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_SCHEMA_ENTRY = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Optional("lock_entities"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("dry_run"): cv.boolean,
    }
)
SERVICE_SCHEMA_SLOT = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Required("slot"): vol.Coerce(int),
        vol.Optional("lock_entities"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("dry_run"): cv.boolean,
    }
)
SERVICE_SCHEMA_UPDATE = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Required("slot"): vol.Coerce(int),
        vol.Optional("name"): cv.string,
        vol.Optional("pin"): cv.string,
        vol.Optional("enabled"): cv.boolean,
    }
)
SERVICE_SCHEMA_EXPORT = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Optional("include_pins"): cv.boolean,
    }
)
SERVICE_SCHEMA_IMPORT = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Required("payload"): cv.string,
        vol.Optional("replace"): cv.boolean,
    }
)

ENTRY_NOT_FOUND = "entry_not_found"
CONFIG_ENTRY_VERSION = 2
PIN_HISTORY_MINOR_VERSION = 2


def _pin_user_ids(entry: ConfigEntry) -> set[str]:
    """Return the user ids allowed to manage PINs for a config entry."""
    users = entry.options.get(CONF_PIN_USERS, [])
    if isinstance(users, str):
        users = [users]
    if not isinstance(users, list):
        return set()
    return {str(user_id) for user_id in users if user_id}


def user_can_manage_pins(entry: ConfigEntry, user: User | None) -> bool:
    """Return True if the user may read or change PINs for a config entry.

    Administrators always may. Other users need to be on the allowlist that
    is stored in the config entry options. Nothing sent by a client (such as
    the card configuration) is taken into account.
    """
    if user is None:
        return False
    if user.is_admin:
        return True
    return user.id in _pin_user_ids(entry)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/slots",
        vol.Required("entry_id"): cv.string,
    }
)
@websocket_api.async_response
async def websocket_list_slots(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    """Return slot data, with PINs only for users allowed to manage them."""
    entry_id = msg["entry_id"]
    runtime = hass.data.get(DOMAIN, {}).get(entry_id)
    if runtime is None:
        connection.send_error(msg["id"], ENTRY_NOT_FOUND, "Entry not found")
        return
    entry = runtime.coordinator.config_entry
    can_manage = user_can_manage_pins(entry, connection.user)
    slots = []
    for slot_id in sorted(runtime.coordinator.data):
        slot = runtime.coordinator.data[slot_id]
        item = {
            "slot": slot.slot,
            "name": slot.name,
            "enabled": bool(slot.enabled),
            "has_pin": bool(slot.pin),
            "busy": bool(slot.busy),
            "status": slot.status,
        }
        if can_manage:
            item["pin"] = slot.pin
        slots.append(item)
    connection.send_result(msg["id"], {"can_manage_pins": can_manage, "slots": slots})


async def _register_websocket_handlers(hass: HomeAssistant) -> None:
    """Register websocket commands."""

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/version",
        }
    )
    @websocket_api.async_response
    async def websocket_get_version(
        _hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict,
    ) -> None:
        """Return the integration version."""
        connection.send_result(msg["id"], {"version": INTEGRATION_VERSION})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/config",
            vol.Required("entry_id"): cv.string,
        }
    )
    @websocket_api.async_response
    async def websocket_get_config(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict,
    ) -> None:
        """Return config entry data used by the card."""
        entry_id = msg["entry_id"]
        runtime = hass.data.get(DOMAIN, {}).get(entry_id)
        if runtime is None:
            connection.send_error(msg["id"], ENTRY_NOT_FOUND, "Entry not found")
            return
        entry = runtime.coordinator.config_entry
        connection.send_result(
            msg["id"],
            {
                "title": entry.title,
            },
        )

    websocket_api.async_register_command(hass, websocket_get_version)
    websocket_api.async_register_command(hass, websocket_get_config)

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/entries",
        }
    )
    @websocket_api.async_response
    async def websocket_list_entries(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict,
    ) -> None:
        """Return Lockly config entries for the card editor."""
        entries = [
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
            }
            for entry in hass.config_entries.async_entries(DOMAIN)
        ]
        connection.send_result(msg["id"], entries)

    websocket_api.async_register_command(hass, websocket_list_entries)

    websocket_api.async_register_command(hass, websocket_list_slots)

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/recent_activity",
            vol.Required("entry_id"): cv.string,
            vol.Optional("max_events", default=20): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=100)
            ),
            vol.Optional("lock_entities"): [cv.string],
        }
    )
    @websocket_api.async_response
    async def websocket_recent_activity(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict,
    ) -> None:
        """Return recent lock activity events from the ring buffer."""
        entry_id = msg["entry_id"]
        max_events = msg.get("max_events", 20)
        runtime = hass.data.get(DOMAIN, {}).get(entry_id)
        if runtime is None:
            connection.send_result(msg["id"], {"events": [], "last_unlockers": {}})
            return

        lock_filter: set[str] | None = None
        raw_entities = msg.get("lock_entities")
        if raw_entities:
            names = runtime.manager.resolve_lock_names_for_entities(raw_entities)
            if names:
                lock_filter = set(names)

        events = runtime.manager.get_recent_activity(max_events)
        last_unlockers = runtime.manager.get_last_unlockers()

        if lock_filter is not None:
            events = [e for e in events if e.get("lock") in lock_filter]
            last_unlockers = {
                k: v for k, v in last_unlockers.items() if k in lock_filter
            }

        connection.send_result(
            msg["id"], {"events": events, "last_unlockers": last_unlockers}
        )

    websocket_api.async_register_command(hass, websocket_recent_activity)


async def _register_frontend(hass: HomeAssistant) -> None:
    """Register frontend resources when enabled."""
    if hass.data.get(f"{DOMAIN}_skip_frontend", False):
        return

    async def _register(_: Event | None = None) -> None:
        registration = JSModuleRegistration(hass)
        await registration.async_register()

    if hass.state is CoreState.running:
        await _register()
    else:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _register)


async def _get_manager(hass: HomeAssistant, call: ServiceCall) -> LocklyManager:
    entry_id = call.data["entry_id"]
    runtime = hass.data[DOMAIN].get(entry_id)
    if runtime is None:
        message = ENTRY_NOT_FOUND
        raise ServiceValidationError(message)
    return runtime.manager


async def _get_manager_for_pin_access(
    hass: HomeAssistant, call: ServiceCall
) -> LocklyManager:
    """Return the manager after checking the caller may manage PINs.

    Calls without a user (automations, scripts, internal calls) are allowed,
    as Home Assistant does for its own admin services.
    """
    manager = await _get_manager(hass, call)
    user_id = call.context.user_id
    if user_id is None:
        return manager
    user = await hass.auth.async_get_user(user_id)
    if not user_can_manage_pins(manager.coordinator.config_entry, user):
        LOGGER.warning(
            "Rejected %s.%s from user %s: not allowed to manage PINs",
            call.domain,
            call.service,
            user_id,
        )
        raise Unauthorized(context=call.context)
    return manager


async def _handle_add_slot(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    await manager.add_slot()


async def _handle_remove_slot(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    await manager.remove_slot(
        call.data["slot"],
        lock_entities=call.data.get("lock_entities"),
        dry_run=call.data.get("dry_run", False),
    )


async def _handle_apply_slot(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    await manager.apply_slot(
        call.data["slot"],
        ApplySlotOptions(
            lock_entities=call.data.get("lock_entities"),
            dry_run=call.data.get("dry_run", False),
            wait_for_completion=False,
        ),
    )


async def _handle_apply_all(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    await manager.apply_all(
        lock_entities=call.data.get("lock_entities"),
        dry_run=call.data.get("dry_run", False),
    )


async def _handle_update_slot(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    await manager.update_slot(
        call.data["slot"],
        name=call.data.get("name"),
        pin=call.data.get("pin"),
        enabled=call.data.get("enabled"),
    )


async def _handle_get_slot(hass: HomeAssistant, call: ServiceCall) -> dict:
    manager = await _get_manager(hass, call)
    slot_id = call.data["slot"]
    slot = manager.coordinator.data.get(slot_id)
    if slot is None:
        message = "slot_not_found"
        raise ServiceValidationError(message)
    return {"name": slot.name, "status": slot.status}


async def _handle_export_slots(hass: HomeAssistant, call: ServiceCall) -> dict:
    include_pins = call.data.get("include_pins", False)
    if include_pins:
        manager = await _get_manager_for_pin_access(hass, call)
    else:
        manager = await _get_manager(hass, call)
    slots = manager.export_slots(include_pins=include_pins)
    return {"slots": slots}


async def _handle_import_slots(hass: HomeAssistant, call: ServiceCall) -> None:
    manager = await _get_manager_for_pin_access(hass, call)
    payload = call.data.get("payload", "")
    if not payload:
        message = "invalid_payload"
        raise ServiceValidationError(message)
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as err:
        message = "invalid_payload"
        raise ServiceValidationError(message) from err
    slots = data.get("slots", []) if isinstance(data, dict) else data
    if not isinstance(slots, list):
        message = "invalid_payload"
        raise ServiceValidationError(message)
    await manager.import_slots(slots, replace=call.data.get("replace", True))


def _register_services(hass: HomeAssistant) -> None:
    """Register services for Lockly."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_SLOT,
        partial(_handle_add_slot, hass),
        schema=SERVICE_SCHEMA_ENTRY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_SLOT,
        partial(_handle_remove_slot, hass),
        schema=SERVICE_SCHEMA_SLOT,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_APPLY_SLOT,
        partial(_handle_apply_slot, hass),
        schema=SERVICE_SCHEMA_SLOT,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PUSH_SLOT,
        partial(_handle_apply_slot, hass),
        schema=SERVICE_SCHEMA_SLOT,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_APPLY_ALL,
        partial(_handle_apply_all, hass),
        schema=SERVICE_SCHEMA_ENTRY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPDATE_SLOT,
        partial(_handle_update_slot, hass),
        schema=SERVICE_SCHEMA_UPDATE,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_SLOT,
        partial(_handle_get_slot, hass),
        schema=SERVICE_SCHEMA_SLOT,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT_SLOTS,
        partial(_handle_export_slots, hass),
        schema=SERVICE_SCHEMA_EXPORT,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_IMPORT_SLOTS,
        partial(_handle_import_slots, hass),
        schema=SERVICE_SCHEMA_IMPORT,
    )


async def async_setup(hass: HomeAssistant, _config: dict) -> bool:
    """Set up the Lockly integration."""
    hass.data.setdefault(DOMAIN, {})
    await _register_websocket_handlers(hass)
    await _register_frontend(hass)
    _register_services(hass)
    return True


async def _setup_entry_runtime(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
) -> LocklyManager:
    """Create runtime data for a config entry."""
    store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}.{entry.entry_id}")
    activity_store = Store(
        hass, STORAGE_VERSION, f"{ACTIVITY_STORAGE_KEY}.{entry.entry_id}"
    )
    activity = ActivityBuffer(hass, activity_store)
    coordinator = LocklySlotCoordinator(
        hass=hass, store=store, entry=entry, logger=LOGGER
    )
    manager = LocklyManager(
        hass=hass,
        entry=entry,
        coordinator=coordinator,
        activity=activity,
    )
    manager.register_stop_listener()
    entry.runtime_data = LocklyData(
        coordinator=coordinator,
        manager=manager,
        integration=async_get_loaded_integration(hass, entry.domain),
        subscriptions=[],
    )
    await coordinator.async_load()
    await activity.async_load()
    return manager


def _cleanup_legacy_entities(hass: HomeAssistant, entry: LocklyConfigEntry) -> None:
    """Remove legacy text/switch entities from the registry."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain in {"text", "switch"}:
            registry.async_remove(entity.entity_id)


def _lock_event_slug(lock_name: str) -> str:
    """Return the unique_id slug used by LocklyLockEvent for a lock_name."""
    return lock_name.lower().replace(" ", "_").replace("-", "_")


def _known_lock_names(hass: HomeAssistant) -> set[str]:
    """Return friendly_names of every lock.* entity currently in HA.

    Lockly intentionally pulls this from the live state machine rather
    than the config entry, so users who specify locks only at the
    Lovelace card level (or via dynamic groups) are not silently
    filtered out. Non-lock devices that publish on the same Zigbee2MQTT
    base topic are excluded by domain, which is the original goal of
    the filter introduced in PR #103.
    """
    names: set[str] = set()
    for state in hass.states.async_all("lock"):
        friendly = state.attributes.get("friendly_name")
        if isinstance(friendly, str) and friendly:
            names.add(friendly)
    return names


def _cleanup_stale_event_entities(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
) -> None:
    """Remove event entities for locks no longer known to HA.

    Older builds created `event.lockly_*` entities for any device that
    happened to publish actions on the same Zigbee2MQTT base topic (e.g.
    Control4 keypads sharing the broker). The discovery path now scopes
    to currently registered `lock.*` entities, but pre-existing stale
    entries must be cleaned up.
    """
    known = {_lock_event_slug(name) for name in _known_lock_names(hass)}
    if not known:
        return
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}-lock-event-"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain != "event":
            continue
        unique_id = entity.unique_id
        if not unique_id.startswith(prefix):
            continue
        slug = unique_id[len(prefix) :]
        if slug not in known:
            LOGGER.info(
                "Removing stale Lockly event entity %s (lock %s not a known HA lock)",
                entity.entity_id,
                slug,
            )
            registry.async_remove(entity.entity_id)


async def _handle_action_message(
    manager: LocklyManager, msg: mqtt.ReceiveMessage
) -> None:
    """Handle raw action string from {topic}/+/action (slot confirmation)."""
    topic = msg.topic
    payload = msg.payload
    if isinstance(payload, bytes):
        try:
            payload = payload.decode()
        except UnicodeDecodeError:
            payload = payload.decode(errors="replace")
    lock_name = topic[len(manager.mqtt_topic) + 1 : -len("/action")]
    if not lock_name:
        return
    if lock_name not in _known_lock_names(manager.hass):
        LOGGER.debug(
            "Ignoring MQTT %s (lock %s not a known HA lock entity)", topic, lock_name
        )
        return
    LOGGER.debug("MQTT %s: %s", topic, payload)
    await manager.handle_mqtt_action(lock_name, str(payload))


async def _handle_state_payload(
    manager: LocklyManager, msg: mqtt.ReceiveMessage
) -> None:
    """Handle JSON state from {topic}/+ (actions, state changes)."""
    topic = msg.topic
    payload = msg.payload
    if isinstance(payload, bytes):
        try:
            payload = payload.decode()
        except UnicodeDecodeError:
            payload = payload.decode(errors="replace")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return
    if not isinstance(payload, dict):
        return
    lock_name = topic[len(manager.mqtt_topic) + 1 :]
    if not lock_name:
        return
    if lock_name not in _known_lock_names(manager.hass):
        LOGGER.debug(
            "Ignoring MQTT %s (lock %s not a known HA lock entity)", topic, lock_name
        )
        return
    action = payload.get("action")
    if action:
        action_user = payload.get("action_user")
        if isinstance(action_user, str) and action_user.isdigit():
            action_user = int(action_user)
        if not isinstance(action_user, int):
            action_user = None
        action_source_name = payload.get("action_source_name")
        if not isinstance(action_source_name, str):
            action_source_name = None
        if action in ("pin_code_added", "pin_code_deleted"):
            action_source_name = None
        LOGGER.debug("MQTT %s action: %s", topic, action)
        await manager.handle_mqtt_action(
            lock_name,
            str(action),
            action_user=action_user,
            action_source_name=action_source_name,
            fire_lock_event=True,
        )
        return
    await manager.handle_mqtt_state(lock_name, payload)


async def _subscribe_mqtt(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
    manager: LocklyManager,
) -> None:
    """Subscribe to MQTT updates for a lockly entry."""
    if hass.data.get(f"{DOMAIN}_skip_mqtt", False):
        return

    async def _on_action(msg: mqtt.ReceiveMessage) -> None:
        await _handle_action_message(manager, msg)

    async def _on_state(msg: mqtt.ReceiveMessage) -> None:
        await _handle_state_payload(manager, msg)

    unsub_action: Callable[[], None] = await mqtt.async_subscribe(
        hass,
        f"{manager.mqtt_topic}/+/action",
        _on_action,
    )
    unsub_state: Callable[[], None] = await mqtt.async_subscribe(
        hass,
        f"{manager.mqtt_topic}/+",
        _on_state,
    )
    entry.runtime_data.subscriptions.extend([unsub_action, unsub_state])


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
) -> bool:
    """Set up this integration using UI."""
    manager = await _setup_entry_runtime(hass, entry)
    hass.data[DOMAIN][entry.entry_id] = entry.runtime_data
    _cleanup_legacy_entities(hass, entry)
    _cleanup_stale_event_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await _subscribe_mqtt(hass, entry, manager)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: LocklyConfigEntry) -> bool:
    """Migrate old config entries."""
    if entry.version == 1:
        data = {**entry.data}
        options = {**entry.options}
        first_slot = data.get(CONF_FIRST_SLOT, DEFAULT_FIRST_SLOT)
        last_slot = data.get(
            CONF_LAST_SLOT, data.get(CONF_MAX_SLOTS, DEFAULT_MAX_SLOTS)
        )
        data[CONF_FIRST_SLOT] = first_slot
        data[CONF_LAST_SLOT] = last_slot
        if options:
            options.setdefault(CONF_FIRST_SLOT, first_slot)
            options.setdefault(CONF_LAST_SLOT, last_slot)
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, version=2
        )
    if (
        entry.version == CONFIG_ENTRY_VERSION
        and entry.minor_version < PIN_HISTORY_MINOR_VERSION
    ):
        await _purge_slot_sensor_history(hass, entry)
        hass.config_entries.async_update_entry(
            entry, minor_version=PIN_HISTORY_MINOR_VERSION
        )
    return True


async def _purge_slot_sensor_history(
    hass: HomeAssistant, entry: LocklyConfigEntry
) -> None:
    """Purge recorded history of the slot sensors, once.

    Earlier versions kept the PIN as a state attribute of each slot sensor,
    so the recorder database still holds those values. The sensors no longer
    carry it; this removes what was recorded before.
    """
    registry = er.async_get(hass)
    entity_ids = [
        entity.entity_id
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
        if entity.domain == Platform.SENSOR
    ]
    if not entity_ids:
        return
    if not hass.services.has_service("recorder", "purge_entities"):
        LOGGER.warning(
            "Could not purge recorded history for the Lockly slot sensors (the "
            "recorder is not available). If you use the recorder, run the "
            "recorder.purge_entities action for: %s",
            ", ".join(entity_ids),
        )
        return
    try:
        await hass.services.async_call(
            "recorder",
            "purge_entities",
            {"entity_id": entity_ids, "keep_days": 0},
            blocking=True,
        )
    except (HomeAssistantError, vol.Invalid):
        LOGGER.exception(
            "Could not purge recorded history for the Lockly slot sensors; run "
            "the recorder.purge_entities action for: %s",
            ", ".join(entity_ids),
        )
        return
    LOGGER.info("Purged recorded history for %s Lockly slot sensors", len(entity_ids))


async def async_unload_entry(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
) -> bool:
    """Handle removal of an entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        runtime = hass.data[DOMAIN].get(entry.entry_id)
        if runtime and runtime.subscriptions:
            for unsub in runtime.subscriptions:
                unsub()
        if runtime:
            await runtime.manager.async_stop(remove_listeners=True)
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def async_reload_entry(
    hass: HomeAssistant,
    entry: LocklyConfigEntry,
) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
