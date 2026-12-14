# -*- coding: utf-8 -*-
"""モデルが問う種類を、数だけで出す（版 0.7.2。その 3 の下書き 6 の決め 18。X64-03）。

何のためか: 最初の手順書を作ったモデルと、新しいモデルで、探索に決めさせる種類（実際に問われる種類）が増えたかを、
数だけで比べる。増えた種類があれば、その種類も、決め 18 と同じ考え（最初のモデルの動きに固定する）で、探索の前に決めて封じる。
出す物（数だけ。鍵・選択肢の名前、シミュレーションの時間は出さない）: 種類ごとの、一覧（catalog）の鍵の数と、
出発点の表（through_rows）で模擬して問われた鍵の数・問われた回数。
使い方（不老の上で）: python3 -X utf8 -B shurui_kazoeru.py <tansaku の親> <モデルの写し> [走りの数] [時刻帯]
  モデルの名前は model.bdsp:BDSPModel（約束の置き場は、環境変数 TANSAKU_YAKUSOKU。無ければ <tansaku の親>）。
"""
import json
import os
import sys


def main(argv):
    oya, mroot = argv[0], argv[1]
    n = int(argv[2]) if len(argv) > 2 else 8
    band = argv[3] if len(argv) > 3 else "昼"
    sys.path.insert(0, oya)
    os.environ.setdefault("TANSAKU_YAKUSOKU", oya)
    from tansaku import ransu, toi, yakusoku
    from tansaku.hyo import Hyo
    A = yakusoku.yomu()
    model = yakusoku.moderu("model.bdsp:BDSPModel", mroot, band)
    cat, _ = model.catalog()
    kind = lambda k: k.split(A.KEY_SEP, 1)[0]
    rows = [tuple(r) for r in (model.through_rows() or [])]
    t = toi.atsumeru(model, Hyo(rows, A), ransu.tane(1, "種類を数える", 0), range(n))
    out = {"約束の版": A.API_VERSION, "走りの数": n, "種類": {}}
    for s in A.KIND_NAMES:
        ks = [k for k in t.sentakushi if kind(k) == s]
        out["種類"][s] = {"一覧の鍵の数": sum(1 for e in cat if kind(e.key) == s),
                          "問われた鍵の数": len(ks),
                          "問われた回数": sum(int(t.kaisu.get(k, 0)) for k in ks),
                          "約束で問う種類": bool(A.KIND_ASKED.get(s))}
    out["問われた種類の数"] = sum(1 for v in out["種類"].values() if v["問われた鍵の数"] > 0)
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
