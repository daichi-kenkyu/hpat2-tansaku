# -*- coding: utf-8 -*-
"""決まった評価の指紋を、取っておいた値（shimon_kitai.json）と比べる。

何のためか: Python の版（3.9 と 3.12）と計算機（この PC と計算ノード）をまたいで、評価の結果が 1 ビットまで同じかを、
試験で確かめる（取っておいた値は、どこか 1 か所で取った物。ほかの版・計算機で、この試験が通れば、同じ結果）。
指紋は、約束のファイルと作り物の例のファイルに依る。取った時と違うファイルなら、比べずに、試験を飛ばす
（飛ばした時は、scripts/shimon.py --kitai で取り直す）。ファイルの指紋は、改行の形（CRLF・LF）に依らない。
環境変数 TANSAKU_SHIMON_KANARAZU を 1 にすると、飛ばさずに、落とす（別の計算機で、必ず比べたいとき）。
値は、どれも作り物。
"""
import io
import json
import os
import unittest

from . import kyotsu  # noqa: F401  （部品の場所を探す）
from tansaku import kakunin

KITAI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shimon_kitai.json")
KANARAZU = "TANSAKU_SHIMON_KANARAZU"


class TestShimon(unittest.TestCase):
    def _tobasu(self, why):
        if os.environ.get(KANARAZU) == "1":
            self.fail(why)
        self.skipTest(why)

    def test_fingerprints_match_the_recorded_ones(self):
        if not os.path.exists(KITAI):
            self._tobasu("比べる相手のファイルが無い（scripts/shimon.py --kitai で作る）")
        with io.open(KITAI, encoding="utf-8") as f:
            kitai = json.load(f)
        ima = kakunin.yakusoku_no_shimon()
        if any(kitai.get(name) != v for name, v in ima.items()) or kitai.get("探索の版") != kakunin.mae_oki()["探索の版"]:
            self._tobasu("約束か、作り物の例か、探索の版が、指紋を取った時と違う（取り直す）")
        self.assertEqual(kakunin.keisan(), kitai["指紋"])


if __name__ == "__main__":
    unittest.main()
