# -*- coding: utf-8 -*-
"""島の結果の「切り替え」の欄（設定の記録。シミュレーションの値は無い）と、結果の「探索の版」だけを出す。

使い方: python3 -X utf8 -B kirikae_ran.py <島のフォルダ> [...]
"""
import io
import json
import os
import sys


def main(argv):
    for d in argv:
        p = os.path.join(d, "kekka.json")
        if not os.path.exists(p):
            print(os.path.basename(d), "結果が無い")
            continue
        with io.open(p, encoding="utf-8") as f:
            k = json.load(f)
        print(os.path.basename(d), k.get("探索の版"), json.dumps(k.get("切り替え"), ensure_ascii=False, sort_keys=True),
              "始めた時の印の切り替え:", json.dumps((k.get("始めた時の印") or {}).get("切り替え"), ensure_ascii=False,
                                                   sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
