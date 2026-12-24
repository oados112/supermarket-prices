"""מצפין את נתוני הדף שעולה לאינטרנט, כך שהוא נפתח רק עם הסיסמה.
הסיסמה נקראת ממשתנה הסביבה SITE_PASSWORD (ב-GitHub: secret) או מהקובץ site_password.txt, שלא עולה ל-git."""
import base64
import gzip
import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = Path(__file__).resolve().parent
SALT = b"supermarket-prices/v1"  # קבוע, כדי שדפדפן שכבר נכנס יזכור גם אחרי עדכון מחירים
ROUNDS = 600_000


def password() -> str:
    f = HERE / "site_password.txt"
    pw = os.environ.get("SITE_PASSWORD") or (f.read_text(encoding="utf-8-sig") if f.exists() else "")
    if not pw.strip():
        raise SystemExit("חסרה סיסמה לאתר: site_password.txt או SITE_PASSWORD. הדף לאינטרנט לא נוצר")
    return pw.strip()


def lock(text: str) -> dict:
    key = hashlib.pbkdf2_hmac("sha256", password().encode("utf-8"), SALT, ROUNDS)
    iv = os.urandom(12)
    data = AESGCM(key).encrypt(iv, gzip.compress(text.encode("utf-8"), 9), None)
    b64 = lambda b: base64.b64encode(b).decode()
    return {"salt": b64(SALT), "rounds": ROUNDS, "iv": b64(iv), "data": b64(data)}
