"""SQLite katmanı: tablolar, başlangıç verisi ve küçük yardımcı fonksiyonlar."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(os.environ.get("URETIM_DB", Path(__file__).parent / "uretim.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS units(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, fairness_days INTEGER NOT NULL DEFAULT 14);
CREATE TABLE IF NOT EXISTS staff(
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
  name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE(unit_id, name));
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
  name TEXT NOT NULL, UNIQUE(unit_id, name));
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
  name TEXT NOT NULL, difficulty INTEGER NOT NULL, min_count INTEGER NOT NULL,
  max_count INTEGER NOT NULL, is_filler INTEGER NOT NULL DEFAULT 0,
  optional INTEGER NOT NULL DEFAULT 0, sort_order INTEGER NOT NULL DEFAULT 0,
  UNIQUE(product_id, name));
CREATE TABLE IF NOT EXISTS shifts(
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
  day TEXT NOT NULL, shift_type TEXT NOT NULL,
  break1 TEXT, break2 TEXT, break3 TEXT, locked INTEGER NOT NULL DEFAULT 0,
  approved INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '',
  UNIQUE(unit_id, day, shift_type));
CREATE TABLE IF NOT EXISTS attendance(
  shift_id INTEGER NOT NULL REFERENCES shifts(id), staff_id INTEGER NOT NULL REFERENCES staff(id),
  present INTEGER NOT NULL, sick INTEGER NOT NULL, PRIMARY KEY(shift_id, staff_id));
CREATE TABLE IF NOT EXISTS shift_products(
  id INTEGER PRIMARY KEY, shift_id INTEGER NOT NULL REFERENCES shifts(id), seq INTEGER NOT NULL,
  product_id INTEGER NOT NULL REFERENCES products(id), target_kg REAL NOT NULL,
  options TEXT NOT NULL DEFAULT '{}', completed_at TEXT);
CREATE TABLE IF NOT EXISTS assignments(
  id INTEGER PRIMARY KEY, shift_product_id INTEGER NOT NULL REFERENCES shift_products(id),
  staff_id INTEGER NOT NULL REFERENCES staff(id), task_name TEXT NOT NULL,
  difficulty INTEGER NOT NULL, UNIQUE(shift_product_id, staff_id));
CREATE TABLE IF NOT EXISTS production(
  id INTEGER PRIMARY KEY, shift_product_id INTEGER NOT NULL REFERENCES shift_products(id),
  kg REAL NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS downtime(
  id INTEGER PRIMARY KEY, shift_id INTEGER NOT NULL REFERENCES shifts(id),
  minutes INTEGER NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL);
"""

# (ad, zorluk, en az kişi, en çok kişi, kalanlar mı, kapatılabilir mi)
DEFAULT_PRODUCTS = {
    "Bisküvili Çikolata": [
        ("Çikolata Taşıma", 3, 1, 1, 0, 1),
        ("Tünel", 3, 2, 2, 0, 0),
        ("Çikolata Kapatma", 2, 1, 1, 0, 0),
        ("Kap Yerleştirme", 1, 1, 1, 0, 0),
        ("Bisküvi Doldurma", 1, 0, 0, 1, 0),
    ],
    "Külahlı Bisküvili Çikolata": [
        ("Tünel", 3, 2, 2, 0, 0),
        ("Külah Temizleme", 2, 2, 3, 0, 0),
        ("Tabak Koyma", 1, 1, 1, 0, 0),
        ("Tabaklara Külah Dizme", 1, 0, 0, 1, 0),
    ],
}

SAMPLE_STAFF = ["Ayşe Yılmaz", "Mehmet Kaya", "Fatma Demir", "Ali Çelik", "Zeynep Şahin",
                "Mustafa Yıldız", "Emine Aydın", "Ahmet Öztürk", "Hatice Arslan",
                "Hüseyin Doğan", "Elif Kılıç", "İbrahim Aslan", "Merve Çetin"]


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:  # hata olursa geri alır, olmazsa kaydeder
            yield con
    finally:
        con.close()


def query(sql, params=()):
    with connect() as con:
        return [dict(r) for r in con.execute(sql, params)]


def one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    with connect() as con:
        return con.execute(sql, params).lastrowid


def init_db():
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT COUNT(*) FROM units").fetchone()[0]:
            return
        unit = con.execute("INSERT INTO units(name) VALUES('Ana Üretim Birimi')").lastrowid
        con.executemany("INSERT INTO staff(unit_id,name) VALUES(?,?)",
                        [(unit, n) for n in SAMPLE_STAFF])
        for product, tasks in DEFAULT_PRODUCTS.items():
            pid = con.execute("INSERT INTO products(unit_id,name) VALUES(?,?)",
                              (unit, product)).lastrowid
            con.executemany(
                "INSERT INTO tasks(product_id,name,difficulty,min_count,max_count,is_filler,"
                "optional,sort_order) VALUES(?,?,?,?,?,?,?,?)",
                [(pid, *t, i) for i, t in enumerate(tasks)])


def get_shift(unit_id, day, shift_type):
    execute("INSERT OR IGNORE INTO shifts(unit_id,day,shift_type) VALUES(?,?,?)",
            (unit_id, day, shift_type))
    return one("SELECT * FROM shifts WHERE unit_id=? AND day=? AND shift_type=?",
               (unit_id, day, shift_type))


def shift_products(shift_id):
    return query(
        "SELECT sp.*, p.name AS product, COALESCE((SELECT SUM(kg) FROM production "
        "WHERE shift_product_id=sp.id),0) AS produced FROM shift_products sp "
        "JOIN products p ON p.id=sp.product_id WHERE shift_id=? ORDER BY seq", (shift_id,))


def refresh_completion(sp_id):
    """Hedef dolduysa tamamlanma anını yaz, kayıt geri alınıp altına düşerse sil."""
    with connect() as con:
        row = con.execute(
            "SELECT target_kg, completed_at, COALESCE((SELECT SUM(kg) FROM production WHERE "
            "shift_product_id=sp.id),0) AS total FROM shift_products sp WHERE id=?",
            (sp_id,)).fetchone()
        done = row["total"] >= row["target_kg"] - 1e-6
        if done and not row["completed_at"]:
            con.execute("UPDATE shift_products SET completed_at=? WHERE id=?",
                        (datetime.now().isoformat(), sp_id))
        elif not done:
            con.execute("UPDATE shift_products SET completed_at=NULL WHERE id=?", (sp_id,))


def add_kg(sp_id, kg):
    execute("INSERT INTO production(shift_product_id,kg,created_at) VALUES(?,?,?)",
            (sp_id, kg, datetime.now().isoformat()))
    refresh_completion(sp_id)


def assignments(sp_id):
    return query("SELECT a.*, s.name FROM assignments a JOIN staff s ON s.id=a.staff_id "
                 "WHERE shift_product_id=? ORDER BY difficulty DESC, task_name, s.name", (sp_id,))
