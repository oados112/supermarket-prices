# -*- coding: utf-8 -*-
"""
תמונות מוצרים מהמאגר הפתוח Open Food Facts (רישיון CC BY-SA), לפי ברקוד.
נשלחים רק ברקודים. התוצאות נשמרות ב-data/images.json, ובכל ריצה נבדקים רק מוצרים חדשים
(ומוצרים בלי תמונה נבדקים שוב אחרי 60 יום).

    python images.py        # השלמת תמונות לכל המוצרים שב-data/latest.json
"""
import datetime as dt
import json
import logging
import time
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

CACHE = Path(__file__).resolve().parent / "data" / "images.json"
API = "https://search.openfoodfacts.org/search"
PREFIX = "https://images.openfoodfacts.org/images/products/"
BATCH, PAUSE, RETRY_DAYS = 100, 1.0, 60
log = logging.getLogger("prices")


def load_cache() -> dict:
    """{ברקוד: [נתיב תמונה או "", תאריך בדיקה]}"""
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(cache: dict) -> None:
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    tmp.replace(CACHE)


def update(codes: list) -> dict:
    """משלים למטמון את הברקודים החסרים. תקלה ברשת לא מפילה את הריצה."""
    cache = load_cache()
    today = dt.date.today()
    old = (today - dt.timedelta(days=RETRY_DAYS)).isoformat()
    todo = [c for c in codes if c not in cache or (not cache[c][0] and cache[c][1] < old)]
    fails = 0
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        q = "code:(" + " OR ".join(c if len(c) <= 8 else c.zfill(13) for c in chunk) + ")"
        try:
            r = requests.get(API, params={"q": q, "fields": "code,image_front_small_url", "page_size": BATCH},
                             headers={"User-Agent": "PriceCompare/1.0"}, timeout=30)
            r.raise_for_status()
            hits = r.json()["hits"]
        except Exception as e:  # noqa: BLE001
            fails += 1
            log.warning("תמונות: %s", e)
            if fails >= 3:
                log.warning("תמונות: עוצרים, ההשלמה תימשך בריצה הבאה")
                break
            time.sleep(10)
            continue
        found = {h["code"].lstrip("0"): h.get("image_front_small_url") or "" for h in hits}
        for c in chunk:
            url = found.get(c, "")
            cache[c] = [url[len(PREFIX):] if url.startswith(PREFIX) else "", today.isoformat()]
        if i // BATCH % 20 == 0:
            save_cache(cache)
        time.sleep(PAUSE)
    save_cache(cache)
    return cache


def attach(data: dict, online: bool = True) -> None:
    """מוסיף ל-data את images: {ברקוד: נתיב}."""
    codes = [r[0] for r in data["products"] if r[6] and r[0].isdigit() and len(r[0]) >= 8]
    cache = update(codes) if online and requests else load_cache()
    data["images_base"] = PREFIX
    data["images"] = {c: cache[c][0] for c in codes if c in cache and cache[c][0]}
    log.info("תמונות: %d מתוך %d מוצרים", len(data["images"]), len(data["products"]))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    attach(json.loads((CACHE.parent / "latest.json").read_text(encoding="utf-8")))
