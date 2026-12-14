# -*- coding: utf-8 -*-
"""探索の版 0.7 の試しの結果を、数だけで読む（2026-12-10。探索のプログラムの役）。

何のためか: 試しのジョブが動いたか・19・20・17 が候補になり入れ替えに使われたか・行の上限に当たったか・前の版と同じ探索に
なったかを、統括の側が見てよい数だけで出す。シミュレーションの時間の値（曲線の目的の値・罰の値など）と、表の中身
（鍵・選択肢の名前）は、出さない。

使い方（不老の上で。結果のフォルダは開かずに、この台本だけが読む）:
  python3 -X utf8 -B shiken_yomu.py shima <島のフォルダの親>     … 島ごとの数
  python3 -X utf8 -B shiken_yomu.py hikaku <hikaku のフォルダ>    … 前の版と新しい版の照らし（同じか、だけ）
"""
import io
import json
import os
import sys

DASU = ("終わり方", "巡", "段", "採った表の行の数", "入れ替えた数", "確かめで戻した数", "候補の数", "模擬の本数",
        "全部の模擬の本数", "終えたひと回り", "鍵を回した候補の数", "でたらめの候補の数", "エラー", "探索の版",
        "新しい形の候補", "新しい形で入れ替えた", "採った表の新しい形")
TERASU = ("採った表の指紋", "巡", "模擬の本数", "入れ替えた数", "確かめで戻した数", "候補の数", "採った表の行の数", "段")


def _yomu(d):
    p = os.path.join(d, "kekka.json")
    if not os.path.exists(p):
        return None
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


def _shima(d):
    k = _yomu(d)
    if k is None:
        return {"結果": "無い"}
    out = {n: k.get(n) for n in DASU}
    g = k.get("形の決め", {}) or {}
    jogen = max(int(g.get("行の数の上限", 0)), int(g.get("出発点の行の数", 0)) + int(g.get("出発点に足してよい行の数", 0)))
    out["行の数の上限（全体）"] = jogen
    out["上限に当たった"] = k.get("採った表の行の数") == jogen
    out["出発点の行の数"] = g.get("出発点の行の数")
    out["切り替え"] = k.get("切り替え")
    return out


def main(argv):
    how, d = argv[0], argv[1]
    if how == "shima":
        res = {}
        for na in sorted(os.listdir(d)):
            p = os.path.join(d, na)
            if os.path.isdir(p):
                res[na] = _shima(p)
        sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
        return 0
    if how == "hikaku":
        res = {"組": {}}
        for s in ("1", "2"):
            a, b = _yomu(os.path.join(d, "mae_" + s)), _yomu(os.path.join(d, "atarashii_" + s))
            if a is None or b is None:
                res["組"][s] = {"結果": "無い"}
                continue
            res["組"][s] = {"同じ欄": [n for n in TERASU if a.get(n) == b.get(n)],
                           "違う欄": [n for n in TERASU if a.get(n) != b.get(n)],
                           "前の版の探索の版": a.get("探索の版"), "新しい版の探索の版": b.get("探索の版"),
                           "終わり方": [a.get("終わり方"), b.get("終わり方")], "巡": [a.get("巡"), b.get("巡")]}
        res["切り替えの試し"] = _shima(os.path.join(d, "kirikae_1"))
        sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
