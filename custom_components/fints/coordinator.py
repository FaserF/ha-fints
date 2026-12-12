"""Data update coordinator for the FinTS Banking integration."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .client import FinTSClient
from .const import (
    CONF_BANK_CODE,
    CONF_CONNECTION_TYPE,
    CONF_CUSTOMER_ID,
    CONF_EB_APP_ID,
    CONF_EB_ASPSP_NAME,
    CONF_EB_COUNTRY,
    CONF_EB_PRIVATE_KEY,
    CONF_EB_SESSION_ID,
    CONF_EB_VALID_UNTIL,
    CONF_FETCH_TRANSACTIONS,
    CONF_LOGIN,
    CONF_PIN,
    CONF_PRODUCT_ID,
    CONF_SCAN_INTERVAL,
    CONF_SERVER,
    CONF_TAN_MEDIUM,
    CONF_TRANSACTION_DAYS,
    CONNECTION_TYPE_ENABLE_BANKING,
    CONNECTION_TYPE_FINTS,
    DEFAULT_FETCH_TRANSACTIONS,
    DEFAULT_PRODUCT_ID,
    DEFAULT_PSD2_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TRANSACTION_DAYS,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .enable_banking import EnableBankingClient

_LOGGER = logging.getLogger(__name__)


class FinTSDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to manage polling FinTS or PSD2/Enable Banking accounts and balances."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the banking coordinator."""
        self.entry = entry
        self.connection_type = str(
            entry.data.get(CONF_CONNECTION_TYPE, CONNECTION_TYPE_FINTS)
        )
        default_interval = (
            DEFAULT_PSD2_SCAN_INTERVAL
            if self.connection_type == CONNECTION_TYPE_ENABLE_BANKING
            else DEFAULT_SCAN_INTERVAL
        )
        interval_seconds = entry.options.get(
            CONF_SCAN_INTERVAL,
            entry.data.get(CONF_SCAN_INTERVAL, default_interval),
        )
        scan_interval = timedelta(seconds=max(interval_seconds, MIN_SCAN_INTERVAL))

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=scan_interval,
        )

        tx_days = entry.options.get(
            CONF_TRANSACTION_DAYS,
            entry.data.get(CONF_TRANSACTION_DAYS, DEFAULT_TRANSACTION_DAYS),
        )
        fetch_tx = bool(
            entry.options.get(
                CONF_FETCH_TRANSACTIONS,
                entry.data.get(CONF_FETCH_TRANSACTIONS, DEFAULT_FETCH_TRANSACTIONS),
            )
        )

        if self.connection_type == CONNECTION_TYPE_ENABLE_BANKING:
            self.client: FinTSClient | EnableBankingClient = EnableBankingClient(
                hass=hass,
                app_id=entry.data[CONF_EB_APP_ID],
                private_key_pem=entry.data[CONF_EB_PRIVATE_KEY],
                aspsp_name=entry.data[CONF_EB_ASPSP_NAME],
                country=entry.data.get(CONF_EB_COUNTRY, "DE"),
                session_id=entry.data.get(CONF_EB_SESSION_ID, ""),
                valid_until=entry.data.get(CONF_EB_VALID_UNTIL),
                transaction_days=tx_days,
                fetch_transactions=fetch_tx,
            )
        else:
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
                transaction_days=tx_days,
                fetch_transactions=fetch_tx,
            )
        self.last_update: datetime | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the latest banking data from FinTS."""
        new_data = await self.client.async_fetch_all_data()
        self.last_update = datetime.now(UTC)
        if new_data.get("tan_required") and self.data:
            # Preserve existing accounts and balances during pending 2FA challenge
            preserved = dict(self.data)
            preserved["tan_required"] = True
            preserved["last_update_success"] = False
            if "auth" in new_data:
                preserved["auth"] = new_data["auth"]
            return preserved

        hub_coord = self.hass.data.get(DOMAIN, {}).get("_hub_coordinator")
        if hub_coord is not None:
            self.hass.async_create_task(hub_coord.async_recompute())
        return new_data
