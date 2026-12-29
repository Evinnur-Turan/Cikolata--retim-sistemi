"""İş kuralları: adalet rotasyonu, görev dağıtımı, mola saatleri, devir ve paylaşım metinleri."""
from datetime import date, datetime, timedelta

SHIFTS = {
    "08-16": {"label": "08:00 - 16:00", "start": 8, "end": 16,
              "breaks": [("Çay", 15), ("Yemek", 30), ("Çay", 15)],
              "defaults": ["10:00", "12:00", "14:15"]},
    "16-00": {"label": "16:00 - 00:00 (4-12)", "start": 16, "end": 24,
              "breaks": [("Yemek", 30), ("Çay", 15), ("Çay", 15)],
              "defaults": ["18:30", "20:30", "22:15"]},
}


# ---------- Adalet puanı ve dağıtım ----------
def compute_scores(history, staff_ids):
    """history: [{staff_id, difficulty, day, shift_type}]
    Puan = görev başına ortalama zorluk (izinli olan, az gelmiş diye ağır işe itilmez).
    Geçmişi olmayan kişi ekip ortalamasıyla başlar."""
    data = {}
    for h in history:
        d = data.setdefault(h["staff_id"], {"total": 0, "count": 0, "last_heavy": ""})
        d["total"] += h["difficulty"]
        d["count"] += 1
        if h["difficulty"] > 1:
            d["last_heavy"] = max(d["last_heavy"], f'{h["day"]} {h["shift_type"]}')
    averages = [d["total"] / d["count"] for d in data.values()]
    team = sum(averages) / len(averages) if averages else 0.0
    result = {}
    for sid in staff_ids:
        d = data.get(sid)
        result[sid] = {"avg": d["total"] / d["count"] if d else team,
                       "total": d["total"] if d else 0,
                       "count": d["count"] if d else 0,
                       "last_heavy": d["last_heavy"] if d else ""}
    return result


def task_count(task, options):
    """Şefin o günkü seçimine göre görevdeki kişi sayısı."""
    chosen = options.get(task["name"])
    if chosen is None:
        return task["min_count"]
    low = 0 if task["optional"] else task["min_count"]
    return max(low, min(int(chosen), task["max_count"]))


def distribute(tasks, options, people, scores):
    """people: [{id, name, sick}]. (atamalar, uyarılar) döndürür.
    Ağır işler en düşük puanlıya gider; rahatsız personel yalnızca 1 puanlık iş alır."""
    def rank(p):
        s = scores[p["id"]]
        return (s["avg"], s["last_heavy"], s["total"], p["id"])

    pool = sorted(people, key=rank)
    result, warnings = [], []

    def give(person, task):
        pool.remove(person)
        result.append({"staff_id": person["id"], "name": person["name"],
                       "task_name": task["name"], "difficulty": task["difficulty"]})

    fixed = sorted((t for t in tasks if not t["is_filler"]),
                   key=lambda t: (-t["difficulty"], t["sort_order"]))
    for task in fixed:
        need = task_count(task, options)
        for i in range(need):
            if task["difficulty"] > 1:
                person = next((p for p in pool if not p["sick"]), None)
            else:  # hafif sabit istasyonda öncelik rahatsız personelde
                person = next((p for p in pool if p["sick"]), pool[-1] if pool else None)
            if person is None:
                warnings.append(f'{task["name"]}: {need - i} kişi eksik.')
                break
            give(person, task)

    filler = next((t for t in tasks if t["is_filler"]), None)
    if filler:
        for person in list(pool):
            give(person, filler)
    return result, warnings


def swap_problem(a, b, sick_ids):
    """İki atama takas edilemiyorsa nedenini döndürür."""
    for person, new in ((a, b), (b, a)):
        if person["staff_id"] in sick_ids and new["difficulty"] > 1:
            return f'{person["name"]} rahatsız olduğu için "{new["task_name"]}" görevine verilemez.'
    return None


# ---------- Mola ----------
def parse_time(day, text):
    d = date.fromisoformat(day) if isinstance(day, str) else day
    hour, minute = map(int, text.split(":"))
    return datetime(d.year, d.month, d.day) + timedelta(hours=hour, minutes=minute)


def break_windows(shift_type, day, times):
    """[(sıra, tür, dakika, başlangıç, bitiş)]"""
    result = []
    for i, ((kind, minutes), text) in enumerate(zip(SHIFTS[shift_type]["breaks"], times), 1):
        start = parse_time(day, text)
        result.append((i, kind, minutes, start, start + timedelta(minutes=minutes)))
    return result


def validate_breaks(shift_type, day, times):
    conf = SHIFTS[shift_type]
    base = parse_time(day, "00:00")
    first, last = base + timedelta(hours=conf["start"]), base + timedelta(hours=conf["end"])
    errors, previous_end = [], first
    for i, _, _, start, end in break_windows(shift_type, day, times):
        if start < first or end > last:
            errors.append(f"{i}. mola vardiya saatleri ({conf['label']}) dışında.")
        elif start < previous_end:
            errors.append(f"{i}. mola bir önceki moladan sonra başlamalı.")
        previous_end = end
    return errors


def break_announcements(shift, max_age_after=120):
    """Kilitli plan için sesli anons listesi (saniye cinsinden zaman damgası)."""
    if not shift["locked"]:
        return []
    events = []
    times = [shift["break1"], shift["break2"], shift["break3"]]
    for i, kind, minutes, start, end in break_windows(shift["shift_type"], shift["day"], times):
        name = "çay" if kind == "Çay" else "yemek"
        events.append({"id": f'b{shift["id"]}-{i}-s-{start:%H%M}', "at": start.timestamp(),
                       "ttl": max_age_after,
                       "text": f"Dikkat, {minutes} dakikalık {name} molası başlamıştır"})
        events.append({"id": f'b{shift["id"]}-{i}-e-{end:%H%M}', "at": end.timestamp(),
                       "ttl": max_age_after,
                       "text": "Mola süresi dolmuştur, üretim hattına geçebilirsiniz"})
    return events


def target_announcements(products):
    events = []
    for sp in products:
        if sp["completed_at"]:
            events.append({"id": f'k{sp["id"]}-{sp["completed_at"]}',
                           "at": datetime.fromisoformat(sp["completed_at"]).timestamp(),
                           "ttl": 600,
                           "text": "Hedef kilo tamamlandı, sıradaki ürüne geçebilirsiniz"})
    return events


# ---------- Metinler ----------
def kg(value):
    text = f"{value:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return text.removesuffix(",0") + " kg"


def break_lines(shift):
    if not shift["locked"]:
        return ["Mola planı henüz kilitlenmedi."]
    times = [shift["break1"], shift["break2"], shift["break3"]]
    return [f'{"🍽️" if kind == "Yemek" else "☕"} {i}. Mola: {start:%H:%M}-{end:%H:%M} '
            f'({minutes} dk {kind})'
            for i, kind, minutes, start, end in break_windows(shift["shift_type"], shift["day"], times)]


def whatsapp_text(unit_name, shift, blocks):
    """blocks: [(shift_product, atamalar)]"""
    day = date.fromisoformat(shift["day"])
    lines = [f"🍫 *{unit_name}*", f"📅 {day:%d.%m.%Y} | 🕗 {SHIFTS[shift['shift_type']]['label']}"]
    for sp, rows in blocks:
        lines += ["", f"📦 *{sp['seq']}. {sp['product']}* — 🎯 {kg(sp['target_kg'])}"]
        grouped = {}
        for r in rows:
            grouped.setdefault((r["difficulty"], r["task_name"]), []).append(r["name"])
        for (difficulty, task), names in sorted(grouped.items(), key=lambda x: -x[0][0]):
            icon = {3: "🔴", 2: "🟠"}.get(difficulty, "🟢")
            lines.append(f"{icon} {task}: {', '.join(names)}")
    lines += ["", "⏰ *Mola Saatleri*", *break_lines(shift), "", "Kolay gelsin! 💪"]
    return "\n".join(lines)
