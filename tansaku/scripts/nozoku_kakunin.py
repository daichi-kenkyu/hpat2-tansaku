# -*- coding: utf-8 -*-
"""比べの切り替えで除く選択肢が、本当に除かれているかを、数だけで確かめる（版 0.7。2026-12-13。その 3 の下書き 2 の 5-4）。

何のためか: 切り替えの名前（印の名前）は、新しいモデルの約束から写す。写した後に、その名前が、モデルの問いの選択肢に
本当に合うか（合う選択肢が出るか）と、切り替えを入れた時に、その選択肢が 1 度も選ばれないかを、1 回だけ数える。
出すのは数だけ（鍵の数・選択肢の名前の数・問われた回数・選ばれた回数）。鍵と選択肢の名前、シミュレーションの時間は出さない。

使い方（cd しなくてよい）:
  PYTHONIOENCODING=utf-8 <python> -X utf8 -B <この台本> --model <モジュール>:<クラス> [--model-root 場所] [--jikantai 名前]
      --gyo <切り替えを入れた形の決めの JSON> [--n 8] [--seed 1]
元にする表は、モデルの通しを終えられる表（through_rows。切り替えの決まりで削った物）。
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import kirikae, ransu, toi, yakusoku   # noqa: E402
from tansaku.hyo import Hyo   # noqa: E402


def kazoeru(model, k, n, seed):
    """k ＝ 切り替えの決まり（kirikae.tsukuru の返す形）。モデルは、k を当てた後に作った物を渡す。"""
    A = yakusoku.yomu()
    kirikae.oku(k)
    rows =kirikae.hyo_wo_kezuru([tuple(r) for r in (model.through_rows() or [])])
    hyo = Hyo(rows, A)
    erabu = {"選ばれた回数": 0, "除く選択肢が選ばれた回数": 0, "除く選択肢が出た問いの回数": 0}
    pol = hyo.policy
    moto = pol.choose

    def choose(key, options, obs=None):
        kind = key.split(A.KEY_SEP, 1)[0]
        if any(type(o) is str and kirikae.nozoku(kind, o) for o in options):
            erabu["除く選択肢が出た問いの回数"] += 1
        r = moto(key, options, obs)
        erabu["選ばれた回数"] += 1
        if kirikae.nozoku(kind, r[0]):
            erabu["除く選択肢が選ばれた回数"] += 1
        return r

    pol.choose = choose
    t = toi.atsumeru(model, hyo, ransu.tane(seed, "除く確かめ", 0), range(n))
    keys = [key for key, d in t.sentakushi.items()
            if any(kirikae.nozoku(key.split(A.KEY_SEP, 1)[0], nm) for nm in d)]
    names = set()
    for key in keys:
        kind = key.split(A.KEY_SEP, 1)[0]
        names.update(nm for nm in t.sentakushi[key] if kirikae.nozoku(kind, nm))
    return {"切り替え": kirikae.kiroku(k), "走りの数": n, "問われた鍵の数": len(t.sentakushi),
            "除く選択肢が出た鍵の数": len(keys), "除く選択肢の名前の数": len(names),
            "出発点の表の行の数（削った後）": len(rows), **erabu}


def tsukatta_kazu(model, k, rows, n, seed):
    """版 0.7.2（決め 18・X64-13。その 3 の 3-5-3 の「使っているか」）: 切り替えを入れずに、表 rows（最後の選びの作戦）を
    模擬して、k の除く決まりに合う選択肢が選ばれた回数を数える（表の行で選ばれた分と、既定で選ばれた分を分けて出す。
    行が 0 でも、既定で使っていれば数に出る）。モデルは、切り替えを当てずに作った物を渡す。"""
    import re
    A = yakusoku.yomu()
    kirikae.oku(kirikae.tsukuru(None))
    kimari = list(k.get("除く選択肢", []))

    def au(kind, name):
        return type(name) is str and any(r["種類"] == kind and re.fullmatch(r["正規表現"], name) for r in kimari)

    hyo = Hyo([tuple(r) for r in rows], A)
    erabu = {"選ばれた回数": 0, "決まりに合う選択肢が選ばれた回数": 0, "そのうち既定で選ばれた回数": 0,
             "決まりに合う選択肢が出た問いの回数": 0}
    pol = hyo.policy
    moto = pol.choose

    def choose(key, options, obs=None):
        kind = key.split(A.KEY_SEP, 1)[0]
        if any(au(kind, o) for o in options):
            erabu["決まりに合う選択肢が出た問いの回数"] += 1
        r = moto(key, options, obs)
        erabu["選ばれた回数"] += 1
        if au(kind, r[0]):
            erabu["決まりに合う選択肢が選ばれた回数"] += 1
            if r[2] == -1:
                erabu["そのうち既定で選ばれた回数"] += 1
        return r

    pol.choose = choose
    toi.atsumeru(model, hyo, ransu.tane(seed, "使っているか", 0), range(n))
    return {"決まり": kirikae.kiroku(k)["除く選択肢"], "走りの数": n, "表の行の数": len(rows),
            "決まりに合う選択肢を取る行の数": sum(1 for r in rows if au(r[0].split(A.KEY_SEP, 1)[0], r[3])), **erabu}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--model-root", default=None)
    p.add_argument("--jikantai", default=None)
    p.add_argument("--gyo", required=True)
    p.add_argument("--n", type=int, default=8)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--hyo", default=None,
                   help="版 0.7.2: 渡すと、切り替えを入れずに、この表（最後の選びの作戦）で、決まりに合う選択肢が選ばれた回数を数える")
    a = p.parse_args(argv)
    with open(a.gyo, encoding="utf-8") as f:
        gd = json.load(f)
    A = yakusoku.yomu()
    k = kirikae.tsukuru(gd)
    kirikae.yakusoku_to_terasu(A, k)
    if a.hyo:
        from tansaku import iriguchi
        rows = iriguchi._hyo_wo_yomu(A, a.hyo)
        kirikae.oku(kirikae.tsukuru(None))      # 本当の最後の作戦を模擬する（モデルの引数も当てない）
        model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
        sys.stdout.write(json.dumps(tsukatta_kazu(model, k, rows, a.n, a.seed), ensure_ascii=False) + "\n")
        return 0
    kirikae.oku(k)                     # モデルの引数（move_order など）を、モデルを作る前に当てる
    model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
    out = kazoeru(model, k, a.n, a.seed)
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
