# -*- coding: utf-8 -*-
"""入口（中身は tansaku/iriguchi.py の main_mitsumori）。引数は --help で見る。cd しなくてよい。"""
import os
import sys

sys.dont_write_bytecode = True
BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import iriguchi   # noqa: E402

if __name__ == "__main__":
    sys.exit(iriguchi.main_mitsumori(sys.argv[1:]))
