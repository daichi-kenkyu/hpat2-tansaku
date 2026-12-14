# -*- coding: utf-8 -*-
"""測り: 覚えた区間の結果（葉）1 つあたりのメモリと、覚えの大きさの見積もりの比。

何のためか: 評価器は、覚えの上限を「大きさの見積もり（バイト）」で決める（hyoka.py の max_byte）。その見積もりの置き数が、
実際のメモリより小さすぎないかを確かめる（記録の 5-6。統括に決めてほしい所 8-9 の材料）。
測り方: 元の表と、1 行を足した候補を、同じ走りで続けて評価して、覚えを埋める。その間に増えたメモリ（tracemalloc）を、
葉の数で割る。走りごとの人の側の値の覚えも、増えた分に入っている。モデルも値も作り物。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_oboe.py
結果は、標準出力（数だけ）と、kekka/oboe_<日付>_<時刻>_py<版>.json。時間は測らない（計算機が混んでいても、同じ数になる）。
"""
import io
import json
import os
import sys
import time
import tracemalloc

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, hyoka, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                # noqa: E402
from tansaku.tests import kyotsu           # noqa: E402

MODELS = (("作り物の例（3 区間）", "api.example_toy:ToyModel", 40, 40),
          ("4 周つないだ物（12 区間）", "tansaku.tsukurimono.shukai:ShukaiModel", 20, 40),
          ("8 周つないだ物（24 区間）", "tansaku.tsukurimono.shukai:Shukai8Model", 10, 30),
          ("小さな作り物（4 区間）", "tansaku.tsukurimono.chiisai:ChiisaiModel", 40, 20))


def one(label, spec, n_runs, limit, A, T, model=None, jk=None):
    model = model or yakusoku.moderu(spec)
    jk = jk or kyotsu.jk()
    cands = [list(T.THROUGH_ROWS)] + [c[2] for c in kyotsu.kouho(model, T.THROUGH_ROWS, kyotsu.SEED, range(6), limit)]
    hyos = [Hyo(r, A) for r in cands]
    ev = hyoka.Hyoka(model, jk)
    ev.hyoka(hyos[0], kyotsu.SEED, range(2))      # 最初の 1 回だけ作られる物（仮の値など）を、先に作っておく
    ev.wasureru()
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    for h in hyos:
        ev.hyoka(h, kyotsu.SEED, range(n_runs))
    used = tracemalloc.get_traced_memory()[0] - base
    tracemalloc.stop()
    k = ev.kazu()
    n = k["覚えている結果"]
    tot = cnt = 0                                  # 出口の状態の、保存した形の長さの平均
    stack = list(ev._eda.values())
    while stack:
        x = stack.pop()
        if type(x) is list:
            stack.extend(x[1].values())
        elif x[hyoka.L_DEGUCHI] is not None:
            tot += len(x[hyoka.L_DEGUCHI])
            cnt += 1
    return {"モデル": label, "表の数": len(hyos), "走りの数": n_runs, "葉の数": n, "忘れた回数": k["忘れた回数"],
            "測ったバイト／葉": used / n, "見積もりのバイト／葉": k["覚えの大きさの見積もり"] / n,
            "測った値 ÷ 見積もり": used / k["覚えの大きさの見積もり"],
            "出口の状態の保存した形の長さの平均": tot / max(1, cnt)}


def main(argv):
    """引数なし: 作り物のモデル 4 つ。--model を渡すと、そのモデル（本物のモデルの写し）だけを測る（統括の決め 3-7。
    覚えの上限を決める材料）。出すのは、葉の数・バイトの数・状態の長さだけ（モデルの中身・表の中身は出さない）。"""
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=None)
    p.add_argument("--model-root", default=None)
    p.add_argument("--jikantai", default=None)
    p.add_argument("--jk", default=None, help="操作の時間の値の JSON（無ければ、作り物の値。メモリの測りには、ほぼ効かない）")
    p.add_argument("--runs", type=int, default=10)
    p.add_argument("--kouho", type=int, default=30)
    p.add_argument("--out", default=None, help="結果の JSON を書くフォルダ（無ければ kekka/）")
    a = p.parse_args(argv)
    A = yakusoku.yomu()
    from api import example_toy as T
    models = MODELS
    extra = {}
    if a.model:
        from tansaku import jikkosha

        class _T:
            pass
        model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
        rows = model.through_rows()
        T = _T()
        T.THROUGH_ROWS = tuple(rows) if rows is not None else ()
        jk = jikkosha.Jikkosha.yomu(a.jk) if a.jk else kyotsu.jk()
        models = (("指定のモデル", a.model, a.runs, a.kouho),)
        extra = {"model": model, "jk": jk}
    res = {"何の測りか": "覚え（葉）1 つあたりのメモリ", "作り物": not a.model, "python": sys.version.split()[0],
           "探索の版": HAN, "測った時刻": time.strftime("%Y-%m-%d %H:%M"), "約束の指紋": yakusoku.shimon()[:16],
           "モデルごと": []}
    if a.model:
        res["モデル"] = yakusoku.moderu_no_na(extra["model"])
        res["モデルのコード"] = yakusoku.moderu_no_hash(extra["model"])
    for label, spec, n_runs, limit in models:
        m = one(label, spec, n_runs, limit, A, T, **extra)
        res["モデルごと"].append(m)
        print("%s｜葉 %d｜測った %.0f バイト／葉｜見積もり %.0f バイト／葉｜測った値 ÷ 見積もり %.2f｜出口の状態 %.0f バイト｜忘れた回数 %d"
              % (m["モデル"], m["葉の数"], m["測ったバイト／葉"], m["見積もりのバイト／葉"], m["測った値 ÷ 見積もり"],
                 m["出口の状態の保存した形の長さの平均"], m["忘れた回数"]))
        sys.stdout.flush()
    name = "oboe_%s_py%d%d.json" % (time.strftime("%Y-%m-%d_%H%M"), sys.version_info[0], sys.version_info[1])
    saki = a.out or os.path.join(BUHIN, "tansaku", "kekka")
    os.makedirs(saki, exist_ok=True)
    with io.open(os.path.join(saki, name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
