"""The FinTS Banking (Enhanced) integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import FinTSDataUpdateCoordinator
from .hub_coordinator import (
    HUB_COORDINATOR_KEY,
    HUB_ENTITIES_ADDED_KEY,
    FinTSPortfolioHubCoordinator,
)
from .services import async_setup_services, async_unload_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the FinTS component from YAML if configured."""
    if DOMAIN in config:
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_IMPORT},
                data=dict(config[DOMAIN]),
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up FinTS Banking from a config entry."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if HUB_COORDINATOR_KEY not in domain_data:
        domain_data[HUB_COORDINATOR_KEY] = FinTSPortfolioHubCoordinator(hass)

    coordinator = FinTSDataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    domain_data[entry.entry_id] = coordinator

    hub_coord: FinTSPortfolioHubCoordinator = domain_data[HUB_COORDINATOR_KEY]
    await hub_coord.async_recompute()

    await async_setup_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _async_refresh_external_brokers(_event_or_now: Event | object) -> None:
        await hub_coord.async_recompute()

    if hass.is_running:
        entry.async_on_unload(
            async_call_later(hass, 30, _async_refresh_external_brokers)
        )
    else:
        fired = False

        async def _on_started(event: Event) -> None:
            nonlocal fired
            fired = True
            await _async_refresh_external_brokers(event)

        unsub = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started)

        def _cleanup_started_listener() -> None:
            if not fired:
                unsub()

        entry.async_on_unload(_cleanup_started_listener)

    entry.async_on_unload(entry.add_update_listener(async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a FinTS config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data = hass.data.get(DOMAIN, {})
        domain_data.pop(entry.entry_id, None)
        remaining_banks = [k for k in domain_data if not k.startswith("_")]
        if not remaining_banks:
            domain_data.pop(HUB_COORDINATOR_KEY, None)
            domain_data.pop(HUB_ENTITIES_ADDED_KEY, None)
        else:
            hub_coord = domain_data.get(HUB_COORDINATOR_KEY)
            if hub_coord is not None:
                await hub_coord.async_recompute()
        await async_unload_services(hass)
    return unload_ok


async def async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options or config entry updates."""
    await hass.config_entries.async_reload(entry.entry_id)
