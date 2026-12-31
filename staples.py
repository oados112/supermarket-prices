# -*- coding: utf-8 -*-
"""הרשימה הקבועה: מה שקונים בדרך כלל. מופיעה בסל באפור, ולחיצה מכניסה לסל.
לשינוי: מוסיפים או מוחקים שורה כאן. לכל שורה ברקוד, שם קצר ואייקון."""
import hashlib
import re
from collections import Counter, defaultdict
from statistics import median

import units

ITEMS = [
    ("7290004131074", "חלב 3% ליטר", "🥛"), ("7290004127329", "קוטג' 5%", "🧀"), ("7290000048185", "גבינה לבנה 5%", "🧀"),
    ("7290004122270", "גבינה צהובה פרוסה", "🧀"), ("7290116932033", "חמאה", "🧈"), ("7290004125455", "שמנת חמוצה", "🥛"),
    ("7290000057149", "יוגורט", "🥛"), ("5411188134985", "משקה שיבולת שועל נוטמילק", "🌾"),
    ("7290018500361", "לחם אחיד פרוס", "🍞"), ("7290018540329", "פיתות", "🫓"),
    ("7290006742278", "פסטרמה", "🥓"),
    ("7290100700396", "אורז", "🍚"), ("7290000060248", "פסטה", "🍝"), ("7290000144474", "שמן קנולה", "🫗"),
    ("7290016144031", "קמח", "🌾"), ("7290003643387", "סוכר", "🍬"), ("7290000523804", "מלח", "🧂"), ("7290015039338", "טונה", "🐟"),
    ("7290106577282", "טחינה", "🥣"), ("7290106573628", "חומוס", "🧆"), ("7290000072623", "קטשופ", "🍅"),
    ("7290018989333", "רסק עגבניות", "🥫"),
    ("7290110114855", "מים מינרליים", "💧"), ("7290110115364", "קולה שישייה", "🥤"), ("7290110115418", "קולה זירו שישייה", "🥤"), ("7290000072753", "קפה נמס", "☕"),
    ("7290112494351", "קורנפלקס", "🥣"), ("7290000066318", "במבה", "🥜"), ("7290000066196", "ביסלי", "🍿"), ("7296073450740", "חטיף פריכיות טבעי", "🍘"),
    ("7290006739445", "שניצל תירס", "🌽"), ("7290000104201", "אפונה קפואה", "🫛"),
    ("8001841625362", "נוזל כלים", "🧽"), ("8006530244091", "קפסולות כביסה", "🧺"), ("7290108350623", "מרכך כביסה", "🧺"),
    ("7290000294780", "אקונומיקה", "🧴"), ("7290000692210", "נוזל רצפות", "🧹"), ("7290000295404", "שקיות אשפה", "🗑️"),
    ("7290012823602", "נייר טואלט", "🧻"), ("7290000188355", "מגבות נייר", "🧻"),
    ("7290112492449", "שמפו", "🧴"), ("8718951689985", "משחת שיניים", "🪥"), ("7290107973038", "סבון ידיים", "🧼"),
    ("7290111344206", "מגבונים", "🧻"),
    ("7290004011284", "בסיס לקצפת צמחי", "🍦"), ("7296073724537", "מיץ לימון", "🍋"), ("7290116537351", "כריות נוגט", "🥣"),
    ("7296073754466", "כדורי דגני קקאו", "🥣"), ("5900020012814", "דגני נסקוויק", "🥣"), ("8410076600790", "חטיף נייטשר וואלי דבש", "🍫"),
    ("7290008409216", "שניצל דק דק", "🍗"), ("7290119373352", "פריכיות משולשות סלק", "🍘"), ("7290008775816", "ערגליות שוקו", "🍪"),
    ("7290018091531", "חטיפי פיצה", "🍕"), ("7290002766056", "עגבניות שרי תמר", "🍅"), ("7290000136523", "גאמפ ענבים", "🧃"),
    ("7290004125721", "שמנת בישול 15%", "🥛"), ("7290000074184", "פתי בר", "🍪"), ("6935325410118", "שום", "🧄"),
    ("7290019056409", "תפוזינה מנגו", "🧃"),
]
# מוצרים מהרשימה שהשם בקובץ מוביל אותם לקטגוריה לא נכונה
CATS = {"7290002766056": "produce", "7290000136523": "drinks", "7290018091531": "frozen", "7290008775816": "snacks", "7290116537351": "breakfast"}

IL = r"( ישראל)?"
# מוצרים שלכל רשת יש להם קוד משלה: בכל סניף נבחר הזול ביותר ששמו מתאים. (קוד, שם, אייקון, קטגוריה, שקיל, תבנית)
GENERIC = [
    ("9990000000011", "עגבניות", "🍅", "produce", 1, r"עגבני(ה|יה|יות|ות)" + IL),
    ("9990000000028", "מלפפונים", "🥒", "produce", 1, r"מלפפו(ן|נים)" + IL),
    ("9990000000035", "בצל יבש", "🧅", "produce", 1, r"בצל( יבש)?" + IL),
    ("9990000000042", "תפוחי אדמה", "🥔", "produce", 1, r"תפו(ח אדמה|\"?א)( לבן| אדום)?( ארוז| ב?תפזורת)?" + IL + r"\.?"),
    ("9990000000059", "גזר", "🥕", "produce", 1, r"גזר( ארוז| ב?תפזורת)?" + IL),
    ("9990000000066", "פלפל אדום", "🫑", "produce", 1, r"פלפל אדום( מובחר)?" + IL),
    ("9990000000073", "בננות", "🍌", "produce", 1, r"בננ(ה|ות)( מובחרת)?" + IL),
    ("9990000000080", "תפוחי עץ", "🍎", "produce", 1, r"תפוח (עץ )?(חרמון|מוזהב|זהוב|סמיט|גאלה|גלה)( ברשת)?( .*)?"),
    ("9990000000097", "לימונים", "🍋", "produce", 1, r"לימון( ברשת| ארוז ברשת)?" + IL),
    ("9990000000103", "בטטה", "🍠", "produce", 1, r"בטטה( מובחרת| ארוזה)?" + IL),
    ("9990000000110", "חזה עוף טרי", "🍗", "meat", 1, r"חזה (שלם )?עוף( שלם| ארוז| חצוי)*( טרי.*)?"),
    ("9990000000127", "ביצים L, 12 יח'", "🥚", "dairy", 0, r"ביצים 12 יח(ידות)?( ארוזות| גדול)?,? L.*"),
]


# במוצרים האלה התבנית מתארת מוצר אחד ממש, ולכן השורה הכללית מחליפה בחיפוש את שורות הרשתות
SAME = {"9990000000011", "9990000000028", "9990000000035", "9990000000066", "9990000000073", "9990000000097", "9990000000103"}


def _same_name(name: str) -> str:
    """שם אחיד להשוואה בין רשתות. רק הבדלי כתיב, לא הבדלי סוג (שרי, מגי, אורגני נשארים בשם)."""
    n = re.sub(r"עגבני(יה|יות|ות)", "עגבניה", name)
    n = re.sub(r'תפו"?א(?!\w)', "תפוח אדמה", n)
    n = re.sub(r"(?<!\w)(ישראל|מובחרת?|במשקל|שקיל|ב?תפזורת|ק\x22?ג)(?!\w)", " ", n)
    return " ".join(sorted(re.sub(r'[^\w"%]+', " ", n).split()))  # "עוף טרי שלם" ו"עוף שלם טרי" הם אותו מוצר


def _merge(data: dict, taken: set) -> tuple[list, dict]:
    """מאחד מוצרים עם אותו שם וקוד שונה בכל רשת. שני מוצרים שונים באותו סניף לא מתאחדים."""
    groups = defaultdict(list)
    for p in data["products"]:
        # ברקוד בינלאומי זהה בכל הרשתות ולא צריך איחוד
        if p[0] not in taken and (p[5] or not p[6]):
            groups[_same_name(p[1]), p[8], p[5]].append(p)
    rows, alias = [], {}
    for (name, cat, weighed), members in groups.items():
        if not name or all(p[1].endswith("…") for p in members):
            continue  # שם שנחתך בקובץ מתאחד רק אם יש רשת שאצלה זה השם המלא
        by_store = defaultdict(list)
        for p in members:
            for store, price in p[7].items():
                if not (store.startswith("ramilevy") and weighed and price == 5.0):
                    by_store[store].append((price, p[0]))
        # כמה קודים באותו סניף: בפירות וירקות הזול הוא הרגיל, ובשאר אי אפשר לדעת ולכן הסניף נשאר בנפרד
        best = {s: min(v) for s, v in by_store.items()
                if len({x for x, _ in v}) == 1 or (weighed and cat != "meat")}
        if not best:
            continue
        mid = median(x for x, _ in best.values())
        best = {s: v for s, v in best.items() if mid / 2.5 <= v[0] <= mid * 2.5}
        prices = [x for x, _ in best.values()]
        # פי 2 במחיר מחוץ לפירות וירקות: כנראה מוצר אחר עם אותו שם (טרי ומעושן, למשל)
        if cat not in ("produce", "other", "care") and max(prices) > 2 * min(prices):
            continue
        if len({s.split("_")[0] for s in best}) < 2 or len({c for _, c in best.values()}) < 2:
            continue
        code = "998" + str(int(hashlib.sha1(f"{name}|{cat}|{weighed}".encode()).hexdigest(), 16) % 10**10).zfill(10)
        chosen = {c for _, c in best.values()}
        first = next(p for p in members if p[0] in chosen)
        title = Counter(p[1].rstrip(".… ") for p in members if p[0] in chosen).most_common(1)[0][0]
        alias[code] = {s: c for s, (_, c) in best.items()}
        rows.append([code, title, "", first[3], first[4], weighed, 0, {s: x for s, (x, _) in best.items()}, cat,
                     first[9]])
    return rows, alias


BRANDS = {"אנגל", "ברמן", "דוידוביץ", "תנובה", "טרה", "שטראוס", "אסם", "סוגת", "שופרסל", "קרפור", "ויקטורי", "יוחננוף", "וילי",
          "סנו", "תלמה", "עלית", "יכין", "צבר", "אחלה", "נפלאות", "שטיבל", "מאסטר", "זוגלובק", "יטבתה", "גד", "מחלבות", "קנור", "מיה",
          "סנפרוסט", "ניקול", "פרימור", "פריגת", "נביעות", "טעמן", "אושר", "ליימן", "גורי", "מעולה", "מותג", "פרטי"}
UNIT = r'(?:גרם|גר|ג|קג|קילו|מל|ליטר|לי|ל|ק ג|מ ל)'


def _full_name(p: list) -> tuple[frozenset, frozenset]:
    """מילות השם בלי הגודל ובלי מילים שלא מבדילות בין מוצרים, ובנפרד המותג."""
    n = re.sub(r"(\d)(?=[^\d\s.,*%])|([^\d\s.,*])(?=\d)", lambda m: m[0] + " ", re.sub(r"[`'׳’\"״]", "", p[1]))
    n = re.sub(rf"(?<![\w*])\d+(?:\.\d+)?\s+{UNIT}(?!\w)", " ", n)
    n = re.sub(r"(?<!\w)(פיקוח|ישראל)(?!\w)", " ", n)
    size = f"{p[9][1]:g}"
    words = frozenset(w for w in re.sub(r"[^\w%*+]+", " ", n).split() if w != size)
    return words - BRANDS, words & BRANDS


def _merge_barcodes(data: dict, hide: dict) -> tuple[dict, dict]:
    """מאחד ברקודים שונים של אותו מוצר ארוז: אותו תיאור, אותו גודל ומחיר קרוב, גם באותו סניף.
    השורה נשארת עם הברקוד שנמכר בהכי הרבה סניפים. מחזיר (קוד לכל סניף, כל הברקודים של השורה)."""
    groups = defaultdict(list)
    for p in data["products"]:
        # שם שנחתך (…) לא נכנס: בדרך כלל הטעם או הריח הם מה שנחתך
        if p[6] and not p[5] and p[9] and p[8] != "other" and p[0] not in hide and "…" not in p[1]:
            words, brand = _full_name(p)
            if len(words) >= 2:
                groups[words, tuple(p[9]), p[8]].append((p, brand))
    alias, same = {}, {}
    for (words, _, _), members in groups.items():
        while len(members) > 1:
            members.sort(key=lambda m: (-len(m[0][7]), m[0][0]))
            (main, brand), rest, left = members[0], members[1:], []
            joined, mid = [main], median(main[7].values())
            for p, b in rest:
                brands = brand | b
                near = abs(median(p[7].values()) - mid) <= 0.15 * mid
                shared = set(p[7]) & set(main[7])
                near = near and all(abs(p[7][s] - main[7][s]) <= 0.1 * main[7][s] for s in shared)
                # אותו שם בדיוק, אותו יצרן, באותו סניף: כנראה שני טעמים שהרשת לא פירטה
                twins = any(set(p[7]) & set(q[7]) and p[0][:7] == q[0][:7] and p[1].split() == q[1].split() for q in joined)
                if near and not twins and (len(brands) < 2 or brand == b or {"לחם", "אחיד"} <= words):
                    joined.append(p)
                    brand = brands
                else:
                    left.append((p, b))
            if len(joined) > 1:
                code, by_store = main[0], {}
                for p in joined[1:]:
                    hide[p[0]] = code
                    for s, x in p[7].items():
                        if s not in main[7] or s in by_store and x < main[7][s]:
                            main[7][s], by_store[s] = x, p[0]
                alias[code], same[code] = by_store, [p[0] for p in joined]
            members = left
    return alias, same


def add(data: dict) -> None:
    """מוסיף ל-data את המוצרים הכלליים, את הרשימה הקבועה ואת הקוד האמיתי של כל מוצר כללי בכל סניף."""
    for p in data["products"]:
        p[8] = CATS.get(p[0], p[8])
    alias, rows = {}, []
    for code, name, _, cat, weighed, pattern in GENERIC:
        rx, best = re.compile(pattern), {}
        for p in data["products"]:
            if p[5] != weighed or p[8] not in (cat, "other") or not rx.fullmatch(p[1].rstrip("…").strip()):
                continue
            for store, price in p[7].items():
                if store.startswith("ramilevy") and weighed and price == 5.0:
                    continue  # ברמי לוי 5.00 הוא מחיר ברירת מחדל לקודים שלא בשימוש
                if store not in best or price < best[store][0]:
                    best[store] = (price, p[0])
        if best:
            alias[code] = {s: c for s, (_, c) in best.items()}
            rows.append([code, name + (' (לק"ג)' if weighed else ""), "הזול מסוגו בכל סניף", "1", 'ק"ג' if weighed else "יח'",
                         weighed, 0, {s: v for s, (v, _) in best.items()}, cat, ["g", 1000.0] if weighed else ["u", 12, "ביצה"]])
    merged, merged_alias = _merge(data, {c for g in SAME for c in alias.get(g, {}).values()})
    alias.update(merged_alias)
    # hide: קוד של רשת אחת -> השורה המאוחדת. קוד שהמחיר שלו באחד הסניפים שונה נשאר גם בשורה משלו
    by_code, hide = {p[0]: p for p in data["products"]}, {}
    for row in rows + merged:
        if row[0] in SAME or row[0] in merged_alias:
            for c in set(alias[row[0]].values()):
                if all(row[7].get(s) == x for s, x in by_code[c][7].items()):
                    hide[c] = row[0]
    codes, data["same"] = _merge_barcodes(data, hide)
    alias.update({c: a for c, a in codes.items() if a})
    data["hide"] = hide
    data["words"] = {g: " ".join(sorted({by_code[c][1] for c in alias[g].values()})) for g in SAME if g in alias}
    data["products"].extend(rows + merged)
    data["kinds"] = units.kinds([p for p in data["products"] if p[0] not in hide])
    known = {p[0] for p in data["products"]}
    data["alias"] = alias
    data["staples"] = [[c, n, i] for c, n, i in [*((g[0], g[1], g[2]) for g in GENERIC), *((hide.get(c, c), n, i) for c, n, i in ITEMS)]
                       if c in known]
