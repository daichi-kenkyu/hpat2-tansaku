# -*- coding: utf-8 -*-
"""人の側の時間の値のファイルを作る（決め 14。中身は tansaku/jk_tsukuri.py）。cd しなくてよい。

使い方:
  確かめ（列の名前と行の数だけを出す。中身は出さない）:
    python3 -X utf8 -B jk_wo_tsukuru.py --kata <型の入力.csv の写し> --miru
  作る（上書きしない。標準出力は、数だけの 1 行）:
    python3 -X utf8 -B jk_wo_tsukuru.py --atai <その 1 の 2 節の値の JSON> --kata <型の入力.csv の写し> --out <書く JSON>
        [--wakaranai-wa-chijimu] [--tsukurimono]
  値の JSON の形: {"2-1": {"下": 0.2, "中央": 0.3, "上": 0.5}, …, "2-8": {…}, "2-9": 4}
"""
import argparse
import io
import json
import os
import sys

sys.dont_write_bytecode = True
BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import jk_tsukuri   # noqa: E402


def main(argv):
    p = argparse.ArgumentParser(description="人の側の時間の値のファイルを作る")
    p.add_argument("--kata", required=True)
    p.add_argument("--atai", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--miru", action="store_true")
    p.add_argument("--wakaranai-wa-chijimu", action="store_true", help="押すと縮むが「分からない」の型を、縮むと数える")
    p.add_argument("--tsukurimono", action="store_true", help="作り物の印を付ける（試し用）")
    try:
        a = p.parse_args(argv)
        if a.miru:
            out = jk_tsukuri.miru(a.kata)
        else:
            if not a.atai or not a.out:
                raise ValueError("--atai と --out が要る")
            with io.open(a.atai, encoding="utf-8") as f:
                atai = json.load(f)
            data, out = jk_tsukuri.tsukuru(atai, a.kata, a.wakaranai_wa_chijimu, a.tsukurimono)
            jk_tsukuri.kaku(a.out, data)
            out["終わり方"] = "書いた"
    except Exception as e:
        sys.stdout.write(json.dumps({"終わり方": "入口の誤り", "種類": type(e).__name__}, ensure_ascii=False) + "\n")
        return 4
    sys.stdout.write(json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
