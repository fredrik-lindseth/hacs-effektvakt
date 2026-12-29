"""Meldingene Effektvakt legger i Reparasjoner, og oppryddingen av dem.

Noekkelen er ogsaa translation_key i strings.json, og issue_id-en henger paa
entry_id saa to oppsett kan ha hver sin.
"""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

ISSUE_UKJENT_DSO = "ukjent_dso"
ISSUE_MANGLER_TOPPTRINN = "mangler_topptrinn"
ISSUE_FASTLEDD_METODE = "fastledd_metode_ikke_stoettet"
ISSUE_MAALTRINN_UGYLDIG = "maaltrinn_ugyldig"
ISSUE_EFFEKTSENSOR_BORTE = "effektsensor_borte"
ISSUE_ENERGISENSOR_BORTE = "energisensor_borte"
ALLE_ISSUES: tuple[str, ...] = (
    ISSUE_UKJENT_DSO,
    ISSUE_MANGLER_TOPPTRINN,
    ISSUE_FASTLEDD_METODE,
    ISSUE_MAALTRINN_UGYLDIG,
    ISSUE_EFFEKTSENSOR_BORTE,
    ISSUE_ENERGISENSOR_BORTE,
)


def _knytt_til_oppsettet(entry: ConfigEntry) -> dict[str, Any]:
    """Argumentet som lar HA skjule meldingen mens oppsettet er deaktivert.

    Kom i HA 2026.11. Signaturen avgjoer, ikke versjonsnummeret, saa eldre HA
    faar meldingen uten koblingen.
    """
    if "config_entry_id" in inspect.signature(ir.async_create_issue).parameters:
        return {"config_entry_id": entry.entry_id}
    return {}


def sett_repair(
    hass: HomeAssistant,
    entry: ConfigEntry,
    *,
    noekkel: str,
    aktiv: bool,
    severity: ir.IssueSeverity,
    placeholders: dict[str, str],
) -> None:
    """Opprett eller rydd bort en repair-melding, avhengig av om problemet finnes."""
    issue_id = f"{noekkel}_{entry.entry_id}"
    if not aktiv:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=severity,
        translation_key=noekkel,
        translation_placeholders=placeholders,
        **_knytt_til_oppsettet(entry),
    )


def slett_repairs(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Slett alle meldingene til et oppsett som fjernes.

    Hoerer hjemme i async_remove_entry, ikke ved unload: sletting der ville
    glemt at brukeren har ignorert en melding, hver gang oppsettet lastes om.
    """
    for noekkel in ALLE_ISSUES:
        ir.async_delete_issue(hass, DOMAIN, f"{noekkel}_{entry.entry_id}")
