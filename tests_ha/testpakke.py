"""Hjelperne fra testpakken som er installert, samlet paa ett sted.

``ha-current`` bruker ``pytest-homeassistant``, Home Assistants egen testpakke.
Den finnes ikke for minimumsversjonen, saa ``ha-minimum`` blir paa
``pytest-homeassistant-custom-component``. Hjelperne heter det samme i begge.
Importer dem herfra, ikke fra pakken direkte: da virker testen paa begge
maalene.
"""

from __future__ import annotations

from importlib.util import find_spec

if find_spec("pytest_homeassistant") is not None:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
    from pytest_homeassistant.components.recorder.common import async_wait_recording_done
else:
    from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
    from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

__all__ = ["MockConfigEntry", "async_fire_time_changed", "async_wait_recording_done"]
