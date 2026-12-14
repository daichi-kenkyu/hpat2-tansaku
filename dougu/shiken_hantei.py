# -*- coding: utf-8 -*-
"""続きの試し（腕 A′・腕 B′）の判定（版 0.7.2。その 3 の下書き 6 の決め 11・20）。人は数を比べない。この台本が決める。

決め 20 の読み（結果の前に封じた形）:
 (a) 比べる巡 ＝ 最初の探索の同じ種の島の巡（下書き 5 の 4-3 の数。初回の島・延長を含まない）。--mae で渡す。
 (b) 時間の前に自分で「終わり」になった島も、その島の「巡」で判定する（別の扱いをしない）。
 (c) エラー 0 ＝ 結果の「エラー」が空（件数 0）で、終わり方が「終わり」か「時間切れ」で始まる物。結果が無い・
     「採らない.txt」がある島は、通らない。ジョブが計算機の都合で落ちた時の投げ直し（同じ形で 1 回だけ）は、台本の外で
     統括が決める（この台本は、渡された島の結果だけを判定する。落ちた時の結果は使わない）。
 (d) 島ごとに、4 本とも当てる（和で判定しない）。
 (e) 腕が通る ＝ 4 本とも「エラー 0」かつ「巡 ≧ 比べる巡の半分」。
決め 11: (2) 通った腕が 2 つなら、続きの候補が入れ替えに使われた数（4 本の和）の多い方。同じなら腕 A′。(3) 1 つなら、その腕
（入れ替えに使われた数が 0 でも）。(4) どちらも通らなければ、続きは入れない。
使い方: python -X utf8 -B shiken_hantei.py --mae 1:21032,2:15257,3:15033,4:24047
          --ude A2 <島のフォルダ 4 つ> --ude B2 <島のフォルダ 4 つ>
標準出力は数だけ（腕ごとの島の通り・巡・入れ替えに使われた数と、選んだ腕）。時間の値は読まない・出さない。
"""
import argparse
import json
import os
import sys

UKERU = ("終わり", "時間切れ")
KITEI_NO_JUN = "A2"


def _mae(s):
    out = {}
    for x in s.split(","):
        a, b = x.split(":")
        out[int(a)] = int(b)
    return out


def shima_no_hantei(d, mae):
    p = os.path.join(d, "kekka.json")
    if os.path.exists(os.path.join(d, "採らない.txt")):
        return {"通る": False, "理由": "採らない印"}
    if not os.path.exists(p):
        return {"通る": False, "理由": "結果が無い"}
    with open(p, encoding="utf-8") as f:
        k = json.load(f)
    seed = k.get("元の種")
    jun = k.get("巡")
    err = k.get("エラー") or {}
    n_err = sum(int(v) for v in err.values()) if isinstance(err, dict) else 1
    ow = str(k.get("終わり方", ""))
    tz = int((k.get("新しい形で入れ替えた") or {}).get("続き", 0))
    out = {"種": seed, "巡": jun, "比べる巡": mae.get(seed), "エラー": n_err, "終わり方": ow.split(":")[0],
           "続きで入れ替えた": tz}
    if seed not in mae or type(jun) is not int:
        out.update({"通る": False, "理由": "種か巡が無い"})
    elif n_err != 0 or not ow.startswith(UKERU):
        out.update({"通る": False, "理由": "エラーか終わり方"})
    elif 2 * jun < mae[seed]:
        out.update({"通る": False, "理由": "巡が半分より下"})
    else:
        out.update({"通る": True})
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--mae", required=True)
    p.add_argument("--ude", nargs="+", action="append", required=True, help="腕の名前と、島のフォルダ 4 つ")
    a = p.parse_args(argv)
    mae = _mae(a.mae)
    ude = {}
    for g in a.ude:
        na, dirs = g[0], g[1:]
        if len(dirs) != 4:
            print("島のフォルダは 4 つ")
            return 2
        sh = [shima_no_hantei(d, mae) for d in dirs]
        seeds = sorted(x.get("種") for x in sh if x.get("種") is not None)
        ok = all(x["通る"] for x in sh) and seeds == sorted(mae)
        ude[na] = {"通る": ok, "続きで入れ替えた（和）": sum(x.get("続きで入れ替えた", 0) for x in sh), "島": sh}
    tooru = [na for na in ude if ude[na]["通る"]]
    if len(tooru) >= 2:
        best = max(ude[na]["続きで入れ替えた（和）"] for na in tooru)
        top = [na for na in tooru if ude[na]["続きで入れ替えた（和）"] == best]
        erabu = KITEI_NO_JUN if KITEI_NO_JUN in top else sorted(top)[0]
    elif len(tooru) == 1:
        erabu = tooru[0]
    else:
        erabu = None
    sys.stdout.write(json.dumps({"腕": ude, "選んだ腕": erabu, "続きを入れる": erabu is not None},
                                ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
