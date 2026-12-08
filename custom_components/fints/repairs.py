"""Repair issue helpers for the FinTS Banking integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN


def _tan_issue_id(entry_id: str) -> str:
    """Return the repair issue ID for pending SCA/TAN challenges."""
    return f"tan_required_{entry_id}"


def _connection_issue_id(entry_id: str) -> str:
    """Return the repair issue ID for persistent connection failures."""
    return f"connection_failed_{entry_id}"


def async_create_tan_repair(
    hass: HomeAssistant,
    entry_id: str,
    bank_code: str,
    login: str,
) -> None:
    """Create or update a repair issue when SCA/2FA TAN approval is required."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        _tan_issue_id(entry_id),
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="tan_required",
        translation_placeholders={
            "bank_code": bank_code,
            "login": login,
        },
    )


def async_delete_tan_repair(hass: HomeAssistant, entry_id: str) -> None:
    """Clear the SCA/2FA TAN repair issue once resolved."""
    ir.async_delete_issue(hass, DOMAIN, _tan_issue_id(entry_id))


def async_create_connection_repair(
    hass: HomeAssistant,
    entry_id: str,
    bank_code: str,
    error: str,
) -> None:
    """Create a repair issue for persistent FinTS connection failures."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        _connection_issue_id(entry_id),
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="connection_failed",
        translation_placeholders={
            "bank_code": bank_code,
            "error": error,
        },
    )


def async_delete_connection_repair(hass: HomeAssistant, entry_id: str) -> None:
    """Clear the connection failure repair issue once recovered."""
    ir.async_delete_issue(hass, DOMAIN, _connection_issue_id(entry_id))


def async_clear_entry_repairs(hass: HomeAssistant, entry_id: str) -> None:
    """Remove all repair issues associated with a config entry."""
    async_delete_tan_repair(hass, entry_id)
    async_delete_connection_repair(hass, entry_id)
