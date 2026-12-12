"""FinTS 3.0 / HBCI bank directory (live AqBanking DB + curated presets)."""

from __future__ import annotations

import io
import logging
import tarfile
from dataclasses import dataclass
from urllib.parse import unquote

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

AQBANKING_DE_URL = (
    "https://github.com/aqbanking/aqbanking/raw/master/"
    "src/libs/plugins/bankinfo/generic/de.tar.bz2"
)


@dataclass(frozen=True)
class FinTSBankPreset:
    """Preset metadata for a FinTS 3.0 banking institution."""

    key: str
    label: str
    bank_code: str
    server: str
    protocol: str = "fints"
    country: str = "DE"


PSD2_BANK_PRESETS: tuple[FinTSBankPreset, ...] = (
    FinTSBankPreset(
        "psd2_revolut", "Revolut (PSD2 / Open Banking)", "", "", "enable_banking", "DE"
    ),
    FinTSBankPreset(
        "psd2_n26", "N26 (PSD2 / Open Banking)", "", "", "enable_banking", "DE"
    ),
    FinTSBankPreset(
        "psd2_c24", "C24 Bank (PSD2 / Open Banking)", "", "", "enable_banking", "DE"
    ),
    FinTSBankPreset(
        "psd2_traderepublic",
        "Trade Republic (PSD2 Cash-only — see ha-traderepublic)",
        "",
        "",
        "enable_banking",
        "DE",
    ),
    FinTSBankPreset(
        "psd2_wise", "Wise (PSD2 / Open Banking)", "", "", "enable_banking", "BE"
    ),
    FinTSBankPreset(
        "psd2_bunq", "bunq (PSD2 / Open Banking)", "", "", "enable_banking", "NL"
    ),
    FinTSBankPreset(
        "psd2_openbank",
        "Openbank (PSD2 / Open Banking)",
        "",
        "",
        "enable_banking",
        "DE",
    ),
    FinTSBankPreset(
        "psd2_vivid",
        "Vivid Money (PSD2 / Open Banking)",
        "",
        "",
        "enable_banking",
        "DE",
    ),
    FinTSBankPreset(
        "psd2_other",
        "Other European Bank (PSD2 / Enable Banking — 2,500+ banks)",
        "",
        "",
        "enable_banking",
        "DE",
    ),
)

PSD2_ASPSP_NAMES: dict[str, str] = {
    "psd2_revolut": "Revolut",
    "psd2_n26": "N26",
    "psd2_c24": "C24 Bank",
    "psd2_traderepublic": "Trade Republic",
    "psd2_wise": "Wise",
    "psd2_bunq": "bunq",
    "psd2_openbank": "Openbank",
    "psd2_vivid": "Vivid Money",
    "psd2_other": "",
}


FINTS_BANK_PRESETS: tuple[FinTSBankPreset, ...] = (
    FinTSBankPreset(
        "ing", "ING-DiBa (50010517)", "50010517", "https://fints.ing-diba.de/fints/"
    ),
    FinTSBankPreset(
        "dkb",
        "DKB - Deutsche Kreditbank (12030000)",
        "12030000",
        "https://banking-dkb.s-fints-pt-dkb.de/fints30",
    ),
    FinTSBankPreset(
        "deutsche_bank",
        "Deutsche Bank (10070000)",
        "10070000",
        "https://fints.deutsche-bank.de/fints",
    ),
    FinTSBankPreset(
        "norisbank",
        "Norisbank (10077777)",
        "10077777",
        "https://fints.norisbank.de/fints",
    ),
    FinTSBankPreset(
        "postbank",
        "Postbank (10010010)",
        "10010010",
        "https://fints.postbank.de/fints/",
    ),
    FinTSBankPreset(
        "commerzbank",
        "Commerzbank (10040000)",
        "10040000",
        "https://fints1.commerzbank.de/fints",
    ),
    FinTSBankPreset(
        "gls",
        "GLS Bank (43060967)",
        "43060967",
        "https://fints1.atruvia.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset(
        "1822direkt",
        "1822direkt (50050201)",
        "50050201",
        "https://banking-hes.s-fints-pt-hes.de/fints30",
    ),
    FinTSBankPreset(
        "consorsbank",
        "Consorsbank (76030080)",
        "76030080",
        "https://brokerage-hbci.consorsbank.de/hbci",
    ),
    FinTSBankPreset(
        "targobank",
        "Targobank (30020900)",
        "30020900",
        "https://fints.targobank.de/fints",
    ),
    FinTSBankPreset(
        "triodos",
        "Triodos Bank (50031000)",
        "50031000",
        "https://fints1.atruvia.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset(
        "meine_bank",
        "Meine Bank / RB Hochtaunus (50061741)",
        "50061741",
        "https://fints1.atruvia.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset(
        "volksbank",
        "Volksbank / Raiffeisenbank (Atruvia — enter BLZ)",
        "",
        "https://fints1.atruvia.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset(
        "psd",
        "PSD Bank (Atruvia — enter BLZ)",
        "",
        "https://fints1.atruvia.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset(
        "sparda",
        "Sparda-Bank (enter BLZ)",
        "",
        "https://fints.sparda.de/cgi-bin/hbciservlet",
    ),
    FinTSBankPreset("sparkasse", "Sparkasse (enter BLZ & regional URL)", "", ""),
    FinTSBankPreset("manual", "Manual / Other Bank (enter BLZ & URL)", "", ""),
)

FINTS_PRESET_MAP: dict[str, FinTSBankPreset] = {p.key: p for p in FINTS_BANK_PRESETS}
_CACHED_LIVE_BANKS: dict[str, FinTSBankPreset] | None = None


def parse_aqbanking_de_archive(raw_bytes: bytes) -> dict[str, FinTSBankPreset]:
    """Parse AqBanking `de.tar.bz2` into FinTSBankPreset entries keyed by BLZ."""
    tar = tarfile.open(fileobj=io.BytesIO(raw_bytes))
    member = tar.extractfile("de/banks.data")
    if member is None:
        return {}
    text = member.read().decode("utf-8", errors="replace")
    parsed: dict[str, FinTSBankPreset] = {}
    blz = ""
    name = ""
    in_hbci = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('bankId="'):
            blz = s.split('"')[1]
        elif s.startswith('bankName="'):
            name = unquote(s.split('"')[1]).strip()
        elif 'type="HBCI"' in s:
            in_hbci = True
        elif in_hbci and s.startswith('address="'):
            addr = unquote(s.split('"')[1]).strip()
            if addr.startswith("https://") and blz and name and blz not in parsed:
                parsed[blz] = FinTSBankPreset(
                    key=f"blz_{blz}",
                    label=f"{name} ({blz})",
                    bank_code=blz,
                    server=addr,
                )
            in_hbci = False
        elif s == "}":
            in_hbci = False
    return parsed


async def async_get_fints_bank_map(hass: HomeAssistant) -> dict[str, FinTSBankPreset]:
    """Return curated presets merged with the live AqBanking FinTS bank directory."""
    global _CACHED_LIVE_BANKS
    merged: dict[str, FinTSBankPreset] = dict(FINTS_PRESET_MAP)
    if _CACHED_LIVE_BANKS is None:
        try:
            session = async_get_clientsession(hass)
            async with session.get(
                AQBANKING_DE_URL, timeout=aiohttp.ClientTimeout(total=12)
            ) as resp:
                if resp.status == 200:
                    raw = await resp.read()
                    _CACHED_LIVE_BANKS = await hass.async_add_executor_job(
                        parse_aqbanking_de_archive, raw
                    )
        except Exception as err:
            _LOGGER.debug(
                "AqBanking live bank list fetch failed, using presets: %s", err
            )
            _CACHED_LIVE_BANKS = {}

    curated_blzs = {p.bank_code for p in FINTS_BANK_PRESETS if p.bank_code}
    for blz, preset in sorted(
        (_CACHED_LIVE_BANKS or {}).items(), key=lambda kv: kv[1].label.lower()
    ):
        if blz not in curated_blzs:
            merged[preset.key] = preset
    return merged
