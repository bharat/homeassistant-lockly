"""Tests for server-side PIN protection."""

from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_NAME
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.lockly import async_migrate_entry
from custom_components.lockly.const import (
    CONF_ENDPOINT,
    CONF_FIRST_SLOT,
    CONF_LAST_SLOT,
    CONF_MQTT_TOPIC,
    CONF_PIN_USERS,
    DEFAULT_ENDPOINT,
    DEFAULT_FIRST_SLOT,
    DEFAULT_LAST_SLOT,
    DEFAULT_MQTT_TOPIC,
    DOMAIN,
)
from custom_components.lockly.sensor import LocklySlotSensor

PIN = "4321"
ENTRY_DATA = {
    CONF_NAME: "Lockly",
    CONF_FIRST_SLOT: DEFAULT_FIRST_SLOT,
    CONF_LAST_SLOT: DEFAULT_LAST_SLOT,
    CONF_MQTT_TOPIC: DEFAULT_MQTT_TOPIC,
    CONF_ENDPOINT: DEFAULT_ENDPOINT,
}
PURGED_MINOR_VERSION = 2


async def _setup_entry(
    hass: HomeAssistant, pin_users: list[str] | None = None
) -> MockConfigEntry:
    """Set up a Lockly entry with one slot that has a PIN."""
    hass.data["lockly_skip_frontend"] = True
    hass.data["lockly_skip_timeout"] = True
    hass.data["lockly_skip_mqtt"] = True
    hass.data["lockly_skip_worker"] = True
    options = {}
    if pin_users is not None:
        options = {
            key: value for key, value in ENTRY_DATA.items() if key != CONF_NAME
        } | {CONF_PIN_USERS: pin_users}
    entry = MockConfigEntry(
        domain=DOMAIN, title="Lockly", data=dict(ENTRY_DATA), options=options
    )
    entry.add_to_hass(hass)
    hass.states.async_set(
        "lock.garden_upper_lock",
        "locked",
        {"friendly_name": "Garden Upper Lock"},
    )
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    manager = hass.data[DOMAIN][entry.entry_id].manager
    await manager.add_slot()
    await manager.update_slot(1, name="Guest", pin=PIN, enabled=True)
    await hass.async_block_till_done()
    return entry


def _slot_state(hass: HomeAssistant, slot_id: int = 1) -> State:
    states = [
        state
        for state in hass.states.async_all("sensor")
        if state.attributes.get("lockly_slot") == slot_id
    ]
    assert len(states) == 1
    return states[0]


def _contains(value: object, needle: str) -> bool:
    """Return True if needle appears anywhere inside a nested value."""
    if isinstance(value, dict):
        return any(
            _contains(key, needle) or _contains(item, needle)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_contains(item, needle) for item in value)
    return needle in str(value)


@pytest.mark.enable_socket
async def test_sensor_has_no_pin_attribute(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """The slot sensor exposes has_pin and never the PIN itself."""
    _ = enable_custom_integrations
    await _setup_entry(hass)
    state = _slot_state(hass)
    assert "pin" not in state.attributes
    assert state.attributes["has_pin"] is True
    assert state.attributes["name"] == "Guest"
    assert not _contains(dict(state.attributes), PIN)
    assert PIN not in state.state


@pytest.mark.enable_socket
async def test_sensor_has_pin_false_for_empty_slot(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """A slot without a PIN reports has_pin False."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    manager = hass.data[DOMAIN][entry.entry_id].manager
    await manager.add_slot()
    await hass.async_block_till_done()
    assert _slot_state(hass, 2).attributes["has_pin"] is False


@pytest.mark.enable_socket
async def test_pin_is_unrecorded(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """The recorder is told to skip pin and last_response."""
    _ = enable_custom_integrations
    assert {"pin", "last_response"} <= LocklySlotSensor._unrecorded_attributes  # noqa: SLF001
    await _setup_entry(hass)
    state = _slot_state(hass)
    assert state.state_info is not None
    assert {"pin", "last_response"} <= state.state_info["unrecorded_attributes"]


@pytest.mark.enable_socket
async def test_last_response_is_redacted(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """A PIN inside a lock response is masked before it reaches the state."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    manager = hass.data[DOMAIN][entry.entry_id].manager
    await manager.update_slot(
        1,
        last_response={
            "lock": "Garden Upper Lock",
            "users": [{"user": 1, "pin": PIN}],
            "pin_code": {"user": 1, "pin_code": PIN},
        },
    )
    await hass.async_block_till_done()
    last_response = _slot_state(hass).attributes["last_response"]
    assert last_response["lock"] == "Garden Upper Lock"
    assert last_response["users"] == [{"user": 1, "pin": "***"}]
    assert not _contains(last_response, PIN)


@pytest.mark.enable_socket
async def test_lock_event_and_activity_carry_no_pin(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Lock events, the activity feed and pushed states never include a PIN."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    manager = hass.data[DOMAIN][entry.entry_id].manager
    await manager.handle_mqtt_action(
        "Garden Upper Lock", "unlock", action_user=1, fire_lock_event=True
    )
    await hass.async_block_till_done()
    assert not _contains(manager.get_recent_activity(), PIN)
    assert not _contains(manager.get_last_unlockers(), PIN)
    for state in hass.states.async_all():
        assert not _contains(dict(state.attributes), PIN), state.entity_id
        assert PIN not in state.state


@pytest.mark.enable_socket
async def test_ws_slots_returns_pins_for_admin(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """An administrator receives PINs."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "lockly/slots", "entry_id": entry.entry_id})
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"] == {
        "can_manage_pins": True,
        "slots": [
            {
                "slot": 1,
                "name": "Guest",
                "enabled": True,
                "has_pin": True,
                "busy": False,
                "status": "",
                "pin": PIN,
            }
        ],
    }


@pytest.mark.enable_socket
async def test_ws_slots_returns_pins_for_allowlisted_user(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_user: MockUser,
    hass_read_only_access_token: str,
) -> None:
    """A non-admin on the integration allowlist receives PINs."""
    _ = enable_custom_integrations
    assert not hass_read_only_user.is_admin
    entry = await _setup_entry(hass, pin_users=[hass_read_only_user.id])
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "lockly/slots", "entry_id": entry.entry_id})
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"]["can_manage_pins"] is True
    assert msg["result"]["slots"][0]["pin"] == PIN


@pytest.mark.enable_socket
async def test_ws_slots_hides_pins_from_other_users(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_user: MockUser,
    hass_read_only_access_token: str,
) -> None:
    """A non-admin who is not on the allowlist gets slot data without PINs."""
    _ = enable_custom_integrations
    assert not hass_read_only_user.is_admin
    entry = await _setup_entry(hass, pin_users=["some-other-user-id"])
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "lockly/slots", "entry_id": entry.entry_id})
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"] == {
        "can_manage_pins": False,
        "slots": [
            {
                "slot": 1,
                "name": "Guest",
                "enabled": True,
                "has_pin": True,
                "busy": False,
                "status": "",
            }
        ],
    }
    assert not _contains(msg, PIN)


@pytest.mark.enable_socket
async def test_ws_slots_unknown_entry(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """An unknown entry id is an error."""
    _ = enable_custom_integrations
    await _setup_entry(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "lockly/slots", "entry_id": "missing"})
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "entry_not_found"


def _service_calls(entry_id: str) -> list[tuple[str, dict, bool]]:
    """Return (service, data, returns_response) for every protected service."""
    locks = {"lock_entities": ["lock.garden_upper_lock"], "dry_run": True}
    slot = {"entry_id": entry_id, "slot": 1}
    return [
        ("update_slot", {**slot, "pin": "9999"}, False),
        ("update_slot", {**slot, "name": "Renamed"}, False),
        ("add_slot", {"entry_id": entry_id}, False),
        ("apply_slot", {**slot, **locks}, False),
        ("push_slot", {**slot, **locks}, False),
        ("apply_all", {"entry_id": entry_id, **locks}, False),
        (
            "import_slots",
            {
                "entry_id": entry_id,
                "payload": '[{"slot": 2, "name": "X", "pin": "1111"}]',
                "replace": False,
            },
            False,
        ),
        ("export_slots", {"entry_id": entry_id, "include_pins": True}, True),
        ("remove_slot", {**slot, **locks}, False),
    ]


@pytest.mark.enable_socket
async def test_services_reject_user_not_on_allowlist(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_read_only_user: MockUser,
) -> None:
    """A non-admin who is not on the allowlist cannot write or read PINs."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass, pin_users=["some-other-user-id"])
    context = Context(user_id=hass_read_only_user.id)
    for service, data, returns_response in _service_calls(entry.entry_id):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                service,
                data,
                blocking=True,
                context=context,
                return_response=returns_response,
            )
    await hass.async_block_till_done()
    slots = hass.data[DOMAIN][entry.entry_id].coordinator.data
    assert list(slots) == [1]
    assert slots[1].pin == PIN
    assert slots[1].name == "Guest"


@pytest.mark.enable_socket
async def test_services_reject_unknown_user(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """A user id that does not resolve to a user is refused."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "update_slot",
            {"entry_id": entry.entry_id, "slot": 1, "pin": "9999"},
            blocking=True,
            context=Context(user_id="does-not-exist"),
        )
    assert hass.data[DOMAIN][entry.entry_id].coordinator.data[1].pin == PIN


async def _assert_services_allowed(
    hass: HomeAssistant, entry: MockConfigEntry, context: Context
) -> None:
    """Run every protected service and check the effect."""
    async_mock_service(hass, "mqtt", "publish")
    slots = hass.data[DOMAIN][entry.entry_id].coordinator.data
    for service, data, returns_response in _service_calls(entry.entry_id):
        response = await hass.services.async_call(
            DOMAIN,
            service,
            data,
            blocking=True,
            context=context,
            return_response=returns_response,
        )
        await hass.async_block_till_done()
        if service == "update_slot" and "pin" in data:
            assert slots[1].pin == data["pin"]
        if service == "export_slots":
            assert response["slots"][0]["pin"] == "9999"
    # remove_slot ran last and cleared slot 1.
    assert 1 not in slots


@pytest.mark.enable_socket
async def test_services_allow_admin(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_admin_user: MockUser,
) -> None:
    """An administrator can use every PIN service."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    await _assert_services_allowed(hass, entry, Context(user_id=hass_admin_user.id))


@pytest.mark.enable_socket
async def test_services_allow_allowlisted_user(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_read_only_user: MockUser,
) -> None:
    """A non-admin on the allowlist can use every PIN service."""
    _ = enable_custom_integrations
    assert not hass_read_only_user.is_admin
    entry = await _setup_entry(hass, pin_users=[hass_read_only_user.id])
    await _assert_services_allowed(hass, entry, Context(user_id=hass_read_only_user.id))


@pytest.mark.enable_socket
async def test_services_allow_calls_without_user(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Automations and scripts (no user in the context) are allowed."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    await _assert_services_allowed(hass, entry, Context())


@pytest.mark.enable_socket
async def test_unprotected_services_stay_open(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_read_only_user: MockUser,
) -> None:
    """Services that neither write nor reveal a PIN need no PIN access."""
    _ = enable_custom_integrations
    entry = await _setup_entry(hass)
    context = Context(user_id=hass_read_only_user.id)
    response = await hass.services.async_call(
        DOMAIN,
        "get_slot",
        {"entry_id": entry.entry_id, "slot": 1},
        blocking=True,
        context=context,
        return_response=True,
    )
    assert response == {"name": "Guest", "status": ""}
    response = await hass.services.async_call(
        DOMAIN,
        "export_slots",
        {"entry_id": entry.entry_id},
        blocking=True,
        context=context,
        return_response=True,
    )
    assert response["slots"][0]["pin"] == ""
    assert not _contains(response, PIN)


@pytest.mark.enable_socket
async def test_options_flow_stores_pin_users(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    hass_admin_user: MockUser,
    hass_read_only_user: MockUser,
) -> None:
    """The options flow offers non-admin users and stores the allowlist."""
    _ = enable_custom_integrations
    hass.data["lockly_skip_frontend"] = True
    hass.data["lockly_skip_mqtt"] = True
    entry = MockConfigEntry(domain=DOMAIN, title="Lockly", data=dict(ENTRY_DATA))
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "form"
    selectors = {
        str(key): value
        for key, value in result["data_schema"].schema.items()
        if str(key) == CONF_PIN_USERS
    }
    options = selectors[CONF_PIN_USERS].config["options"]
    offered = [option["value"] for option in options]
    assert hass_read_only_user.id in offered
    assert hass_admin_user.id not in offered

    user_input = {
        CONF_FIRST_SLOT: DEFAULT_FIRST_SLOT,
        CONF_LAST_SLOT: DEFAULT_LAST_SLOT,
        CONF_MQTT_TOPIC: DEFAULT_MQTT_TOPIC,
        CONF_ENDPOINT: DEFAULT_ENDPOINT,
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**user_input, CONF_PIN_USERS: [hass_read_only_user.id]}
    )
    assert result["type"] == "create_entry"
    assert entry.options[CONF_PIN_USERS] == [hass_read_only_user.id]

    # Leaving the field out clears the list.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] == "create_entry"
    assert entry.options[CONF_PIN_USERS] == []


@pytest.mark.enable_socket
async def test_migration_purges_slot_sensor_history(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Upgrading purges what the recorder kept for the slot sensors, once."""
    _ = enable_custom_integrations
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Lockly",
        data=dict(ENTRY_DATA),
        version=2,
        minor_version=1,
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    sensor = registry.async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}-slot-1", config_entry=entry
    )
    registry.async_get_or_create(
        "event", DOMAIN, f"{entry.entry_id}-lock-event-x", config_entry=entry
    )
    purge_calls = async_mock_service(hass, "recorder", "purge_entities")

    assert await async_migrate_entry(hass, entry)
    assert entry.minor_version == PURGED_MINOR_VERSION
    assert len(purge_calls) == 1
    assert purge_calls[0].data == {"entity_id": [sensor.entity_id], "keep_days": 0}

    assert await async_migrate_entry(hass, entry)
    assert len(purge_calls) == 1
