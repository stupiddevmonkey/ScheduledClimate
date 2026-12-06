"""Config flow for Scheduled Climate."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.climate import ATTR_HVAC_MODES, HVACMode
from homeassistant.components.schedule import DOMAIN as SCHEDULE_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult, section
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    ObjectSelectorConfig,
    ObjectSelectorField,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_ACTIVATION,
    CONF_APPLY_ON_START,
    CONF_DEFAULT_HVAC_MODE,
    CONF_HIDE_TARGETS,
    CONF_HOLD_LIMITS,
    CONF_HYSTERESIS,
    CONF_OFF_BEHAVIOR,
    CONF_OUTDOOR_TEMP_ENTITY_ID,
    CONF_OVERRIDE_DEFAULT_MINUTES,
    CONF_OVERRIDE_MAX_MINUTES,
    CONF_PLAN_ACTION,
    CONF_PLAN_CHOICE,
    CONF_PLAN_ICON,
    CONF_PLAN_MAX_OUTDOOR_TEMP,
    CONF_PLAN_MIN_OUTDOOR_TEMP,
    CONF_PLAN_SELECTION_MODE,
    CONF_SCHEDULE_ENABLED,
    CONF_SCHEDULE_LINKS,
    CONF_SCHEDULED_TARGETS,
    CONF_SUSTAIN_MINUTES,
    CONF_SWITCHING,
    CONF_TARGET_ENTITY_ID,
    CONF_TARGETS,
    DEFAULT_PLAN_NAME,
    DOMAIN,
    OFF_BEHAVIORS,
    PLAN_ACTION_ADD,
    PLAN_ACTION_EDIT,
    PLAN_ACTION_SETTINGS,
    PLAN_MODE_OUTDOOR_TEMP,
    PLAN_MODES,
)
from .models import (
    OverrideConfig,
    PlanConfig,
    PlanSelectionConfig,
    RoomConfig,
    TargetBehavior,
    TargetConfig,
    build_options,
    new_key,
    options_from_config,
    targets_as_data,
)
from .visibility import async_unhide_targets

CONF_TARGET = "target"
CONF_REMOVE = "remove"

OPTIONS_MENU = (
    "plans",
    "targets",
    "preferences",
)


def _entity_name(hass: HomeAssistant, entity_id: str, fallback: str) -> str:
    """Return a friendly name for an entity, falling back when unknown."""
    state = hass.states.get(entity_id)
    if state is None:
        return fallback
    name = state.attributes.get("friendly_name")
    return str(name) if name else fallback


def _hvac_modes(hass: HomeAssistant, entity_id: str | None) -> list[str]:
    """Return the on modes a target offers, or every standard mode."""
    state = hass.states.get(entity_id) if entity_id else None
    modes = [
        mode
        for mode in (state.attributes.get(ATTR_HVAC_MODES, []) if state else [])
        if mode != HVACMode.OFF
    ]
    return modes or [mode for mode in HVACMode if mode is not HVACMode.OFF]


def _target_error(
    hass: HomeAssistant,
    entity_id: str,
    *,
    current_entry_id: str | None,
    room: RoomConfig | None = None,
    allow_key: str | None = None,
) -> str | None:
    """Return a validation error for a chosen climate entity, if any."""
    if hass.states.get(entity_id) is None:
        return "target_not_found"

    registry_entry = er.async_get(hass).async_get(entity_id)
    if registry_entry is not None and registry_entry.platform == DOMAIN:
        return "target_is_scheduled_climate"

    if room is not None:
        clash = room.target_by_entity_id(entity_id)
        if clash is not None and clash.key != allow_key:
            return "target_already_configured"

    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == current_entry_id:
            continue
        other = RoomConfig.from_entry(entry)
        if other.target_by_entity_id(entity_id) is not None:
            return "target_already_configured"

    return None


def _temperature_selector(unit: str | None = None) -> NumberSelector:
    """Return the selector used for an outdoor temperature bound."""
    config = NumberSelectorConfig(step=0.5, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _initial_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Return the schema that creates a room around its first target."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "Scheduled Climate")
            ): str,
            vol.Required(
                CONF_TARGET_ENTITY_ID,
                default=defaults.get(CONF_TARGET_ENTITY_ID, vol.UNDEFINED),
            ): EntitySelector(EntitySelectorConfig(domain=Platform.CLIMATE)),
        }
    )


class ScheduledClimateConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Scheduled Climate."""

    VERSION = 3

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> ScheduledClimateOptionsFlow:
        """Return the options flow handler."""
        return ScheduledClimateOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Create a room around its first climate entity."""
        errors: dict[str, str] = {}

        if user_input is not None:
            entity_id = user_input[CONF_TARGET_ENTITY_ID]
            if error := _target_error(self.hass, entity_id, current_entry_id=None):
                errors[CONF_TARGET_ENTITY_ID] = error
            else:
                name = user_input[CONF_NAME]
                target = TargetConfig(
                    key=new_key(),
                    entity_id=entity_id,
                    name=_entity_name(self.hass, entity_id, name),
                )
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_TARGETS: targets_as_data([target]),
                    },
                    options=build_options(
                        behaviors={target.key: TargetBehavior()},
                        plans=[PlanConfig(id=new_key(), name=DEFAULT_PLAN_NAME)],
                        plan_selection=PlanSelectionConfig(),
                        override=OverrideConfig(),
                    ),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_initial_schema(),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Rename the room. Its climate entities are managed from the options."""
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            return self.async_update_reload_and_abort(
                entry,
                data_updates={CONF_NAME: user_input[CONF_NAME]},
                title=user_input[CONF_NAME],
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=entry.data.get(CONF_NAME, entry.title)
                    ): str
                }
            ),
        )


class ScheduledClimateOptionsFlow(config_entries.OptionsFlow):
    """Manage the targets, plans and plan selection of one room."""

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._target_key: str | None = None
        self._plan_id: str | None = None
        self._selection: PlanSelectionConfig | None = None

    @property
    def room(self) -> RoomConfig:
        """Return the current room configuration."""
        return RoomConfig.from_entry(self.config_entry)

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show what can be configured for this room."""
        return self.async_show_menu(step_id="init", menu_options=list(OPTIONS_MENU))

    async def async_step_targets(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Group adding and editing the room's climate entities."""
        options = ["add_target"]
        if self.room.targets:
            options.insert(0, "edit_target")
        return self.async_show_menu(step_id="targets", menu_options=options)

    def _sensor_unit(self, selection: PlanSelectionConfig) -> str | None:
        """Return the sensor's reported unit without converting stored bounds."""
        state = (
            self.hass.states.get(selection.outdoor_temp_entity_id)
            if selection.outdoor_temp_entity_id
            else None
        )
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
        return unit if isinstance(unit, str) and unit else None

    async def async_step_plans(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Stage selection settings and continue directly into a plan's rules."""
        room = self.room
        selection = self._selection or room.plan_selection
        errors: dict[str, str] = {}
        if user_input is not None:
            mode = user_input[CONF_PLAN_SELECTION_MODE]
            outdoor = user_input.get(CONF_OUTDOOR_TEMP_ENTITY_ID) or None
            switching = user_input.get(CONF_SWITCHING, {})
            selection = PlanSelectionConfig(
                mode=mode,
                outdoor_temp_entity_id=outdoor,
                hysteresis=float(switching.get(CONF_HYSTERESIS, selection.hysteresis)),
                sustain_minutes=int(
                    switching.get(CONF_SUSTAIN_MINUTES, selection.sustain_minutes)
                ),
            )
            action = user_input[CONF_PLAN_ACTION]
            if mode == PLAN_MODE_OUTDOOR_TEMP and outdoor is None:
                errors[CONF_OUTDOOR_TEMP_ENTITY_ID] = "outdoor_sensor_required"
            elif (
                mode == PLAN_MODE_OUTDOOR_TEMP
                and outdoor
                and self.hass.states.get(outdoor) is None
            ):
                errors[CONF_OUTDOOR_TEMP_ENTITY_ID] = "outdoor_sensor_not_found"
            elif (
                action == PLAN_ACTION_EDIT
                and room.plan_by_id(user_input.get(CONF_PLAN_CHOICE)) is None
            ):
                errors[CONF_PLAN_CHOICE] = "plan_required"
            elif action == PLAN_ACTION_SETTINGS:
                return self.async_create_entry(
                    data=options_from_config(room, plan_selection=selection)
                )
            else:
                self._selection = selection
                self._plan_id = (
                    user_input[CONF_PLAN_CHOICE] if action == PLAN_ACTION_EDIT else None
                )
                return await self.async_step_plan_details()

        unit = self._sensor_unit(selection)
        hysteresis_config = NumberSelectorConfig(
            min=0, max=20, step=0.5, mode=NumberSelectorMode.SLIDER
        )
        if unit:
            hysteresis_config["unit_of_measurement"] = unit
        schema: dict[vol.Marker, Any] = {
            vol.Required(
                CONF_PLAN_SELECTION_MODE, default=selection.mode
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(PLAN_MODES),
                    mode=SelectSelectorMode.LIST,
                    translation_key="plan_selection_mode",
                )
            ),
            vol.Optional(CONF_OUTDOOR_TEMP_ENTITY_ID): EntitySelector(
                EntitySelectorConfig(
                    domain=[Platform.SENSOR, Platform.NUMBER, "input_number"]
                )
            ),
            vol.Optional(CONF_SWITCHING): section(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_HYSTERESIS, default=selection.hysteresis
                        ): NumberSelector(hysteresis_config),
                        vol.Required(
                            CONF_SUSTAIN_MINUTES, default=selection.sustain_minutes
                        ): NumberSelector(
                            NumberSelectorConfig(
                                min=0,
                                max=1440,
                                step=1,
                                mode=NumberSelectorMode.BOX,
                                unit_of_measurement="min",
                            )
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            vol.Required(
                CONF_PLAN_ACTION,
                default=PLAN_ACTION_EDIT if room.plans else PLAN_ACTION_ADD,
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        PLAN_ACTION_EDIT,
                        PLAN_ACTION_ADD,
                        PLAN_ACTION_SETTINGS,
                    ],
                    mode=SelectSelectorMode.LIST,
                    translation_key="plan_action",
                )
            ),
        }
        if room.plans:
            schema[vol.Optional(CONF_PLAN_CHOICE)] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=plan.id, label=plan.name)
                        for plan in room.plans
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        return self.async_show_form(
            step_id="plans",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema),
                user_input
                if user_input is not None
                else {
                    CONF_OUTDOOR_TEMP_ENTITY_ID: selection.outdoor_temp_entity_id,
                    CONF_PLAN_CHOICE: room.plans[0].id if room.plans else None,
                },
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_plan_details(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Save a plan, its helpers and the staged room selection together."""
        room = self.room
        selection = self._selection or room.plan_selection
        plan = room.plan_by_id(self._plan_id)
        if self._plan_id is not None and plan is None:
            return self.async_abort(reason="no_plans")
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_REMOVE):
                if plan is None or len(room.plans) <= 1:
                    errors["base"] = "last_plan"
                else:
                    return self.async_create_entry(
                        data=options_from_config(
                            room,
                            plans=[item for item in room.plans if item.id != plan.id],
                            plan_selection=selection,
                        )
                    )
            else:
                name = user_input[CONF_NAME].strip()
                clash = room.plan_by_name(name)
                activation = user_input.get(CONF_ACTIVATION, {})
                minimum = (
                    activation.get(CONF_PLAN_MIN_OUTDOOR_TEMP)
                    if selection.mode == PLAN_MODE_OUTDOOR_TEMP
                    else plan.min_outdoor_temp
                    if plan
                    else None
                )
                maximum = (
                    activation.get(CONF_PLAN_MAX_OUTDOOR_TEMP)
                    if selection.mode == PLAN_MODE_OUTDOOR_TEMP
                    else plan.max_outdoor_temp
                    if plan
                    else None
                )
                schedules = user_input.get(CONF_SCHEDULE_LINKS, {})
                if not name:
                    errors[CONF_NAME] = "plan_name_required"
                elif clash is not None and (plan is None or clash.id != plan.id):
                    errors[CONF_NAME] = "plan_name_taken"
                elif minimum is not None and maximum is not None and minimum >= maximum:
                    errors["base"] = "plan_band_inverted"
                elif any(
                    room.target_by_key(key) is None
                    or not isinstance(entity_id, str)
                    or not entity_id.startswith(f"{SCHEDULE_DOMAIN}.")
                    or self.hass.states.get(entity_id) is None
                    for key, entity_id in schedules.items()
                ):
                    errors[CONF_SCHEDULE_LINKS] = "schedule_not_found"
                else:
                    updated = PlanConfig(
                        id=plan.id if plan else new_key(),
                        name=name,
                        icon=user_input.get(CONF_PLAN_ICON) or None,
                        min_outdoor_temp=minimum,
                        max_outdoor_temp=maximum,
                        schedules=schedules,
                    )
                    plans = (
                        [updated if item.id == plan.id else item for item in room.plans]
                        if plan
                        else [*room.plans, updated]
                    )
                    enabled = set(user_input[CONF_SCHEDULED_TARGETS])
                    behaviors = {
                        target.key: replace(
                            room.behavior_for(target.key),
                            schedule_enabled=target.key in enabled,
                        )
                        for target in room.targets
                    }
                    return self.async_create_entry(
                        data=options_from_config(
                            room,
                            plans=plans,
                            behaviors=behaviors,
                            plan_selection=selection,
                        )
                    )

        suggested: dict[str, Any] = {
            CONF_PLAN_ICON: plan.icon if plan else None,
            CONF_SCHEDULE_LINKS: dict(plan.schedules) if plan else {},
            CONF_ACTIVATION: (
                {
                    key: value
                    for key, value in (
                        (CONF_PLAN_MIN_OUTDOOR_TEMP, plan.min_outdoor_temp),
                        (CONF_PLAN_MAX_OUTDOOR_TEMP, plan.max_outdoor_temp),
                    )
                    if value is not None
                }
                if plan
                else {}
            ),
        }
        schema: dict[vol.Marker, Any] = {
            vol.Required(
                CONF_NAME, default=plan.name if plan else vol.UNDEFINED
            ): TextSelector(),
            vol.Optional(CONF_PLAN_ICON): IconSelector(),
        }
        if selection.mode == PLAN_MODE_OUTDOOR_TEMP:
            schema[vol.Optional(CONF_ACTIVATION)] = section(
                vol.Schema(
                    {
                        vol.Optional(CONF_PLAN_MIN_OUTDOOR_TEMP): _temperature_selector(
                            self._sensor_unit(selection)
                        ),
                        vol.Optional(CONF_PLAN_MAX_OUTDOOR_TEMP): _temperature_selector(
                            self._sensor_unit(selection)
                        ),
                    }
                )
            )
        fields: dict[str, ObjectSelectorField] = {
            target.key: ObjectSelectorField(
                label=target.name,
                required=False,
                selector=EntitySelector(
                    EntitySelectorConfig(domain=SCHEDULE_DOMAIN)
                ).serialize()["selector"],
            )
            for target in room.targets
        }
        schema[vol.Optional(CONF_SCHEDULE_LINKS, default=dict)] = ObjectSelector(
            ObjectSelectorConfig(fields=fields)
        )
        schema[
            vol.Required(
                CONF_SCHEDULED_TARGETS,
                default=[
                    target.key
                    for target in room.targets
                    if room.behavior_for(target.key).schedule_enabled
                ],
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=target.key, label=target.name)
                    for target in room.targets
                ],
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        )
        if plan and len(room.plans) > 1:
            schema[vol.Optional(CONF_REMOVE, default=False)] = BooleanSelector()
        return self.async_show_form(
            step_id="plan_details",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input if user_input is not None else suggested
            ),
            errors=errors,
            last_step=True,
        )

    async def async_step_preferences(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Configure hold limits and wrapped-entity visibility together."""
        room = self.room
        errors: dict[str, str] = {}
        if user_input is not None:
            holds = user_input.get(CONF_HOLD_LIMITS, {})
            default = int(
                holds.get(CONF_OVERRIDE_DEFAULT_MINUTES, room.override.default_minutes)
            )
            maximum = int(
                holds.get(CONF_OVERRIDE_MAX_MINUTES, room.override.max_minutes)
            )
            if default > maximum:
                errors["base"] = "override_bounds"
            else:
                return self.async_create_entry(
                    data=options_from_config(
                        room,
                        override=OverrideConfig(
                            default_minutes=default, max_minutes=maximum
                        ),
                        hide_targets=user_input[CONF_HIDE_TARGETS],
                    )
                )
        return self.async_show_form(
            step_id="preferences",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_HIDE_TARGETS, default=room.hide_targets
                        ): BooleanSelector(),
                        vol.Optional(CONF_HOLD_LIMITS): section(
                            vol.Schema(
                                {
                                    vol.Required(
                                        CONF_OVERRIDE_DEFAULT_MINUTES,
                                        default=room.override.default_minutes,
                                    ): NumberSelector(
                                        NumberSelectorConfig(
                                            min=1,
                                            max=1440,
                                            step=1,
                                            mode=NumberSelectorMode.BOX,
                                            unit_of_measurement="min",
                                        )
                                    ),
                                    vol.Required(
                                        CONF_OVERRIDE_MAX_MINUTES,
                                        default=room.override.max_minutes,
                                    ): NumberSelector(
                                        NumberSelectorConfig(
                                            min=1,
                                            max=1440,
                                            step=1,
                                            mode=NumberSelectorMode.BOX,
                                            unit_of_measurement="min",
                                        )
                                    ),
                                }
                            ),
                            {"collapsed": True},
                        ),
                    }
                ),
                user_input,
            ),
            errors=errors,
            last_step=True,
        )

    # ------------------------------------------------------------------
    # Targets
    # ------------------------------------------------------------------

    async def async_step_add_target(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Add another climate entity to the room."""
        room = self.room
        errors: dict[str, str] = {}

        if user_input is not None:
            entity_id = user_input[CONF_TARGET_ENTITY_ID]
            error = _target_error(
                self.hass,
                entity_id,
                current_entry_id=self.config_entry.entry_id,
                room=room,
            )
            if error:
                errors[CONF_TARGET_ENTITY_ID] = error
            else:
                target = TargetConfig(
                    key=new_key(),
                    entity_id=entity_id,
                    name=user_input.get(CONF_NAME)
                    or _entity_name(self.hass, entity_id, entity_id),
                )
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={
                        **self.config_entry.data,
                        CONF_TARGETS: targets_as_data([*room.targets, target]),
                    },
                )
                behaviors = dict(room.behaviors)
                behaviors[target.key] = TargetBehavior()
                return self.async_create_entry(
                    data=options_from_config(room, behaviors=behaviors)
                )

        return self.async_show_form(
            step_id="add_target",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TARGET_ENTITY_ID): EntitySelector(
                        EntitySelectorConfig(domain=Platform.CLIMATE)
                    ),
                    vol.Optional(CONF_NAME): TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_edit_target(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Pick which climate entity to edit."""
        room = self.room
        if not room.targets:
            return self.async_abort(reason="no_targets")

        if user_input is not None:
            self._target_key = user_input[CONF_TARGET]
            return await self.async_step_target_options()

        return self.async_show_form(
            step_id="edit_target",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TARGET): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=target.key, label=target.name)
                                for target in room.targets
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_target_options(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit or remove one climate entity."""
        room = self.room
        target = room.target_by_key(self._target_key or "")
        if target is None:
            return self.async_abort(reason="no_targets")

        errors: dict[str, str] = {}
        behavior = room.behavior_for(target.key)

        if user_input is not None:
            if user_input.get(CONF_REMOVE):
                if len(room.targets) <= 1:
                    errors["base"] = "last_target"
                else:
                    return self._remove_target(room, target)
            else:
                entity_id = user_input[CONF_TARGET_ENTITY_ID]
                error = _target_error(
                    self.hass,
                    entity_id,
                    current_entry_id=self.config_entry.entry_id,
                    room=room,
                    allow_key=target.key,
                )
                if error:
                    errors[CONF_TARGET_ENTITY_ID] = error
                else:
                    return self._save_target(room, target, user_input)

        return self.async_show_form(
            step_id="target_options",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=target.name): TextSelector(),
                    vol.Required(
                        CONF_TARGET_ENTITY_ID, default=target.entity_id
                    ): EntitySelector(EntitySelectorConfig(domain=Platform.CLIMATE)),
                    vol.Required(
                        CONF_SCHEDULE_ENABLED, default=behavior.schedule_enabled
                    ): BooleanSelector(),
                    vol.Required(
                        CONF_DEFAULT_HVAC_MODE, default=behavior.default_hvac_mode
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=_hvac_modes(self.hass, target.entity_id),
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key="hvac_mode",
                        )
                    ),
                    vol.Required(
                        CONF_OFF_BEHAVIOR, default=behavior.off_behavior
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=list(OFF_BEHAVIORS),
                            mode=SelectSelectorMode.LIST,
                            translation_key="off_behavior",
                        )
                    ),
                    vol.Required(
                        CONF_APPLY_ON_START, default=behavior.apply_on_start
                    ): BooleanSelector(),
                    vol.Required(CONF_REMOVE, default=False): BooleanSelector(),
                }
            ),
            errors=errors,
            description_placeholders={"name": target.name},
        )

    def _save_target(
        self, room: RoomConfig, target: TargetConfig, user_input: dict[str, Any]
    ) -> FlowResult:
        """Persist edits to one target."""
        updated = TargetConfig(
            key=target.key,
            entity_id=user_input[CONF_TARGET_ENTITY_ID],
            name=user_input[CONF_NAME] or target.name,
        )
        targets = [
            updated if existing.key == target.key else existing
            for existing in room.targets
        ]
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={**self.config_entry.data, CONF_TARGETS: targets_as_data(targets)},
        )

        if updated.entity_id != target.entity_id:
            # The old entity is no longer wrapped; the new one now is.
            async_unhide_targets(self.hass, [target.entity_id])

        behaviors = dict(room.behaviors)
        behaviors[target.key] = TargetBehavior(
            schedule_enabled=user_input[CONF_SCHEDULE_ENABLED],
            default_hvac_mode=user_input[CONF_DEFAULT_HVAC_MODE],
            off_behavior=user_input[CONF_OFF_BEHAVIOR],
            apply_on_start=user_input[CONF_APPLY_ON_START],
        )
        return self.async_create_entry(
            data=options_from_config(room, behaviors=behaviors)
        )

    def _remove_target(self, room: RoomConfig, target: TargetConfig) -> FlowResult:
        """Drop one target, leaving its schedule helpers untouched."""
        targets = [existing for existing in room.targets if existing.key != target.key]
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={**self.config_entry.data, CONF_TARGETS: targets_as_data(targets)},
        )

        # Nothing wraps this entity any more, so it must become visible again.
        async_unhide_targets(self.hass, [target.entity_id])

        behaviors = {
            key: behavior
            for key, behavior in room.behaviors.items()
            if key != target.key
        }
        plans = [plan.with_schedule(target.key, None) for plan in room.plans]
        return self.async_create_entry(
            data=options_from_config(room, behaviors=behaviors, plans=plans)
        )
