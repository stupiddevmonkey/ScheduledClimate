"""Tests for the Scheduled Climate config and options flow."""

import pytest
from conftest import make_room_entry, make_target
from homeassistant import config_entries
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.components.climate import HVACMode
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.scheduled_climate.config_flow import (
    CONF_REMOVE,
    CONF_TARGET,
)
from custom_components.scheduled_climate.const import (
    CONF_APPLY_ON_START,
    CONF_DEFAULT_HVAC_MODE,
    CONF_OFF_BEHAVIOR,
    CONF_PLAN_NAME,
    CONF_PLANS,
    CONF_SCHEDULE_ENABLED,
    CONF_TARGET_ENTITY_ID,
    CONF_TARGETS,
    DEFAULT_PLAN_NAME,
    DOMAIN,
    OFF_BEHAVIOR_TURN_OFF,
    PLAN_MODE_MANUAL,
    PLAN_MODE_OUTDOOR_TEMP,
)
from custom_components.scheduled_climate.models import (
    PlanConfig,
    PlanSelectionConfig,
    RoomConfig,
    TargetBehavior,
)

TARGET_ENTITY_ID = "climate.living_room"
SECOND_TARGET_ID = "climate.bedroom"
SCHEDULE_ENTITY_ID = "schedule.office"
TARGET_KEY = "living-room-key"
BEDROOM_KEY = "bedroom-key"
PLAN_ID = "plan-default"


async def test_integration_is_visible_on_integrations_dashboard(
    hass: HomeAssistant,
) -> None:
    """Test the integration is not classified as a hidden helper."""
    integration = await async_get_integration(hass, DOMAIN)

    assert integration.integration_type == "service"


# ----------------------------------------------------------------------
# User flow
# ----------------------------------------------------------------------


async def _start_user_flow(hass: HomeAssistant) -> config_entries.ConfigFlowResult:
    """Start a user config flow."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )


async def test_user_flow_creates_room(hass: HomeAssistant) -> None:
    """Test the user step creates a room, its first target and a Default plan."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)

    result = await _start_user_flow(hass)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Living Room", CONF_TARGET_ENTITY_ID: TARGET_ENTITY_ID},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Living Room"

    data = result["data"]
    assert data[CONF_NAME] == "Living Room"
    assert len(data[CONF_TARGETS]) == 1
    assert data[CONF_TARGETS][0][CONF_TARGET_ENTITY_ID] == TARGET_ENTITY_ID

    plans = result["options"][CONF_PLANS]
    assert [plan[CONF_PLAN_NAME] for plan in plans] == [DEFAULT_PLAN_NAME]


async def test_user_flow_rejects_missing_target(hass: HomeAssistant) -> None:
    """Test rejecting a target that does not exist."""
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Missing", CONF_TARGET_ENTITY_ID: "climate.missing"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TARGET_ENTITY_ID: "target_not_found"}


async def test_user_flow_rejects_scheduled_climate_target(
    hass: HomeAssistant,
) -> None:
    """Test preventing wrappers from targeting other wrappers."""
    registry = er.async_get(hass)
    wrapper = registry.async_get_or_create(CLIMATE_DOMAIN, DOMAIN, "wrapper")
    hass.states.async_set(wrapper.entity_id, HVACMode.HEAT)

    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Nested", CONF_TARGET_ENTITY_ID: wrapper.entity_id},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TARGET_ENTITY_ID: "target_is_scheduled_climate"}


async def test_user_flow_rejects_duplicate_target(hass: HomeAssistant) -> None:
    """Test preventing a target already used by another room."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)
    make_room_entry(
        title="Existing",
        targets=[make_target(TARGET_ENTITY_ID, "Living Room", key=TARGET_KEY)],
    ).add_to_hass(hass)

    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Duplicate", CONF_TARGET_ENTITY_ID: TARGET_ENTITY_ID},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TARGET_ENTITY_ID: "target_already_configured"}


async def test_reconfigure_renames_room(hass: HomeAssistant) -> None:
    """Test reconfiguration only renames the room."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)
    entry = make_room_entry(
        title="Living Room",
        targets=[make_target(TARGET_ENTITY_ID, "Living Room", key=TARGET_KEY)],
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Lounge"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "Lounge"
    assert entry.data[CONF_NAME] == "Lounge"
    # The target list is untouched by a rename.
    assert entry.data[CONF_TARGETS][0][CONF_TARGET_ENTITY_ID] == TARGET_ENTITY_ID


# ----------------------------------------------------------------------
# Options flow
# ----------------------------------------------------------------------


def _single_target_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an added one-target, one-plan room entry."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)
    entry = make_room_entry(
        title="Living Room",
        targets=[make_target(TARGET_ENTITY_ID, "Living Room", key=TARGET_KEY)],
        plans=[PlanConfig(id=PLAN_ID, name=DEFAULT_PLAN_NAME)],
    )
    entry.add_to_hass(hass)
    return entry


async def test_options_add_target(hass: HomeAssistant) -> None:
    """Test adding another climate entity to the room."""
    entry = _single_target_entry(hass)
    hass.states.async_set(SECOND_TARGET_ID, HVACMode.HEAT)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "targets"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_target"}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_TARGET_ENTITY_ID: SECOND_TARGET_ID, CONF_NAME: "Bedroom"},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert {target.entity_id for target in room.targets} == {
        TARGET_ENTITY_ID,
        SECOND_TARGET_ID,
    }


async def test_options_edit_target(hass: HomeAssistant) -> None:
    """Test editing one target's behaviour."""
    entry = _single_target_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "targets"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_target"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TARGET: TARGET_KEY}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Lounge",
            CONF_TARGET_ENTITY_ID: TARGET_ENTITY_ID,
            CONF_SCHEDULE_ENABLED: True,
            CONF_DEFAULT_HVAC_MODE: HVACMode.HEAT,
            CONF_OFF_BEHAVIOR: OFF_BEHAVIOR_TURN_OFF,
            CONF_APPLY_ON_START: True,
            CONF_REMOVE: False,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert room.target_by_key(TARGET_KEY).name == "Lounge"
    assert room.behavior_for(TARGET_KEY).schedule_enabled is True


async def test_options_remove_last_target_is_rejected(hass: HomeAssistant) -> None:
    """Test the only target cannot be removed."""
    entry = _single_target_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "targets"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_target"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TARGET: TARGET_KEY}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Living Room",
            CONF_TARGET_ENTITY_ID: TARGET_ENTITY_ID,
            CONF_SCHEDULE_ENABLED: False,
            CONF_DEFAULT_HVAC_MODE: HVACMode.HEAT,
            CONF_OFF_BEHAVIOR: OFF_BEHAVIOR_TURN_OFF,
            CONF_APPLY_ON_START: True,
            CONF_REMOVE: True,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "last_target"}


async def test_options_remove_target(hass: HomeAssistant) -> None:
    """Test removing a target from a multi-target room."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)
    hass.states.async_set(SECOND_TARGET_ID, HVACMode.HEAT)
    entry = make_room_entry(
        title="Home",
        targets=[
            make_target(TARGET_ENTITY_ID, "Living Room", key=TARGET_KEY),
            make_target(SECOND_TARGET_ID, "Bedroom", key=BEDROOM_KEY),
        ],
        plans=[PlanConfig(id=PLAN_ID, name=DEFAULT_PLAN_NAME)],
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "targets"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_target"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TARGET: BEDROOM_KEY}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Bedroom",
            CONF_TARGET_ENTITY_ID: SECOND_TARGET_ID,
            CONF_SCHEDULE_ENABLED: False,
            CONF_DEFAULT_HVAC_MODE: HVACMode.HEAT,
            CONF_OFF_BEHAVIOR: OFF_BEHAVIOR_TURN_OFF,
            CONF_APPLY_ON_START: True,
            CONF_REMOVE: True,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert [target.key for target in room.targets] == [TARGET_KEY]


# ----------------------------------------------------------------------
# Awkward plan and target edits
# ----------------------------------------------------------------------


async def test_options_edit_target_rejects_entity_owned_by_another_room(
    hass: HomeAssistant,
) -> None:
    """Re-pointing a target at an entity another room owns is refused."""
    hass.states.async_set(TARGET_ENTITY_ID, HVACMode.HEAT)
    hass.states.async_set(SECOND_TARGET_ID, HVACMode.HEAT)

    entry = make_room_entry(
        title="Living Room",
        targets=[make_target(TARGET_ENTITY_ID, "Living Room", key=TARGET_KEY)],
        plans=[PlanConfig(id=PLAN_ID, name=DEFAULT_PLAN_NAME)],
    )
    entry.add_to_hass(hass)
    # A second room already owns the bedroom climate entity.
    make_room_entry(
        title="Bedroom",
        targets=[make_target(SECOND_TARGET_ID, "Bedroom", key=BEDROOM_KEY)],
    ).add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "targets"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_target"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_TARGET: TARGET_KEY}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Living Room",
            CONF_TARGET_ENTITY_ID: SECOND_TARGET_ID,
            CONF_SCHEDULE_ENABLED: False,
            CONF_DEFAULT_HVAC_MODE: HVACMode.HEAT,
            CONF_OFF_BEHAVIOR: OFF_BEHAVIOR_TURN_OFF,
            CONF_APPLY_ON_START: True,
            CONF_REMOVE: False,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TARGET_ENTITY_ID: "target_already_configured"}


async def _open_area(
    hass: HomeAssistant, entry: MockConfigEntry, area: str
) -> config_entries.ConfigFlowResult:
    """Open one area of the public configuration workflow."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": area}
    )


async def _open_plan(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    *,
    action: str = "edit",
    plan_id: str = PLAN_ID,
    mode: str = PLAN_MODE_MANUAL,
    outdoor: str | None = None,
) -> config_entries.ConfigFlowResult:
    """Stage selection settings and open the second screen."""
    result = await _open_area(hass, entry, "plans")
    user_input = {"mode": mode, "plan_action": action, "plan": plan_id}
    if outdoor:
        user_input["outdoor_temp_entity_id"] = outdoor
    return await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )


async def test_options_groups_related_settings(hass: HomeAssistant) -> None:
    """Only the three consolidated areas are exposed to users."""
    entry = _single_target_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["menu_options"] == ["plans", "targets", "preferences"]
    result = await _open_area(hass, entry, "targets")
    assert result["menu_options"] == ["edit_target", "add_target"]


@pytest.mark.parametrize(
    ("user_input", "error"),
    [
        ({"mode": PLAN_MODE_MANUAL, "plan_action": "settings"}, None),
        (
            {"mode": PLAN_MODE_OUTDOOR_TEMP, "plan_action": "settings"},
            {"outdoor_temp_entity_id": "outdoor_sensor_required"},
        ),
        (
            {"mode": PLAN_MODE_MANUAL, "plan_action": "edit"},
            {"plan": "plan_required"},
        ),
    ],
)
async def test_clearing_plan_selection_controls_does_not_restore_old_values(
    hass: HomeAssistant,
    user_input: dict[str, str],
    error: dict[str, str] | None,
) -> None:
    """Cleared pickers are respected or rejected, never silently repopulated."""
    hass.states.async_set("sensor.outdoor", "40.5")
    entry = make_room_entry(
        targets=[make_target(TARGET_ENTITY_ID, key=TARGET_KEY)],
        plan_selection=PlanSelectionConfig(
            mode=PLAN_MODE_OUTDOOR_TEMP, outdoor_temp_entity_id="sensor.outdoor"
        ),
    )
    entry.add_to_hass(hass)
    original = dict(entry.options)
    result = await _open_area(hass, entry, "plans")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    if error:
        assert result["errors"] == error
        assert dict(entry.options) == original
    else:
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert (
            RoomConfig.from_entry(entry).plan_selection.outdoor_temp_entity_id is None
        )


async def test_selection_rules_and_helpers_save_together(hass: HomeAssistant) -> None:
    """A single guided edit saves Fahrenheit rules, helpers and target enabling."""
    entry = _single_target_entry(hass)
    original = dict(entry.options)
    hass.states.async_set("sensor.outdoor", "40.5", {"unit_of_measurement": "°F"})
    hass.states.async_set(SCHEDULE_ENTITY_ID, "off")
    result = await _open_area(hass, entry, "plans")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "mode": PLAN_MODE_OUTDOOR_TEMP,
            "outdoor_temp_entity_id": "sensor.outdoor",
            "switching": {"hysteresis": 2.0, "sustain_minutes": 5},
            "plan_action": "edit",
            "plan": PLAN_ID,
        },
    )
    assert result["step_id"] == "plan_details"
    assert dict(entry.options) == original
    activation = result["data_schema"].schema["activation"]
    assert (
        activation.schema.schema["min_outdoor_temp"].config["unit_of_measurement"]
        == "°F"
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Summer",
            "activation": {"min_outdoor_temp": 90.0},
            "schedule_links": {TARGET_KEY: SCHEDULE_ENTITY_ID},
            "scheduled_targets": [TARGET_KEY],
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert room.plan_selection.mode == PLAN_MODE_OUTDOOR_TEMP
    assert room.plan_selection.hysteresis == 2.0
    assert room.plan_selection.sustain_minutes == 5
    plan = room.plan_by_id(PLAN_ID)
    assert plan is not None
    assert plan.name == "Summer"
    assert plan.min_outdoor_temp == 90.0
    assert plan.schedule_for(TARGET_KEY) == SCHEDULE_ENTITY_ID
    assert room.behavior_for(TARGET_KEY).schedule_enabled


async def test_cancelling_guided_edit_does_not_save_selection(
    hass: HomeAssistant,
) -> None:
    """Staged changes are discarded when the flow is cancelled."""
    entry = _single_target_entry(hass)
    hass.states.async_set("sensor.outdoor", "40")
    original = dict(entry.options)
    result = await _open_plan(
        hass, entry, mode=PLAN_MODE_OUTDOOR_TEMP, outdoor="sensor.outdoor"
    )
    assert result["step_id"] == "plan_details"
    hass.config_entries.options.async_abort(result["flow_id"])
    assert dict(entry.options) == original


@pytest.mark.parametrize(
    ("outdoor", "error"),
    [(None, "outdoor_sensor_required"), ("sensor.missing", "outdoor_sensor_not_found")],
)
async def test_guided_selection_requires_an_existing_sensor(
    hass: HomeAssistant, outdoor: str | None, error: str
) -> None:
    """Outdoor mode validates the entity before offering temperature rules."""
    entry = _single_target_entry(hass)
    result = await _open_plan(hass, entry, mode=PLAN_MODE_OUTDOOR_TEMP, outdoor=outdoor)
    assert result["step_id"] == "plans"
    assert result["errors"] == {"outdoor_temp_entity_id": error}
    assert RoomConfig.from_entry(entry).plan_selection.mode == PLAN_MODE_MANUAL


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"name": "   "}, {"name": "plan_name_required"}),
        (
            {"activation": {"min_outdoor_temp": 70, "max_outdoor_temp": 60}},
            {"base": "plan_band_inverted"},
        ),
        (
            {"schedule_links": {TARGET_KEY: "schedule.missing"}},
            {"schedule_links": "schedule_not_found"},
        ),
    ],
)
async def test_guided_plan_errors_preserve_draft_and_configuration(
    hass: HomeAssistant,
    changes: dict[str, str | dict[str, int | str]],
    error: dict[str, str],
) -> None:
    """A rejected edit retains the entered values without partially saving."""
    entry = _single_target_entry(hass)
    hass.states.async_set("sensor.outdoor", "40")
    original = dict(entry.options)
    result = await _open_plan(
        hass, entry, mode=PLAN_MODE_OUTDOOR_TEMP, outdoor="sensor.outdoor"
    )
    data = {"name": "Summer", "scheduled_targets": [TARGET_KEY], **changes}
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    assert result["errors"] == error
    assert result["step_id"] == "plan_details"
    assert dict(entry.options) == original

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Summer",
            "activation": {"min_outdoor_temp": 70},
            "scheduled_targets": [TARGET_KEY],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert RoomConfig.from_entry(entry).plan_selection.mode == PLAN_MODE_OUTDOOR_TEMP


@pytest.mark.parametrize("remove", [False, True])
async def test_guided_rename_collision_and_plan_deletion(
    hass: HomeAssistant, remove: bool
) -> None:
    """Rename errors are atomic; deletion preserves other plans and helpers."""
    hass.states.async_set("sensor.outdoor", "40.5")
    hass.states.async_set(SCHEDULE_ENTITY_ID, "off")
    remaining = PlanConfig(
        id="plan-winter",
        name="Winter",
        max_outdoor_temp=60,
        schedules={TARGET_KEY: SCHEDULE_ENTITY_ID},
    )
    entry = make_room_entry(
        targets=[make_target(TARGET_ENTITY_ID, key=TARGET_KEY)],
        plans=[
            PlanConfig(id=PLAN_ID, name="Summer"),
            remaining,
        ],
    )
    entry.add_to_hass(hass)
    original = dict(entry.options)
    result = await _open_plan(
        hass, entry, mode=PLAN_MODE_OUTDOOR_TEMP, outdoor="sensor.outdoor"
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Winter",
            "remove": remove,
            "activation": {"min_outdoor_temp": 70},
            "scheduled_targets": [],
        },
    )
    if remove:
        assert result["type"] is FlowResultType.CREATE_ENTRY
        room = RoomConfig.from_entry(entry)
        assert room.plans == (remaining,)
        assert room.plan_selection.mode == PLAN_MODE_OUTDOOR_TEMP
        assert room.plan_selection.outdoor_temp_entity_id == "sensor.outdoor"
    else:
        assert result["errors"] == {"name": "plan_name_taken"}
        assert dict(entry.options) == original
    assert hass.states.get(SCHEDULE_ENTITY_ID) is not None


@pytest.mark.parametrize("name", ["Default", "  default  ", "DEFAULT"])
async def test_guided_add_plan_rejects_duplicate_names(
    hass: HomeAssistant, name: str
) -> None:
    """The new creation path preserves case-insensitive name validation."""
    entry = _single_target_entry(hass)
    result = await _open_plan(hass, entry, action="add")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": name, "scheduled_targets": []}
    )
    assert result["errors"] == {"name": "plan_name_taken"}


async def test_guided_add_plan_keeps_existing_plans_and_helpers(
    hass: HomeAssistant,
) -> None:
    """Adding a plan does not replace the default plan or mint unstable IDs."""
    entry = _single_target_entry(hass)
    result = await _open_plan(hass, entry, action="add")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Night", "scheduled_targets": []}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert room.plan_names == ("Default", "Night")
    assert room.plan_by_id(PLAN_ID) is not None


async def test_manual_plan_edit_preserves_hidden_temperature_rules(
    hass: HomeAssistant,
) -> None:
    """Switching to manual hides inactive rules without deleting stored bands."""
    entry = make_room_entry(
        targets=[make_target(TARGET_ENTITY_ID, key=TARGET_KEY)],
        plans=[PlanConfig(id=PLAN_ID, name="Summer", min_outdoor_temp=70)],
        plan_selection=PlanSelectionConfig(
            mode=PLAN_MODE_OUTDOOR_TEMP,
            outdoor_temp_entity_id="sensor.outdoor",
            hysteresis=3.5,
            sustain_minutes=17,
        ),
    )
    entry.add_to_hass(hass)
    result = await _open_plan(hass, entry, mode=PLAN_MODE_MANUAL)
    assert "activation" not in result["data_schema"].schema
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Warm weather", "scheduled_targets": []}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    plan = room.plan_by_id(PLAN_ID)
    assert plan is not None
    assert plan.min_outdoor_temp == 70
    assert room.plan_selection.hysteresis == 3.5
    assert room.plan_selection.sustain_minutes == 17


async def test_guided_edit_links_all_targets_without_altering_other_behaviors(
    hass: HomeAssistant,
) -> None:
    """Multi-target helper pickers support linking, clearing and pausing."""
    hass.states.async_set(SCHEDULE_ENTITY_ID, "off")
    hass.states.async_set("schedule.bedroom", "off")
    entry = make_room_entry(
        targets=[
            make_target(TARGET_ENTITY_ID, "Minisplit", key=TARGET_KEY),
            make_target(SECOND_TARGET_ID, "Radiant", key=BEDROOM_KEY),
        ],
        behaviors={
            TARGET_KEY: TargetBehavior(default_hvac_mode=HVACMode.COOL),
            BEDROOM_KEY: TargetBehavior(schedule_enabled=True, apply_on_start=False),
        },
        plans=[
            PlanConfig(
                id=PLAN_ID, name="Default", schedules={BEDROOM_KEY: "schedule.bedroom"}
            )
        ],
    )
    entry.add_to_hass(hass)
    result = await _open_plan(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Default",
            "schedule_links": {TARGET_KEY: SCHEDULE_ENTITY_ID},
            "scheduled_targets": [TARGET_KEY],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    plan = room.plan_by_id(PLAN_ID)
    assert plan is not None
    assert plan.schedule_for(TARGET_KEY) == SCHEDULE_ENTITY_ID
    assert plan.schedule_for(BEDROOM_KEY) is None
    assert room.behavior_for(TARGET_KEY).default_hvac_mode == HVACMode.COOL
    assert not room.behavior_for(BEDROOM_KEY).apply_on_start
    assert not room.behavior_for(BEDROOM_KEY).schedule_enabled
    assert hass.states.get("schedule.bedroom") is not None


async def test_selection_only_does_not_change_plan_rules(hass: HomeAssistant) -> None:
    """Room selection can be saved without entering or changing a plan."""
    entry = _single_target_entry(hass)
    result = await _open_area(hass, entry, "plans")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "mode": PLAN_MODE_MANUAL,
            "plan_action": "settings",
            "switching": {"hysteresis": 3, "sustain_minutes": 15},
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = RoomConfig.from_entry(entry)
    assert room.plan_selection.hysteresis == 3
    assert room.plan_selection.sustain_minutes == 15
    assert room.plan_names == ("Default",)


@pytest.mark.parametrize("schedule_input", [{}, {"schedule_links": {}}])
async def test_guided_edit_can_clear_existing_bounds_and_helper_links(
    hass: HomeAssistant, schedule_input: dict[str, dict[str, str]]
) -> None:
    """Clearing optional controls creates a fallback without deleting helpers."""
    hass.states.async_set("sensor.outdoor", "40.5")
    hass.states.async_set(SCHEDULE_ENTITY_ID, "off")
    entry = make_room_entry(
        targets=[make_target(TARGET_ENTITY_ID, key=TARGET_KEY)],
        plans=[
            PlanConfig(
                id=PLAN_ID,
                name="Summer",
                min_outdoor_temp=70,
                max_outdoor_temp=80,
                schedules={TARGET_KEY: SCHEDULE_ENTITY_ID},
            )
        ],
        plan_selection=PlanSelectionConfig(
            mode=PLAN_MODE_OUTDOOR_TEMP, outdoor_temp_entity_id="sensor.outdoor"
        ),
    )
    entry.add_to_hass(hass)
    result = await _open_plan(
        hass, entry, mode=PLAN_MODE_OUTDOOR_TEMP, outdoor="sensor.outdoor"
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Fallback",
            "activation": {},
            "scheduled_targets": [],
            **schedule_input,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    plan = RoomConfig.from_entry(entry).plan_by_id(PLAN_ID)
    assert plan is not None
    assert not plan.bounded
    assert plan.schedule_for(TARGET_KEY) is None
    assert hass.states.get(SCHEDULE_ENTITY_ID) is not None


@pytest.mark.parametrize(
    ("holds", "error"),
    [
        ({"default_minutes": 200, "max_minutes": 100}, {"base": "override_bounds"}),
        ({"default_minutes": 60, "max_minutes": 240}, None),
    ],
)
async def test_room_preferences_save_visibility_and_validate_holds(
    hass: HomeAssistant, holds: dict[str, int], error: dict[str, str] | None
) -> None:
    """Room preferences validate hold limits before changing visibility."""
    entry = _single_target_entry(hass)
    result = await _open_area(hass, entry, "preferences")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"hide_targets": False, "hold_limits": holds}
    )
    room = RoomConfig.from_entry(entry)
    if error:
        assert result["errors"] == error
        assert room.hide_targets
    else:
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert not room.hide_targets
        assert room.override.default_minutes == 60
        assert room.override.max_minutes == 240
