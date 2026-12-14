# -*- coding: utf-8 -*-
"""1 つの島を回すジョブの入口（中身は tansaku/iriguchi.py の main_shima）。

使い方（cd しなくてよい）:
    PYTHONIOENCODING=utf-8 <python> -X utf8 -B <この台本> --model <モジュール>:<クラス> --seed <数> --out <フォルダ>
        [--workers 数] [--hours 時間] [--model-root 場所] [--yakusoku 場所] [--jk 値の JSON] [--jikantai 名前]
        [--settei 探索の決めの JSON] [--hajime tooshi|kara] [--kotei 固定する行の表] [--max-jun 数]
"""
import os
import sys

sys.dont_write_bytecode = True
BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import iriguchi   # noqa: E402

if __name__ == "__main__":
    sys.exit(iriguchi.main_shima(sys.argv[1:]))
