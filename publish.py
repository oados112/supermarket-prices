"""מעלה ל-GitHub את הדף הנעול בסיסמה (ענף gh-pages) ואת קובצי הרשתות שחסומות מחוץ לישראל (ענף chain-files).
שימוש:  python publish.py page files
כל ענף מכיל רק את הגרסה האחרונה, כדי שהמאגר לא יתנפח."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = "oados112/supermarket-prices"
BLOCKED = ("carrefour", "carrefour_lod", "victory")  # לא עונות לשרתים של GitHub
BLOCKED_ONLINE = ("carrefour_online", "victory_online")


def push(branch: str, files: dict) -> None:
    token = os.environ.get("GH_TOKEN")
    url = f"https://x-access-token:{token}@github.com/{REPO}.git" if token else f"https://github.com/{REPO}.git"
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            r = subprocess.run(["git", "-c", "user.name=oados112",
                                "-c", "user.email=221186059+oados112@users.noreply.github.com",
                                "-c", "core.autocrlf=false", *args], cwd=tmp, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            if r.returncode:
                err = r.stderr.replace(token, "***") if token else r.stderr
                sys.exit(f"git {args[0]} נכשל: {err[-500:]}")
        git("init", "-q", "-b", branch)
        for name, src in files.items():
            shutil.copy(src, Path(tmp) / name)
        (Path(tmp) / ".nojekyll").touch()
        git("add", "-A")
        git("commit", "-q", "-m", "Update")
        git("push", "-q", "--force", url, branch)
    print(f"הועלה: {branch} ({len(files)} קבצים)")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    stores = {s["key"]: s for s in json.loads((HERE / "data/latest.json").read_text(encoding="utf-8"))["stores"]}
    if "page" in sys.argv:
        branches = [s for s in stores.values() if not s.get("online")]
        if sum(s["ok"] for s in branches) < len(branches) - 2:
            sys.exit("יותר משני סניפים נכשלו, הדף הקודם נשאר באוויר")
        if "const LOCKED = {" not in (HERE / "out/site/index.html").read_text(encoding="utf-8"):
            sys.exit("הדף לא נעול בסיסמה, ולכן לא הועלה")
        app = {f.name: f for f in (HERE / "site").iterdir()}  # אייקון ופתיחה בלי קליטה
        push("gh-pages", {**app, "index.html": HERE / "out/site/index.html", "last.json": HERE / "data/last.json"})
    if "files" in sys.argv:
        if not all(stores[k]["ok"] for k in BLOCKED):
            sys.exit("אחד הסניפים החסומים נכשל, הקבצים הקודמים נשארים")
        names = [f["name"] for k in BLOCKED + BLOCKED_ONLINE if stores[k]["ok"] for f in stores[k]["files"].values()]
        push("chain-files", {n: HERE / "raw" / n for n in names if (HERE / "raw" / n).exists()})


if __name__ == "__main__":
    main()
