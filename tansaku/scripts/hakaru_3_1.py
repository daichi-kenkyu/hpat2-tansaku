# -*- coding: utf-8 -*-
"""測り 3-1: 通しの模擬の速さ（1 コア）と、プロセスを増やしたときの伸び。作り物のモデルと、作り物の値で測る。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_3_1.py [--hayai]
結果は、標準出力（数だけ）と、kekka/3-1_<日付>_<時刻>_py<版>.json。時間は、この計算機の値（作り物のモデルは軽いので、
本物のモデルの速さではない）。計算機が空いている時に走らせる。
"""
import io
import json
import os
import sys
import time

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, heiretsu, hyoka, jikkosha, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                               # noqa: E402
from tansaku.tests import kyotsu                          # noqa: E402

SEED = 20261202
MODELS = (("作り物の例（3 区間）", "api.example_toy:ToyModel"),
          ("4 周つないだ物（12 区間）", "tansaku.tsukurimono.shukai:ShukaiModel"))


def best(fn, rep):
    ts = []
    for _ in range(rep):
        t0 = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t0)
    return min(ts)


def one_core(A, T, jk, hayai):
    out = []
    tables = (("既定だけ（空の表）", ()), ("通しを終えられる表", T.THROUGH_ROWS), ("もう 1 つの例", T.VARIANT_ROWS))
    for label, spec in MODELS:
        model = yakusoku.moderu(spec)
        n = (120 if hayai else 400) if model.n_sections() == 3 else (40 if hayai else 120)
        for tname, rows in tables:
            h = Hyo(rows, A)
            t_raw = best(lambda: [A.run_through(model, h.policy, SEED, i) for i in range(n)], 3)
            plain = hyoka.Hyoka(model, jk, tsukaimawashi=False)
            t_plain = best(lambda: plain.hyoka(h, SEED, range(n)), 3)

            def cold():
                ev = hyoka.Hyoka(model, jk)
                ev.hyoka(h, SEED, range(n))
                return ev
            t_cold = best(cold, 3)
            ev = cold()
            t_warm = best(lambda: ev.hyoka(h, SEED, range(n)), 3)
            ev0 = hyoka.Hyoka(model, jk, tashikame=0)        # 使い回しの確かめ（既定は 500 に 1 回）を切った物
            ev0.hyoka(h, SEED, range(n))
            t_warm0 = best(lambda: ev0.hyoka(h, SEED, range(n)), 3)
            ev2 = hyoka.Hyoka(model, jk, tsukaimawashi=False)
            t0 = time.perf_counter()
            r = ev2.hyoka(h, SEED, range(n))
            t_once = time.perf_counter() - t0
            secs = sum(ev2.n_moshi)
            out.append({
                "モデル": label, "表": tname, "本数": n, "終えた本数": sum(1 for x in r.owari if x == hyoka.OETA),
                "区間の模擬の数／本": secs / n,
                "約束の口だけ（本／秒）": n / t_raw, "評価・使い回しなし（本／秒）": n / t_plain,
                "評価・使い回しあり・初回（本／秒）": n / t_cold, "評価・ぜんぶ使い回し（本／秒）": n / t_warm,
                "評価・ぜんぶ使い回し・確かめなし（本／秒）": n / t_warm0,
                "1 本のミリ秒（約束の口だけ）": 1e3 * t_raw / n, "1 本のミリ秒（評価・使い回しなし）": 1e3 * t_plain / n,
                "評価の上乗せの割合": t_plain / t_raw - 1.0, "覚える手間の割合": t_cold / t_plain - 1.0,
                "約束の口の中の時間の割合（評価・使い回しなし）": ev2.t_moshi / t_once,
            })
    return out


def processes(A, T, jk_data, hayai):
    model = yakusoku.moderu(MODELS[0][1])
    cands = [c[2] for c in kyotsu.kouho(model, T.THROUGH_ROWS, SEED, range(8), 48 if not hayai else 16)]
    out = []
    n_many = 128 if not hayai else 32
    works = (("多い回数の段（候補 %d × %d 本）" % (len(cands), n_many), cands, list(range(n_many))),
             ("少ない回数の段（候補 %d × 8 本）" % len(cands), cands, list(range(1000, 1008))))
    counts = (0, 1, 2, 4, 8, 12, 16) if not hayai else (0, 1, 2, 4)
    for reuse in (False, True):
        for wname, cs, runs in works:
            base = None
            for n in counts:
                t0 = time.perf_counter()
                nb = heiretsu.Narabi(MODELS[0][1], jk_data, n, hyoka_opts={"tsukaimawashi": reuse})
                t_start = time.perf_counter() - t0
                try:
                    ts = []
                    for rep in range(3 if len(runs) > 8 else 6):
                        nb.wasureru()
                        t1 = time.perf_counter()
                        res, bad = nb.hyoka(cs, SEED + rep, runs)
                        ts.append(time.perf_counter() - t1)
                    if bad:
                        raise RuntimeError("失敗した候補がある: %d" % len(bad))
                finally:
                    nb.owaru()
                t = min(ts)
                total = len(cs) * len(runs)
                if n == 1:
                    base = t
                out.append({"使い回し": reuse, "仕事": wname, "働き手の数": n, "通しの本数": total, "秒": t,
                            "本／秒": total / t, "1 個のときの何倍": (base / t) if (base and n >= 1) else None,
                            "立てるのにかかった秒": t_start})
    return out


def main(argv):
    hayai = "--hayai" in argv
    A = yakusoku.yomu()
    from api import example_toy as T
    jk_data = kyotsu.jk_data()
    jk = jikkosha.Jikkosha(jk_data)
    res = {"何の測りか": "3-1 通しの模擬の速さ", "作り物": True, "python": sys.version.split()[0],
           "探索の版": HAN, "測った時刻": time.strftime("%Y-%m-%d %H:%M"),
           "約束の指紋": yakusoku.shimon()[:16], "コア": os.cpu_count(), "1コア": one_core(A, T, jk, hayai),
           "プロセス": processes(A, T, jk_data, hayai)}
    for row in res["1コア"]:
        print("%s｜%s｜本数 %d｜約束の口だけ %.0f 本/秒（%.2f ms）｜評価 %.0f｜初回 %.0f｜ぜんぶ使い回し %.0f（確かめなし %.0f）｜区間/本 %.2f｜口の中 %.0f%%"
              % (row["モデル"], row["表"], row["本数"], row["約束の口だけ（本／秒）"], row["1 本のミリ秒（約束の口だけ）"],
                 row["評価・使い回しなし（本／秒）"], row["評価・使い回しあり・初回（本／秒）"],
                 row["評価・ぜんぶ使い回し（本／秒）"], row["評価・ぜんぶ使い回し・確かめなし（本／秒）"],
                 row["区間の模擬の数／本"], 100 * row["約束の口の中の時間の割合（評価・使い回しなし）"]))
    for row in res["プロセス"]:
        print("使い回し %s｜%s｜働き手 %2d｜%.3f 秒｜%.0f 本/秒｜%s 倍｜立てる %.2f 秒"
              % ("あり" if row["使い回し"] else "なし", row["仕事"], row["働き手の数"], row["秒"], row["本／秒"],
                 ("%.2f" % row["1 個のときの何倍"]) if row["1 個のときの何倍"] else "-", row["立てるのにかかった秒"]))
    # 名前に時刻を入れる（前に測った結果のファイルを、上書きしない）
    name = "3-1_%s_py%d%d%s.json" % (time.strftime("%Y-%m-%d_%H%M"), sys.version_info[0], sys.version_info[1],
                                     "_hayai" if hayai else "")
    with io.open(os.path.join(BUHIN, "tansaku", "kekka", name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
