# -*- coding: utf-8 -*-
"""測り: 画面の出来事の記録（trace）を取りながら模擬すると、どれだけ遅くなるか（取る ÷ 取らない の比）。

何のためか: 手順書を見る回数を、戦闘ごとに正しく数えるには、戦闘の始まりが要る。約束を変えずに済む道は、trace を
取りながら模擬することで、その費用（模擬が何倍遅くなるか）を出す（記録の 5-8。統括に決めてほしい所 8-3 の材料）。
測り方: 同じプロセスの中で、取らない・取るを交互に何回か測り、それぞれのいちばん短い時間の比を出す。
時間の測りなので、計算機が空いている時に測る（混んでいる時の比は、粗い目安にしかならない）。モデルは作り物。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_trace.py [--memo <測った時の様子>]
結果は、標準出力（数だけ）と、kekka/trace_<日付>_<時刻>_py<版>.json。--memo の字は、結果の「覚え書き」に残る
（計算機が混んでいた、など）。
"""
import io
import json
import os
import sys
import time

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, yakusoku          # noqa: E402
from tansaku.hyo import Hyo                # noqa: E402
from tansaku.tests import kyotsu           # noqa: E402

SEED = 20261202
MODELS = (("作り物の例（3 区間）", kyotsu.TOY, 300), ("4 周つないだ物（12 区間）", kyotsu.SHUKAI, 100))
REP = 5


def one(A, spec, rows, n):
    model = yakusoku.moderu(spec)
    h = Hyo(rows, A)
    best = {False: None, True: None}
    n_ev = 0
    for rep in range(REP):
        for tracing in (False, True):
            t0 = time.perf_counter()
            for i in range(n):
                outs = A.run_through(model, h.policy, SEED, i, True, tracing)
                if tracing and rep == 0:
                    n_ev += sum(len(o.trace) for o in outs)
            t = time.perf_counter() - t0
            if best[tracing] is None or t < best[tracing]:
                best[tracing] = t
    return best[False], best[True], n_ev / float(n)


def main(argv):
    A = yakusoku.yomu()
    from api import example_toy as T
    res = {"何の測りか": "trace を取りながら模擬するときの遅さの比", "作り物": True, "python": sys.version.split()[0],
           "探索の版": HAN, "測った時刻": time.strftime("%Y-%m-%d %H:%M"), "約束の指紋": yakusoku.shimon()[:16],
           "覚え書き": argv[argv.index("--memo") + 1] if "--memo" in argv[:-1] else "", "行": []}
    for label, spec, n in MODELS:
        for tname, rows in (("通しを終えられる表", T.THROUGH_ROWS), ("もう 1 つの例", T.VARIANT_ROWS)):
            off, on, ev = one(A, spec, rows, n)
            row = {"モデル": label, "表": tname, "本数": n, "取らない（ミリ秒／本）": 1e3 * off / n,
                   "取る（ミリ秒／本）": 1e3 * on / n, "比（取る ÷ 取らない）": on / off, "出来事の数／本": ev}
            res["行"].append(row)
            print("%s｜%s｜取らない %.2f ms/本｜取る %.2f ms/本｜比 %.2f｜出来事 %.0f 個/本"
                  % (label, tname, row["取らない（ミリ秒／本）"], row["取る（ミリ秒／本）"], row["比（取る ÷ 取らない）"], ev))
            sys.stdout.flush()
    name = "trace_%s_py%d%d.json" % (time.strftime("%Y-%m-%d_%H%M"), sys.version_info[0], sys.version_info[1])
    with io.open(os.path.join(BUHIN, "tansaku", "kekka", name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
