# -*- coding: utf-8 -*-
"""封じる束の案の一覧（名前と SHA-256）を作る。控え（.bak）と __pycache__ は入れない。

使い方: python -X utf8 -B taba_no_ichiran.py <探索_v2_下書き の道> <その 3 の文書の道> <出す TSV の道>
"""
import hashlib
import os
import sys


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main(argv):
    root, bunsho, out = argv
    rows = [("文書", os.path.basename(bunsho), sha(bunsho))]
    for sub, shu in (("tansaku", "プログラム"), ("jobs", "試しと稽古の台本"), ("dougu", "数だけを読む台本")):
        for dp, dns, fns in os.walk(os.path.join(root, sub)):
            dns[:] = sorted(d for d in dns if d != "__pycache__")
            for fn in sorted(fns):
                if ".bak" in fn or fn.endswith(".pyc"):
                    continue
                p = os.path.join(dp, fn)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                s = shu
                if rel.startswith("tansaku/an/gyo_v2_") and rel.endswith("_an_2026-12-13.json"):
                    s = "決めた値の形の決め"
                elif rel == "tansaku/an/namae_v2_an_2026-12-10.json":
                    s = "名前の置き場"
                rows.append((s, rel, sha(p)))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("種類\t名前\tSHA-256\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    kazu = {}
    for r in rows:
        kazu[r[0]] = kazu.get(r[0], 0) + 1
    print("行", len(rows), kazu)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
