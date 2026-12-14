# -*- coding: utf-8 -*-
"""島の結果を集めて、最後の選びをする入口（中身は tansaku/iriguchi.py の main_saigo）。

使い方（cd しなくてよい）:
    PYTHONIOENCODING=utf-8 <python> -X utf8 -B <この台本> --model <モジュール>:<クラス> --seed <数> --out <フォルダ>
        --shima <島のフォルダ> [<島のフォルダ> …] [--n 本数] [--workers 数] [--mikan-max 割合] [--jk 値の JSON]
"""
import os
import sys

sys.dont_write_bytecode = True
BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import iriguchi   # noqa: E402

if __name__ == "__main__":
    sys.exit(iriguchi.main_saigo(sys.argv[1:]))
