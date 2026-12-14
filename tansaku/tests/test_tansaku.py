# -*- coding: utf-8 -*-
"""探索（tansaku.py）・変え方（henkou.py）・最後の選び（erabu.py）・入口（iriguchi.py）の要の試験。値は、どれも作り物。

確かめること（依頼文 4-7 のうち、統括が先に頼んだ物）:
- 同じ種なら、同じ結果（種を替えると、変わる）。
- プロセスの数を変えても、同じ結果。
- 途中から再開しても、通して回したのと同じ結果。
- 小さく切った問題を全部数え上げた答えと、探索の答えが合う（新しい乱数の組で、差が偶然の幅に入るか、同じ表）。
"""
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import erabu, heiretsu, henkou, hyoka as H, tansaku, toi, yakusoku
from tansaku.hyo import Hyo

ST = {"段の本数": [8, 32], "残す数": [6], "確かめの本数": 32, "でたらめの数": 6, "巡の上限": 10, "仕上げの巡の上限": 2,
      "曲線の本数": 32, "罰の本数": 32}
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")


def shima(n_workers, seed, max_jun=None, jotai=None, settei=None, gyo=None, hajime=None):
    model = yakusoku.moderu(kyotsu.TOY)
    with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), n_workers) as nb:
        st = tansaku.TansakuSettei(settei or ST)
        rows = list(T.THROUGH_ROWS) if hajime is None else hajime
        batsu = tansaku.batsu_wo_kimeru(nb, rows, st["罰の本数"], st["罰の余裕"])
        sh = tansaku.Shima(nb, model, seed, st, gyo or henkou.GyoSettei(), batsu, rows, model.catalog()[1],
                           model.catalog()[0])
        if jotai is not None:
            sh.jotai = json.loads(json.dumps(jotai))
        sh.mawasu(None, None, max_jun)
        return sh


class TestHenkou(unittest.TestCase):
    def setUp(self):
        self.model = yakusoku.moderu(kyotsu.TOY)
        self.t = toi.atsumeru(self.model, Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(4))

    def test_candidates_are_valid_and_within_limits(self):
        gyo = henkou.GyoSettei(gyo_max=12, joken_max=1)
        hk = henkou.Henkou(self.t, gyo, self.model.catalog()[1])
        self.assertTrue(hk.keys)
        sai = henkou.Sai("試験", 1)
        n = 0
        for _ in range(300):
            c = hk.detarame(list(T.THROUGH_ROWS), sai, 1 + sai.below(3))
            if c is None:
                continue
            n += 1
            A.Policy(c)                                   # 約束の形の検査を通る
            self.assertTrue(hk.seigen_ok(c))
            self.assertLessEqual(len(c), 12)
        self.assertGreater(n, 100)
        for key in hk.keys:
            for c in hk.kagi_no_kouho(list(T.THROUGH_ROWS), key):
                A.Policy(c)

    def test_same_seed_same_candidates_and_fixed_keys(self):
        key0 = self.t.kagi()[0]
        gyo = henkou.GyoSettei(kotei=[key0])
        hk = henkou.Henkou(self.t, gyo)
        self.assertNotIn(key0, hk.keys)
        a = [hk.detarame(list(T.THROUGH_ROWS), henkou.Sai("x", 5), 2) for _ in range(1)]
        b = [hk.detarame(list(T.THROUGH_ROWS), henkou.Sai("x", 5), 2) for _ in range(1)]
        self.assertEqual(a, b)

    def test_numeric_grid(self):
        hk = henkou.Henkou(self.t, henkou.GyoSettei(kizami=(1, 2, 5, 10)))
        self.assertEqual(hk.kizami(7), [1, 2, 5, 7])
        self.assertEqual(hk.kizami(10), [1, 2, 5, 10])
        self.assertEqual(hk.kizami(1), [1])


class TestShima(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = shima(0, 11)

    def test_it_improves_and_ends(self):
        j = self.a.jotai
        self.assertEqual(j["段"], "終わり")
        self.assertGreater(j["入れ替えた数"], 0)
        self.assertLess(j["曲線"][-1][2], j["曲線"][0][2])
        self.assertEqual(j["エラー"], {})
        A.Policy(self.a.saiyo())

    def test_same_seed_same_result(self):
        b = shima(0, 11)
        self.assertEqual(b.jotai, self.a.jotai)
        c = shima(0, 12)
        self.assertNotEqual(c.jotai["曲線"], self.a.jotai["曲線"])

    def test_workers_do_not_change_result(self):
        b = shima(3, 11)
        self.assertEqual(b.jotai, self.a.jotai)

    def test_resume_gives_same_result(self):
        half = shima(0, 11, max_jun=7)
        self.assertFalse(half.owatta())
        saved = json.loads(json.dumps(half.jotai, ensure_ascii=False))      # 途中の保存（JSON）を通す
        rest = shima(2, 11, jotai=saved)
        self.assertEqual(rest.jotai, self.a.jotai)

    def test_save_and_load_file(self):
        d = kyotsu.ichiji()
        try:
            path = os.path.join(d, "tochu.json")
            self.a.hozon(path)
            sh = shima(0, 11, max_jun=0)
            sh.saikai(path)
            self.assertEqual(sh.jotai, self.a.jotai)
            other = shima(0, 99, max_jun=0)
            self.assertRaises(ValueError, other.saikai, path)          # 元の種が違えば、読まない
        finally:
            pass   # 一時フォルダは消さない（研究の決まり §1.3）。場所は環境変数 TANSAKU_TMP で決める


class TestKazoeage(unittest.TestCase):
    """小さく切った問題（2 択の鍵を 4 つ）を全部数え上げた最良と、探索の答えが合うか。"""

    def test_search_matches_enumeration(self):
        model = yakusoku.moderu(kyotsu.TOY)
        base = list(T.THROUGH_ROWS)
        t = toi.atsumeru(model, Hyo(base, A), kyotsu.SEED, range(8))
        # 選択肢が 2 つで、数の選択肢の無い鍵を、問われた順に 4 つ（名前は、問われた物から取る。書き込まない）
        keys = [k for k in t.kagi() if len(t.sentakushi[k]) == 2 and not t.kazu[k]
                and not k.startswith("戦闘の手") and not k.startswith("次に出す")][:4]
        self.assertEqual(len(keys), 4)
        kinds = sorted(set(k.split("/")[0] for k in keys))
        moto = [r for r in base if r[0] not in keys]
        tables = []
        for combo in itertools.product(*[list(t.sentakushi[k]) for k in keys]):
            tables.append(moto + [(k, "いつも", None, o, 0) for k, o in zip(keys, combo)])
        n = 256
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            st = tansaku.TansakuSettei(dict(ST, **{"段の本数": [16, 64], "確かめの本数": 64, "でたらめの数": 0}))
            batsu = tansaku.batsu_wo_kimeru(nb, base, st["罰の本数"], st["罰の余裕"])
            # 探索: 変えてよいのは、この 4 つの鍵の種類だけ。ほかの鍵は固定
            others = [k for k in t.kagi() if k not in keys]
            gyo = henkou.GyoSettei(shurui=kinds, kotei=others)
            # 一覧（catalog）を渡す: まれにしか問われない鍵も、一覧から試せる（渡さないと、この試験は落ちた。記録 3-3）
            sh = tansaku.Shima(nb, model, 5, st, gyo, batsu, moto, (), model.catalog()[0])
            sh.mawasu()
            found = sh.saiyo()
            # 新しい乱数の組で、数え上げた最良と比べる
            seed = H.kumi_no_tane(4242, "最後の選び", 0)
            res, bad = nb.hyoka(tables + [found], seed, range(n))
            self.assertEqual(bad, {})
            vals = [H.mokuteki(r, batsu) for r in res[:-1]]
            ibest = min(range(len(vals)), key=lambda i: vals[i])
            d = H.sa(res[-1], res[ibest], batsu)
            same = H.sa(res[-1], res[ibest], batsu)["すべて0"]
            self.assertTrue(same or d["差の平均"] <= 2.0 * d["標準誤差"],
                            msg="探索の答えが、数え上げた最良より、偶然の幅を超えて悪い")


class TestSaigo(unittest.TestCase):
    def test_final_choice(self):
        a = shima(0, 11)
        b = shima(0, 12)
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 2) as nb:
            out, rows = erabu.saigo_no_erabi(nb, A, [("島0", a.saiyo()), ("島1", b.saiyo()), ("島2", a.saiyo())],
                                             7, 200, a.batsu)
        self.assertIsNotNone(rows)
        self.assertEqual(out["島の数"], 3)
        self.assertEqual(len(out["候補"]), 3 if Hyo(a.saiyo(), A).shimon() != Hyo(b.saiyo(), A).shimon() else 2)
        self.assertIn("B0", out["候補"][-1]["出所"])
        chosen = [c for c in out["候補"] if c["表の指紋"] == out["選んだ表の指紋"]][0]
        self.assertFalse(chosen["上限を超えた"])
        self.assertTrue(all(c["平均（罰つき）"] >= chosen["平均（罰つき）"] for c in out["候補"]
                            if c["評価できた"] and not c["上限を超えた"]))


class TestIriguchi(unittest.TestCase):
    """入口（台本）を別のプロセスで走らせ、時間切れの後に続きから再開しても、通しと同じ表になること。標準出力は 1 行だけ。"""

    def _run(self, script, args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(SCRIPTS, script)] + args,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        lines = p.stdout.decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1, msg=p.stderr.decode("utf-8", "replace")[-500:])
        return p.returncode, json.loads(lines[0])

    def test_job_resume_and_final(self):
        d = kyotsu.ichiji()
        try:
            sp = os.path.join(d, "st.json")
            with io.open(sp, "w", encoding="utf-8") as f:
                json.dump(ST, f, ensure_ascii=False)
            common = ["--model", kyotsu.TOY, "--settei", sp, "--workers", "2"]
            code, y = self._run("shima.py", common + ["--seed", "11", "--out", os.path.join(d, "s1"), "--max-jun", "5"])
            self.assertEqual((code, y["終わり方"]), (2, "巡の数"))
            code, y = self._run("shima.py", common + ["--seed", "11", "--out", os.path.join(d, "s1")])
            self.assertEqual((code, y["終わり方"]), (0, "終わり"))
            code, y = self._run("shima.py", common + ["--seed", "11", "--out", os.path.join(d, "s2")])
            self.assertEqual(code, 0)
            with io.open(os.path.join(d, "s1", "saiyo.tsv"), encoding="utf-8") as f1, \
                    io.open(os.path.join(d, "s2", "saiyo.tsv"), encoding="utf-8") as f2:
                self.assertEqual(f1.read(), f2.read())
            with io.open(os.path.join(d, "s1", "kekka.json"), encoding="utf-8") as f:
                k1 = json.load(f)
            with io.open(os.path.join(d, "s2", "kekka.json"), encoding="utf-8") as f:
                k2 = json.load(f)
            self.assertEqual(k1["曲線"], k2["曲線"])
            self.assertTrue(k1["作り物の値"])
            self.assertIsNotNone(k1["モデルのコード"]["指紋"])
            # 探索の決め（と罰）を渡し忘れると、島は外れる（決め 11）
            code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--out", os.path.join(d, "f0"),
                                             "--n", "100", "--shima", os.path.join(d, "s1"), os.path.join(d, "s2")])
            self.assertEqual(y["外した島"], {"探索の決めが違う": 2})
            code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--out", os.path.join(d, "f"),
                                             "--settei", sp, "--n", "100",
                                             "--shima", os.path.join(d, "s1"), os.path.join(d, "s2"),
                                             os.path.join(d, "nai")])
            self.assertEqual((code, y["終わり方"]), (0, "選んだ"))
            self.assertEqual(y["同じ表の島の割合"], 1.0)
            self.assertEqual(y["外した島"], {"結果が無い": 1})          # 結果の無い島は、外して数える（決め 7）
            with io.open(os.path.join(d, "f", "kekka.json"), encoding="utf-8") as f:
                fk = json.load(f)
            self.assertEqual([c["出所"] for c in fk["候補"]][-1][-1], "B0")
            self.assertTrue(any("T0" in c["出所"] for c in fk["候補"]))   # T0 も候補（決め 6）
            self.assertIn("T0との差", fk)
            for c in fk["候補"]:
                self.assertIn("仮の値を当てた回数", c)
                self.assertIn("0秒のまま数えた回数", c)
            code, y = self._run("shima.py", ["--model", "api.example_toy:無いモデル", "--seed", "1",
                                             "--out", os.path.join(d, "s3")])
            self.assertNotEqual(code, 0)
        finally:
            pass   # 一時フォルダは消さない（研究の決まり §1.3）。場所は環境変数 TANSAKU_TMP で決める


if __name__ == "__main__":
    unittest.main()


class TestIriguchi2(unittest.TestCase):
    """区切り 2 で足した入口: 見積もり・幅で評価し直す・でたらめな出発点・でたらめの最良。"""

    _run = TestIriguchi._run

    def test_estimate_width_and_baselines(self):
        d = kyotsu.ichiji()
        sp = os.path.join(d, "st.json")
        with io.open(sp, "w", encoding="utf-8") as f:
            json.dump(ST, f, ensure_ascii=False)
        common = ["--model", kyotsu.TOY, "--settei", sp, "--workers", "2"]
        code, y = self._run("shima.py", common + ["--seed", "11", "--out", os.path.join(d, "s1")])
        self.assertEqual(code, 0)
        # でたらめな出発点（B4）。同じ種なら同じ出発点・同じ結果
        code, y = self._run("shima.py", common + ["--seed", "21", "--hajime", "detarame", "--out", os.path.join(d, "b4a")])
        self.assertEqual(code, 0)
        code, y = self._run("shima.py", common + ["--seed", "21", "--hajime", "detarame", "--out", os.path.join(d, "b4b")])
        with io.open(os.path.join(d, "b4a", "kekka.json"), encoding="utf-8") as f:
            ka = json.load(f)
        with io.open(os.path.join(d, "b4b", "kekka.json"), encoding="utf-8") as f:
            kb = json.load(f)
        self.assertEqual(ka["曲線"], kb["曲線"])
        self.assertEqual(ka["出発点"], "detarame")
        # 同じ本数で、でたらめに作った作戦の中の最良
        code, y = self._run("shima.py", common + ["--seed", "31", "--hoshiki", "detarame_no_sairyo", "--yosan",
                                                  str(ka["模擬の本数"]), "--out", os.path.join(d, "rnd")])
        self.assertEqual((code, y["終わり方"]), (0, "終わり"))
        self.assertGreaterEqual(y["模擬の本数"], ka["模擬の本数"])
        code, y = self._run("shima.py", common + ["--seed", "31", "--hoshiki", "detarame_no_sairyo",
                                                  "--out", os.path.join(d, "rnd2")])
        self.assertEqual(code, 4)                       # --yosan が無ければ、入口の誤り
        # 最後の選び → 見積もり
        code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--out", os.path.join(d, "f"), "--n", "100",
                                         "--settei", sp,
                                         "--shima", os.path.join(d, "s1"), os.path.join(d, "b4a"), os.path.join(d, "rnd")])
        self.assertEqual(code, 0)
        # 比べる相手は、候補にしない。でたらめな出発点の島も、出発点が違うので外す（版 0.6。Z07）
        self.assertEqual(y["外した島"], {"探索の結果でない": 1, "出発点か変えてよい種類が違う": 1})
        code, y = self._run("mitsumori.py", ["--model", kyotsu.TOY, "--seed", "3", "--out", os.path.join(d, "m"),
                                             "--n", "120", "--hyo", os.path.join(d, "f", "saiyo.tsv"), "--workers", "2"])
        self.assertEqual((code, y["終わり方"], y["本数"]), (0, "書いた", 120))
        self.assertEqual(set(y), {"終わり方", "本数", "途中で終えた本数", "T0を評価できた"})   # 標準出力に、時間の値を出さない
        self.assertTrue(y["T0を評価できた"])
        with io.open(os.path.join(d, "m", "mitsumori.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(len(m["本ごと"]["時間（罰なし）"]), 120)
        self.assertEqual(len(m["区間ごと（入った本だけ）"]), 3)
        self.assertEqual(m["組"], "見積もり")
        # 見積もりの組は、最後の選びの組と重ならない（同じ表・同じ本数でも、走りの値が違う）
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            rows = [tuple(r) for r in A.parse_policy(io.open(os.path.join(d, "f", "saiyo.tsv"), encoding="utf-8").read())]
            r_sel, _ = nb.hyoka([rows], H.kumi_no_tane(3, "最後の選び", 0), range(120))
        self.assertNotEqual(r_sel[0].T, m["本ごと"]["時間（罰なし）"])
        # 幅で評価し直す
        code, y = self._run("haba.py", ["--model", kyotsu.TOY, "--seed", "3", "--out", os.path.join(d, "h"), "--n", "100",
                                        "--settei", sp,
                                        "--shima", os.path.join(d, "s1"), os.path.join(d, "b4a"), "--workers", "2"])
        self.assertEqual((code, y["終わり方"]), (0, "書いた"))
        with io.open(os.path.join(d, "h", "haba.json"), encoding="utf-8") as f:
            h = json.load(f)
        names = [x["位置"] for x in h["位置ごと"]]
        self.assertEqual(names[:3], ["中央", "全部を下", "全部を上"])
        self.assertIn("仮の値:上", names)
        self.assertTrue(h["位置ごと"][0]["中央と同じ表"])
        n_t = len(h["表"])
        self.assertTrue(all(len(x["目的の値"]) == n_t for x in h["位置ごと"]))
        lo = h["位置ごと"][1]["目的の値"]
        hi = h["位置ごと"][2]["目的の値"]
        self.assertTrue(all(lo[i] < hi[i] for i in range(n_t)))       # 全部を下 ＜ 全部を上（同じ模擬で）


class TestKatachi(unittest.TestCase):
    def test_forms_run_and_differ(self):
        out = {}
        for katachi in ("混ぜる", "鍵だけ", "でたらめだけ"):
            st = dict(ST, **{"形": katachi, "仕上げ": False, "模擬の上限": 3000})
            out[katachi] = shima(0, 11, settei=st).jotai
            self.assertEqual(out[katachi]["段"], "終わり")
        self.assertNotEqual(out["混ぜる"]["曲線"], out["鍵だけ"]["曲線"])
        self.assertRaises(ValueError, tansaku.TansakuSettei, {"形": "知らない形"})


class TestKugiri4(unittest.TestCase):
    """区切り 4 の直し: 出発点が上限を超えるときの許し、島の分け方（--waku）、上限を超えたときの最後の選び、
    通しを終えられる表が無いモデルでは罰の数を決めずに止まること、でたらめの変え方が問われた鍵に寄ること。"""

    _run = TestIriguchi._run

    def test_start_table_allowance(self):
        model = yakusoku.moderu(kyotsu.TOY)
        base = list(T.THROUGH_ROWS)
        t = toi.atsumeru(model, Hyo(base, A), kyotsu.SEED, range(4))
        gyo = henkou.GyoSettei(gyo_max=2, joken_max=0)
        hk = henkou.Henkou(t, gyo)
        n0 = sum(len(hk.kagi_no_kouho(base, k)) for k in hk.keys)
        gyo.kijun_wo_oku(base)
        hk = henkou.Henkou(t, gyo)
        n1 = sum(len(hk.kagi_no_kouho(base, k)) for k in hk.keys)
        self.assertGreater(n1, n0)
        self.assertEqual(gyo.kiroku()["出発点の行の数"], len(base))
        for k in hk.keys:
            for c in hk.kagi_no_kouho(base, k):
                self.assertTrue(len(c) <= len(base) + 1)

    def test_random_ops_prefer_asked_keys(self):
        model = yakusoku.moderu(kyotsu.TOY)
        t = toi.atsumeru(model, Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(4))
        hk = henkou.Henkou(t, henkou.GyoSettei(), (), model.catalog()[0])
        self.assertLess(len(hk.toikeys), len(hk.keys))
        sai = henkou.Sai("寄り", 1)
        picks = [hk._kagi_wo_erabu(sai) for _ in range(2000)]
        share = sum(1 for k in picks if k in hk.toikeys) / len(picks)
        want = henkou.TOI_WARIAI + (1 - henkou.TOI_WARIAI) * len(hk.toikeys) / len(hk.keys)
        self.assertAlmostEqual(share, want, delta=0.04)

    def test_final_choice_when_all_exceed(self):
        a = shima(0, 11)
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            out, rows = erabu.saigo_no_erabi(nb, A, [("島0", a.saiyo())], 7, 60, a.batsu, -1.0)
            self.assertIsNone(rows)
            out, rows = erabu.saigo_no_erabi(nb, A, [("島0", a.saiyo())], 7, 60, a.batsu, -1.0, koeta="saisho")
            self.assertIsNotNone(rows)
            self.assertTrue(out["上限を超えた中から選んだ"])
            self.assertRaises(ValueError, erabu.saigo_no_erabi, nb, A, [], 7, 10, a.batsu, 0.01, "平均", None, "なにか")

    def test_waku_and_no_through_rows(self):
        d = kyotsu.ichiji()
        sp = os.path.join(d, "st.json")
        with io.open(sp, "w", encoding="utf-8") as f:
            json.dump(dict(ST, **{"巡の上限": 3, "仕上げ": False}), f, ensure_ascii=False)
        common = ["--model", kyotsu.TOY, "--settei", sp, "--workers", "0", "--seed", "5"]
        code, y = self._run("shima.py", common + ["--waku", "最初のポケモン:1", "--out", os.path.join(d, "w1")])
        self.assertEqual(code, 0)
        with io.open(os.path.join(d, "w1", "kekka.json"), encoding="utf-8") as f:
            k = json.load(f)
        self.assertEqual(k["枠"]["選んだ位置"], 1)
        self.assertGreater(k["枠"]["選択肢の数"], 1)
        self.assertIn("入れ替えた時の模擬の本数", k)
        self.assertIn("罰のもとの模擬で途中で終えた本数", k["罰"])
        rows = A.parse_policy(io.open(os.path.join(d, "w1", "saiyo.tsv"), encoding="utf-8").read())
        fixed = [r for r in rows if r[0] == "最初のポケモン"]
        self.assertEqual(len(fixed), 1)
        code, y = self._run("shima.py", common + ["--waku", "最初のポケモン:4", "--out", os.path.join(d, "w4")])
        rows4 = A.parse_policy(io.open(os.path.join(d, "w4", "saiyo.tsv"), encoding="utf-8").read())
        n = k["枠"]["選択肢の数"]
        same = [r for r in rows4 if r[0] == "最初のポケモン"][0][3] == fixed[0][3]
        self.assertEqual(same, 4 % n == 1)
        code, y = self._run("shima.py", common + ["--waku", "店:0", "--out", os.path.join(d, "w5")])
        self.assertEqual(code, 4)                      # 一覧に鍵が 1 つだけではない種類は、入口の誤り
        code, y = self._run("shima.py", ["--model", "tansaku.tsukurimono.shukai:ShukaiModel", "--settei", sp,
                                         "--seed", "5", "--out", os.path.join(d, "nt")])
        self.assertEqual((code, y["終わり方"]), (3, "止まった:ValueError"))   # 通しを終えられる表が無い
