# -*- coding: utf-8 -*-
"""速さと大きさの測りの台本（scripts/hakaru_hayasa.py）の試験。値は、どれも作り物。

確かめること: 台本が通ること。結果の JSON の項目が、決めた項目（計算の速さと大きさ）だけで、シミュレーションの中の時間の
値（目的の値・平均など）や、鍵・選択肢の名前が出ていないこと。作り物でない値の JSON は受け付けないこと。
"""
import io
import json
import os
import re
import subprocess
import sys
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import toi, yakusoku
from tansaku.hyo import Hyo

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "hakaru_hayasa.py")

# 出てよい項目（この試験のために、台本とは別に書いた一覧）
YOI = {
    "a", "b", "c", "d", "aの秒", "bの秒", "cの秒", "dの秒", "合計の秒", "python", "モデル", "モデルのコード", "ファイルの数", "指紋",
    "何の測りか", "作り物の値", "引数", "探索の版", "測った時刻", "約束の指紋", "計算機のCPUの数", "通しを終えられる表がある",
    "dake", "n_a", "n_toi", "oboe_kouho", "oboe_runs", "shima_byo", "shima_jun", "workers_list",
    "既定の作戦", "通しを終えられる表", "中央", "数", "最大", "最小", "途中で終えた本数",
    "一覧", "増やす関係の数", "数の選択肢の数", "行の数", "選択肢の数", "鍵に＊のある行", "区間の数", "一覧が読めなかった",
    "問い（既定の作戦）", "問い（通しを終えられる表）", "まれな鍵の数（半分より少ない走りで問われた）", "一覧を足した鍵の数",
    "問われた鍵の数", "戦闘ごとの鍵の数", "戦闘の数", "数の選択肢を持つ鍵の数", "種類ごとの鍵の数", "走り",
    "鍵ごとの問われた回数", "鍵ごとの選択肢の数", "鍵を 1 つずつ回す候補の数（1 巡分の合計）",
    "出口の状態の保存した形の長さの平均", "忘れた回数", "測ったバイト／葉", "測った値 ÷ 見積もり", "葉の数", "表の数",
    "見積もりのバイト／葉", "走りの数",
    "1巡の秒", "エラーの種類と件数", "候補の数", "働き手が模擬していた割合（回した秒 × 働き手の数に対して）",
    "働き手が模擬していた秒の合計", "働き手の数", "働き手を待っていた秒", "働き手を立てる秒", "問いの模擬の本数",
    "問いを集める秒", "回した秒", "巡の数", "模擬した区間の数", "模擬の本数", "段", "省けた区間の数", "覚えている結果",
    "親のプロセスの秒（回した秒 − 待っていた秒）", "警告の種類と件数", "通しの本数／秒", "頼みの種類ごと", "回数", "秒",
    "曲線", "確かめ直し", "罰", "止まった",
}
DAN = re.compile(r"段[0-9]+（[0-9]+ 本）")


def _keys(x, out):
    if isinstance(x, dict):
        for k, v in x.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(x, list):
        for v in x:
            _keys(v, out)


class TestHayasa(unittest.TestCase):
    def _run(self, args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", SCRIPT] + args, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env)
        lines = p.stdout.decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1, msg=p.stderr.decode("utf-8", "replace")[-800:])
        return p.returncode, json.loads(lines[0])

    def test_only_speed_and_size_come_out(self):
        d = kyotsu.ichiji()
        code, y = self._run(["--model", kyotsu.TOY, "--out", d, "--workers-list", "0,2", "--shima-jun", "2",
                             "--shima-byo", "60", "--n-a", "3", "--n-toi", "3", "--oboe-runs", "2", "--oboe-kouho", "3"])
        self.assertEqual((code, y["終わり方"]), (0, "終わり"))
        self.assertEqual(set(y), {"終わり方", "ファイル", "合計の秒"})
        with io.open(os.path.join(d, y["ファイル"]), encoding="utf-8") as f:
            text = f.read()
        res = json.loads(text)
        for part in ("a", "b", "c", "d"):
            self.assertNotIn("止まった", res[part] if isinstance(res[part], dict) else {}, msg=part)
        self.assertEqual([x["働き手の数"] for x in res["d"]], [0, 2])
        self.assertTrue(all(x["巡の数"] == 2 for x in res["d"]))
        names = set()
        _keys(res, names)
        extra = {k for k in names if k not in YOI and k not in A.KIND_NAMES and not DAN.fullmatch(k)}
        self.assertEqual(extra, set())
        # 鍵や選択肢の名前（作り物の例で問われる物。約束の決まった名前と種類の名前は除く）が、どこにも出ていない
        model = yakusoku.moderu(kyotsu.TOY)
        t = toi.atsumeru(model, Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(4))
        kotei = set(A.KIND_NAMES)
        for opts in A.FIXED_OPTIONS.values():
            kotei.update(opts)
        for key in t.kagi():
            if key not in kotei:                  # 欄の無い鍵（例: 最初のポケモン）は、種類の名前そのもの
                self.assertNotIn(key, text)
            for part in key.split("/")[1:]:
                if part not in kotei:
                    self.assertNotIn(part, text, msg="鍵の欄の名前が出ている")
            for o in t.sentakushi[key]:
                if o not in kotei and len(o) >= 2:
                    self.assertNotIn(o, text, msg="選択肢の名前が出ている")
        self.assertNotIn("目的", text)
        self.assertNotIn("平均（罰つき）", text)

    def test_refuses_real_values(self):
        d = kyotsu.ichiji()
        jp = os.path.join(d, "hontou.json")
        data = kyotsu.jk_data()
        data["作り物"] = False
        with io.open(jp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        code, y = self._run(["--model", kyotsu.TOY, "--out", d, "--jk", jp, "--dake", "a"])
        self.assertEqual(code, 4)


if __name__ == "__main__":
    unittest.main()
