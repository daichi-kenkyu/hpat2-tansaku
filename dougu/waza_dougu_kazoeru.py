# -*- coding: utf-8 -*-
"""最初の探索で、「技を覚える」と「道具を使う」の 2 つの種類が、どれだけ探索の材料になっていたかを、数だけで出す（2026-12-13）。

出す物（数だけ。鍵・選択肢の名前、シミュレーションの時間は出さない）:
- 一覧（catalog）の鍵の数（種類ごと。「/*」の鍵と、そうでない鍵）と、選択肢の数の最大・合計
- 一覧の「増やす関係」（Enable）のうち、元か先が、その種類の物の数（元 → 先の種類の組ごと）
- 出発点の表（through_rows）と、最後に選んだ表の、その種類の行の数（「いつも」と条件つき、「/*」の行）
- 最後に選んだ表で模擬して問われた鍵の数と、そのうち、表に行が有る鍵の数（種類ごと）

使い方（不老の上で）: python3 -X utf8 -B waza_dougu_kazoeru.py <tansaku の親> <モデルの写し> <最後に選んだ表> [走りの数]
"""
import io
import json
import os
import sys

SHURUI = ("技を覚える", "道具を使う")


def main(argv):
    oya, mroot, saiyo = argv[0], argv[1], argv[2]
    n = int(argv[3]) if len(argv) > 3 else 8
    sys.path.insert(0, oya)
    os.environ.setdefault("TANSAKU_YAKUSOKU", oya)
    from tansaku import ransu, toi, yakusoku
    from tansaku.hyo import Hyo
    A = yakusoku.yomu()
    model = yakusoku.moderu("model.bdsp:BDSPModel", mroot, "昼")
    cat, enables = model.catalog()
    kind = lambda k: k.split(A.KEY_SEP, 1)[0]
    out = {"一覧": {}, "増やす関係": {}, "出発点の表": {}, "最後の表": {}, "問われた鍵": {}}
    for s in SHURUI:
        es = [e for e in cat if kind(e.key) == s]
        out["一覧"][s] = {"鍵の数": len(es), "「/*」の鍵の数": sum(1 for e in es if e.key.endswith("/*")),
                         "選択肢の数の最大": max((len(e.options) for e in es), default=0),
                         "選択肢の数の合計": sum(len(e.options) for e in es)}
    for e in enables:
        a, b = kind(e.src_key), kind(e.dst_key)
        if a in SHURUI or b in SHURUI:
            na = "%s → %s" % (a, b)
            out["増やす関係"][na] = out["増やす関係"].get(na, 0) + 1

    def gyo(rows, s):
        rs = [r for r in rows if kind(r[0]) == s]
        return {"行の数": len(rs), "いつも": sum(1 for r in rs if r[1] == "いつも"),
                "条件つき": sum(1 for r in rs if r[1] != "いつも"), "「/*」の行": sum(1 for r in rs if r[0].endswith("/*"))}

    hajime = [tuple(r) for r in (model.through_rows() or [])]
    with io.open(saiyo, encoding="utf-8") as f:
        rows = A.parse_policy(f.read())
    for s in SHURUI:
        out["出発点の表"][s] = gyo(hajime, s)
        out["最後の表"][s] = gyo(rows, s)
    hyo = Hyo(rows, A)
    t = toi.atsumeru(model, hyo, ransu.tane(1, "数える", 0), range(n))
    pol = A.Policy(rows)
    for s in SHURUI:
        ks = [k for k in t.sentakushi if kind(k) == s]
        out["問われた鍵"][s] = {"走りの数": n, "鍵の数": len(ks), "表に行が有る鍵の数": sum(1 for k in ks if pol.rows_for(k)),
                             "選択肢の数の最大": max((len(t.sentakushi[k]) for k in ks), default=0)}
    out["最後の表の行の数（全体）"] = len(rows)
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
