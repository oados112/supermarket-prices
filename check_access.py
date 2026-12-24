"""בודק אילו רשתות עונות מהמחשב שמריץ את הסקריפט. לא שומר כלום."""
import sys
from concurrent.futures import ThreadPoolExecutor

import fetch_prices as f

f.TIMEOUT = 20


def check(cfg):
    try:
        x = f.ENGINES[cfg["engine"]](cfg)
        name, url = x.latest("PriceFull", cfg["store_id"])
        n = len(f.parse_prices(f.parse_xml(x.download(url))))
        return f"OK    {cfg['key']}: {n} items ({name})"
    except Exception as e:  # noqa: BLE001
        return f"FAIL  {cfg['key']}: {type(e).__name__} {str(e)[:200]}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor(6) as pool:
        for line in pool.map(check, f.STORES):
            print(line, flush=True)
