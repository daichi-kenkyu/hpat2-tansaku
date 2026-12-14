# -*- coding: utf-8 -*-
"""測り 3-2: 区間ごとの結果の使い回しで、どれだけ模擬が省けたか（変える所が、通しの前の方・後ろの方で分けて）。

やり方: 元の作戦を 1 つ決めて評価し（その結果を覚える）、元の作戦に 1 行を足した候補（問われた鍵ごとに、選択肢を
1 つずつ）を評価して、候補ごとに「模擬した区間の数」と「省けた区間の数」と時間を数える。候補ごとに、覚えは
「元の作戦だけ」の状態に戻す（候補どうしの使い回しを混ぜない）。あわせて、1 つの評価器で候補を続けて評価したとき
（島の中での使い方）の合計と、2 行・3 行を同時に変えた候補も測る。使い回しなしの評価と、結果が同じことも確かめる。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_3_2.py [--hayai]
結果は、標準出力（数だけ）と、kekka/3-2_<日付>_<時刻>_py<版>.json。作り物のモデルと、作り物の値で測る。
時間を測るので、計算機が空いている時に走らせる（省けた割合などの数えは、混んでいても同じ）。
"""
import io
import json
import os
import sys
import time

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, hyoka, jikkosha, ransu, toi, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                                 # noqa: E402
from tansaku.tests import kyotsu                            # noqa: E402

SEED = 20261202
ST = hyoka.Settei(1800.0, 900.0)
MODELS = (("作り物の例（3 区間）", "api.example_toy:ToyModel", 64, 400),
          ("4 周つないだ物（12 区間）", "tansaku.tsukurimono.shukai:ShukaiModel", 48, 120),
          ("8 周つないだ物（24 区間）", "tansaku.tsukurimono.shukai:Shukai8Model", 32, 100))
BASHO = ("前の 3 分の 1", "まん中", "後ろの 3 分の 1")


def one(model, jk, plain, base, r_base, rows, runs, A):
    """候補 1 つを、「元の作戦だけを覚えた評価器」で評価して、数える。"""
    h = Hyo(rows, A)
    ev = hyoka.Hyoka(model, jk)
    ev.hyoka(base, SEED, runs)
    ev.kazu_wo_modosu()
    t0 = time.perf_counter()
    r = ev.hyoka(h, SEED, runs)
    t_reuse = time.perf_counter() - t0
    t0 = time.perf_counter()
    r0 = plain.hyoka(h, SEED, runs)
    t_plain = time.perf_counter() - t0
    if r.gyo() != r0.gyo():
        raise RuntimeError("使い回しで結果が変わった")
    d = hyoka.sa(r, r_base, ST)
    susumi = sum(1 for i in range(len(r.T)) if (r.G[i], r.susumi[i], r.owari[i], r.zenmetsu[i]) !=
                 (r_base.G[i], r_base.susumi[i], r_base.owari[i], r_base.zenmetsu[i]))
    return {"模擬": sum(ev.n_moshi), "省けた": sum(ev.n_habuki), "秒・使い回し": t_reuse, "秒・なし": t_plain,
            "変わった走り": d["本数"] - d["差がちょうど0の本数"], "進みが変わった走り": susumi}


def matomeru(rows):
    if not rows:
        return None
    sim = sum(r["模擬"] for r in rows)
    hit = sum(r["省けた"] for r in rows)
    return {"候補の数": len(rows), "省けた区間の割合": hit / (sim + hit),
            "省けた割合の、候補ごとの平均": ransu.heikin([r["省けた"] / (r["模擬"] + r["省けた"]) for r in rows]),
            "時間の比（使い回し ÷ なし）": ransu.wa(r["秒・使い回し"] for r in rows) / ransu.wa(r["秒・なし"] for r in rows),
            "どの走りでもゲームの進みが変わらなかった候補の数": sum(1 for r in rows if r["進みが変わった走り"] == 0),
            "時間が変わった走りの割合の平均": ransu.heikin([r["変わった走り"] / r["走り"] for r in rows]),
            "ゲームの進みが変わった走りの割合の平均": ransu.heikin([r["進みが変わった走り"] / r["走り"] for r in rows]),
            "前にある区間の割合（鍵が初めて問われる区間 ÷ 区間の数）の平均": ransu.heikin([r["区間"] / r["K"] for r in rows])}


def measure(label, spec, n_runs, limit, A, T, jk, hayai):
    model = yakusoku.moderu(spec)
    K = model.n_sections()
    if hayai:
        n_runs, limit = max(8, n_runs // 4), max(12, limit // 6)
    runs = range(n_runs)
    base_rows = list(T.THROUGH_ROWS)
    base = Hyo(base_rows, A)
    t = toi.atsumeru(model, base, SEED, runs)
    cands = kyotsu.kouho(model, base_rows, SEED, runs, limit, "3-2")
    plain = hyoka.Hyoka(model, jk, tsukaimawashi=False)
    r_base = plain.hyoka(base, SEED, runs)
    out = {"モデル": label, "区間の数": K, "走りの数": n_runs, "問われた鍵の数": len(t.sentakushi),
           "1 行を変えた候補の数": len(cands), "元の作戦で通しを終えた本数": sum(1 for x in r_base.owari if x == hyoka.OETA)}
    singles = []
    for key, kukan, rows in cands:
        rec = one(model, jk, plain, base, r_base, rows, runs, A)
        rec.update({"区間": kukan, "K": K, "走り": n_runs, "問われた走り": t.hashiri[key]})
        singles.append(rec)
    out["1 行・全体"] = matomeru(singles)
    out["1 行・場所ごと"] = {}
    for b, name in enumerate(BASHO):
        out["1 行・場所ごと"][name] = matomeru([r for r in singles if min(2, r["区間"] * 3 // K) == b])
    if K <= 12:
        out["1 行・区間ごと"] = {str(k): matomeru([r for r in singles if r["区間"] == k]) for k in range(K)}
    # 2 行・3 行を同時に変えた候補（別の鍵どうしを、でたらめに組む）
    for m in (2, 3):
        multi = []
        n_multi = 20 if hayai else 60
        tries = 0
        while len(multi) < n_multi and tries < 20 * n_multi:
            pick = sorted(set(ransu.miman(len(cands), "kumi", m, tries, j) for j in range(m)))
            tries += 1
            if len(pick) < m or len(set(cands[i][0] for i in pick)) < m:
                continue
            rows = [cands[i][2][0] for i in pick] + base_rows
            rec = one(model, jk, plain, base, r_base, rows, runs, A)
            rec.update({"区間": min(cands[i][1] for i in pick), "K": K, "走り": n_runs})
            multi.append(rec)
        out["%d 行・全体" % m] = matomeru(multi)
    # 1 つの評価器で、元の作戦の後に、1 行の候補を続けて評価する（候補どうしの使い回しも効く）
    ev = hyoka.Hyoka(model, jk)
    ev.hyoka(base, SEED, runs)
    ev.kazu_wo_modosu()
    t0 = time.perf_counter()
    for _, _, rows in cands:
        ev.hyoka(Hyo(rows, A), SEED, runs)
    t_seq = time.perf_counter() - t0
    sim, hit = sum(ev.n_moshi), sum(ev.n_habuki)
    out["続けて評価"] = {"省けた区間の割合": hit / (sim + hit), "秒": t_seq,
                    "時間の比（使い回し ÷ なし）": t_seq / ransu.wa(r["秒・なし"] for r in singles),
                    "覚えている結果": ev.kazu()["覚えている結果"]}
    return out


def main(argv):
    hayai = "--hayai" in argv
    A = yakusoku.yomu()
    from api import example_toy as T
    jk = jikkosha.Jikkosha(kyotsu.jk_data())
    res = {"何の測りか": "3-2 使い回しで省けた模擬", "作り物": True, "python": sys.version.split()[0],
           "探索の版": HAN, "測った時刻": time.strftime("%Y-%m-%d %H:%M"),
           "約束の指紋": yakusoku.shimon()[:16], "モデルごと": []}
    for label, spec, n_runs, limit in MODELS:
        m = measure(label, spec, n_runs, limit, A, T, jk, hayai)
        res["モデルごと"].append(m)
        print("■ %s｜区間 %d｜走り %d｜鍵 %d｜候補 %d｜元の作戦で終えた %d"
              % (m["モデル"], m["区間の数"], m["走りの数"], m["問われた鍵の数"], m["1 行を変えた候補の数"],
                 m["元の作戦で通しを終えた本数"]))
        items = [("1 行・全体", m["1 行・全体"])] + [("1 行・" + k, v) for k, v in m["1 行・場所ごと"].items()]
        items += [("2 行・全体", m["2 行・全体"]), ("3 行・全体", m["3 行・全体"])]
        for name, v in items:
            if v is None:
                print("  %s｜候補なし" % name)
                continue
            print("  %s｜候補 %d｜省けた区間 %.1f%%｜時間の比 %.2f（%.2f 倍速い）｜進みが変わらなかった候補 %d｜進みが変わった走り %.0f%%｜前にある区間 %.0f%%"
                  % (name, v["候補の数"], 100 * v["省けた区間の割合"], v["時間の比（使い回し ÷ なし）"],
                     1.0 / v["時間の比（使い回し ÷ なし）"], v["どの走りでもゲームの進みが変わらなかった候補の数"],
                     100 * v["ゲームの進みが変わった走りの割合の平均"],
                     100 * v["前にある区間の割合（鍵が初めて問われる区間 ÷ 区間の数）の平均"]))
        s = m["続けて評価"]
        print("  続けて評価｜省けた区間 %.1f%%｜時間の比 %.2f（%.2f 倍速い）｜覚えている結果 %d"
              % (100 * s["省けた区間の割合"], s["時間の比（使い回し ÷ なし）"], 1.0 / s["時間の比（使い回し ÷ なし）"], s["覚えている結果"]))
    # 名前に時刻を入れる（前に測った結果のファイルを、上書きしない）
    name = "3-2_%s_py%d%d%s.json" % (time.strftime("%Y-%m-%d_%H%M"), sys.version_info[0], sys.version_info[1],
                                     "_hayai" if hayai else "")
    with io.open(os.path.join(BUHIN, "tansaku", "kekka", name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
