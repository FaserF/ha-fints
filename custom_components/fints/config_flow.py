"""Config flow and Options flow for FinTS Banking."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.update_coordinator import UpdateFailed

from .client import FinTSClient
from .const import (
    CONF_BANK_CODE,
    CONF_BLZ,
    CONF_CONNECTION_TYPE,
    CONF_CUSTOMER_ID,
    CONF_DISCOVER_TRADEREPUBLIC,
    CONF_DISCOVER_TRADING212,
    CONF_ENABLE_GRANULAR_ENTITIES,
    CONF_FETCH_TRANSACTIONS,
    CONF_INFLATION_MODE,
    CONF_INFLATION_RATE,
    CONF_LOGIN,
    CONF_MARIADB_DATABASE,
    CONF_MARIADB_ENABLED,
    CONF_MARIADB_HOST,
    CONF_MARIADB_PASSWORD,
    CONF_MARIADB_PORT,
    CONF_MARIADB_USER,
    CONF_PIN,
    CONF_PRODUCT_ID,
    CONF_SCAN_INTERVAL,
    CONF_SERVER,
    CONF_TAN_MEDIUM,
    CONF_TRANSACTION_DAYS,
    CONNECTION_TYPE_ENABLE_BANKING,
    CONNECTION_TYPE_FINTS,
    DEFAULT_FETCH_TRANSACTIONS,
    DEFAULT_INFLATION_MODE,
    DEFAULT_INFLATION_RATE,
    DEFAULT_MARIADB_DATABASE,
    DEFAULT_MARIADB_HOST,
    DEFAULT_MARIADB_PORT,
    DEFAULT_MARIADB_USER,
    DEFAULT_PRODUCT_ID,
    DEFAULT_PSD2_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TRANSACTION_DAYS,
    DOMAIN,
    MIN_PSD2_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .enable_banking_flow import EnableBankingFlowMixin
from .fints_banks import (
    FINTS_PRESET_MAP,
    PSD2_ASPSP_NAMES,
    PSD2_BANK_PRESETS,
    async_get_fints_bank_map,
)
from .hub_coordinator import (
    CONF_INCLUDED_FINTS_ENTRIES,
    ECB_DE_HICP_URL,
    HUB_COORDINATOR_KEY,
    async_fetch_ecb_rate,
)

_LOGGER = logging.getLogger(__name__)


class FinTSConfigFlow(EnableBankingFlowMixin, config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for FinTS Banking & PSD2 Open Banking."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._reauth_entry: config_entries.ConfigEntry | None = None
        self._fints_preset_blz: str = ""
        self._fints_preset_server: str = ""
        self._eb_preset_bank: str = ""
        self._eb_preset_country: str = "DE"
        self._eb_data: dict[str, Any] = {}
        self._eb_aspsps: list[dict[str, Any]] = []
        self._eb_auth_url: str = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Let the user select any supported bank (FinTS 3.0 or PSD2) first."""
        bank_map = await async_get_fints_bank_map(self.hass)
        psd2_map = {p.key: p for p in PSD2_BANK_PRESETS}
        if user_input is not None:
            key = str(user_input.get("bank_selection", "ing"))
            if key in psd2_map:
                p = psd2_map[key]
                self._eb_preset_bank = PSD2_ASPSP_NAMES.get(key, "")
                self._eb_preset_country = p.country
                if key == "psd2_traderepublic":
                    return await self.async_step_tr_hint()
                return await self.async_step_eb_credentials()
            preset = bank_map.get(key) or FINTS_PRESET_MAP.get(key)
            self._fints_preset_blz = preset.bank_code if preset else ""
            self._fints_preset_server = preset.server if preset else ""
            return await self.async_step_fints_setup()

        all_banks = (
            list(bank_map.values())[:-1]
            + list(PSD2_BANK_PRESETS)
            + [bank_map["manual"]]
        )
        opts = [SelectOptionDict(value=p.key, label=p.label) for p in all_banks]
        schema = vol.Schema(
            {
                vol.Required("bank_selection", default="ing"): SelectSelector(
                    SelectSelectorConfig(options=opts, mode=SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_tr_hint(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Inform user about ha-traderepublic before continuing with PSD2 Cash-only."""
        if user_input is not None:
            return await self.async_step_eb_credentials()
        return self.async_show_form(step_id="tr_hint", data_schema=vol.Schema({}))

    async def async_step_fints_setup(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle FinTS 3.0 / HBCI credential setup."""
        errors: dict[str, str] = {}

        if user_input is not None:
            bank_code = str(user_input[CONF_BANK_CODE]).strip()
            login = str(user_input[CONF_LOGIN]).strip()
            pin = str(user_input[CONF_PIN]).strip()
            raw_server = str(user_input[CONF_SERVER]).strip()
            customer_id = user_input.get(CONF_CUSTOMER_ID)
            if customer_id:
                customer_id = str(customer_id).strip()
            product_id = str(
                user_input.get(CONF_PRODUCT_ID) or DEFAULT_PRODUCT_ID
            ).strip()

            try:
                server = _normalize_server_url(raw_server)
            except InvalidServerUrl:
                errors[CONF_SERVER] = "invalid_server_url"
            else:
                return self.async_create_entry(
                    title=f"FinTS {bank_code} ({login})",
                    data={
                        CONF_CONNECTION_TYPE: CONNECTION_TYPE_FINTS,
                        CONF_BANK_CODE: bank_code,
                        CONF_LOGIN: login,
                        CONF_PIN: pin,
                        CONF_SERVER: server,
                        CONF_CUSTOMER_ID: customer_id,
                        CONF_PRODUCT_ID: product_id,
                    },
                )

                try:
                    await client.async_connect_and_test()
                except ConfigEntryAuthFailed:
                    errors["base"] = "invalid_auth"
                except (UpdateFailed, HomeAssistantError):
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected error validating FinTS credentials")
                    errors["base"] = "unknown"
                else:
                    return self.async_create_entry(
                        title=f"FinTS {bank_code} ({login})",
                        data={
                            CONF_BANK_CODE: bank_code,
                            CONF_LOGIN: login,
                            CONF_PIN: pin,
                            CONF_SERVER: server,
                            CONF_CUSTOMER_ID: customer_id,
                            CONF_PRODUCT_ID: product_id,
                        },
                    )

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_BANK_CODE, default=self._fints_preset_blz): str,
                vol.Required(CONF_LOGIN): str,
                vol.Required(CONF_PIN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(CONF_SERVER, default=self._fints_preset_server): str,
                vol.Optional(CONF_CUSTOMER_ID): str,
                vol.Optional(CONF_PRODUCT_ID, default=DEFAULT_PRODUCT_ID): str,
            }
        )

        return self.async_show_form(
            step_id="fints_setup",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_import(
        self, import_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Import legacy configuration from YAML (including official HA fints schema)."""
        bank_code = str(
            import_data.get("bank_identification_number")
            or import_data.get(CONF_BANK_CODE)
            or import_data.get(CONF_BLZ)
            or ""
        ).strip()
        login = str(
            import_data.get("username") or import_data.get(CONF_LOGIN) or ""
        ).strip()
        pin = str(import_data.get(CONF_PIN) or "").strip()
        raw_server = str(
            import_data.get("url") or import_data.get(CONF_SERVER) or ""
        ).strip()
        try:
            server = _normalize_server_url(raw_server) if raw_server else ""
        except InvalidServerUrl:
            server = raw_server
        customer_id = import_data.get(CONF_CUSTOMER_ID)
        if customer_id:
            customer_id = str(customer_id).strip()
        else:
            customer_id = ""
        product_id = str(import_data.get(CONF_PRODUCT_ID) or DEFAULT_PRODUCT_ID).strip()

        if not bank_code or not login or not pin or not server:
            _LOGGER.error(
                "Cannot import FinTS from YAML: missing required connection parameter(s)"
            )
            return self.async_abort(reason="missing_parameters")

        unique_id = f"{bank_code}_{login}"
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        account_names: dict[str, str] = {}
        for acc in import_data.get("accounts", []):
            if isinstance(acc, dict) and "account" in acc:
                acc_key = str(acc["account"]).replace(" ", "").upper()
                acc_name = acc.get("name")
                if acc_name:
                    account_names[acc_key] = str(acc_name)

        entry_data: dict[str, Any] = {
            CONF_BANK_CODE: bank_code,
            CONF_LOGIN: login,
            CONF_PIN: pin,
            CONF_SERVER: server,
            CONF_CUSTOMER_ID: customer_id,
            CONF_PRODUCT_ID: product_id,
            "account_names": account_names,
        }

        client = FinTSClient(
            hass=self.hass,
            bank_code=bank_code,
            login=login,
            pin=pin,
            server=server,
            customer_id=customer_id,
            product_id=product_id,
        )

        try:
            await client.async_connect_and_test()
        except ConfigEntryAuthFailed:
            _LOGGER.error(
                "FinTS YAML import failed: Invalid PIN / authentication rejected by bank %s for user %s",
                bank_code,
                login,
            )
            return self.async_abort(reason="invalid_auth")
        except Exception as err:
            _LOGGER.warning(
                "FinTS YAML import could not verify connection immediately (%s); proceeding with entry creation so coordinator can manage authentication",
                err,
            )

        return self.async_create_entry(
            title=f"FinTS {bank_code} ({login})",
            data=entry_data,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Handle reauthentication upon expired or invalid credentials."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        if (
            self._reauth_entry is not None
            and self._reauth_entry.data.get(CONF_CONNECTION_TYPE)
            == CONNECTION_TYPE_ENABLE_BANKING
        ):
            self._eb_data = dict(self._reauth_entry.data)
            return await self._async_prepare_eb_auth({})
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm reauthentication with updated PIN."""
        errors: dict[str, str] = {}
        if self._reauth_entry is None:
            return self.async_abort(reason="unknown")

        if user_input is not None:
            new_pin = str(user_input[CONF_PIN]).strip()
            data = dict(self._reauth_entry.data)
            data[CONF_PIN] = new_pin

            client = FinTSClient(
                hass=self.hass,
                bank_code=data[CONF_BANK_CODE],
                login=data[CONF_LOGIN],
                pin=new_pin,
                server=data[CONF_SERVER],
                customer_id=data.get(CONF_CUSTOMER_ID),
                product_id=data.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID),
            )

            try:
                await client.async_connect_and_test()
            except ConfigEntryAuthFailed:
                errors["base"] = "invalid_auth"
            except (UpdateFailed, HomeAssistantError):
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during FinTS reauthentication")
                errors["base"] = "unknown"
            else:
                async_clear_entry_repairs(self.hass, self._reauth_entry.entry_id)
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry, data=data
                )
                await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        schema = vol.Schema(
            {
                vol.Required(CONF_PIN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                CONF_LOGIN: self._reauth_entry.data.get(CONF_LOGIN, ""),
                CONF_BANK_CODE: self._reauth_entry.data.get(CONF_BANK_CODE, ""),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Allow reconfiguring connection details and credentials."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None:
            bank_code = str(user_input[CONF_BANK_CODE]).strip()
            login = str(user_input[CONF_LOGIN]).strip()
            pin = str(user_input.get(CONF_PIN) or "").strip() or str(
                reconfigure_entry.data.get(CONF_PIN, "")
            )
            raw_server = str(user_input[CONF_SERVER]).strip()
            customer_id = str(user_input.get(CONF_CUSTOMER_ID) or "").strip()
            product_id = str(
                user_input.get(CONF_PRODUCT_ID) or DEFAULT_PRODUCT_ID
            ).strip()

            try:
                server = _normalize_server_url(raw_server)
            except InvalidServerUrl:
                errors[CONF_SERVER] = "invalid_server_url"
            else:
                client = FinTSClient(
                    hass=self.hass,
                    bank_code=bank_code,
                    login=login,
                    pin=pin,
                    server=server,
                    customer_id=customer_id,
                    product_id=product_id,
                )
                try:
                    await client.async_connect_and_test()
                except ConfigEntryAuthFailed:
                    errors["base"] = "invalid_auth"
                except (UpdateFailed, HomeAssistantError):
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected error during FinTS reconfiguration")
                    errors["base"] = "unknown"
                else:
                    updated_data = dict(reconfigure_entry.data)
                    updated_data.update(
                        {
                            CONF_BANK_CODE: bank_code,
                            CONF_LOGIN: login,
                            CONF_PIN: pin,
                            CONF_SERVER: server,
                            CONF_CUSTOMER_ID: customer_id,
                            CONF_PRODUCT_ID: product_id,
                        }
                    )
                    async_clear_entry_repairs(self.hass, reconfigure_entry.entry_id)
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        unique_id=f"{bank_code}_{login}",
                        title=f"FinTS {bank_code} ({login})",
                        data=updated_data,
                    )

        defaults = user_input or reconfigure_entry.data
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BANK_CODE, default=defaults.get(CONF_BANK_CODE, "")
                ): str,
                vol.Required(CONF_LOGIN, default=defaults.get(CONF_LOGIN, "")): str,
                vol.Optional(CONF_PIN, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(CONF_SERVER, default=defaults.get(CONF_SERVER, "")): str,
                vol.Optional(
                    CONF_CUSTOMER_ID, default=defaults.get(CONF_CUSTOMER_ID, "")
                ): str,
                vol.Optional(
                    CONF_PRODUCT_ID,
                    default=defaults.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID),
                ): str,
            }
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> FinTSOptionsFlowHandler:
        """Get the options flow for this handler."""
        return FinTSOptionsFlowHandler(config_entry)


class FinTSOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options for FinTS Banking."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        super().__init__()
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the FinTS options."""
        hub_coord = self.hass.data.get(DOMAIN, {}).get(HUB_COORDINATOR_KEY)
        if user_input is not None:
            updated = dict(user_input)
            if updated.get(CONF_INFLATION_MODE, DEFAULT_INFLATION_MODE) == "auto":
                live_rate = await async_fetch_ecb_rate(self.hass, ECB_DE_HICP_URL)
                if live_rate is not None:
                    updated[CONF_INFLATION_RATE] = live_rate
                    if hub_coord is not None:
                        hub_coord.history_store.data["inflation_cache"] = {
                            "rate": live_rate,
                            "fetched_at": datetime.now(UTC).isoformat(),
                            "source": "ECB (DE HICP)",
                        }
                        await hub_coord.history_store.async_save()
            return self.async_create_entry(title="", data=updated)

        is_psd2 = (
            self._config_entry.data.get(CONF_CONNECTION_TYPE)
            == CONNECTION_TYPE_ENABLE_BANKING
        )
        default_interval = (
            DEFAULT_PSD2_SCAN_INTERVAL if is_psd2 else DEFAULT_SCAN_INTERVAL
        )
        min_interval = MIN_PSD2_SCAN_INTERVAL if is_psd2 else MIN_SCAN_INTERVAL
        current_interval = self._config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self._config_entry.data.get(CONF_SCAN_INTERVAL, default_interval),
        )
        current_product_id = self._config_entry.options.get(
            CONF_PRODUCT_ID,
            self._config_entry.data.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID),
        )
        current_tan_medium = self._config_entry.options.get(
            CONF_TAN_MEDIUM,
            self._config_entry.data.get(CONF_TAN_MEDIUM, ""),
        )

        current_days = self._config_entry.options.get(
            CONF_TRANSACTION_DAYS,
            self._config_entry.data.get(
                CONF_TRANSACTION_DAYS, DEFAULT_TRANSACTION_DAYS
            ),
        )

        detected_labels: list[str] = []
        fints_entries = [
            e
            for e in self.hass.config_entries.async_entries(DOMAIN)
            if e.disabled_by is None
        ]
        tr_entries = [
            e
            for e in self.hass.config_entries.async_entries("traderepublic")
            if e.disabled_by is None
        ]
        t212_entries = [
            e
            for e in self.hass.config_entries.async_entries("trading212")
            if e.disabled_by is None
        ]
        if fints_entries:
            detected_labels.extend(
                e.title or f"FinTS ({e.entry_id[:6]})" for e in fints_entries
            )
        if tr_entries:
            detected_labels.extend(e.title or "Trade Republic" for e in tr_entries)
        if t212_entries:
            detected_labels.extend(e.title or "Trading 212" for e in t212_entries)
        detected_summary = (
            ", ".join(detected_labels) if detected_labels else "None detected"
        )

        fints_options = [
            SelectOptionDict(
                value=e.entry_id,
                label=str(e.title or f"FinTS ({e.entry_id[:6]})"),
            )
            for e in fints_entries
        ]
        default_included = self._config_entry.options.get(
            CONF_INCLUDED_FINTS_ENTRIES,
            [e.entry_id for e in fints_entries],
        )

        schema_dict: dict[Any, Any] = {
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=max(current_interval, min_interval),
            ): vol.All(vol.Coerce(int), vol.Range(min=min_interval)),
            vol.Optional(
                CONF_TRANSACTION_DAYS,
                default=max(current_days, 1),
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
            vol.Optional(
                CONF_FETCH_TRANSACTIONS,
                default=self._config_entry.options.get(
                    CONF_FETCH_TRANSACTIONS, DEFAULT_FETCH_TRANSACTIONS
                ),
            ): bool,
            vol.Optional(
                CONF_PRODUCT_ID,
                default=current_product_id,
            ): str,
            vol.Optional(
                CONF_TAN_MEDIUM,
                default=current_tan_medium,
            ): str,
        }
        opts = self._config_entry.options
        if fints_options:
            schema_dict[
                vol.Optional(CONF_INCLUDED_FINTS_ENTRIES, default=default_included)
            ] = SelectSelector(
                SelectSelectorConfig(
                    options=fints_options,
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        if tr_entries:
            schema_dict[
                vol.Optional(
                    CONF_DISCOVER_TRADEREPUBLIC,
                    default=opts.get(CONF_DISCOVER_TRADEREPUBLIC, True),
                )
            ] = bool
        if t212_entries:
            schema_dict[
                vol.Optional(
                    CONF_DISCOVER_TRADING212,
                    default=opts.get(CONF_DISCOVER_TRADING212, True),
                )
            ] = bool

        current_inflation_mode = opts.get(CONF_INFLATION_MODE, DEFAULT_INFLATION_MODE)
        current_inflation_rate = opts.get(CONF_INFLATION_RATE, DEFAULT_INFLATION_RATE)
        if current_inflation_mode == "auto":
            live_rate = await async_fetch_ecb_rate(self.hass, ECB_DE_HICP_URL)
            if live_rate is not None:
                current_inflation_rate = live_rate
            elif hub_coord is not None:
                cached = hub_coord.history_store.data.get("inflation_cache")
                if isinstance(cached, dict) and "rate" in cached:
                    current_inflation_rate = float(cached["rate"])

        schema_dict[
            vol.Optional(CONF_INFLATION_MODE, default=current_inflation_mode)
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value="auto", label="Auto (ECB Germany HICP)"),
                    SelectOptionDict(value="manual", label="Manual fixed rate"),
                ],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
        schema_dict[
            vol.Optional(CONF_INFLATION_RATE, default=current_inflation_rate)
        ] = vol.All(vol.Coerce(float), vol.Range(min=0.0, max=50.0))
        schema_dict[
            vol.Optional(
                CONF_ENABLE_GRANULAR_ENTITIES,
                default=opts.get(CONF_ENABLE_GRANULAR_ENTITIES, False),
            )
        ] = bool
        schema_dict[
            vol.Optional(
                CONF_MARIADB_ENABLED, default=opts.get(CONF_MARIADB_ENABLED, False)
            )
        ] = bool
        schema_dict[
            vol.Optional(
                CONF_MARIADB_HOST,
                default=self._config_entry.options.get(
                    CONF_MARIADB_HOST, DEFAULT_MARIADB_HOST
                ),
            )
        ] = str
        schema_dict[
            vol.Optional(
                CONF_MARIADB_PORT,
                default=self._config_entry.options.get(
                    CONF_MARIADB_PORT, DEFAULT_MARIADB_PORT
                ),
            )
        ] = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))
        schema_dict[
            vol.Optional(
                CONF_MARIADB_DATABASE,
                default=self._config_entry.options.get(
                    CONF_MARIADB_DATABASE, DEFAULT_MARIADB_DATABASE
                ),
            )
        ] = str
        schema_dict[
            vol.Optional(
                CONF_MARIADB_USER,
                default=self._config_entry.options.get(
                    CONF_MARIADB_USER, DEFAULT_MARIADB_USER
                ),
            )
        ] = str
        schema_dict[
            vol.Optional(
                CONF_MARIADB_PASSWORD,
                default=self._config_entry.options.get(CONF_MARIADB_PASSWORD, ""),
            )
        ] = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={"detected_integrations": detected_summary},
        )
