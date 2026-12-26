"""SQLite kayıtları. Sadece kullanıcı "Save" deyince yazılır."""
import json
import os
import re
import sqlite3
from contextlib import closing
from decimal import Decimal, InvalidOperation

DB_YOLU = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "kayitlar.db"))
METIN = ["date", "currency", "from", "to", "account", "note", "raw", "by"]


def baglan():
    c = sqlite3.connect(DB_YOLU)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS records (
        id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE,
        data TEXT NOT NULL, saved_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return c


def temizle(r):
    """Geçerli kayıt için (anahtar, veri), eksik ya da hatalıysa None."""
    if not isinstance(r, dict):
        return None
    v = {a: str(r.get(a) or "").strip() for a in METIN}
    v["currency"] = v["currency"].upper()
    tarih = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2}|\d{4}))?", v["date"])
    try:
        tutar = Decimal(str(r.get("amount")).replace(",", ""))
    except InvalidOperation:
        return None
    if not (tarih and 1 <= int(tarih[1]) <= 31 and 1 <= int(tarih[2]) <= 12):
        return None
    if not (tutar.is_finite() and tutar > 0 and v["currency"] and v["from"] and v["to"]):
        return None
    v["amount"] = format(tutar.normalize(), "f")
    extra = r.get("extra") if isinstance(r.get("extra"), dict) else {}
    v["extra"] = {str(k): str(x) for k, x in extra.items()}
    # Aynı tarih, gönderen, alıcı, tutar ve para birimi = aynı kayıt
    anahtar = json.dumps([int(tarih[1]), int(tarih[2]), int(tarih[3] or 0) % 100, v["amount"],
                          v["currency"], v["from"].lower(), v["to"].lower()], ensure_ascii=False)
    return anahtar, v


def listele():
    with closing(baglan()) as c:
        return [{**json.loads(s["data"]), "id": s["id"]} for s in c.execute("SELECT id, data FROM records ORDER BY id")]


def kaydet(kayitlar):
    sonuc = []
    with closing(baglan()) as c, c:
        for r in kayitlar:
            temiz = temizle(r)
            if not temiz:
                sonuc.append({"status": "invalid"})
                continue
            anahtar, veri = temiz
            data = json.dumps(veri, ensure_ascii=False)
            no = r.get("id") if isinstance(r.get("id"), int) else None
            try:
                if no and c.execute("UPDATE records SET key=?, data=? WHERE id=?", (anahtar, data, no)).rowcount:
                    sonuc.append({"status": "saved", "id": no, "record": veri})
                else:
                    no = c.execute("INSERT INTO records (key, data) VALUES (?, ?)", (anahtar, data)).lastrowid
                    sonuc.append({"status": "saved", "id": no, "record": veri})
            except sqlite3.IntegrityError:
                sonuc.append({"status": "duplicate"})
    return sonuc


def sil(numaralar):
    with closing(baglan()) as c, c:
        c.executemany("DELETE FROM records WHERE id=?", [(n,) for n in numaralar])
