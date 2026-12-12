"""Curated FinTS 3.0 / HBCI bank preset directory for German & Austrian banks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FinTSBankPreset:
    """Preset metadata for a FinTS 3.0 banking institution."""

    key: str
    label: str
    bank_code: str
    server: str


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
