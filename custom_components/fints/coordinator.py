"""Data update coordinator for the FinTS Banking integration."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import FinTSClient
from .const import (
    CONF_BANK_CODE,
    CONF_CUSTOMER_ID,
    CONF_LOGIN,
    CONF_PIN,
    CONF_PRODUCT_ID,
    CONF_SCAN_INTERVAL,
    CONF_SERVER,
    CONF_TAN_MEDIUM,
    CONF_TRANSACTION_DAYS,
    DEFAULT_PRODUCT_ID,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TRANSACTION_DAYS,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .repairs import (
    async_clear_entry_repairs,
    async_create_connection_repair,
    async_create_tan_repair,
    async_delete_connection_repair,
    async_delete_tan_repair,
)

_LOGGER = logging.getLogger(__name__)


class FinTSDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to manage polling FinTS banking accounts and balances."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the FinTS coordinator."""
        self.entry = entry
        interval_seconds = entry.options.get(
            CONF_SCAN_INTERVAL,
            entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        scan_interval = timedelta(seconds=max(interval_seconds, MIN_SCAN_INTERVAL))

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=scan_interval,
        )

        self.client = FinTSClient(
            hass=hass,
            bank_code=entry.data[CONF_BANK_CODE],
            login=entry.data[CONF_LOGIN],
            pin=entry.data[CONF_PIN],
            server=entry.data[CONF_SERVER],
            customer_id=entry.data.get(CONF_CUSTOMER_ID),
            product_id=entry.options.get(
                CONF_PRODUCT_ID,
                entry.data.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID),
            ),
            tan_medium=entry.options.get(
                CONF_TAN_MEDIUM,
                entry.data.get(CONF_TAN_MEDIUM),
            ),
            transaction_days=entry.options.get(
                CONF_TRANSACTION_DAYS,
                entry.data.get(CONF_TRANSACTION_DAYS, DEFAULT_TRANSACTION_DAYS),
            ),
        )
        self.last_update: datetime | None = None
        self._consecutive_failures: int = 0

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the latest banking data from FinTS."""
        bank_code = self.entry.data[CONF_BANK_CODE]
        login = self.entry.data[CONF_LOGIN]
        try:
            new_data = await self.client.async_fetch_all_data()
        except ConfigEntryAuthFailed:
            async_clear_entry_repairs(self.hass, self.entry.entry_id)
            raise
        except UpdateFailed as err:
            self._consecutive_failures += 1
            if self._consecutive_failures >= 3:
                async_create_connection_repair(
                    self.hass, self.entry.entry_id, bank_code, str(err)
                )
            raise

        self.last_update = datetime.now(UTC)
        self._consecutive_failures = 0
        async_delete_connection_repair(self.hass, self.entry.entry_id)

        if new_data.get("tan_required"):
            async_create_tan_repair(self.hass, self.entry.entry_id, bank_code, login)
            if self.data:
                # Preserve existing accounts and balances during pending 2FA challenge
                preserved = dict(self.data)
                preserved["tan_required"] = True
                preserved["last_update_success"] = False
                if "auth" in new_data:
                    preserved["auth"] = new_data["auth"]
                return preserved
            return new_data

        async_delete_tan_repair(self.hass, self.entry.entry_id)
        return new_data
