"""Ekran bölümleri."""
import html
import json
import sqlite3
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

import database as db
import logic
from voice import voice_panel

CSS = """<style>
.block-container{padding:3.5rem 1rem 3rem;max-width:1100px}
.stElementContainer:has(.stButton,.stFormSubmitButton,.stLinkButton),.stButton,.stFormSubmitButton,
.stLinkButton{width:100%!important}
.stButton button,.stFormSubmitButton button,.stLinkButton a{width:100%;min-height:3rem}
.gorev{display:flex;justify-content:space-between;gap:.5rem;padding:.55rem .75rem;border-radius:10px;
 margin-bottom:.3rem;border-left:8px solid;background:rgba(128,128,128,.12);overflow-wrap:anywhere}
.z3{border-color:#d64541}.z2{border-color:#e8912d}.z1{border-color:#2e9e5b}
.alarm{background:#1e7d46;color:#fff;border-radius:14px;padding:1rem;text-align:center;
 font-size:1.4rem;font-weight:800;margin-bottom:.8rem}
.kalan{font-size:2.3rem;font-weight:800;line-height:1.2}
</style>"""


def flash(message):
    st.session_state["mesaj"] = message
    st.rerun()


def show_flash():
    if message := st.session_state.pop("mesaj", None):
        st.success(message)


def unapprove(shift_id):
    db.execute("UPDATE shifts SET approved=0 WHERE id=?", (shift_id,))


# ---------- Sesli panel (5 sn'de bir veritabanını okur) ----------
@st.fragment(run_every=5)
def live_voice(shift_id):
    shift = db.one("SELECT * FROM shifts WHERE id=?", (shift_id,))
    voice_panel(logic.break_announcements(shift)
                + logic.target_announcements(db.shift_products(shift_id)))


# ---------- Yoklama ----------
def attendance_map(shift_id):
    return {r["staff_id"]: r for r in db.query("SELECT * FROM attendance WHERE shift_id=?", (shift_id,))}


def page_attendance(unit, shift):
    st.subheader("Yoklama")
    staff = db.query("SELECT * FROM staff WHERE unit_id=? AND active=1 ORDER BY name", (unit["id"],))
    if not staff:
        st.info("Bu birimde personel yok. **Tanımlar** bölümünden ekleyin.")
        return
    saved = attendance_map(shift["id"])
    options = ["✅ Çalışıyor", "🤒 Rahatsız (Hafif İş)", "🏠 İzinli / Raporlu"]
    choices = {}
    with st.form(f"yoklama_{shift['id']}"):
        for person in staff:
            row = saved.get(person["id"])
            index = 0 if row is None else (2 if not row["present"] else int(row["sick"]))
            choices[person["id"]] = st.radio(person["name"], options, index=index, horizontal=True,
                                             key=f"y_{shift['id']}_{person['id']}_{index}")
        if st.form_submit_button("💾 Yoklamayı Kaydet", type="primary"):
            with db.connect() as con:
                for sid, choice in choices.items():
                    i = options.index(choice)
                    con.execute("INSERT OR REPLACE INTO attendance VALUES(?,?,?,?)",
                                (shift["id"], sid, int(i != 2), int(i == 1)))
                con.execute("UPDATE shifts SET approved=0 WHERE id=?", (shift["id"],))
            flash("Yoklama kaydedildi.")
    if saved:
        present = [r for r in saved.values() if r["present"]]
        st.caption(f"Kayıtlı: {len(present)} kişi hatta, {sum(r['sick'] for r in present)} rahatsız.")


def present_people(shift_id):
    return db.query("SELECT s.id, s.name, a.sick FROM attendance a JOIN staff s ON s.id=a.staff_id "
                    "WHERE a.shift_id=? AND a.present=1 AND s.active=1", (shift_id,))


# ---------- Üretim planı ----------
def page_plan(unit, shift):
    st.subheader("Üretim sırası ve hedef kilo")
    products = db.query("SELECT * FROM products WHERE unit_id=? ORDER BY id", (unit["id"],))
    planned = db.shift_products(shift["id"])
    for i, sp in enumerate(planned):
        with st.container(border=True):
            st.markdown(f"**{sp['seq']}. {sp['product']}**  \nÜretilen: {logic.kg(sp['produced'])}")
            target = st.number_input("Hedef (kg)", 1.0, 1e6, float(sp["target_kg"]), 50.0,
                                     key=f"hedef_{sp['id']}_{sp['target_kg']}")
            if target != sp["target_kg"]:
                db.execute("UPDATE shift_products SET target_kg=? WHERE id=?", (target, sp["id"]))
                db.refresh_completion(sp["id"])
                unapprove(shift["id"])
                st.rerun()
            up, remove = st.columns(2)
            if up.button("⬆️ Öne al", key=f"up_{sp['id']}", disabled=i == 0):
                other = planned[i - 1]
                db.execute("UPDATE shift_products SET seq=? WHERE id=?", (other["seq"], sp["id"]))
                db.execute("UPDATE shift_products SET seq=? WHERE id=?", (sp["seq"], other["id"]))
                unapprove(shift["id"])
                st.rerun()
            if remove.button("🗑️ Kaldır", key=f"del_{sp['id']}", disabled=sp["produced"] > 0,
                             help="Üretim girilmiş ürün kaldırılamaz."):
                with db.connect() as con:
                    con.execute("DELETE FROM assignments WHERE shift_product_id=?", (sp["id"],))
                    con.execute("DELETE FROM shift_products WHERE id=?", (sp["id"],))
                    for n, r in enumerate(con.execute(
                            "SELECT id FROM shift_products WHERE shift_id=? ORDER BY seq",
                            (shift["id"],)).fetchall(), 1):
                        con.execute("UPDATE shift_products SET seq=? WHERE id=?", (n, r["id"]))
                    con.execute("UPDATE shifts SET approved=0 WHERE id=?", (shift["id"],))
                st.rerun()
    if not products:
        st.info("Bu birimde ürün yok. **Tanımlar** bölümünden ekleyin.")
        return
    with st.form("urun_ekle", clear_on_submit=True):
        name = st.selectbox("Ürün", [p["name"] for p in products])
        target = st.number_input("Hedef kilo (kg)", 1.0, 1e6, 1500.0, 50.0)
        if st.form_submit_button("➕ Sıraya Ekle"):
            pid = next(p["id"] for p in products if p["name"] == name)
            db.execute("INSERT INTO shift_products(shift_id,seq,product_id,target_kg) VALUES(?,?,?,?)",
                       (shift["id"], len(planned) + 1, pid, target))
            unapprove(shift["id"])
            flash(f"{name} sıraya eklendi.")


# ---------- Görev dağıtımı ----------
def history_for(unit, shift, sp_id):
    start = date.fromisoformat(shift["day"]) - timedelta(days=unit["fairness_days"])
    return db.query(
        "SELECT a.staff_id, a.difficulty, s.day, s.shift_type FROM assignments a "
        "JOIN shift_products sp ON sp.id=a.shift_product_id JOIN shifts s ON s.id=sp.shift_id "
        "WHERE s.unit_id=? AND s.day>=? AND (s.day<? OR (s.day=? AND s.shift_type<=?)) AND sp.id<>?",
        (unit["id"], start.isoformat(), shift["day"], shift["day"], shift["shift_type"], sp_id))


def save_assignments(shift_id, sp_id, options, rows):
    with db.connect() as con:
        con.execute("UPDATE shift_products SET options=? WHERE id=?",
                    (json.dumps(options, ensure_ascii=False), sp_id))
        con.execute("DELETE FROM assignments WHERE shift_product_id=?", (sp_id,))
        con.executemany(
            "INSERT INTO assignments(shift_product_id,staff_id,task_name,difficulty) VALUES(?,?,?,?)",
            [(sp_id, r["staff_id"], r["task_name"], r["difficulty"]) for r in rows])
        con.execute("UPDATE shifts SET approved=0 WHERE id=?", (shift_id,))


def is_stale(rows, people):
    sick = {p["id"] for p in people if p["sick"]}
    return bool(rows) and ({r["staff_id"] for r in rows} != {p["id"] for p in people}
                           or any(r["staff_id"] in sick and r["difficulty"] > 1 for r in rows))


def page_tasks(unit, shift):
    st.subheader("Görev dağıtımı")
    people = present_people(shift["id"])
    planned = db.shift_products(shift["id"])
    if not people:
        st.info("Önce **Yoklama** kaydedin.")
        return
    if not planned:
        st.info("Önce **Plan** bölümünden ürün ve hedef kilo ekleyin.")
        return
    sick = {p["id"] for p in people if p["sick"]}
    blocks, ready = [], True
    for sp in planned:
        st.markdown(f"### {sp['seq']}. {sp['product']}")
        tasks = db.query("SELECT * FROM tasks WHERE product_id=? ORDER BY sort_order", (sp["product_id"],))
        options = json.loads(sp["options"])
        for t in tasks:
            key = f"sec_{sp['id']}_{t['name']}"
            if t["optional"] and not t["is_filler"]:
                needed = st.toggle(f"{t['name']} gerekli mi?", value=logic.task_count(t, options) > 0, key=key)
                options[t["name"]] = t["min_count"] if needed else 0
            elif t["max_count"] > t["min_count"] and not t["is_filler"]:
                values = list(range(t["min_count"], t["max_count"] + 1))
                options[t["name"]] = st.radio(f"{t['name']} kaç kişi?", values, horizontal=True,
                                              index=values.index(logic.task_count(t, options)), key=key)
        rows = db.assignments(sp["id"])
        changed = options != json.loads(sp["options"])
        if st.button("🔄 Yeniden Dağıt" if rows else "⚖️ Adil Dağıt", key=f"dagit_{sp['id']}",
                     type="secondary" if rows else "primary"):
            scores = logic.compute_scores(history_for(unit, shift, sp["id"]), [p["id"] for p in people])
            new, warnings = logic.distribute(tasks, options, people, scores)
            save_assignments(shift["id"], sp["id"], options, new)
            st.session_state[f"uyari_{sp['id']}"] = warnings
            st.rerun()
        for warning in st.session_state.get(f"uyari_{sp['id']}", []):
            st.error("⚠️ " + warning)
        if not rows:
            ready = False
            continue
        if changed or is_stale(rows, people):
            ready = False
            st.warning("Yoklama veya seçenekler değişti. **Yeniden Dağıt** butonuna basın.")
        for r in rows:
            mark = " 🤒" if r["staff_id"] in sick else ""
            st.markdown(f'<div class="gorev z{r["difficulty"]}"><b>{html.escape(r["name"])}{mark}</b>'
                        f'<span>{html.escape(r["task_name"])}</span></div>', unsafe_allow_html=True)
        with st.expander("🔁 Şef Kilidi: iki kişinin görevini takas et"):
            labels = {r["id"]: f'{r["name"]} — {r["task_name"]}' for r in rows}
            first = st.selectbox("1. çalışan", list(labels), format_func=labels.get, key=f"t1_{sp['id']}")
            second = st.selectbox("2. çalışan", list(labels), format_func=labels.get,
                                  index=len(labels) - 1, key=f"t2_{sp['id']}")
            if st.button("Takas Et", key=f"takas_{sp['id']}", disabled=first == second):
                a = next(r for r in rows if r["id"] == first)
                b = next(r for r in rows if r["id"] == second)
                if problem := logic.swap_problem(a, b, sick):
                    st.error(problem)
                else:
                    with db.connect() as con:
                        for target, source in ((a, b), (b, a)):
                            con.execute("UPDATE assignments SET task_name=?, difficulty=? WHERE id=?",
                                        (source["task_name"], source["difficulty"], target["id"]))
                        con.execute("UPDATE shifts SET approved=0 WHERE id=?", (shift["id"],))
                    flash("Görevler takas edildi, puanlar güncellendi.")
        blocks.append((sp, rows))

    with st.expander(f"📊 Adalet puanları (son {unit['fairness_days']} gün)"):
        scores = logic.compute_scores(history_for(unit, shift, -1), [p["id"] for p in people])
        st.dataframe(pd.DataFrame(
            [{"Personel": p["name"], "Ort. zorluk": round(scores[p["id"]]["avg"], 2),
              "Görev": scores[p["id"]]["count"]} for p in people]
        ).sort_values("Ort. zorluk"), hide_index=True)
        st.caption("Ortalaması düşük olan, sıradaki ağır işi alır. Bu vardiyanın atamaları da dahildir.")

    st.markdown("### Onay ve WhatsApp")
    if not (ready and shift["locked"]):
        st.info("Onay için tüm ürünlerin dağıtımı güncel olmalı ve mola planı kilitlenmeli.")
    elif not shift["approved"]:
        if st.button("✅ Görev ve Molaları Onayla", type="primary"):
            db.execute("UPDATE shifts SET approved=1 WHERE id=?", (shift["id"],))
            st.rerun()
    else:
        text = logic.whatsapp_text(unit["name"], shift, blocks)
        st.success("Onaylandı. Metni kopyalayın veya doğrudan WhatsApp'ta açın.")
        st.code(text, language=None, wrap_lines=True)
        st.link_button("📲 WhatsApp'ta Aç", "https://wa.me/?text=" + quote(text))


# ---------- Kilo takibi ----------
@st.fragment(run_every=5)
def progress_panel(shift_id):
    planned = db.shift_products(shift_id)
    if not planned:
        st.info("Önce **Plan** bölümünden ürün ve hedef kilo ekleyin.")
        return
    total, target = sum(p["produced"] for p in planned), sum(p["target_kg"] for p in planned)
    st.metric("Toplam üretim", logic.kg(total))
    st.caption(f"Toplam hedef: {logic.kg(target)}")
    active = next((p for p in planned if not p["completed_at"]), None)
    done = [p for p in planned if p["completed_at"]]
    if done:
        tail = f"Sıradaki: {active['product']}" if active else "Tüm hedefler tamamlandı."
        st.markdown(f'<div class="alarm">🎉 {html.escape(done[-1]["product"])} hedefi tamamlandı!<br>'
                    f'{html.escape(tail)}</div>', unsafe_allow_html=True)
    if active:
        st.markdown(f"**Şu an:** {active['seq']}. {active['product']}")
        st.markdown(f'<div class="kalan">Kalan: {logic.kg(active["target_kg"] - active["produced"])}</div>',
                    unsafe_allow_html=True)
    for p in planned:
        st.progress(min(p["produced"] / p["target_kg"], 1.0),
                    f"{'✅' if p['completed_at'] else '⏳'} {p['seq']}. {p['product']}: "
                    f"{logic.kg(p['produced'])} / {logic.kg(p['target_kg'])}")


def page_kg(unit, shift):
    st.subheader("Kilo takibi")
    progress_panel(shift["id"])
    planned = db.shift_products(shift["id"])
    if not planned:
        return
    ids = [p["id"] for p in planned]
    names = {p["id"]: f"{p['seq']}. {p['product']}" for p in planned}
    active = next((i for i, p in enumerate(planned) if not p["completed_at"]), len(ids) - 1)
    with st.form("tarti", clear_on_submit=True):
        sp_id = st.selectbox("Ürün", ids, index=active, format_func=names.get,
                             key=f"tarti_urun_{shift['id']}_{active}")
        amount = st.number_input("Tartılan miktar (kg)", 0.0, 100000.0, None, 10.0)
        if st.form_submit_button("➕ Kiloyu Ekle", type="primary"):
            if amount:
                db.add_kg(sp_id, amount)
                st.rerun()
            st.warning("Sıfırdan büyük bir kilo girin.")
    entries = db.query("SELECT pr.* FROM production pr JOIN shift_products sp ON sp.id=pr.shift_product_id "
                       "WHERE sp.shift_id=? ORDER BY pr.id DESC", (shift["id"],))
    if entries:
        last = entries[0]
        if st.button(f"↩️ Son girişi geri al ({logic.kg(last['kg'])})"):
            db.execute("DELETE FROM production WHERE id=?", (last["id"],))
            db.refresh_completion(last["shift_product_id"])
            st.rerun()
        with st.expander("Tartım geçmişi"):
            st.dataframe(pd.DataFrame(
                [{"Saat": e["created_at"][11:16], "Ürün": names[e["shift_product_id"]], "kg": e["kg"]}
                 for e in entries]), hide_index=True)


# ---------- Mola ----------
def page_breaks(unit, shift):
    conf = logic.SHIFTS[shift["shift_type"]]
    st.subheader("Günlük mola planı")
    if shift["locked"]:
        st.success("🔒 Plan kilitli. Herkes bu saatlere uyar.")
        for line in logic.break_lines(shift):
            st.markdown(f"#### {line}")
        with st.expander("Kilidi aç (yalnızca şef)"):
            sure = st.checkbox("Saatleri değiştirmek istediğime eminim", key=f"emin_{shift['id']}")
            if st.button("🔓 Kilidi Aç", disabled=not sure):
                db.execute("UPDATE shifts SET locked=0, approved=0 WHERE id=?", (shift["id"],))
                st.rerun()
        return
    times = []
    for i, ((kind, minutes), default) in enumerate(zip(conf["breaks"], conf["defaults"]), 1):
        current = shift[f"break{i}"] or default
        value = st.time_input(f"{i}. Mola: {minutes} dk {kind}", time.fromisoformat(current),
                              step=300, key=f"mola_{shift['id']}_{i}")
        times.append(value.strftime("%H:%M"))
    if st.button("🔒 Günlük Mola Planını Kilitle", type="primary"):
        errors = logic.validate_breaks(shift["shift_type"], shift["day"], times)
        for error in errors:
            st.error(error)
        if not errors:
            db.execute("UPDATE shifts SET break1=?, break2=?, break3=?, locked=1, approved=0 WHERE id=?",
                       (*times, shift["id"]))
            flash("Mola planı kilitlendi.")


# ---------- Arıza ve devir ----------
def handover_card(shift, title):
    planned = db.shift_products(shift["id"])
    stops = db.query("SELECT * FROM downtime WHERE shift_id=? ORDER BY id", (shift["id"],))
    sick = [p["name"] for p in present_people(shift["id"]) if p["sick"]]
    day = date.fromisoformat(shift["day"])
    with st.container(border=True):
        st.markdown(f"#### 📋 {title}")
        st.caption(f"{day:%d.%m.%Y} | {logic.SHIFTS[shift['shift_type']]['label']}")
        st.markdown(f"**Toplam üretim:** {logic.kg(sum(p['produced'] for p in planned))}")
        if not planned:
            st.write("Ürün planı girilmemiş.")
        for p in planned:
            left = p["target_kg"] - p["produced"]
            state = "✅ tamamlandı" if left <= 1e-6 else f"⏳ **{logic.kg(left)} kaldı**"
            st.markdown(f"- {p['seq']}. {p['product']}: {logic.kg(p['produced'])} / "
                        f"{logic.kg(p['target_kg'])} — {state}")
        st.markdown(f"**Makine duruşu:** {sum(s['minutes'] for s in stops)} dk")
        for s in stops:
            st.text(f"• {s['reason']} - {s['minutes']} dk")
        st.markdown("**Rahatsız personel:** " + (", ".join(sick) if sick else "Yok"))
        if shift["note"]:
            st.info("📝 " + shift["note"])


def previous_shift(shift):
    return db.one(
        "SELECT * FROM shifts s WHERE unit_id=? AND (day<? OR (day=? AND shift_type<?)) AND ("
        "note<>'' OR EXISTS(SELECT 1 FROM shift_products WHERE shift_id=s.id) OR "
        "EXISTS(SELECT 1 FROM downtime WHERE shift_id=s.id) OR "
        "EXISTS(SELECT 1 FROM attendance WHERE shift_id=s.id)) "
        "ORDER BY day DESC, shift_type DESC LIMIT 1",
        (shift["unit_id"], shift["day"], shift["day"], shift["shift_type"]))


def incoming_handover(shift):
    previous = previous_shift(shift)
    if not previous:
        return
    open_items = [p for p in db.shift_products(previous["id"]) if p["target_kg"] - p["produced"] > 1e-6]
    empty = not db.shift_products(shift["id"])
    label = "📥 Önceki vardiyadan devir"
    if open_items:
        label += " — " + logic.kg(sum(p["target_kg"] - p["produced"] for p in open_items)) + " kaldı"
    with st.expander(label, expanded=empty):
        handover_card(previous, "Devir Teslim Kartı")
        if open_items and empty and st.button("➡️ Kalan hedefleri bu vardiyaya aktar"):
            for n, p in enumerate(open_items, 1):
                db.execute("INSERT INTO shift_products(shift_id,seq,product_id,target_kg) VALUES(?,?,?,?)",
                           (shift["id"], n, p["product_id"], p["target_kg"] - p["produced"]))
            flash("Kalan hedefler aktarıldı.")


def page_handover(unit, shift):
    st.subheader("Arıza / duruş kaydı")
    with st.form("ariza", clear_on_submit=True):
        reason = st.text_input("Sebep", placeholder="Tünel arızası")
        minutes = st.number_input("Süre (dakika)", 1, 480, None, 5)
        if st.form_submit_button("➕ Duruş Ekle"):
            if reason.strip() and minutes:
                db.execute("INSERT INTO downtime(shift_id,minutes,reason,created_at) VALUES(?,?,?,?)",
                           (shift["id"], int(minutes), reason.strip(), datetime.now().isoformat()))
                flash("Duruş kaydedildi.")
            st.warning("Sebep ve dakika girin.")
    stops = {s["id"]: f"{s['reason']} - {s['minutes']} dk" for s in
             db.query("SELECT * FROM downtime WHERE shift_id=?", (shift["id"],))}
    if stops:
        with st.expander("Hatalı duruş kaydını sil"):
            chosen = st.selectbox("Kayıt", list(stops), format_func=stops.get)
            if st.button("Sil"):
                db.execute("DELETE FROM downtime WHERE id=?", (chosen,))
                st.rerun()
    note = st.text_area("Sonraki şefe not", shift["note"], key=f"not_{shift['id']}_{shift['note']}")
    if st.button("💾 Notu Kaydet"):
        db.execute("UPDATE shifts SET note=? WHERE id=?", (note.strip(), shift["id"]))
        flash("Not kaydedildi.")
    handover_card(shift, "Vardiya Devir Teslim Kartı")


# ---------- Tanımlar ----------
TASK_COLUMNS = {"name": "Görev", "difficulty": "Zorluk (1-3)", "min_count": "En az kişi",
                "max_count": "En çok kişi", "is_filler": "Kalan herkes", "optional": "Kapatılabilir"}


def clean_tasks(frame):
    """Tablodaki görevleri doğrular; (satırlar, hata) döndürür."""
    rows = []
    for raw in frame.to_dict("records"):
        name = "" if pd.isna(raw["Görev"]) else str(raw["Görev"]).strip()
        if not name:
            continue
        number = lambda key, default: default if pd.isna(raw[key]) else int(raw[key])
        flag = lambda key: int(not pd.isna(raw[key]) and bool(raw[key]))
        filler = flag("Kalan herkes")
        low = 0 if filler else number("En az kişi", 1)
        high = 0 if filler else max(low, number("En çok kişi", low))
        rows.append((name, number("Zorluk (1-3)", 1), low, high, filler, 0 if filler else flag("Kapatılabilir")))
    if len({r[0] for r in rows}) != len(rows):
        return None, "Görev adları farklı olmalı."
    fillers = [r for r in rows if r[4]]
    if len(fillers) != 1 or fillers[0][1] != 1:
        return None, "Tam olarak bir görev 'Kalan herkes' olmalı ve zorluğu 1 olmalı."
    return rows, None


def write_tasks(con, product_id, rows):
    con.execute("DELETE FROM tasks WHERE product_id=?", (product_id,))
    con.executemany("INSERT INTO tasks(product_id,name,difficulty,min_count,max_count,is_filler,optional,"
                    "sort_order) VALUES(?,?,?,?,?,?,?,?)",
                    [(product_id, *r, i) for i, r in enumerate(rows)])


def task_editor(tasks, key):
    frame = pd.DataFrame(tasks, columns=list(TASK_COLUMNS)).rename(columns=TASK_COLUMNS)
    for col in ("Kalan herkes", "Kapatılabilir"):
        frame[col] = frame[col].astype(bool)
    return st.data_editor(
        frame, num_rows="dynamic", hide_index=True, key=key,
        column_config={
            "Görev": st.column_config.TextColumn(),
            "Zorluk (1-3)": st.column_config.NumberColumn(min_value=1, max_value=3, step=1, default=1),
            "En az kişi": st.column_config.NumberColumn(min_value=0, step=1, default=1),
            "En çok kişi": st.column_config.NumberColumn(min_value=0, step=1, default=1),
            "Kalan herkes": st.column_config.CheckboxColumn(default=False),
            "Kapatılabilir": st.column_config.CheckboxColumn(default=False)})


def page_settings(unit, shift):
    st.subheader("Birim ayarları")
    days = st.slider("Adalet puanında bakılacak gün sayısı", 7, 14, unit["fairness_days"])
    if days != unit["fairness_days"]:
        db.execute("UPDATE units SET fairness_days=? WHERE id=?", (days, unit["id"]))

    with st.expander("➕ Yeni birim"):
        with st.form("birim", clear_on_submit=True):
            name = st.text_input("Birim adı")
            copy = st.checkbox("Bu birimin ürünlerini kopyala", True)
            if st.form_submit_button("Birim Ekle") and name.strip():
                try:
                    with db.connect() as con:
                        new = con.execute("INSERT INTO units(name) VALUES(?)", (name.strip(),)).lastrowid
                        if copy:
                            for p in con.execute("SELECT * FROM products WHERE unit_id=?", (unit["id"],)).fetchall():
                                pid = con.execute("INSERT INTO products(unit_id,name) VALUES(?,?)",
                                                  (new, p["name"])).lastrowid
                                con.execute(
                                    "INSERT INTO tasks(product_id,name,difficulty,min_count,max_count,is_filler,"
                                    "optional,sort_order) SELECT ?,name,difficulty,min_count,max_count,"
                                    "is_filler,optional,sort_order FROM tasks WHERE product_id=?", (pid, p["id"]))
                    flash("Birim eklendi. Sol menüden seçebilirsiniz.")
                except sqlite3.IntegrityError:
                    st.error("Bu birim adı zaten var.")

    with st.expander("👥 Personel"):
        with st.form("personel", clear_on_submit=True):
            names = st.text_area("Yeni personel (her satıra bir isim)")
            if st.form_submit_button("Personel Ekle") and names.strip():
                with db.connect() as con:
                    for n in filter(None, map(str.strip, names.splitlines())):
                        con.execute("INSERT INTO staff(unit_id,name) VALUES(?,?) "
                                    "ON CONFLICT(unit_id,name) DO UPDATE SET active=1", (unit["id"], n))
                flash("Personel eklendi.")
        staff = db.query("SELECT * FROM staff WHERE unit_id=? ORDER BY name", (unit["id"],))
        if staff:
            labels = {s["id"]: s["name"] + ("" if s["active"] else " (pasif)") for s in staff}
            sid = st.selectbox("Aktif / pasif yap", list(labels), format_func=labels.get)
            if st.button("Durumu Değiştir"):
                db.execute("UPDATE staff SET active=1-active WHERE id=?", (sid,))
                st.rerun()

    with st.expander("📦 Ürünler ve görevler"):
        products = {p["id"]: p["name"] for p in
                    db.query("SELECT * FROM products WHERE unit_id=? ORDER BY id", (unit["id"],))}
        pid = st.selectbox("Ürün", [*products, 0], format_func=lambda i: products.get(i, "➕ Yeni ürün"))
        name = st.text_input("Ürün adı", products.get(pid, ""), key=f"urun_adi_{unit['id']}_{pid}")
        tasks = db.query("SELECT * FROM tasks WHERE product_id=? ORDER BY sort_order", (pid,)) or [
            dict(name="Diğer işler", difficulty=1, min_count=0, max_count=0, is_filler=1, optional=0)]
        st.caption("Tabloyu yana kaydırabilirsiniz. Kişi sayısı günlük seçilecekse en az/en çok farklı olsun.")
        edited = task_editor(tasks, f"gorevler_{unit['id']}_{pid}")
        if st.button("💾 Ürünü Kaydet", type="primary"):
            rows, error = clean_tasks(edited)
            if error or not name.strip():
                st.error(error or "Ürün adı girin.")
                return
            try:
                with db.connect() as con:
                    if pid:
                        con.execute("UPDATE products SET name=? WHERE id=?", (name.strip(), pid))
                        target = pid
                    else:
                        target = con.execute("INSERT INTO products(unit_id,name) VALUES(?,?)",
                                             (unit["id"], name.strip())).lastrowid
                    write_tasks(con, target, rows)
                flash("Ürün kaydedildi.")
            except sqlite3.IntegrityError:
                st.error("Bu ürün adı zaten var.")
