# -*- coding: utf-8 -*-
"""
משיכה שבועית של קבצי שקיפות מחירים (PriceFull + PromoFull) לשבעה סניפים,
נרמול לפי ברקוד ויצירת קובץ JSON אחד + דף HTML עצמאי להשוואה.

הרצה:
    pip install requests
    python fetch_prices.py                 # מוריד מהאינטרנט (צריך IP ישראלי לקרפור)
    python fetch_prices.py --from-dir raw   # מפענח קבצים שכבר הורדו ידנית לתיקייה

פלט (ליד הסקריפט):
    data/latest.json      - הנתונים המנורמלים
    data/latest.json.gz   - אותו דבר דחוס
    out/prices.html       - דף עצמאי עם הנתונים בפנים (פותחים בדאבל-קליק)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import ftplib
import gzip
import hashlib
import io
import json
import logging
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import categories
import staples
import units
import images

try:
    import requests
except ImportError:  # requests נדרש רק להורדה, לא ל--from-dir
    requests = None

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
OUT_DIR = HERE / "out"
RAW_DIR = HERE / "raw"
TEMPLATE = HERE / "page_template.html"
APP_LINKS = ('<link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="icon-192.png">'
             '<link rel="apple-touch-icon" href="icon-180.png"><meta name="theme-color" content="#00a862">'
             '<meta name="apple-mobile-web-app-title" content="הכי זול">')

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PriceCompare/1.0"}
TIMEOUT = 60

# ---------------------------------------------------------------------------
# הגדרת הסניפים. store_id=None => זיהוי אוטומטי מקובץ Stores לפי store_match
# ---------------------------------------------------------------------------
STORES = [
    {
        "key": "shufersal",
        "name": "שופרסל שלי מזכרת בתיה",
        "engine": "shufersal",
        "chain_id": "7290027600007",
        "store_id": "262",
        "store_match": ["מזכרת"],
    },
    {
        "key": "universe",
        "name": "יוניברס בילו (קרית עקרון)",
        "engine": "shufersal",          # יוניברס שייכת לשופרסל ומפורסמת באותו אתר
        "chain_id": "7290027600007",
        "store_id": "283",
        "store_match": ["יוניברס", "עקרון"],
    },
    {
        "key": "yochananof",
        "name": "יוחננוף צומת בילו",
        "engine": "cerberus",
        "chain_id": "7290803800003",
        "user": "yohananof",            # משתמש ציבורי ללא סיסמה
        "store_id": "004",
        "store_match": ["בילו"],
    },
    {
        "key": "yochananof_ekron",
        "name": "יוחננוף קרית עקרון",
        "engine": "cerberus",
        "chain_id": "7290803800003",
        "user": "yohananof",
        "store_id": "007",              # "עקרון", המלך חסן השני 1
        "store_match": ["עקרון"],
    },
    {
        "key": "carrefour",
        "name": "קרפור מזכרת בתיה",
        "engine": "publishprice",
        "base_url": "https://prices.carrefour.co.il/",
        "chain_id": "7290055700007",
        "store_id": "449",
        "store_match": ["מזכרת"],
    },
    {
        "key": "carrefour_lod",
        "name": "קרפור גני אביב לוד",
        "engine": "publishprice",
        "base_url": "https://prices.carrefour.co.il/",
        "chain_id": "7290055700007",
        "store_id": "423",              # קרפור מרקט, ארבע עונות 14
        "store_match": ["גני אביב"],
    },
    {
        "key": "osherad",
        "name": "אושר עד לוד",
        "engine": "cerberus",
        "chain_id": "7290103152017",
        "user": "osherad",              # משתמש ציבורי ללא סיסמה
        "store_id": "020",              # בת שבע 1, מתחם טלרד
        "store_match": ["לוד"],
    },
    {
        "key": "keshet",
        "coupons": False,  # קופוני צ'יפר לא זמינים לנו, והמחיר שלהם רק מבלבל
        "name": "קשת טעמים גבעת ברנר",
        "engine": "cerberus",
        "chain_id": "7290785400000",
        "user": "Keshet",               # משתמש ציבורי ללא סיסמה
        "store_id": "017",              # "בילו", מרכז קניות נטו גבעת ברנר
        "store_match": ["ברנר"],
    },
    {
        "key": "ramilevy",
        "name": "רמי לוי רחובות",
        "engine": "cerberus",
        "chain_id": "7290058140886",
        "user": "RamiLevi",             # משתמש ציבורי ללא סיסמה
        "store_id": "041",              # מוטי קינד 1
        "store_match": ["רחובות"],
    },
    {
        "key": "victory",
        "name": "ויקטורי רחובות",
        "engine": "laib",
        "chain_id": "7290696200003",
        "store_id": "083",
        "store_match": ["רחובות"],
    },
    {
        "key": "yochananof_metro",
        "name": "יוחננוף מטרו כלבו שלום ת\"א",
        "engine": "cerberus",
        "chain_id": "7290803800003",
        "user": "yohananof",
        "store_id": "054",              # "ת"א - אחד העם" בקובץ הסניפים. 008 הוא "אחד העם 19", סניף אחר
        "store_match": ["ת\"א - אחד העם"],
    },
    # אתרי האונליין של הרשתות מפורסמים כסניפים לכל דבר. נשמרים מהם רק מוצרים שיש גם בסניף רגיל
    # רמי לוי לא מפרסמים קובץ מחירים לאתר שלהם (סניף 039)
    {"key": "shufersal_online", "name": "שופרסל אונליין", "engine": "shufersal", "chain_id": "7290027600007",
     "store_id": "413", "store_match": ["ONLINE"], "online": True},
    {"key": "carrefour_online", "name": "קרפור אונליין", "engine": "publishprice", "base_url": "https://prices.carrefour.co.il/",
     "chain_id": "7290055700007", "store_id": "471", "store_match": ["אונליין"], "online": True},
    {"key": "victory_online", "name": "ויקטורי אונליין", "engine": "laib", "chain_id": "7290696200003",
     "store_id": "097", "store_match": ["אינטרנט"], "online": True},
]

log = logging.getLogger("prices")


# ---------------------------------------------------------------------------
# עזרי קבצים: פריסת gz / zip / XML גולמי + קידוד UTF-8/UTF-16
# ---------------------------------------------------------------------------
def unpack_bytes(raw: bytes) -> bytes:
    """מחזיר XML גולמי מכל פורמט: gzip, zip (גם אם נקרא .gz), או XML רגיל."""
    if raw[:2] == b"\x1f\x8b":
        return unpack_bytes(gzip.decompress(raw))
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            name = zf.namelist()[0]
            return unpack_bytes(zf.read(name))
    return raw


def parse_xml(raw: bytes) -> ET.Element:
    data = unpack_bytes(raw)
    # טיפול בקידודים: BOM של UTF-16 / UTF-8, והצהרת encoding שלא תואמת
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    elif data[:3] == b"\xef\xbb\xbf":
        text = data[3:].decode("utf-8", errors="replace")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp1255", errors="replace")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)  # מסירים הצהרה כדי ש-ET לא יתבלבל
    return ET.fromstring(text.strip())


def lname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_map(el: ET.Element) -> dict:
    """מילון של ילדים ישירים (שם קטן -> טקסט). חסין לאותיות גדולות/קטנות."""
    out = {}
    for c in el:
        out[lname(c.tag)] = (c.text or "").strip()
    return out


def fnum(v, default=None):
    try:
        if v is None or v == "":
            return default
        return float(str(v).replace(",", ""))
    except ValueError:
        return default


def norm_code(code: str) -> str:
    code = (code or "").strip()
    return code.lstrip("0") or code


def file_ts(name: str) -> str:
    """חותמת זמן מתוך שם קובץ (YYYYMMDD[HHMM[SS]]) לצורך בחירת הקובץ העדכני."""
    m = re.findall(r"(20\d{6})[-_]?(\d{4,6})?", name)
    if not m:
        return ""
    d, t = m[-1]
    return d + (t or "").ljust(6, "0")


def store_in_name(name: str, chain_id: str, store_id: str) -> bool:
    """בדיקה אם קובץ שייך לסניף: <Type><chain>-<sub>-<store>-<date>..."""
    m = re.search(re.escape(chain_id) + r"-(\d+)-(\d+)-", name)
    if not m:
        return False
    return int(m.group(2)) == int(store_id)


# ---------------------------------------------------------------------------
# מנועי הורדה
# ---------------------------------------------------------------------------
class Fetcher:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.s = requests.Session()
        self.s.headers.update(UA)

    def get(self, url, **kw):
        for attempt in range(3):
            try:
                r = self.s.get(url, timeout=TIMEOUT, **kw)
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                if attempt == 2:
                    raise
                log.warning("retry %s (%s)", url, e)
                time.sleep(3 * (attempt + 1))

    def list_files(self, kind: str) -> list[tuple[str, str]]:
        """מחזיר [(שם, url)] לסוג: PriceFull / PromoFull / Stores"""
        raise NotImplementedError

    def download(self, url: str) -> bytes:
        return self.get(url).content

    def latest(self, kind: str, store_id: str | None):
        files = self.list_files(kind)
        if store_id is not None:
            files = [f for f in files if store_in_name(f[0], self.cfg["chain_id"], store_id)]
        files = [f for f in files if f[0].lower().startswith(kind.lower())]
        if not files:
            raise RuntimeError(f"{self.cfg['key']}: לא נמצא קובץ {kind} לסניף {store_id}")
        return max(files, key=lambda f: file_ts(f[0]))


class ShufersalFetcher(Fetcher):
    BASE = "https://prices.shufersal.co.il/"
    CAT = {"PriceFull": 2, "PromoFull": 4, "Stores": 5}

    def list_files(self, kind, store_id=None):
        sid = store_id or self.cfg.get("store_id") or ""
        url = f"{self.BASE}FileObject/UpdateCategory?catID={self.CAT[kind]}"
        if sid and kind != "Stores":
            url += f"&storeId={int(sid)}"
        html = self.get(url).text
        out = []
        for href in re.findall(r'href="(https://[^"]+?\.(?:gz|xml)[^"]*)"', html):
            href = href.replace("&amp;", "&")
            name = href.split("?")[0].rsplit("/", 1)[-1]
            out.append((name, href))
        return out


class CerberusFetcher(Fetcher):
    """url.publishedprices.co.il - כניסה עם משתמש ציבורי, ואם נכשל - FTP."""
    BASE = "https://url.publishedprices.co.il"
    FTP_HOST = "url.retail.publishedprices.co.il"

    def __init__(self, cfg):
        super().__init__(cfg)
        self._files = None
        self._mode = None

    def _token(self, html):
        m = re.search(r'name="csrftoken"\s+content="([^"]+)"', html) or \
            re.search(r'id="csrftoken"\s+value="([^"]+)"', html)
        return m.group(1) if m else ""

    def _web_list(self):
        r = self.get(self.BASE + "/login")
        tok = self._token(r.text)
        self.s.post(self.BASE + "/login/user", timeout=TIMEOUT, data={
            "r": "", "username": self.cfg["user"], "password": "",
            "Submit": "Sign in", "csrftoken": tok})
        tok = self._token(self.get(self.BASE + "/file").text) or tok
        r = self.s.post(self.BASE + "/file/json/dir", timeout=TIMEOUT, data={
            "sEcho": 1, "iColumns": 5, "iDisplayStart": 0, "iDisplayLength": 100000,
            "sSearch": "", "cd": "/", "csrftoken": tok})
        r.raise_for_status()
        rows = r.json().get("aaData", [])
        return [(row["name"], f"{self.BASE}/file/d/{row['name']}") for row in rows if row.get("name")]

    def _ftp_list(self):
        with ftplib.FTP(self.FTP_HOST, timeout=TIMEOUT) as ftp:
            ftp.login(self.cfg["user"], "")
            return [(n, "ftp://" + n) for n in ftp.nlst()]

    def list_files(self, kind, store_id=None):
        if self._files is None:
            try:
                self._files, self._mode = self._web_list(), "web"
                if not self._files:
                    raise RuntimeError("רשימה ריקה")
            except Exception as e:  # noqa: BLE001
                log.warning("cerberus web failed (%s), trying FTP", e)
                self._files, self._mode = self._ftp_list(), "ftp"
        return list(self._files)

    def download(self, url):
        if url.startswith("ftp://"):
            buf = io.BytesIO()
            with ftplib.FTP(self.FTP_HOST, timeout=TIMEOUT) as ftp:
                ftp.login(self.cfg["user"], "")
                ftp.retrbinary("RETR " + url[6:], buf.write)
            return buf.getvalue()
        return self.get(url).content


class PublishPriceFetcher(Fetcher):
    """אתר prices.<chain>.co.il (קרפור): רשימת הקבצים מוטמעת ב-JS בדף."""

    def list_files(self, kind, store_id=None):
        base = self.cfg["base_url"]
        html = self.get(base).text
        path_m = re.search(r"const\s+path\s*=\s*['\"]([^'\"]*)['\"]", html)
        files_m = re.search(r"const\s+files\s*=\s*(\[.*?\])\s*;?\s*\n", html, re.S)
        out = []
        if files_m:
            path = path_m.group(1).strip("./") if path_m else ""
            for f in json.loads(files_m.group(1)):
                name = f.get("name") or f.get("fileName") or ""
                url = urljoin(base, f"{path}/{name}" if path else name)
                out.append((name, url))
        else:  # גיבוי: קישורים רגילים בדף
            for href in re.findall(r'href="([^"]+\.(?:gz|xml|zip))"', html):
                out.append((href.rsplit("/", 1)[-1], urljoin(base, href)))
        return out


class LaibFetcher(Fetcher):
    """laibcatalog.co.il (ויקטורי): API שמחזיר רק את קבצי היום. הקבצים המלאים עולים בבוקר, בערך עד 09:00."""
    API = "https://laibcatalog.co.il/webapi"

    def list_files(self, kind, store_id=None):
        edi = self.cfg["chain_id"]
        rows = self.get(f"{self.API}/api/getfiles?edi={edi}").json()
        return [(r["fileName"], f"{self.API}/{edi}/{r['fileName']}") for r in rows if r.get("fileName")]


ENGINES = {"shufersal": ShufersalFetcher, "cerberus": CerberusFetcher,
           "publishprice": PublishPriceFetcher, "laib": LaibFetcher}


# ---------------------------------------------------------------------------
# פענוח
# ---------------------------------------------------------------------------
def parse_stores(root: ET.Element) -> list[dict]:
    out = []
    for el in root.iter():
        m = child_map(el)
        if "storeid" in m and ("storename" in m or "address" in m):
            out.append({"id": m["storeid"], "name": m.get("storename", ""),
                        "address": m.get("address", ""), "city": m.get("city", "")})
    return out


def resolve_store(stores: list[dict], words: list[str]) -> dict | None:
    for s in stores:
        blob = f"{s['name']} {s['address']} {s['city']}"
        if all(w in blob for w in words):
            return s
    return None


def item_size(m: dict) -> tuple | None:
    """גודל המוצר שהמחיר מתייחס אליו: ("g" או "ml", כמות). None אם לא ידוע או שנמכר ביחידות."""
    if (m.get("bisweighted") or m.get("bweighted") or "0") in ("1", "true"):
        return ("g", 1000.0)  # מוצר שקיל: המחיר הוא לק"ג
    q = fnum(m.get("quantity"), 0)
    # חלק מהרשתות כותבות "לא ידוע" ב-UnitQty, ואז היחידה נמצאת ב-UnitOfMeasure ("100 גרם", "ליטר 1")
    unit = next((u for u in (m.get("unitqty") or "", m.get("unitofmeasure") or "") if u and u != "לא ידוע"), "")
    unit = re.sub(r"[\d\s\"'״׳]", "", unit)
    if unit.startswith(("קילו", "קג")):
        size = ("g", q * 1000)
    elif unit.startswith("גר"):
        size = ("g", q)
    elif unit.startswith(("מיליל", "מל")):
        size = ("ml", q)
    elif unit.startswith("ליטר"):
        size = ("ml", q * 1000)
    else:
        size = None
    if size and 5 <= size[1] <= 30000:  # מחוץ לטווח = טעות בקובץ (למשל 370 "ליטר")
        return size
    return name_size(m.get("itemname") or m.get("itemnm") or "")


def name_size(name: str) -> tuple | None:
    """משקל או נפח שכתובים בשם. מארזים ("6*330") לא נספרים כי לא ברור מה הסך הכול."""
    if re.search(r"\d\s*[*xX]|[*xX]\s*\d", name):
        return None
    hit = re.search(r"(\d+(?:\.\d+)?)\s*(ק[\"״]?ג|קילו|גרם|גר|ג|מ[\"״]?ל|ליטר|ל)(?![א-ת])", name)
    if not hit:
        return None
    n, u = float(hit.group(1)), hit.group(2)
    size = ("g", n * 1000) if u[0] == "ק" else ("g", n) if u[0] == "ג" else ("ml", n) if u[0] == "מ" else ("ml", n * 1000)
    return size if 5 <= size[1] <= 30000 else None


def product_size(by_store: dict, name: str) -> list | None:
    """גודל אחד למוצר: [יחידה, כמות]. כשהרשתות חלוקות קובע הרוב (קול לכל רשת),
    והגודל שכתוב בשם המוצר שווה שני קולות."""
    votes = collections.Counter()
    for size in dict.fromkeys(v for v in by_store.values() if v[1]):  # סדר קבוע, כדי שתיקו יוכרע תמיד אותו דבר
        votes[size[1]] += 1
    if not votes:
        return None
    if len(votes) > 1 and name_size(name) in votes:
        votes[name_size(name)] += 2
    unit, amount = votes.most_common(1)[0][0]
    return [unit, round(amount, 1)]


# יוחננוף, קרפור ואושר עד מפרסמות שמות עד 20 תווים בלבד. 19 = התו ה-20 היה רווח
NAME_CUT = (19, 20)
# מה שבא אחרי שם המוצר בתיאור מבצע ואינו חלק ממנו: מחיר, הגבלות, שם הרשת
PROMO_NOISE = re.compile(r"\s*(?:[-–(]?\s*\d+(?:\.\d+)?\s*[)\"]?\s*ב\b|\bב\s*-?\s*\d|[-–(]\s*\d*\s*ב|[-–]?\s*קרפו|[-–]?\s*אחת שתיים|₪|ש\"?ח\b|\bשח\b|\bמוג|\bהגבל|\bעד \d|\bהנחה|\bמתנה|\b\d*\+\d|\(|\bבקני|\bבמחיר|\bרק ב|\*\*|\s-\s).*$")
NAME_END = re.compile(r"(?:\d\s*(?:גרם|גר|ג|מ[\"'״]?ל|מ ל|ליטר|ל|ק[\"'״]?ג|יח|יחידות|מטר|%)|במשקל|משקל|שקיל)['\".]?$")


def full_name(name: str, promo_descs: set) -> str:
    """משלים שם שנחתך בקובץ הרשת מתיאור מבצע שממשיך בדיוק אותו טקסט. אם אין - מסמן ב-…"""
    if len(name) not in NAME_CUT:
        return name
    best = ""
    for desc in sorted(promo_descs):
        i = desc.find(name)
        if i < 0 or (i and desc[i - 1].isalnum()):
            continue
        rest = PROMO_NOISE.sub("", desc[i + len(name):]).rstrip(" -–.,*")
        # מספר שנחתך ("קופסא 1" + "00") תקין, אבל המשך כמו "0*3" הוא תנאי מבצע
        if rest and not re.match(r"\d*\s*[*xX]", rest) and len(rest) > len(best):
            # גם תיאור המבצע נחתך (40 תווים)
            best = rest + ("…" if len(desc) >= 39 and desc.endswith(rest) and not NAME_END.search(rest) else "")
    if best:
        return name + best
    return name if NAME_END.search(name) else name + "…"


def parse_prices(root: ET.Element) -> dict:
    items = {}
    for el in root.iter():
        if lname(el.tag) not in ("item", "product"):
            continue
        m = child_map(el)
        code, price = m.get("itemcode"), fnum(m.get("itemprice"))
        if not code or price is None or price <= 0.05:  # אגורה = פריט טכני של הקופה, לא מוצר
            continue
        items[norm_code(code)] = {
            "n": re.sub(r"\s+", " ", m.get("itemname") or m.get("itemnm") or "").strip(),
            "m": (m.get("manufacturername") or "").strip(),
            "q": m.get("quantity") or "",
            "u": (m.get("unitqty") or m.get("unitofmeasure") or "").strip(),
            "w": 1 if (m.get("bisweighted") or m.get("bweighted") or "0").strip() in ("1", "true") else 0,
            "p": round(price, 2),
            "size": item_size(m),
            "it": 0 if m.get("itemtype", "1") == "0" else 1,   # 0 = קוד פנימי של הרשת
        }
    return items


def parse_date(d: str, t: str = "") -> str:
    d = (d or "").strip()[:10]
    return d if re.match(r"\d{4}-\d{2}-\d{2}", d) else ""


# מבצעים שמפורסמים כ"כלל הלקוחות" אבל תלויים באמצעי תשלום או בשיוך לקבוצה
CONDITIONAL_DESC = ("תו זהב", "סקטור")


def is_club(club: str) -> bool:
    """האם ClubID מציין מועדון. "0" או "0 - כלל הלקוחות" = מבצע לכולם."""
    return not re.match(r"^\s*(0\s*(-.*)?)?$", club or "", re.S)


def item_terms(m: dict) -> tuple:
    """תנאי המבצע של מוצר: (כמות, מחיר לכל הכמות, כמות מרבית, מחיר לק"ג במוצר שקיל)."""
    mq, dp = fnum(m.get("minqty")), fnum(m.get("discountedprice"))
    per_kg = None
    if (m.get("bisweighted") or "0") in ("1", "true"):
        per_kg = fnum(m.get("discountedpricepermida")) or (dp / mq if dp and mq and mq >= 0.05 else dp)
        per_kg = round(per_kg, 2) if per_kg else 0
    return (mq, dp, fnum(m.get("maxqty")) or None, per_kg)


def merge_promos(promos: list[dict]) -> list[dict]:
    """ויקטורי רושמת מבצע אחד כמה פעמים, פעם לכל מוצר. מאחדים רשומות זהות בכל דבר חוץ מהמוצרים."""
    out = {}
    for p in promos:
        k = tuple((f, str(v)) for f, v in p.items() if f != "terms")
        if k in out:
            for code, term in p["terms"].items():
                out[k]["terms"].setdefault(code, term)
        else:
            out[k] = p
    return list(out.values())


CHIPPER_ITEM = "7290117565179"


def parse_promos(root: ET.Element, today: str) -> list[dict]:
    promos = []
    for el in root.iter():
        if lname(el.tag) not in ("promotion", "sale"):
            continue
        m = child_map(el)
        pid = m.get("promotionid")
        if not pid:
            continue
        end = parse_date(m.get("promotionenddatetime") or m.get("promotionenddate", ""))
        if end and end < today:
            continue  # מבצע שפג תוקפו
        if re.search(r"פיצוי(?![א-ת])", m.get("promotiondescription", "")):
            continue  # קופון פיצוי אישי של הרשת, לא זמין לקונים
        if m.get("additionaliscoupon") == "1" and re.search(
                r"(?<![א-ת])ח[\"״]ע|ח\.ערכי|חד[ -]ערכי", m.get("promotiondescription", "")):
            continue  # קופון אישי חד-ערכי
        if "קופון אישי" in m.get("promotiondescription", ""):
            continue
        terms, groups, min_purchase = {}, 0, fnum(m.get("minpurchaseamount"), 0)
        for sub in el.iter():
            tag = lname(sub.tag)
            if tag == "group":
                groups += 1
                min_purchase = max(min_purchase, fnum(child_map(sub).get("minpurchaseamount"), 0))
            elif tag in ("promotionitem", "item"):
                sm = child_map(sub)
                if sm.get("itemcode"):
                    terms.setdefault(norm_code(sm["itemcode"]), item_terms(sm))
        # צ'יפר (קשת טעמים): קופון דיגיטלי שנסרק בקופה כפריט באגורה בקבוצה נפרדת. המחיר של המוצר עצמו רגיל
        chipper = CHIPPER_ITEM in terms or "ציפר" in m.get("promotiondescription", "")
        if chipper:
            terms = {c: t for c, t in terms.items() if t[1] is None or t[1] > 0.05}
            groups = 1
        promos.append({
            "id": pid,
            "d": re.sub(r"\s+", " ", m.get("promotiondescription", "")).strip(),
            "s": parse_date(m.get("promotionstartdatetime") or m.get("promotionstartdate", "")),
            "e": end,
            "mp": min_purchase,
            "c": 1 if (is_club(m.get("clubid", "")) or any(
                w in m.get("promotiondescription", "") for w in CONDITIONAL_DESC)) else 0,  # 1 = מועדון/כרטיס
            "k": 1 if (chipper or m.get("additionaliscoupon") == "1" or  # 1 = קופון (ויקטורי מציינת לפעמים רק בתיאור)
                       m.get("promotiondescription", "").strip().startswith("קופון")) else 0,
            "x": 1 if groups > 1 else 0,                             # 1 = מבצע משולב (קנה א' קבל ב')
            "r": (m.get("remarks") or "")[:200],
            "terms": terms,
        })
    return promos


# ---------------------------------------------------------------------------
# חישוב מחיר מבצע (קירוב) - זהה ללוגיקה בדף
# ---------------------------------------------------------------------------
def promo_rule(p: dict, terms, regular: float) -> dict | None:
    """
    מחזיר {"qty": N, "total": מחיר ל-N יחידות} או None אם לא ניתן לחשב.
    במוצר שקיל: {"qty": 1, "total": מחיר לק"ג, "min": משקל מינימלי}.
    DiscountedPrice הוא תמיד המחיר לכל הכמות MinQty ("2 ב-18" => 18), לא ליחידה.
    לא מחושבים: סכום קנייה מינימלי, מבצע משולב (כמה קבוצות), מתנה (מחיר 0).
    """
    if (p.get("mp") or 0) > 0 or p.get("x"):
        return None
    mq, dp, _xq, per_kg = terms
    if per_kg is not None:
        if per_kg <= 0 or per_kg >= regular - 0.001:
            return None
        return {"qty": 1, "total": per_kg, "min": mq or 0}
    mq = mq or 1
    if mq != int(mq) or not dp or dp <= 0 or dp >= regular * mq - 0.001:
        return None
    return {"qty": int(mq), "total": round(dp, 2)}


# ---------------------------------------------------------------------------
# ריצה
# ---------------------------------------------------------------------------
def fetch_store(cfg: dict, raw_dir: Path) -> dict:
    f = ENGINES[cfg["engine"]](cfg)
    store_id = cfg.get("store_id")
    store_info = {"id": store_id}
    try:
        name, url = f.latest("Stores", None)
        stores = parse_stores(parse_xml(f.download(url)))
        found = None
        if store_id is not None:
            found = next((s for s in stores if int(s["id"]) == int(store_id)), None)
        if found is None:
            found = resolve_store(stores, cfg["store_match"])
        if found:
            store_info = found
            store_id = found["id"]
    except Exception as e:  # noqa: BLE001
        log.warning("%s: Stores file problem: %s", cfg["key"], e)
    if store_id is None:
        raise RuntimeError(f"{cfg['key']}: לא הצלחתי לזהות מספר סניף")

    result = {"store": store_info, "files": {}}
    for kind in ("PriceFull", "PromoFull"):
        name, url = f.latest(kind, store_id)
        raw = f.download(url)
        (raw_dir / name).write_bytes(raw)
        result["files"][kind] = {"name": name, "ts": file_ts(name), "raw": raw}
        log.info("%s: %s (%d KB)", cfg["key"], name, len(raw) // 1024)
    return result


def load_from_dir(cfg: dict, src: Path) -> dict:
    """מצב offline: מחפש בתיקייה את הקבצים העדכניים של הסניף לפי שם."""
    result = {"store": {"id": cfg.get("store_id")}, "files": {}}
    for kind in ("PriceFull", "PromoFull"):
        cands = [p for p in src.iterdir() if p.name.lower().startswith(kind.lower())
                 and cfg["chain_id"] in p.name
                 and (cfg.get("store_id") is None or store_in_name(p.name, cfg["chain_id"], cfg["store_id"]))]
        if not cands:
            raise RuntimeError(f"{cfg['key']}: אין קובץ {kind} בתיקייה {src}")
        p = max(cands, key=lambda x: file_ts(x.name))
        result["files"][kind] = {"name": p.name, "ts": file_ts(p.name), "raw": p.read_bytes()}
        if result["store"]["id"] is None:
            m = re.search(re.escape(cfg["chain_id"]) + r"-\d+-(\d+)-", p.name)
            result["store"]["id"] = m.group(1) if m else None
    return result


def split_codes(items: dict, chain: str, owners: dict, real: dict, online: bool) -> dict:
    """קוד פנימי של רשת הוא לא ברקוד: 1501 הוא עגבנייה בקרפור ונקניק בקשת טעמים.
    מחזיר קוד בקובץ -> קוד בדף. מוצר אחר עם אותו קוד מקבל קוד משלו (997…), ו-real זוכר את המקורי."""
    out = {}
    for code, it in items.items():
        if len(code) >= 8 and not code.startswith("729000000"):
            continue
        words = [w[:4] for w in re.findall(r"[^\W\d]{2,}", it["n"].replace('תפו"א', "תפוח"))]
        seen = owners.setdefault(code, [])
        hit = next((k for ch, _, k in seen if ch == chain), None)
        if not hit and len(code) >= 8:  # קוד 729000000 משותף לפעמים באמת, ואז השם פותח באותה מילה
            hit = next((k for _, w, k in seen if w and words and (w[0] in words or words[0] in w)), None)
        if not hit:
            if online:  # באונליין נשמרים רק מוצרים שיש בסניפים
                out[code] = None
                continue
            hit = code if not seen else "997" + str(int(hashlib.sha1(f"{chain}:{code}".encode()).hexdigest(), 16) % 10**10).zfill(10)
        if (chain, hit) not in [(ch, k) for ch, _, k in seen]:
            seen.append((chain, words, hit))
        if hit != code:
            out[code] = hit
            real[hit] = code
    return out


def build(results: dict, today: str) -> dict:
    products, prices, promos_out, meta_stores = {}, {}, {}, []
    sizes, owners, real, raw = {}, {}, {}, {}
    for cfg in STORES:
        key = cfg["key"]
        res = results.get(key)
        entry = {"key": key, "name": cfg["name"], "ok": bool(res and "error" not in res)}
        if cfg.get("online"):
            entry["online"] = 1
        if not entry["ok"]:
            entry["error"] = (res or {}).get("error", "לא נמשך")
            meta_stores.append(entry)
            continue
        entry["store_id"] = res["store"].get("id")
        entry["store_name"] = res["store"].get("name", "")
        entry["files"] = {k: {"name": v["name"], "ts": v["ts"]} for k, v in res["files"].items()}
        items = parse_prices(parse_xml(res["files"]["PriceFull"]["raw"]))
        new = split_codes(items, cfg["chain_id"], owners, real, bool(cfg.get("online")))
        items = {new.get(c, c): it if c not in new else {**it, "it": 0} for c, it in items.items() if new.get(c, c)}
        if cfg.get("online"):
            items = {c: it for c, it in items.items() if c in products}
        promos = merge_promos(parse_promos(parse_xml(res["files"]["PromoFull"]["raw"]), today))
        meta_stores.append(entry)
        for code, it in items.items():
            pr = products.setdefault(code, {"n": it["n"], "m": it["m"], "q": it["q"], "u": it["u"],
                                            "w": it["w"], "it": it["it"]})
            if len(it["n"]) > len(pr["n"]):
                pr["n"] = it["n"]
            if not pr["m"] and it["m"]:
                pr["m"] = it["m"]
            prices.setdefault(code, {})[key] = it["p"]
            raw.setdefault(code, []).append((it["n"], it["q"], it["u"]))
            sizes.setdefault(code, {})[key] = (cfg["chain_id"], it["size"])
        # רק פריטים שיש להם מחיר בסניף
        clean = []
        for p in promos:
            terms = {c: t for c, t in ((new.get(c, c), t) for c, t in p.pop("terms").items()) if c in items}
            if not terms:
                continue
            p["i"] = list(terms)
            p["n"] = len(terms)
            # t = תנאים שונים במבצע, ti = איזה תנאי שייך לכל פריט (רק כשיש יותר מאחד)
            p["t"] = list(dict.fromkeys(terms.values()))
            if len(p["t"]) > 1:
                pos = {t: n for n, t in enumerate(p["t"])}
                p["ti"] = [pos[t] for t in terms.values()]
            rule = promo_rule(p, p["t"][0], items[p["i"][0]]["p"]) if p["n"] == 1 else None
            if rule:
                p["rule"] = rule
            clean.append(p)
        promos_out[key] = clean
        entry["items"], entry["promos"], entry["promos_in_file"] = len(items), len(clean), len(promos)
        log.info("%s: %d מבצעים מתוך %d בקובץ", key, len(clean), len(promos))
        if len(clean) < len(promos) / 2:
            log.warning("%s: רוב המבצעים סוננו, ייתכן שמבנה הקובץ השתנה", key)
    descs = {}
    for plist in promos_out.values():
        for p in plist:
            for c in p["i"]:
                descs.setdefault(c, set()).add(re.sub(r"\s+", " ", re.sub(r"\sציפר.*", "", p["d"])).strip())
    # רק אחרי השמות: תיאור הקופון עוזר להשלים שם מוצר שנחתך
    for cfg in STORES:
        if not cfg.get("coupons", True) and cfg["key"] in promos_out:
            kept = [p for p in promos_out[cfg["key"]] if not p["k"]]
            promos_out[cfg["key"]] = kept
            next(m for m in meta_stores if m["key"] == cfg["key"])["promos"] = len(kept)
    for c, v in products.items():
        v["n"] = full_name(v["n"], descs.get(c, set()))
    cats = {c: categories.category(v["n"].replace("קנה סוכר", "קנה")) for c, v in products.items()}
    for plist in promos_out.values():
        for p in plist:
            p["cat"] = categories.promo_category(p["d"], [cats[c] for c in p["i"]])
    # מבנה קומפקטי: products כמערך כדי לחסוך מקום
    codes = sorted(products)

    def size_of(c: str) -> list | None:
        counted = None if products[c]["w"] else units.count_size(raw[c] + [(products[c]["n"], "", "")])
        return product_size(sizes[c], products[c]["n"]) if counted is None else counted or None
    prod_rows = [[c, products[c]["n"], products[c]["m"], products[c]["q"], products[c]["u"],
                  products[c]["w"], products[c]["it"], prices[c], cats[c], size_of(c)] for c in codes]
    return {
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "today": today,
        "stores": meta_stores,
        "product_fields": ["code", "name", "manufacturer", "qty", "unit", "weighted", "global_barcode", "prices", "category", "size"],
        "categories": categories.NAMES,
        "products": prod_rows,
        "real": real,
        "promos": promos_out,
    }


LAST_URL = "https://oados112.github.io/supermarket-prices/last.json"


def remember_last(data: dict) -> None:
    """שומר לכל סניף מתי הצליח לאחרונה. הרשימה הקודמת נקראת מהאתר, כי בריצה ב-GitHub אין היסטוריה."""
    last = {}
    try:
        r = requests.get(LAST_URL, timeout=15)
        last = r.json() if r.ok else {}
    except (requests.RequestException, ValueError):
        log.warning("רשימת העדכונים הקודמת לא נקראה")
    for s in data["stores"]:
        if s["ok"]:
            last[s["key"]] = s["files"]["PriceFull"]["ts"]
        elif last.get(s["key"]):
            s["last"] = last[s["key"]]
    (DATA_DIR / "last.json").write_text(json.dumps(last), encoding="utf-8")


def write_outputs(data: dict, public: bool = False) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    OUT_DIR.mkdir(exist_ok=True)
    remember_last(data)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (DATA_DIR / "latest.json").write_text(js, encoding="utf-8")
    with gzip.open(DATA_DIR / "latest.json.gz", "wt", encoding="utf-8") as g:
        g.write(js)
    if TEMPLATE.exists():
        html = TEMPLATE.read_text(encoding="utf-8")
        safe = js.replace("</", "<\\/")
        html = html.replace("/*__EMBED_DATA__*/null", safe, 1)
        (OUT_DIR / "prices.html").write_text(html, encoding="utf-8")
        if public:  # הגרסה לאינטרנט: אותו דף, מוצפן בסיסמה
            from lock import lock
            site = OUT_DIR / "site"
            site.mkdir(parents=True, exist_ok=True)
            locked = json.dumps(lock(json.dumps({**data, "public": 1}, ensure_ascii=False, separators=(",", ":"))))
            page = TEMPLATE.read_text(encoding="utf-8").replace("/*__LOCKED_DATA__*/null", locked, 1)
            page = page.replace("<!--__APP_LINKS__-->", APP_LINKS, 1)
            (site / "index.html").write_text(page, encoding="utf-8")
    log.info("נכתב: %s (%d KB)", DATA_DIR / "latest.json", len(js.encode()) // 1024)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="משיכת מחירים ומבצעים לשבעה סניפים")
    ap.add_argument("--from-dir", type=Path, help="לפענח קבצים מתיקייה במקום להוריד")
    ap.add_argument("--only", nargs="*", help="רק חלק מהסניפים (shufersal universe yochananof yochananof_ekron carrefour carrefour_lod osherad)")
    ap.add_argument("--saved-dir", type=Path, help="תיקייה עם קבצים שהורדו קודם, לסניפים שב---saved")
    ap.add_argument("--saved", nargs="*", default=[], help="סניפים שנקראים מ---saved-dir ולא מהרשת (חסומים מחוץ לישראל)")
    ap.add_argument("--public", action="store_true", help="ליצור גם out/site/index.html לאינטרנט, נעול בסיסמה")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    today = dt.date.today().isoformat()
    RAW_DIR.mkdir(exist_ok=True)
    results = {}
    for cfg in STORES:
        if a.only and cfg["key"] not in a.only:
            continue
        try:
            if cfg["key"] in a.saved:
                results[cfg["key"]] = load_from_dir(cfg, a.saved_dir)
            elif a.from_dir:
                results[cfg["key"]] = load_from_dir(cfg, a.from_dir)
            else:
                if requests is None:
                    raise RuntimeError("חסר requests: pip install requests")
                results[cfg["key"]] = fetch_store(cfg, RAW_DIR)
        except Exception as e:  # noqa: BLE001 - סניף אחד שנכשל לא מפיל את השאר
            log.error("%s נכשל: %s", cfg["key"], e)
            results[cfg["key"]] = {"error": str(e)[:300]}
    data = build(results, today)
    staples.add(data)
    data["ksp"] = json.loads((DATA_DIR / "ksp.json").read_text(encoding="utf-8"))
    images.attach(data, online=not a.from_dir)
    write_outputs(data, a.public)
    ok = [s["key"] for s in data["stores"] if s["ok"]]
    bad = [s["key"] for s in data["stores"] if not s["ok"]]
    print(f"הצליחו: {', '.join(ok) or '-'} | נכשלו: {', '.join(bad) or '-'} | מוצרים: {len(data['products'])}")
    # ניקוי קבצים גולמיים ישנים (מעל 14 יום)
    cutoff = time.time() - 14 * 86400
    for p in RAW_DIR.glob("*"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
