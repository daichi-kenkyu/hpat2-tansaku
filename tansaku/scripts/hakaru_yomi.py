# -*- coding: utf-8 -*-
"""測り: 手順書を見る回数の数え方（jikkosha.yomi の「続き」）が、戦闘ごとに数える形より、どれだけ少ないか。

何のためか: 問うた並びには、戦闘の始まりの印が無い。だから、ほかの問いを挟まずに続く別々の戦闘（探す・鍛える間の
野生との戦闘、全滅の後の再戦のうち、戦闘の前の問いが出ない物）は、1 つの続きになり、2 つ目からの戦闘の見る時間が
数えられない（jikkosha.py の説明の「弱み」）。その大きさを、約束の画面の出来事の記録（trace）を使って、戦闘の始まりごとに
続きを切った数えと比べて出す（記録の 5-7。統括に決めてほしい所 8-3 の材料）。
比べる相手の数え方: yomi と同じ決まりに、「戦闘の始まりの出来事が来たら、戦闘の中の問いの覚えを捨てる」だけを足した物。
見る時間は、作り物の数（行のある問い 2 秒・行の無い問い 2 秒・行 1 つ 1 秒。広がり 0）で数える。モデルも作り物。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_yomi.py
結果は、標準出力（数だけ）と、kekka/yomi_<日付>_<時刻>_py<版>.json。時間は測らない（計算機が混んでいても、同じ数になる）。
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

A_BYO, A0_BYO, B_BYO = 2.0, 2.0, 1.0       # 作り物の数（行のある問い・行の無い問い・行 1 つ）
TRAINER, YASEI = "battle_trainer", "battle_wild"     # 戦闘の始まりの出来事の型（約束の語彙）
MODELS = (("作り物の例（3 区間）", kyotsu.TOY, 60), ("2 周つないだ物（6 区間）", kyotsu.SHUKAI2, 30))
SEEDS = (7, 8)


def kazoeru(A, events, hyo, cut_types):
    """画面の出来事の記録の順に、見る回数を数える: （行のある問い, 行の無い問い, 見る行の数）。

    cut_types の型の出来事（戦闘の始まり）が来たら、戦闘の中の問いの覚えを捨てる（戦闘の前の問いの覚えは、
    その戦闘の物なので残す）。ほかは、jikkosha.yomi と同じ決まり。
    """
    sento = dict((kind, fields.index("戦闘") + 1) for kind, fields in A.KIND_FIELDS.items() if "戦闘" in fields)
    mae = frozenset(kind for kind, fields in A.KIND_FIELDS.items() if tuple(fields) == ("戦闘",))
    n_toi = n_toi0 = n_gyo = 0
    prev = None
    seen = set()
    naka = False
    for e in events:
        if e.type in cut_types:
            seen = set(k for k in seen if k.split("/")[0] in mae)
            naka = False
            continue
        if e.type != A.TRACE_ASK:
            continue
        key = e.ref
        parts = key.split("/")
        pos = sento.get(parts[0])
        grp = ("鍵", key) if pos is None else ("戦闘", parts[pos])
        if grp != prev or (parts[0] in mae and naka):
            prev = grp
            seen = set()
            naka = False
        if pos is not None and parts[0] not in mae:
            naka = True
        if key in seen:
            continue
        seen.add(key)
        rows = hyo.info(key)[1]
        if rows:
            n_toi += 1
            n_gyo += len(rows)
        else:
            n_toi0 += 1
    return n_toi, n_toi0, n_gyo


def byo(c):
    return A_BYO * c[0] + A0_BYO * c[1] + B_BYO * c[2]


def measure(label, spec, n_runs, A, T):
    if not yakusoku.tsukurimono_ka(spec):
        # この台本は、時間の値を標準出力に出すので、作り物のモデルでしか動かさない（版 0.6。X34 の Z27）
        raise SystemExit("作り物のモデルでないので止めた")
    model = yakusoku.moderu(spec)
    jk = kyotsu.jk()
    out = {"モデル": label, "表の数": 3, "種の数": len(SEEDS), "走りの数": n_runs, "区間の結果の数": 0,
           "全滅のあった区間": 0, "見る秒・いまの数え": 0.0, "見る秒・トレーナーとの戦闘の始まりで切る": 0.0,
           "見る秒・野生との戦闘の始まりでも切る": 0.0, "再戦で違った区間": 0, "野生で違った区間": 0,
           "いまの数えの方が多い区間": 0}
    for rows in ((), T.THROUGH_ROWS, T.VARIANT_ROWS):
        hyo = Hyo(rows, A)
        for seed in SEEDS:
            for run in range(n_runs):
                for o in A.run_through(model, hyo.policy, seed, run, True, True):
                    ima = jk.yomi(o.decisions, hyo)[:3]
                    b = kazoeru(A, o.trace, hyo, (TRAINER,))
                    c = kazoeru(A, o.trace, hyo, (TRAINER, YASEI))
                    out["区間の結果の数"] += 1
                    out["全滅のあった区間"] += o.n_wipes > 0
                    out["見る秒・いまの数え"] += byo(ima)
                    out["見る秒・トレーナーとの戦闘の始まりで切る"] += byo(b)
                    out["見る秒・野生との戦闘の始まりでも切る"] += byo(c)
                    out["再戦で違った区間"] += b != ima
                    out["野生で違った区間"] += c != b
                    out["いまの数えの方が多い区間"] += byo(ima) > byo(b) or byo(ima) > byo(c)
    out["少ない割合（再戦の分）"] = 1.0 - out["見る秒・いまの数え"] / out["見る秒・トレーナーとの戦闘の始まりで切る"]
    out["少ない割合（野生の分も）"] = 1.0 - out["見る秒・いまの数え"] / out["見る秒・野生との戦闘の始まりでも切る"]
    return out


def main(argv):
    A = yakusoku.yomu()
    from api import example_toy as T
    res = {"何の測りか": "手順書を見る回数の数え方の、戦闘ごとの数えとの差", "作り物": True,
           "python": sys.version.split()[0], "探索の版": HAN, "測った時刻": time.strftime("%Y-%m-%d %H:%M"),
           "約束の指紋": yakusoku.shimon()[:16], "見る秒の数（作り物）": [A_BYO, A0_BYO, B_BYO], "モデルごと": []}
    for label, spec, n_runs in MODELS:
        m = measure(label, spec, n_runs, A, T)
        res["モデルごと"].append(m)
        print("%s｜区間の結果 %d（全滅あり %d）｜いまの数え %.0f 秒｜トレーナーとの戦闘で切る %.0f 秒｜野生でも切る %.0f 秒｜少ない割合 %.1f%%〜%.1f%%｜違った区間 再戦 %d・野生 %d｜いまの数えの方が多い区間 %d"
              % (m["モデル"], m["区間の結果の数"], m["全滅のあった区間"], m["見る秒・いまの数え"],
                 m["見る秒・トレーナーとの戦闘の始まりで切る"], m["見る秒・野生との戦闘の始まりでも切る"],
                 100 * m["少ない割合（再戦の分）"], 100 * m["少ない割合（野生の分も）"], m["再戦で違った区間"],
                 m["野生で違った区間"], m["いまの数えの方が多い区間"]))
        sys.stdout.flush()
    name = "yomi_%s_py%d%d.json" % (time.strftime("%Y-%m-%d_%H%M"), sys.version_info[0], sys.version_info[1])
    with io.open(os.path.join(BUHIN, "tansaku", "kekka", name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
