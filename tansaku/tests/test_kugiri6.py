# -*- coding: utf-8 -*-
"""版 0.6（封じる前の点検 X34 の統括の採否 Z01〜Z31）の直しの試験。値は、どれも作り物。

確かめること: 候補にする島の終わり方（Z01）／途中の保存の始めた時の印と、初回の止まり（Z02）／形の決めの照らし（Z07）／
足した型の pre_ の入れ先（Z12）／判定の式と「その時点の作戦が無い」（Z15・Z31）／入口の字止め（Z16）／モデルの指紋が
.py 以外も見ること（Z18）／壊れた結果・表を外すこと（Z19）／前の選びの表を退け、成らなければ後ろの入口が止まること（Z20）／
枠が足りないときの NUMA の数（Z21）／仕上げの並びの固定（Z22）／エラーの件数（Z26）／当てる値が作れなかった回数（Z28）／
見積もりの T0 との差（Z29）／一覧が読めないと止まること（Z30）／ちょうど 1% の境目と、値の 8 つの行き先（Z31）／残りの時間の口（Z03）。
"""
import io
import json
import os
import shutil
import subprocess
import sys
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import erabu, heiretsu, henkou, hyoka as H, iriguchi, jikkosha, jk_tsukuri, tansaku, yakusoku
from tansaku.hyo import Hyo
from .test_tansaku import ST, SCRIPTS, TestIriguchi


def _kaku(path, obj):
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def _yomu(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


class TestShimaAtsume(unittest.TestCase):
    """島を 2 本回し、写しを壊して、最後の選び・途中の作戦の評価が、理由つきで外すかを見る。"""
    _run = TestIriguchi._run

    @classmethod
    def setUpClass(cls):
        cls.d = kyotsu.ichiji()
        cls.sp = os.path.join(cls.d, "st.json")
        _kaku(cls.sp, ST)
        run = TestIriguchi._run.__get__(TestIriguchi())
        cls.s = {}
        for s in (11, 12):
            out = os.path.join(cls.d, "s%d" % s)
            code, y = run("shima.py", ["--model", kyotsu.TOY, "--settei", cls.sp, "--workers", "0", "--seed", str(s),
                                       "--waku", "最初のポケモン:%d" % (s - 1), "--jiten", "0.5", "--jiten-made", "1",
                                       "--shokai", "--out", out])
            assert code == 0, y
            cls.s[s] = out

    def _utsusu(self, s, name):
        dst = os.path.join(self.d, name)
        shutil.copytree(self.s[s], dst)
        return dst

    def test_owari_and_broken_and_order(self):
        ochita = self._utsusu(11, "ochita")
        k = _yomu(os.path.join(ochita, "kekka.json"))
        k["終わり方"] = "働き手の失敗"
        _kaku(os.path.join(ochita, "kekka.json"), k)
        tomatta = self._utsusu(11, "tomatta")
        k["終わり方"] = "止まった:Fuseigo"
        _kaku(os.path.join(tomatta, "kekka.json"), k)
        kara = self._utsusu(11, "kara")
        _kaku(os.path.join(kara, "kekka.json"), [])
        kawatta = self._utsusu(12, "kawatta")
        with io.open(os.path.join(kawatta, "saiyo.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write(A.format_policy([]))
        jikangire = self._utsusu(12, "jikangire")
        k2 = _yomu(os.path.join(jikangire, "kekka.json"))
        k2["終わり方"] = "時間切れ"
        k2["元の種"] = 13
        _kaku(os.path.join(jikangire, "kekka.json"), k2)
        out = os.path.join(self.d, "f")
        code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "40",
                                         "--koeta-toki", "saisho", "--out", out,
                                         "--shima", jikangire, self.s[12], ochita, tomatta, kara, kawatta, self.s[11]])
        self.assertEqual(code, 0)
        self.assertEqual(y["外した島"], {"終わり方が候補にできない物（働き手の失敗）": 1,
                                       "終わり方が候補にできない物（止まった）": 1, "結果の形が違う": 1,
                                       "表の指紋が合わない": 1})
        fk = _yomu(os.path.join(out, "kekka.json"))
        self.assertEqual([c["種"] for c in fk["候補にした島"]], [11, 12, 13])     # 時間切れの島は候補（Z01）
        self.assertEqual(fk["島の終わり方ごとの数"]["働き手の失敗"], 1)
        # 判定の時点の作戦が、どの島にも無い → 「その時点の作戦が無い」（Z15）
        n1, n2 = self._utsusu(11, "n1"), self._utsusu(12, "n2")
        for d in (n1, n2):
            jt = _yomu(os.path.join(d, "jiten.json"))
            jt["残した時点"] = {}
            _kaku(os.path.join(d, "jiten.json"), jt)
        code, y = self._run("jiten.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "40",
                                         "--ichi-jikan", "0.5", "--out", os.path.join(self.d, "jt"), "--shima", n1, n2])
        self.assertEqual((code, y["判定"]), (0, "その時点の作戦が無い"))
        code, y = self._run("jiten.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "40",
                                         "--ichi-jikan", "1.6", "--out", os.path.join(self.d, "jt2"),
                                         "--shima", self.s[11], self.s[12]])
        self.assertEqual((code, y["判定"]), (0, "その時点が無い"))

    def test_katachi_no_terashi(self):
        gp = os.path.join(self.d, "gyo.json")
        _kaku(gp, {"gyo_max": 7})
        code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--gyo", gp,
                                         "--n", "40", "--koeta-toki", "saisho", "--out", os.path.join(self.d, "fg"),
                                         "--shima", self.s[11], self.s[12]])
        self.assertEqual(y["外した島"], {"形の決めか固定の行が違う": 2})    # Z07

    def test_saigo_moves_old_table_and_mitsumori_checks(self):
        out = os.path.join(self.d, "f3")
        args = ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "40", "--out", out,
                "--shima", self.s[11], self.s[12]]
        code, y = self._run("saigo.py", args + ["--koeta-toki", "saisho"])
        self.assertEqual(code, 0)
        code, y = self._run("mitsumori.py", ["--model", kyotsu.TOY, "--seed", "5", "--settei", self.sp, "--n", "30",
                                             "--saigo", out, "--out", os.path.join(self.d, "m3")])
        self.assertEqual((code, y["T0を評価できた"]), (0, True))
        m = _yomu(os.path.join(self.d, "m3", "mitsumori.json"))
        self.assertIn("差の平均（T0 − 選んだ表）", m["T0との差（見積もりの組）"])      # Z29
        self.assertIn("当てる値が作れなかった回数", m)
        # 版 0.6.3: 選んだ表と T0 の、途中で終えた本数（割合と同じ数え方）
        self.assertAlmostEqual(m["途中で終えた本数"] / 30.0, m["途中で終えた割合"])
        t0 = m["T0との差（見積もりの組）"]
        self.assertAlmostEqual(t0["T0 の途中で終えた本数"] / 30.0, t0["T0 の途中で終えた割合"])
        # 版 0.6.3（X37C-01 の広がり）: 探索の決めの中身が辞書でなければ、入口の誤り（4）。既定の値で、黙って回さない
        np_ = os.path.join(self.d, "st_null.json")
        with io.open(np_, "w", encoding="utf-8") as f:
            f.write("null")
        for sc, extra in (("mitsumori.py", ["--seed", "5", "--n", "30", "--saigo", out, "--out", os.path.join(self.d, "mn")]),
                          ("saigo.py", ["--seed", "3", "--n", "40", "--out", os.path.join(self.d, "fn"),
                                        "--shima", self.s[11], self.s[12]]),
                          ("shima.py", ["--workers", "0", "--seed", "5", "--out", os.path.join(self.d, "sn")])):
            code, y = self._run(sc, ["--model", kyotsu.TOY, "--settei", np_] + extra)
            self.assertEqual((code, y["終わり方"]), (4, "入口の誤り"), sc)
        # 次の選びが成らないとき、前の表は退けられ（消さない）、後ろの入口は止まる（Z20）
        code, y = self._run("saigo.py", args + ["--mikan-max", "-1"])
        self.assertEqual((code, y["終わり方"]), (3, "選べなかった"))
        self.assertFalse(os.path.exists(os.path.join(out, "saiyo.tsv")))
        self.assertTrue(any(f.startswith("saiyo.tsv.mae_") for f in os.listdir(out)))
        code, y = self._run("mitsumori.py", ["--model", kyotsu.TOY, "--seed", "5", "--settei", self.sp, "--n", "30",
                                             "--saigo", out, "--out", os.path.join(self.d, "m4")])
        self.assertEqual(code, 4)
        code, y = self._run("jikantai.py", ["--model", "tansaku.tsukurimono.shukai:JikantaiToyModel",
                                            "--jikantai", "ひる", "--seed", "1", "--n", "10", "--saigo", out,
                                            "--out", os.path.join(self.d, "jk4")])
        self.assertEqual(code, 4)

    def test_tochu_no_shirushi_and_shokai_and_nokori(self):
        out = os.path.join(self.d, "t1")
        base = ["--model", kyotsu.TOY, "--settei", self.sp, "--workers", "0", "--seed", "5", "--out", out]
        code, y = self._run("shima.py", base + ["--waku", "最初のポケモン:0", "--max-jun", "2", "--shokai"])
        self.assertEqual(code, 2)
        # 同じ出力先に、別の固定で続けると、止まる（Z02）
        code, y = self._run("shima.py", base + ["--waku", "最初のポケモン:1"])
        self.assertEqual((code, y["終わり方"]), (4, "入口の誤り"))
        # 別の探索の決めでも止まる
        sp2 = os.path.join(self.d, "st2.json")
        _kaku(sp2, dict(ST, **{"でたらめの数": 5}))
        code, y = self._run("shima.py", ["--model", kyotsu.TOY, "--settei", sp2, "--workers", "0", "--seed", "5",
                                         "--out", out, "--waku", "最初のポケモン:0"])
        self.assertEqual(code, 4)
        # 初回なのに前の保存があれば止まる
        code, y = self._run("shima.py", base + ["--waku", "最初のポケモン:0", "--shokai"])
        self.assertEqual(code, 4)
        # 同じ決めなら、続きから回る
        code, y = self._run("shima.py", base + ["--waku", "最初のポケモン:0"])
        self.assertEqual(code, 0)
        # 残りの時間の口（Z03）
        code, y = self._run("nokori.py", ["--shima", out, "--shima-jikan", "6"])
        self.assertEqual(code, 0)
        self.assertEqual(y["ジョブの数"], 2)
        self.assertLess(y["残りの時間（時）"], 6.0)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(SCRIPTS, "nokori.py"), "--shima", out,
                            "--shima-jikan", "6", "--kazu-dake", "nokori"], stdout=subprocess.PIPE, env=env)
        self.assertAlmostEqual(float(p.stdout.decode("utf-8").strip()), y["残りの時間（時）"], places=3)


class TestJizome(unittest.TestCase):
    """入口の字止め（Z16）: 字を書くモデル・名前に字を持つ例外でも、標準出力は 1 行、標準エラーは空。"""

    def _run2(self, script, args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(SCRIPTS, script)] + args,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")

    def test_one_line_and_empty_stderr(self):
        d = kyotsu.ichiji()
        sp = os.path.join(d, "st.json")
        _kaku(sp, dict(ST, **{"巡の上限": 2, "仕上げ": False}))
        for model, workers in (("tansaku.tsukurimono.chiisai:OshaberiModel", "0"),
                               ("tansaku.tsukurimono.chiisai:OshaberiModel", "2"),
                               ("tansaku.tsukurimono.chiisai:NamaeModel", "0")):
            code, out, err = self._run2("shima.py", ["--model", model, "--settei", sp, "--workers", workers,
                                                     "--seed", "3", "--out", os.path.join(d, "o%s%s" % (model[-6:], workers))])
            self.assertEqual(len(out.strip().splitlines()), 1, msg=out[:300])
            self.assertEqual(err, "")
            self.assertNotIn("作り物", out)
        code, out, err = self._run2("saigo.py", ["--model", kyotsu.TOY, "--seed", "1", "--out", os.path.join(d, "x"),
                                                 "--n", "-q"])
        self.assertEqual((code, len(out.strip().splitlines()), err), (4, 1, ""))   # 引数の誤りも 1 行


class TestTaniTest(unittest.TestCase):
    def test_jiten_hantei(self):
        self.assertEqual(iriguchi.jiten_hantei(3.0, 1.0), "足りなかった")        # Z31
        self.assertEqual(iriguchi.jiten_hantei(2.0, 1.0), "足りた")
        self.assertEqual(iriguchi.jiten_hantei(-5.0, 0.0), "足りた")             # 負のときも（Z15）
        self.assertEqual(iriguchi.jiten_hantei(0.5, float("nan")), "足りなかった")
        self.assertEqual(iriguchi.jiten_hantei(None, None), "選べなかった")

    def test_err_kazu(self):
        self.assertEqual(iriguchi._err_kazu({0: "X", 3: "X", 5: "Y"}), {"X": 2, "Y": 1})    # Z26

    def test_iru_numa(self):
        self.assertEqual([iriguchi.iru_numa(n) for n in (1, 4, 5, 17)], [1, 1, 2, 5])        # Z21

    def _kekka(self, n, n_mikan, base=100.0, meta=None):
        r = H.Kekka(1, 3, meta or {})
        for i in range(n):
            ow = H.MIKAN if i < n_mikan else H.OETA
            r.tasu((i, base + i % 7, 1 if ow != H.OETA else 3, ow, 0, base, 0, 2, 1, None))
        return r

    def test_one_percent_boundary(self):
        st = H.Settei(1000.0, 1000.0)
        ok = self._kekka(100, 1)            # ちょうど 1% は選べる（Z31）
        over = self._kekka(100, 2, base=1.0)
        best, koeta = erabu.erabu_ichi([over, ok], range(2), st, 0.01, "平均", "erabanai")
        self.assertEqual((best, koeta), (1, False))
        best, koeta = erabu.erabu_ichi([over], range(1), st, 0.01, "平均", "saisho")
        self.assertEqual((best, koeta), (0, True))
        best, koeta = erabu.erabu_ichi([over], range(1), st, 0.01, "平均", "erabanai")
        self.assertEqual(best, None)

    def test_ateru_atai_ga_nai(self):
        st = H.Settei(10.0, 10.0)
        m = H.matome(self._kekka(10, 0, meta={"仮の値が作れない": True}), st)       # Z28
        self.assertEqual((m["仮の値を当てた回数"], m["当てる値が作れなかった回数"]), (0, 20))
        m = H.matome(self._kekka(10, 0), st)
        self.assertEqual((m["仮の値を当てた回数"], m["当てる値が作れなかった回数"], m["0秒のまま数えた回数"]), (20, 0, 10))

    def test_shiage_order_fixed(self):
        """仕上げのひと回りは、始めに決めた並びを、入れ替えで鍵の並びが変わっても、最後まで回す（Z22）。"""
        model = yakusoku.moderu(kyotsu.TOY)
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            st = tansaku.TansakuSettei(ST)
            batsu = H.Settei(10.0, 10.0)
            sh = tansaku.Shima(nb, model, 1, st, henkou.GyoSettei(), batsu, list(T.THROUGH_ROWS))
        sh.jotai["段"] = "仕上げ"
        L = ["a", "b", "c", "d"]
        sh.jotai["鍵の番"] = 0
        self.assertEqual(sh._shiage_no_kagi(L), "a")
        for ban, want in ((1, "b"), (2, "c"), (3, "d")):
            sh.jotai["鍵の番"] = ban
            self.assertEqual(sh._shiage_no_kagi(list(reversed(L)) + ["e"]), want)    # いまの並びは変わった
        self.assertEqual(sh.jotai["仕上げの並び"], L)

    def test_model_shimon_sees_data_files(self):
        """モデルの指紋は、.py でないファイルも見る（Z18）。"""
        d = kyotsu.ichiji()
        pkg = os.path.join(d, "z18mod")
        os.makedirs(pkg)
        with io.open(os.path.join(pkg, "__init__.py"), "w", encoding="utf-8") as f:
            f.write("from api.example_toy import ToyModel\n\n\nclass M(ToyModel):\n    version = 'z18'\n")
        with io.open(os.path.join(pkg, "atai.csv"), "w", encoding="utf-8") as f:
            f.write("a,1\n")
        model = yakusoku.moderu("z18mod:M", d)
        h1 = yakusoku.moderu_no_hash(model)
        with io.open(os.path.join(pkg, "atai.csv"), "w", encoding="utf-8") as f:
            f.write("a,2\n")
        h2 = yakusoku.moderu_no_hash(model)
        self.assertEqual(h1["ファイルの数"], 2)
        self.assertNotEqual(h1["指紋"], h2["指紋"])

    def test_tsukurimono_ka(self):
        self.assertTrue(yakusoku.tsukurimono_ka(kyotsu.TOY))
        self.assertTrue(yakusoku.tsukurimono_ka(kyotsu.SHUKAI))
        self.assertFalse(yakusoku.tsukurimono_ka("hontou.model:Model"))


class TestNyuguchiTomaru(unittest.TestCase):
    _run = TestIriguchi._run

    def test_catalog_and_wariate_and_hakaru(self):
        d = kyotsu.ichiji()
        code, y = self._run("shima.py", ["--model", "tansaku.tsukurimono.shukai:KatarogguNaiModel", "--seed", "1",
                                         "--out", os.path.join(d, "kn")])
        self.assertEqual((code, y["終わり方"]), (4, "入口の誤り"))                   # Z30
        code, y = self._run("wariate.py", ["--model", kyotsu.TOY, "--numa", "1", "--shima-per-numa", "1"])
        self.assertEqual((code, y["終わり方"]), (4, "枠が足りない"))                  # Z21
        self.assertEqual(y["島が収まる NUMA の数"], y["選択肢の数"])
        code, y = self._run("hakaru_tansaku.py", ["--model", "hontou.model:Model"])
        self.assertEqual(code, 4)                                                    # Z27


class TestJkIkisaki(unittest.TestCase):
    """値の 2-1〜2-8 の 8 つの行き先（Z31）と、pre_ の型が移動・ターンへ入ること（Z12）。"""

    def test_eight_destinations_and_pre(self):
        d = kyotsu.ichiji()
        path = os.path.join(d, "kata.csv")
        lines = ["型,入力,押すと縮む,根拠"]
        for t in jikkosha.KATA_NO_KUMI:
            lines.append("%s,要る,%s,既定" % (t, "縮む" if t == "text" else "縮まない"))
        lines += ["other:pre_walk_step,要らない,縮まない,既定", "other:pre_turn,要る,縮まない,既定",
                  "other:pre_transition,要らない,縮まない,既定"]
        with io.open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        atai = {}
        for i, no in enumerate(sorted(jk_tsukuri.ATAI_NO_NA), 1):
            atai[no] = {"下": float(i), "中央": float(i) + 0.25, "上": float(i) + 0.5}
        atai["2-9"] = 9
        data, yo = jk_tsukuri.tsukuru(atai, path, tsukurimono=True)
        want = {"2-1": "入力", "2-2": "文字の箱", "2-3": "文字の応答", "2-4": "ターンの考える分", "2-5": "移動の上乗せ",
                "2-6": "見る_a", "2-7": "見る_a0", "2-8": "見る_b"}
        for no, na in want.items():
            self.assertEqual(data["値"][na], atai[no], msg=no)
        self.assertEqual(data["確かめの入力の数"], 9)
        self.assertEqual(data["足した型"], {"other:pre_walk_step": "移動", "other:pre_turn": "ターン",
                                          "other:pre_transition": "移動"})
        self.assertEqual(yo["足した型の組ごとの数"], {"移動": 2, "ターン": 1})
        jikkosha.Jikkosha(data)


if __name__ == "__main__":
    unittest.main()
