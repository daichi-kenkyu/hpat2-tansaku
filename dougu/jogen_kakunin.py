# -*- coding: utf-8 -*-
"""最初の探索の島の結果が、作戦の表の行の数の上限に当たっていたかを、数だけで出す（2026-12-10。探索のプログラムの役）。

何のためか: 最後の手順書のための探索で、行の数の上限（細目の 19）を見直すかの材料。値（シミュレーションの時間）と、
表の中身（鍵・選択肢の名前）は、出さない。出すのは、行の数・上限・条件つきの行の数・真偽だけ。

使い方（不老の上で）:
  python3 -X utf8 -B jogen_kakunin.py <封じた tansaku の親> <honban の置き場>
"""
import io
import json
import os
import sys


def main(argv):
    oya, honban = argv[0], argv[1]
    sys.path.insert(0, oya)
    os.environ.setdefault("TANSAKU_YAKUSOKU", oya)
    from tansaku import henkou, yakusoku
    A = yakusoku.yomu()
    out = {"島": []}

    def hyo_no_kazu(path):
        with io.open(path, encoding="utf-8") as f:
            rows = A.parse_policy(f.read())
        per = henkou.joken_no_kazu(rows)
        return {"行の数": len(rows), "条件つきの行の数（全体）": sum(1 for r in rows if r[1] != "いつも"),
                "条件つきの行の、戦闘ごとの最大": max(per.values()) if per else 0,
                "条件つきの行が3以上の戦闘の数": sum(1 for v in per.values() if v >= 3)}

    for s in range(1, 16):
        d = os.path.join(honban, "shima_%d" % s)
        kp = os.path.join(d, "kekka.json")
        if not os.path.exists(kp):
            out["島"].append({"種": s, "結果": "無い"})
            continue
        with io.open(kp, encoding="utf-8") as f:
            k = json.load(f)
        g = k.get("形の決め", {})
        jogen = max(int(g.get("行の数の上限", 0)), int(g.get("出発点の行の数", 0)) + int(g.get("出発点に足してよい行の数", 0)))
        rec = {"種": s, "終わり方": k.get("終わり方"), "出発点の行の数": g.get("出発点の行の数"),
               "行の数の上限（全体）": jogen, "採った表の行の数": k.get("採った表の行の数"),
               "上限に当たった": k.get("採った表の行の数") == jogen,
               "出発点の戦闘ごとの条件つきの行の最大": g.get("出発点の戦闘ごとの条件つきの行の最大"),
               "条件つきの上限": g.get("戦闘ごとの条件つきの行の上限")}
        sp = os.path.join(d, "saiyo.tsv")
        if os.path.exists(sp):
            rec.update(hyo_no_kazu(sp))
        out["島"].append(rec)
    sp = os.path.join(honban, "saigo", "saiyo.tsv")
    if os.path.exists(sp):
        out["最後に選んだ表"] = hyo_no_kazu(sp)
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
