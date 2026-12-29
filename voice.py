"""Tarayıcıda çalışan Türkçe sesli anons bileşeni (Web Speech API)."""
import time
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component(
    "sesli_anons", path=str(Path(__file__).parent / "components" / "sesli"))


def voice_panel(events):
    # Bileşen sayfada sabit kalır; böylece "aktifleştir" izni yenilemelerde kaybolmaz.
    _component(events=events, server_now=time.time(), key="sesli_anons", default=None)
