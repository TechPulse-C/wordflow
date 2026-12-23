#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download the raw word books and ECDICT into source_data/.

Usage:
    python scripts/fetch_sources.py

Sources:
  - kajweb/dict (no license declared in the repository): https://github.com/kajweb/dict
  - ECDICT (MIT): https://github.com/skywind3000/ECDICT
Reference docs and license texts: docs/references/
"""
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source_data"
EX = SRC / "extracted"
SRC.mkdir(exist_ok=True)
EX.mkdir(exist_ok=True)

DICT_BASE = "https://raw.githubusercontent.com/kajweb/dict/master/book/"
ZIPS = [
    "1521164624473_IELTSluan_2.zip",
    "1521164625401_Level4luan_2.zip",
    "1521164630387_Level4luan_1.zip",
    "1521164633851_CET6_3.zip",
    "1521164635290_Level8_1.zip",
    "1521164635506_CET4_2.zip",
    "1521164637271_GRE_2.zip",
    "1521164640451_TOEFL_2.zip",
    "1521164643060_CET4_3.zip",
    "1521164647417_Level4_1.zip",
    "1521164649209_CET4_1.zip",
    "1521164650006_Level8luan_2.zip",
    "1521164653685_Level4_2.zip",
    "1521164654696_KaoYan_2.zip",
    "1521164657744_IELTS_2.zip",
    "1521164658897_KaoYan_3.zip",
    "1521164660466_CET6luan_1.zip",
    "1521164661106_KaoYanluan_1.zip",
    "1521164663794_Level8_2.zip",
    "1521164666922_IELTS_3.zip",
    "1521164667985_TOEFL_3.zip",
    "1521164668667_CET6_1.zip",
    "1521164669833_KaoYan_1.zip",
    "1521164677706_GRE_3.zip",
    "1523620217431_CET4luan_1.zip",
    "1524052539052_CET4luan_2.zip",
    "1524052554766_CET6_2.zip",
]
ECDICT_URL = "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv"


def download(url, dst):
    if dst.exists() and dst.stat().st_size > 0:
        print(f"  exists {dst.name}")
        return
    tmp = dst.with_suffix(dst.suffix + ".part")
    print(f"  download {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "wordflow-source-fetch"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
    tmp.replace(dst)


def main():
    print(f"Fetching word books into {SRC}")
    for name in ZIPS:
        zpath = SRC / name
        target_name = name.split("_", 1)[1][:-4] + ".json"
        target = EX / target_name
        if target.exists() and target.stat().st_size > 0:
            print(f"  exists {target_name}")
            continue
        download(DICT_BASE + name, zpath)
        with zipfile.ZipFile(zpath) as zf:
            entries = [e for e in zf.namelist() if e.lower().endswith(".json")]
            if not entries:
                raise RuntimeError(f"No JSON inside {name}")
            with zf.open(entries[0]) as src, open(target, "wb") as dst:
                dst.write(src.read())
        print(f"  extracted {target_name} ({target.stat().st_size / 1024:.0f} KB)")
    print("Fetching ECDICT...")
    download(ECDICT_URL, SRC / "ecdict.csv")
    print("Done. Now run: python scripts/build_data.py")


if __name__ == "__main__":
    sys.exit(main())