"""Üretim Hattı Görev, Kilo ve Mola Yönetim Sistemi.  Çalıştırma: streamlit run app.py"""
from datetime import date, datetime

import streamlit as st

import database as db
import logic
import ui

st.set_page_config(page_title="Üretim Hattı Yönetimi", page_icon="🍫", layout="centered",
                   initial_sidebar_state="auto")
db.init_db()
st.markdown(ui.CSS, unsafe_allow_html=True)

with st.sidebar:
    st.header("🍫 Vardiya seçimi")
    units = {u["id"]: u for u in db.query("SELECT * FROM units ORDER BY id")}
    unit_id = st.selectbox("Birim", list(units), format_func=lambda i: units[i]["name"], key="birim_sec")
    day = st.date_input("Tarih", date.today(), format="DD.MM.YYYY")
    keys = list(logic.SHIFTS)
    shift_type = st.radio("Vardiya", keys, index=1 if datetime.now().hour >= 16 else 0,
                          format_func=lambda k: logic.SHIFTS[k]["label"])

unit = units[unit_id]
shift = db.get_shift(unit_id, day.isoformat(), shift_type)

ui.live_voice(shift["id"])   # sayfada hep ilk sırada kalmalı
st.markdown(f"**{unit['name']}** · {day:%d.%m.%Y} · {logic.SHIFTS[shift_type]['label']}")
st.caption("Birim, tarih ve vardiyayı sol üstteki menüden (») değiştirin.")
ui.show_flash()
ui.incoming_handover(shift)

PAGES = {"📋 Yoklama": ui.page_attendance, "📦 Plan": ui.page_plan, "⚖️ Görev": ui.page_tasks,
         "🍫 Kilo": ui.page_kg, "☕ Mola": ui.page_breaks, "🛠️ Devir": ui.page_handover,
         "⚙️ Tanımlar": ui.page_settings}
page = st.radio("Bölüm", list(PAGES), horizontal=True, label_visibility="collapsed", key="bolum")
st.divider()
PAGES[page](unit, shift)
