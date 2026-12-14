# -*- coding: utf-8 -*-
"""前の測り（hakaru_jun.py の結果のファイル）から、問われた鍵の数を、版 0.6 の数え方（選択肢ごとにまとめて平均してから、
選択肢の間で平均。X34 の Z09 の (1)(2)）で出し直す。新しいジョブは要らない。

版 0.5 の結果のファイルには、島ごとの選択肢の位置が書いていない。島 i の選択肢の位置は、--waku-shurui を渡した測りでは
i % 選択肢の数 なので、選択肢の数を --n-opt で渡す（2026-12-04 の測り〔ジョブ 177109〕は、選択肢 3。統括の採否 Z09 の (2)）。
出す物は、数だけ（鍵の数と、1 巡の秒の真ん中。時間の値は無い）。

使い方: python3 -X utf8 -B jun_naoshi.py --jun <jun_…json> --n-opt 3
"""
import argparse
import io
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
BUHIN = os.path.abspath(os.path.join(HERE, os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

import importlib.util   # noqa: E402


def _hakaru_jun():
    spec = importlib.util.spec_from_file_location("_hakaru_jun", os.path.join(HERE, "hakaru_jun.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--jun", required=True)
    p.add_argument("--n-opt", type=int, required=True)
    a = p.parse_args(argv)
    with io.open(a.jun, encoding="utf-8") as f:
        d = json.load(f)
    kos = d["島ごと"]
    mean, per = _hakaru_jun().toi_no_heikin(kos, a.n_opt)
    out = {"もとのファイル": os.path.basename(a.jun), "選択肢の数": a.n_opt,
           "島ごとの問われた鍵の数": [k.get("問われた鍵の数") for k in kos],
           "選択肢ごとの平均": per, "選択肢ごとの平均の平均": None if mean is None else round(mean, 2),
           "版 0.5 の数え方（島の真ん中）": d.get("問われた鍵の数の真ん中"),
           "問われた鍵を回す巡の1巡の秒の真ん中（変えない）": d.get("問われた鍵を回す巡の1巡の秒の真ん中")}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
