# -*- coding: utf-8 -*-
"""試験の手伝い（単独で走らせる台本）: 警告を出す・標準出力に字を書く作り物のモデルを、働き手で評価して、警告の種類ごとの
件数を標準出力に 1 行で出す。試験 test_heiretsu.py が、このプロセスの標準エラーに何も出ず、標準出力にその 1 行のほかが
出ないことを確かめる。値は、どれも作り物。

使い方: <python> -X utf8 -B hojo_keikoku.py [<モジュール>:<クラス>] [働き手の数]
"""
import json
import os
import sys

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)


def main(argv):
    from tansaku import heiretsu
    from tansaku.tests import kyotsu
    spec = argv[0] if argv else "tansaku.tsukurimono.chiisai:KeikokuModel"
    n = int(argv[1]) if len(argv) > 1 else 2
    with heiretsu.Narabi(spec, kyotsu.jk_data(), n, hyoka_opts={"tsukaimawashi": False}) as nb:
        res, bad = nb.hyoka([list(kyotsu.T.THROUGH_ROWS)], kyotsu.SEED, list(range(6)))
        k = nb.kazu()
    out = {"失敗": len(bad), "警告の数": k["警告の数"], "模擬した区間": sum(k["模擬した区間"])}
    sys.stdout.write(json.dumps(out, ensure_ascii=True, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
