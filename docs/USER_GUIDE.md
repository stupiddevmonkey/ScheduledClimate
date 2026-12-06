# Scheduled Climate User Guide

Scheduled Climate wraps existing Home Assistant climate entities with weekly schedules, persistent one-shot timers, temporary holds, and a dashboard card. The original climate entities continue to communicate with their devices; use the new Scheduled Climate entities for dashboard controls and automations that should participate in scheduling.

One config entry describes a **room**. A room can hold more than one climate entity — a mini split and a radiant heater, for example — and more than one named **plan**, such as a `Winter` plan that heats and a `Summer` plan that cools. Every target in the room follows the active plan, and the active plan can be chosen by hand, by an automation, or automatically from an outdoor temperature sensor.

## Requirements

- Home Assistant 2026.1 or newer
- HACS, or a manual custom integration installation
- At least one existing `climate` entity to control
- An administrator account to create or edit schedules

Home Assistant restricts schedule helper *edits* to administrators, and that restriction cannot be lifted by an integration. Reading a schedule is not restricted, so everyone else gets a read-only view of the week plus full use of holds, pause/resume, and timers — see [Holds](#place-a-temporary-hold).

Local integration branding requires Home Assistant 2026.3 or newer. The integration registers its dashboard card automatically, so a separate Lovelace resource is not needed.

## Install

### HACS

1. Open **HACS > Integrations**.
2. Open the three-dot menu and choose **Custom repositories**.
3. Enter this repository URL, select **Integration**, and add it.
4. Find **Scheduled Climate** in HACS and select **Download**.
5. Restart Home Assistant.

### Manual installation

1. Copy `custom_components/scheduled_climate` into the `custom_components` directory in the Home Assistant configuration directory.
2. Restart Home Assistant.

After upgrading either installation, restart Home Assistant and force-refresh open dashboards if the card still shows an older version.

## Add the integration

1. Open **Settings > Devices & services**.
2. Select **Add integration**.
3. Search for and select **Scheduled Climate**.
4. Enter a room name and select the first climate entity to wrap.
5. Select **Submit**.

![Add Scheduled Climate configuration flow](images/integration-setup.png)

The integration creates a device for the room, one wrapper climate entity per target — normally with a `_scheduled` suffix such as `climate.living_room_scheduled` — a `select` entity for the active plan, and a plan named `Default`. It rejects missing targets, another Scheduled Climate wrapper, and a target already used by another Scheduled Climate room.

The original climate entity is hidden once it is wrapped, so each thermostat appears once rather than twice. See [Why your thermostats disappear from pickers](#why-your-thermostats-disappear-from-pickers).

To rename the room later, open **Settings > Devices & services > Scheduled Climate**, select the entry's three-dot menu, and choose **Reconfigure**. Climate entities are added, edited and removed from **Configure**. A wrapper follows its target when the target's entity ID is renamed in Home Assistant.

### Upgrading from a single-entity entry

Existing entries migrate automatically. The entry becomes a room holding its one climate entity and a single plan named `Default`, with any linked schedule helper carried into that plan. The wrapper entity keeps its unique ID, so its history, dashboards and automations are untouched.

## Configure the room

Open **Settings > Devices & services > Scheduled Climate** and select **Configure** on the entry. The native Home Assistant dialog now has three grouped areas, rather than separate paths for plan selection, plan rules and helper links:

![Scheduled Climate options menu](images/schedule-settings.png)

| Menu entry | Purpose |
| --- | --- |
| **Plans & automatic selection** | Configures how the room chooses a plan, then edits that plan's rules, helper links and enabled targets in one guided workflow. |
| **Climate entities** | Adds a target or edits its name, thermostat, schedule behavior and membership in the room. |
| **Room preferences** | Controls original-entity visibility and the default and maximum temporary hold lengths. |

Removing a target or deleting a plan never deletes the schedule helpers you own; only the link to them is dropped.

The controls use Home Assistant's entity pickers, radio choices, checkboxes and numeric selectors. Field descriptions explain less obvious settings. Expand **Advanced: prevent frequent switching** for the dead-band slider and entry delay, or **Temporary hold limits** in room preferences for hold durations. These sections are collapsed initially; leaving them untouched preserves their existing values.

### Configure a plan and its selection rule together

1. Select **Plans & automatic selection**.
2. Choose **Choose the plan by hand** or **Follow an outdoor temperature sensor**. The mode applies to the whole room, not just the plan being edited.
3. For outdoor mode, select a numeric outdoor temperature entity. Bounds use its reported unit. Sensors, number entities and input-number helpers are supported; avoid entities that report something other than a temperature.
4. Optionally expand **Advanced: prevent frequent switching** to adjust the temperature dead band and the delay before entering a new plan.
5. Under **Next**, choose **Edit a plan and its schedules** and pick the plan, or **Create a new plan**. Select **Next** to continue. Nothing is saved yet.
6. On **Plan rules & schedules**, enter a name and optionally choose an icon. In outdoor mode, the **Outdoor temperature rule** section contains the inclusive **At or above** and exclusive **Below** bounds. Manual mode hides these inactive controls but preserves any previously stored bounds.
7. In **Schedule helpers by climate entity**, select the pencil (**Edit**). Use the graphical entity picker labeled with each target's name to link its existing helper, then select **Save** to return to the plan. Clear a target's field to unlink just that target, or use the remove (**Delete**) icon beside the helper list to unlink every target in this plan. Neither action deletes the helpers.
8. Under **Climate entities that follow schedules**, check the targets that should run automatically. Unchecked targets stay paused. This enable/pause setting belongs to each target and applies across all plans; it is not unique to the plan being edited.
9. Select **Submit** to save the selection settings, plan rules, helper links and target enable states together. Cancelling before this final submit leaves the stored configuration unchanged.

![Plan rules and schedule links in one guided form](images/options-plan-details.png)

![Graphical schedule-helper picker labeled with the target name](images/options-plan-helpers.png)

To change only the room's selection mode, sensor or switching behavior, choose **Save selection settings only** on the first screen. This saves immediately without opening a plan editor or changing any plan's rules or links.

To delete a plan, edit it and check **Delete this plan** on the second screen. The option is available only when another plan will remain. Deleting ignores other plan edits on that screen; the staged room selection settings are still saved. Schedule helpers are never deleted.

**Selection mode is not a manual override reset.** If a plan was pinned through the dashboard or a service, configuring outdoor mode does not silently override that choice. Select **Automatic** in the dashboard's plan picker or the room's schedule-plan select entity to return control to the outdoor sensor.

### Why your thermostats disappear from pickers

Each climate entity you add is mirrored by a Scheduled Climate entity — for example `climate.living_room` gains `climate.living_room_scheduled`. Leaving both visible would show every thermostat twice, so the original is **hidden** while Scheduled Climate wraps it. This is the same approach Home Assistant uses for its own `switch_as_x` helper.

![Room preferences and temporary hold limits](images/options-wrapped-entities.png)

Hiding affects the user interface only. Automations, scripts, history and the REST and websocket APIs keep addressing the original entity exactly as before, and the wrapper forwards every command to it.

The original becomes visible again automatically when you remove the target from the room or uninstall the integration. To keep both visible, open **Room preferences** and turn off **Hide the original climate entities**. An entity you hid yourself is left alone.

### Per-target schedule behaviour

Open **Climate entities > Edit a climate entity** to adjust these settings for the selected target. The plan editor also provides the enable/pause checkboxes, so enabling a schedule no longer requires a separate trip here.

![Per-target schedule settings](images/options-target.png)

| Setting | Behavior |
| --- | --- |
| **Apply the schedule** | Enables automatic application of active blocks for this target. A helper must be linked for the active plan before this has any effect. |
| **Default on mode** | HVAC mode used when a block does not specify a mode and no recent supported active mode can be restored. |
| **When no block is active** | Either turns this target off or leaves its current state unchanged. |
| **Apply the active block on startup** | Immediately applies the current block after Home Assistant starts. Disable this when startup should preserve the device's current state until the next schedule transition. |

Because these settings are per target, one device in a room can be paused while another keeps running.

### Schedule helpers, one per target and plan

A Home Assistant schedule helper stores a flat set of values per time block, so it cannot describe two devices at once. Scheduled Climate therefore uses **one helper for each target and plan pair**. A room with two devices and two plans uses four helpers. The card creates and links them for you — open the schedule editor, pick the plan and target, and select **Create schedule** — or link existing helpers on the second screen of **Plans & automatic selection**. The Configure dialog links existing helpers; create and edit their weekly blocks in the dashboard's visual schedule editor.

## Plans and seasonal switching

Each room exposes `select.<room>_schedule_plan`. Its options are every plan name, plus **Automatic** when an automatic rule is configured. Whatever the select holds is what the whole room follows, so automations, scripts and voice assistants can switch plans:

```yaml
action: select.select_option
target:
  entity_id: select.living_room_schedule_plan
data:
  option: Summer
```

`scheduled_climate.select_plan` does the same thing from any wrapper entity, and accepts `automatic`:

```yaml
action: scheduled_climate.select_plan
target:
  entity_id: climate.living_room_scheduled
data:
  plan: automatic
```

### Automatic selection from an outdoor temperature sensor

Open **Plans & automatic selection**, choose *Follow an outdoor temperature sensor* and select the sensor, then continue to the plan's rules and schedules on the next screen. Give each plan the outdoor temperature band it applies to. A plan can name a lower bound, an upper bound, both, or neither:

| Plan bounds | Applies when |
| --- | --- |
| Lower only, e.g. `18` | The outdoor temperature is **at or above 18** — a warm-weather plan. |
| Upper only, e.g. `2` | The outdoor temperature is **below 2** — a cold-weather or frost plan. |
| Both, e.g. `8` and `16` | The temperature is **at or above 8 and below 16** — a shoulder-season plan. |
| Neither | Nothing else matches. This is the room's fallback plan. |

Bands are half open, so a plan ending at `16` and one starting at `16` never overlap. Where two bands do overlap, the more specific one wins: a plan naming both bounds beats one naming a single bound, which beats the unbounded fallback.

![Plan selection settings](images/options-plan-selection.png)

| Setting | Behavior |
| --- | --- |
| **Outdoor temperature sensor** | The entity whose numeric state drives the choice. |
| **Temperature dead band** | The width of the dead band around each threshold (hysteresis). The active plan keeps its band until the reading leaves it by half this width, which stops the selection flapping at a boundary. Expand the advanced switching section to adjust the slider. |
| **Wait before entering a new plan** | How long a new band must hold continuously before the plan actually switches (sustain delay). Set to `0` to switch immediately. |

For example, with a `Winter` plan that has no bounds, a `Summer` plan starting at `18`, and a hysteresis of `2`: the room moves to `Summer` at `19` and back to `Winter` below `17`. The same dead zone applies to an upper bound, so a `Frost` plan ending at `2` is entered below `1` and left at `3`.

Enter bounds and hysteresis in the outdoor sensor's reported unit, not the wrapped thermostat's unit. For a sensor reporting Fahrenheit, a lower bound of `70` means **at or above 70°F**; no Celsius conversion is performed.

#### Example: only schedule cooling at 70°F or warmer

1. Open **Plans & automatic selection**, choose outdoor selection and pick a sensor whose state is reported in **°F**.
2. To switch at the exact boundary, expand the advanced section and set **Temperature dead band** and **Wait before entering a new plan** to `0`. Nonzero values deliberately retain a plan near its boundary or delay entry.
3. Edit or create the cooling plan and continue.
4. Set **At or above** to `70` and leave **Below** empty.
5. Link each cooling target's helper and check the targets that should follow schedules. Submit to save.
6. Select **Automatic** in the dashboard plan picker if a plan was previously pinned manually.
7. Ensure **Climate entities > Edit a climate entity > When no block is active** is set to **Turn the climate entity off** if cooling should also stop after leaving the plan.

With no unbounded fallback, `40.5°F` leaves this plan inactive even if its weekly helper is currently on. At `70°F`, the helper's active block is applied; a lower reading detaches the schedule and follows the target's off behavior. An unbounded fallback intentionally supplies another schedule below the cooling threshold, so do not add one unless that is what you want.

Selecting a plan by hand overrides the sensor and stays put until **Automatic** is selected again. If the sensor becomes unavailable or stops reporting a finite number, the last resolved plan stays in force and a repair issue is raised. At startup, an unusable sensor without a previously resolved plan leaves automatic scheduling inactive instead of guessing a plan.

If no plan matches the reading, no automatic plan is active. A sole plan with a lower bound of `70` therefore cannot start its schedule at `40.5`. Once the reading leaves an active band's hysteresis margin, its schedule is detached immediately, without waiting for the sustain delay. Previously scheduled targets follow their configured **Off behavior**: **Turn off** turns them off, while **Ignore** leaves their current settings unchanged. Disabled schedules and active holds are not overridden; manual timers continue to work. Returning to a matching band resumes scheduling after the configured sustain delay. To keep a schedule active at every temperature, add an unbounded fallback plan.

## Add the dashboard card

1. Open a dashboard and select **Edit dashboard**.
2. Select **Add card**.
3. Search for **Scheduled Climate Card**.
4. Select any Scheduled Climate entity from the room and adjust the card options.
5. Select **Save**.

![Scheduled Climate visual card editor and compact preview](images/card-editor.png)

One card covers the whole room: it reads the sibling entities from the entity you choose and offers a target switcher when the room holds more than one.

The visual editor provides these options:

| Option | Purpose |
| --- | --- |
| **Entity** | Any Scheduled Climate wrapper in the room. |
| **Card name** | Optional title override. |
| **Layout** | `standard` includes the circular current-temperature dial; `compact` removes it. |
| **Show the active plan** | Shows or hides the active plan chip and its picker. |
| **Show schedule controls** | Shows or hides the schedule summary and the **Edit schedule** button. |
| **Allow editing the schedule** | Allows administrator editing. Non-administrators always receive a read-only view. |
| **Show hold controls** | Shows or hides the **Hold** button. |
| **Day shown first** | Opens the editor on a selected weekday, or the current day when set to **Today**. |
| **Plan shown first** | Opens the editor on a named plan, or the active plan by default. |
| **Show timer controls** | Shows or hides one-shot timer controls. |
| **Timer presets** | Positive, comma-separated minute values shown as quick choices. |

### YAML configuration

```yaml
type: custom:scheduled-climate-card
entity: climate.living_room_scheduled
name: Living room
layout: compact
show_plan: true
show_schedule: true
schedule_editable: true
show_override: true
default_schedule_day: monday
default_plan: Winter
show_timer: true
timer_presets:
  - 15
  - 30
  - 60
  - 120
```

The card itself stays compact: room name, the active plan, the next scheduled change, a target switcher, the controls for the selected target, a **Hold** button, and the timer row. The full weekly editor opens in a dialog from **Edit schedule**, which keeps the card readable as a room gains devices and plans.

The complete standard layout exposes every feature supported by the wrapped target, including temperature ranges, HVAC modes, presets, fan, swing, horizontal swing, and humidity.

![Standard Scheduled Climate dashboard card](images/dashboard-standard.png)

The compact layout retains the same controls while using less vertical space.

![Compact Scheduled Climate dashboard card](images/dashboard-compact-mobile.png)

The optional sections can be collapsed independently. Collapse state is stored per entity in the current browser.

## Build a weekly schedule

Select **Edit schedule** on the card to open the editor. It edits the linked Home Assistant schedule helper directly.

The dialog is organised as plan tabs, then target tabs, then a week timeline showing all seven days at once. Select a block on the timeline to edit it, or select empty space on a day to start a new block there.

1. Choose the plan and the target you want to edit.
2. Select a block, or select **Add block**.
3. Choose **From** and **To** times.
4. Add the climate settings to apply during the block.
5. Select **Save block**.

![Editing a weekly climate schedule block](images/schedule-editor.png)

Blocks on the same day cannot overlap. The card sorts blocks by start time and validates them before updating the helper.

### Copy a day to several days

Select **Copy** to open the copy dialog:

1. Tick every day the blocks should go to, or use the **All**, **Weekdays** and **Weekend** quick picks.
2. Choose **Replace** to overwrite each target day, or **Merge** to keep what is already there and add only the blocks that fit.
3. Optionally choose a different plan or target as the destination.
4. Select **Copy**.

![Copying a day to several days](images/copy-dialog.png)

Merging reports any day where a block was dropped because it overlapped something already on that day. Each affected schedule helper is written once, no matter how many days were copied.

Each block can contain the following data:

| Key | Meaning |
| --- | --- |
| `hvac_mode` | HVAC mode applied first. |
| `temperature` | Single target temperature. |
| `target_temp_low` and `target_temp_high` | Target range; provide both values. |
| `fan_mode` | Fan mode. |
| `humidity` | Target humidity. |

The editor only shows settings supported by the target entity. If a helper is edited elsewhere and includes an unsupported value, Scheduled Climate applies the supported parts, logs the skipped parts, and creates a repair issue.

When a block begins, its HVAC mode is applied before its setpoint. If the block omits `hvac_mode`, the integration restores the most recently active supported mode and otherwise uses **Default on mode**. When no block is active, **When no block is active** determines whether the target turns off or remains unchanged.

Schedule editing requires a Home Assistant administrator, and an integration cannot work around that: the schedule helper's `create`, `update` and `delete` WebSocket commands are restricted to administrators by Home Assistant itself. Reading is not restricted, so other users see the whole week but cannot add, duplicate, edit, delete, or copy blocks. They can still use holds, pause and resume the schedule, and run timers.

## Place a temporary hold

A hold parks one target at settings of your choosing and suspends the schedule until it lapses. Holds are available to **every** user, which is how household members without an administrator account change the heating.

1. Select **Hold** on the card.
2. Choose the settings to apply.
3. Choose **Until the next scheduled change**, or a length of time.
4. Select **Hold**.

![Placing a temporary hold](images/hold-dialog.png)

While a hold is running, the card shows when it ends and offers **Resume schedule**. When it lapses the integration immediately re-applies whatever the schedule asks for at that moment. Holds are persisted, so they survive a Home Assistant restart, and a hold that expired while Home Assistant was stopped is simply dropped.

The maximum and default hold length are set under **Holds** in the integration options. A requested length longer than the maximum is shortened.

Starting a timer clears any running hold, because the timer is the newer instruction.

A hold cannot be placed while the wrapped climate entity is unavailable. Home Assistant skips unavailable entities when a service targets them, so the call quietly does nothing; wait for the device to come back and try again.

### Automation examples

Hold the living room at 21 °C until the next scheduled change:

```yaml
action: scheduled_climate.set_override
target:
  entity_id: climate.living_room_scheduled
data:
  until_next_block: true
  temperature: 21
```

Hold at 18 °C for two hours, then hand control back:

```yaml
action: scheduled_climate.set_override
target:
  entity_id: climate.living_room_scheduled
data:
  duration:
    hours: 2
  hvac_mode: heat
  temperature: 18
```

Resume the schedule immediately:

```yaml
action: scheduled_climate.clear_override
target:
  entity_id: climate.living_room_scheduled
```

## Use one-shot timers

The timer section can turn the wrapper on or off after a delay:

1. Select a preset or enter a positive number of minutes.
2. Select **Turn on later** or **Turn off later**.
3. Use the cancel button beside an active timer to clear it.

Only one timer can be active for each target. Starting another timer replaces the current timer, and clears any running hold. Deadlines are stored in UTC and survive restarts. If a deadline passes while Home Assistant is stopped, the action runs once after startup and the timer is cleared.

### Automation examples

Turn the living room off after 45 minutes:

```yaml
action: scheduled_climate.start_off_timer
target:
  entity_id: climate.living_room_scheduled
data:
  duration:
    minutes: 45
```

Cancel its active timer:

```yaml
action: scheduled_climate.cancel_timer
target:
  entity_id: climate.living_room_scheduled
```

Link a schedule helper from an automation or Developer Tools. `schedule_id` is the helper's storage ID, normally the object ID without the `schedule.` domain. The helper is linked to the target you aim at, for the currently active plan unless you name another one:

```yaml
action: scheduled_climate.link_schedule
target:
  entity_id: climate.living_room_scheduled
data:
  schedule_id: living_room_winter
  plan: Winter
```

Call `scheduled_climate.link_schedule` without `schedule_id` to unlink the helper for that target and plan. The helper itself is never deleted.

## Repairs and migration

Scheduled Climate creates a repair issue when:

- an upgraded entry still needs its legacy daily times converted or linked to a helper;
- a linked schedule helper no longer exists;
- an active block contains settings the target cannot accept;
- a room has no plans, so nothing can be scheduled;
- automatic plan selection is on but its outdoor temperature sensor is not reporting a number.

Open **Settings > System > Repairs** for details. Legacy daily times remain available on the wrapper until they are converted, so the card can create a weekly helper without losing the old interval.

Config entries are migrated automatically to version 3. A single-entity entry becomes a room with one target and one plan named `Default`; the target keeps the entry ID as its key so the wrapper entity's unique ID, and therefore its history and dashboards, are preserved.

## Troubleshooting

### The card is missing from the card picker

1. Confirm Home Assistant was restarted after installation or upgrade.
2. Force-refresh the browser or clear the Home Assistant frontend cache.
3. Confirm the Scheduled Climate integration entry is loaded. The card resource is registered automatically from a content-versioned URL.

### The wrapper is unavailable

Confirm the target climate entity exists and is available. Use **Reconfigure** if the wrapper should control a different entity.

### The schedule does not run

1. Open the integration options and confirm **Schedule helper** is selected.
2. Confirm **Apply the schedule** is enabled.
3. Check that the current time is inside a helper block.
4. Confirm the target supports the block's HVAC mode and setpoint type.
5. Check **Settings > System > Repairs** for a missing helper or unsupported block setting.

### A timer does not start

Timer services require a duration greater than zero. Confirm the automation targets the Scheduled Climate wrapper, not the original device entity.

### Collect diagnostics

Open **Settings > Devices & services > Scheduled Climate**, select the entry's three-dot menu, and choose **Download diagnostics**. Diagnostics include entry options, linked schedule state, current block, next event, issues, and target state. They do not include timer deadlines or integration credentials.

For detailed logs, enable debug logging:

```yaml
logger:
  logs:
    custom_components.scheduled_climate: debug
```

Restart Home Assistant after changing `configuration.yaml`, reproduce the issue, and include the relevant log entries and diagnostics in a bug report.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release history.
