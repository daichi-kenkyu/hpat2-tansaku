# -*- coding: utf-8 -*-
"""形の決めの JSON が、版 0.7 のプログラムで読めるか（GyoSettei と切り替えの決まりを作れるか）を確かめる。数だけを出す。

使い方: python -X utf8 -B json_kakunin.py <tansaku の親> <約束の置き場> <JSON> [<JSON> …]
"""
import json
import os
import sys


def main(argv):
    oya, yak = argv[0], argv[1]
    sys.path.insert(0, oya)
    os.environ["TANSAKU_YAKUSOKU"] = yak
    from tansaku import henkou, kirikae, yakusoku
    A = yakusoku.yomu()
    rc = 0
    for p in argv[2:]:
        try:
            with open(p, encoding="utf-8") as f:
                gd = json.load(f)
            g = henkou.gyo_settei_kara(gd)
            k = kirikae.tsukuru(gd)
            kirikae.yakusoku_to_terasu(A, k)
            print(os.path.basename(p), "読めた", "行の上限", g.gyo_max, "足してよい", g.gyo_tsuika,
                  "切り替え", len(k["切り替え"]), "未定のまま", len(k["未定のまま"]))
        except Exception as e:
            rc = 1
            print(os.path.basename(p), "読めない", type(e).__name__, str(e))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
