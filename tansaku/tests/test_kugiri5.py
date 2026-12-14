# -*- coding: utf-8 -*-
"""区切り 5（版 0.5）の直しの試験。値は、どれも作り物。

確かめること: 問われた鍵だけを回すこと（決め 2）／曲線の欄（決め 10）／数え直しの「選べなかった」（決め 1）／
終わりの値の分け方（決め 7）／延ばす判定（決め 8）／島の数の割り当て（決め 13）／でたらめの最良の許しと止まり方・
相手の島から本数を読むこと（決め 5）／時間帯の確かめ・出発点の確かめ・途中の作戦の評価の入口（決め 4・7・12）／
値のファイルづくり（決め 14）／「不明」の 2 つの回数（軽 10）。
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
from tansaku import heiretsu, henkou, iriguchi, jk_tsukuri, jikkosha, tansaku, toi, yakusoku
from tansaku.hyo import Hyo
from .test_tansaku import ST, SCRIPTS, TestIriguchi, shima

JIKANTAI = "tansaku.tsukurimono.shukai:JikantaiToyModel"


class _Kiroku(tansaku.Shima):
    """回した鍵と、その時の問われた鍵の並びを、書き留める島。"""

    def __init__(self, *args, **kw):
        tansaku.Shima.__init__(self, *args, **kw)
        self.kiroku = []

    def _tsugi_no_kagi(self, mawasu_kagi):
        key = tansaku.Shima._tsugi_no_kagi(self, mawasu_kagi)
        self.kiroku.append((key, list(mawasu_kagi), self.jotai["終えたひと回り"]))
        return key


class TestMawasuKagi(unittest.TestCase):
    def test_only_asked_keys_and_one_round_without_repeats(self):
        model = yakusoku.moderu(kyotsu.TOY)
        st = tansaku.TansakuSettei(dict(ST, **{"巡の上限": 30, "仕上げ": False}))
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            batsu = tansaku.batsu_wo_kimeru(nb, list(T.THROUGH_ROWS), st["罰の本数"], st["罰の余裕"])
            sh = _Kiroku(nb, model, 11, st, henkou.GyoSettei(), batsu, list(T.THROUGH_ROWS), model.catalog()[1],
                         model.catalog()[0])
            sh.mawasu()
        self.assertTrue(sh.kiroku)
        t = toi.atsumeru(model, Hyo(T.THROUGH_ROWS, A), 1, range(4))
        hk = henkou.Henkou(t, henkou.GyoSettei(), (), model.catalog()[0])
        self.assertLess(len(hk.toikeys), len(hk.keys))          # 一覧にしかない鍵がある（この試験が意味を持つ）
        for key, mawasu, _ in sh.kiroku:
            self.assertIn(key, mawasu)
        # 同じひと回りの中では、同じ鍵を 2 回回さない
        per = {}
        for key, _, r in sh.kiroku:
            per.setdefault(r, []).append(key)
        for keys in per.values():
            self.assertEqual(len(keys), len(set(keys)))
        self.assertGreater(len(per), 1)                          # ひと回りを終えて、次に入った
        k = sh.kekka()
        self.assertEqual(len(k["曲線"][0]), 5)                   # 決め 10
        self.assertEqual(k["曲線の欄"][3:], ["途中で終えた割合", "全滅のあった割合"])
        self.assertGreater(k["鍵を回した候補の数"], 0)
        self.assertGreater(k["でたらめの候補の数"], 0)


class TestHantei(unittest.TestCase):
    def test_exit_codes_split(self):
        self.assertEqual(iriguchi._narabi_no_shippai(heiretsu.NarabiError("受け取れなかった: TimeoutError"))[1], 2)
        self.assertEqual(iriguchi._narabi_no_shippai(heiretsu.NarabiError("評価が止まった: SystemExit"))[1], 5)

    def test_nobasu(self):
        H = iriguchi.nobasu_hantei
        t = lambda tot, xs: {"終わり方": "時間切れ", "模擬の本数": tot, "入れ替えた時の模擬の本数": xs}
        late, early = t(100, [10, 90]), t(100, [10, 50])
        self_end = {"終わり方": "終わり", "模擬の本数": 100, "入れ替えた時の模擬の本数": [95]}
        out = H([late, late, early, self_end])
        self.assertEqual((out["回した島の数"], out["最後の2割に入れ替えた島の数"], out["延ばす"]), (4, 2, False))
        out = H([late, late, late, None])                    # 落ちた島（None）も分母に入る
        self.assertEqual((out["延ばす"], out["延ばす島の番号"]), (True, [0, 1, 2]))
        out = H([late, late, early, early, self_end, late, late, late, late])   # 9 本中 6 本
        self.assertTrue(out["延ばす"])
        self.assertEqual(out["延ばす島の番号"], [0, 1, 2, 3, 5, 6, 7, 8])         # 時間で止まった島だけ
        self.assertFalse(H([t(100, [80])])["延ばす"])                             # ちょうど 8 割は、最後の 2 割でない

    def test_wariate(self):
        for n_opt in (1, 2, 3, 5, 7):
            for numa in (1, 2, 4, 8):
                if n_opt > numa * 4:
                    self.assertRaises(ValueError, iriguchi.shima_no_kazu, n_opt, numa * 4)
                    continue
                d = iriguchi.shima_no_kazu(n_opt, numa * 4)
                w = iriguchi.wariate(d["島の数"], n_opt)
                self.assertEqual(len(set(w.count(i) for i in range(n_opt))), 1)   # 選択肢ごとに同じ数
                self.assertEqual(d["島の数"] % n_opt, 0)
                self.assertLessEqual(d["島の数"], numa * 4)
                self.assertGreater(d["島の数"] + n_opt, numa * 4)              # m は、収まる最大
        self.assertRaises(ValueError, iriguchi.shima_no_kazu, 5, 4)


class TestDetarameNoSairyo(unittest.TestCase):
    def test_allowance_and_stop(self):
        model = yakusoku.moderu(kyotsu.TOY)
        base = list(T.THROUGH_ROWS)
        st = tansaku.TansakuSettei(ST)
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            batsu = tansaku.batsu_wo_kimeru(nb, base, st["罰の本数"], st["罰の余裕"])
            # 行の上限が出発点より小さくても、許しで候補が作れる
            rows, info = tansaku.detarame_no_sairyo(nb, model, 5, st, henkou.GyoSettei(gyo_max=2, joken_max=0), batsu,
                                                    base, model.catalog()[0], 200)
            self.assertEqual(info["終わり方"], "終わり")
            self.assertGreaterEqual(info["模擬の本数"], 200)
            # 変えてよい鍵が無いと、候補が作れず、止まる（回り続けない）
            rows, info = tansaku.detarame_no_sairyo(nb, model, 5, st, henkou.GyoSettei(shurui=[]), batsu, base,
                                                    model.catalog()[0], 200)
            # 模擬の本数には、問われる鍵を集めるシミュレーションの分も入る（Z06）
            self.assertEqual((info["終わり方"], info["模擬の本数"]), ("候補が作れない", st["問いを集める本数"]))
            self.assertEqual(info["届かなかった模擬の本数"], 200 - st["問いを集める本数"])
            self.assertEqual(info["束の数"], tansaku.KARA_NO_TABA_JOGEN)


class TestIriguchi5(unittest.TestCase):
    _run = TestIriguchi._run

    @classmethod
    def setUpClass(cls):
        cls.d = kyotsu.ichiji()
        cls.sp = os.path.join(cls.d, "st.json")
        with io.open(cls.sp, "w", encoding="utf-8") as f:
            json.dump(ST, f, ensure_ascii=False)
        cls.common = ["--model", kyotsu.TOY, "--settei", cls.sp, "--workers", "2"]
        run = TestIriguchi._run.__get__(cls())   # 下で使う
        cls.shima_out = {}
        for s in (12, 11):                        # 種の大きい方を先に渡しても、種の順に並ぶ
            out = os.path.join(cls.d, "s%d" % s)
            code, y = run("shima.py", cls.common + ["--seed", str(s), "--waku", "最初のポケモン:%d" % (s - 1),
                                                    "--jiten", "0.0001,0.5,9", "--jiten-made", "1", "--out", out])
            assert code == 0, y
            cls.shima_out[s] = out

    def runTest(self):
        pass

    def test_haba_cannot_choose(self):
        d = self.d
        args = ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "60",
                "--shima", self.shima_out[12], self.shima_out[11]]
        code, y = self._run("haba.py", args + ["--out", os.path.join(d, "h1"), "--mikan-max", "-1"])
        self.assertEqual((code, y["終わり方"], y["選びが変わった位置の数"]), (3, "選べなかった", None))
        code, y = self._run("haba.py", args + ["--out", os.path.join(d, "h2"), "--mikan-max", "-1",
                                               "--koeta-toki", "saisho"])
        self.assertEqual((code, y["終わり方"], y["選びが変わった位置の数"]), (0, "確かめられなかった", None))   # Z13
        code, y = self._run("haba.py", args + ["--out", os.path.join(d, "h3")])
        self.assertEqual((code, y["終わり方"]), (0, "書いた"))
        with io.open(os.path.join(d, "h3", "haba.json"), encoding="utf-8") as f:
            h = json.load(f)
        src = [x["出所"] for x in h["表"]]
        flat = [nm for s in src for nm in s]
        self.assertLess(flat.index("島11"), flat.index("島12"))   # 種の順（渡した順は 12 → 11）
        self.assertIn("T0", flat)                                  # 最後の選びと同じ集まり（軽 3）
        self.assertIn("B0", flat)

    def test_saigo_order_and_jiten(self):
        d = self.d
        code, y = self._run("saigo.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "60",
                                         "--out", os.path.join(d, "f"),
                                         "--shima", self.shima_out[12], self.shima_out[11]])
        self.assertEqual(code, 0)
        with io.open(os.path.join(d, "f", "kekka.json"), encoding="utf-8") as f:
            k = json.load(f)
        self.assertEqual([c["種"] for c in k["候補にした島"]], [11, 12])
        names = [nm for c in k["候補"] for nm in c["出所"]]
        self.assertLess(names.index("島11"), names.index("島12"))
        self.assertLess(names.index("島12"), names.index("T0"))
        # 途中の作戦: 0.0001 時間の時点は残り、9 時間（島の時間 1 時間より長い）は飛ばす。0.5 時間は、島が終わった後に残る
        with io.open(os.path.join(self.shima_out[11], "jiten.json"), encoding="utf-8") as f:
            jt = json.load(f)
        self.assertEqual(jt["飛ばした時点"], ["9時間"])
        self.assertEqual(sorted(jt["残した時点"]), ["0.0001時間", "0.5時間"])
        self.assertEqual(jt["残した時点"]["0.5時間"]["どう残したか"], "島が終わった後（終わった時の作戦）")
        self.assertTrue(os.path.exists(os.path.join(self.shima_out[11], "saiyo_0.0001時間.tsv")))
        code, y = self._run("jiten.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "60",
                                         "--ichi-jikan", "0.5", "--out", os.path.join(d, "jt"),
                                         "--shima", self.shima_out[12], self.shima_out[11]])
        self.assertEqual((code, y["判定"]), (0, "足りた"))       # 0.5 時間の作戦は、最後の作戦と同じ
        self.assertEqual(set(y), {"終わり方", "判定", "判定の時点", "時点の数", "島の数", "外した島", "表の無かった島の数"})
        with io.open(os.path.join(d, "jt", "jiten_hyoka.json"), encoding="utf-8") as f:
            jv = json.load(f)
        self.assertEqual([x["時点"] for x in jv["時点ごと"]], ["0.0001時間", "0.5時間", "最後"])

    def test_baseline_with_aite(self):
        d = self.d
        base = ["--model", kyotsu.TOY, "--settei", self.sp, "--workers", "0", "--hoshiki", "detarame_no_sairyo",
                "--aite", self.shima_out[11]]
        code, y = self._run("shima.py", base + ["--seed", "111", "--waku", "最初のポケモン:10",
                                                "--out", os.path.join(d, "r1")])
        self.assertEqual((code, y["終わり方"]), (0, "終わり"))
        with io.open(os.path.join(self.shima_out[11], "kekka.json"), encoding="utf-8") as f:
            ks = json.load(f)
        # 目標 ＝ 島の全部の模擬の本数（候補の評価 ＋ 問い ＋ 曲線。Z06）。目標以上、目標 ＋ 束 1 つ分以下
        self.assertEqual(ks["全部の模擬の本数"],
                         ks["模擬の本数"] + ks["問いの模擬の本数"] + ks["曲線の模擬の本数"])
        with io.open(os.path.join(d, "r1", "kekka.json"), encoding="utf-8") as f:
            kr = json.load(f)
        self.assertEqual(kr["比べる模擬の本数"], ks["全部の模擬の本数"])
        self.assertGreaterEqual(y["模擬の本数"], ks["全部の模擬の本数"])
        self.assertLessEqual(y["模擬の本数"], ks["全部の模擬の本数"] + kr["束 1 つの模擬の本数の最大"])
        self.assertEqual(y["目標を超えた模擬の本数"], y["模擬の本数"] - ks["全部の模擬の本数"])
        self.assertEqual((y["届かなかった模擬の本数"], y["届かなかった割合"]), (0, 0.0))
        # 形の決めが島と違う相手は、作らない（Z07）
        gp = os.path.join(d, "gyo_semai.json")
        with io.open(gp, "w", encoding="utf-8") as f:
            json.dump({"gyo_max": 5}, f)
        code, y2 = self._run("shima.py", base + ["--seed", "111", "--waku", "最初のポケモン:10", "--gyo", gp,
                                                 "--out", os.path.join(d, "r4")])
        self.assertEqual(code, 4)
        code, y = self._run("hikaku.py", ["--model", kyotsu.TOY, "--seed", "3", "--settei", self.sp, "--n", "60",
                                          "--koeta-toki", "saisho",
                                          "--shima", self.shima_out[12], self.shima_out[11],
                                          "--aite", os.path.join(d, "r1"), os.path.join(d, "nai"),
                                          "--out", os.path.join(d, "hk")])
        self.assertEqual((code, y["島の数"], y["相手の数"], y["対の数"]), (0, 2, 1, 1))
        self.assertEqual(y["外した相手"], {"結果が無い": 1})
        self.assertIn(y["最良どうしの読み"], ("島が良い", "相手が良い", "偶然の幅"))
        code, y = self._run("shima.py", base + ["--seed", "112", "--waku", "最初のポケモン:10",
                                                "--out", os.path.join(d, "r2")])
        self.assertEqual(code, 4)                 # 種が 100 ＋ 島の種でない
        code, y = self._run("shima.py", base + ["--seed", "111", "--out", os.path.join(d, "r3")])
        self.assertEqual(code, 4)                 # 最初のポケモンの固定が違う

    def test_hajime_and_nobasu_and_jikantai(self):
        d = self.d
        code, y = self._run("hajime.py", ["--model", kyotsu.TOY, "--seed", "1", "--n", "4", "--out", os.path.join(d, "hj")])
        self.assertEqual((code, y["エラーの出た番号"]), (0, []))
        self.assertGreater(y["選択肢の数"], 1)
        code, y = self._run("nobasu.py", ["--shima", self.shima_out[11], self.shima_out[12], os.path.join(d, "nai")])
        self.assertEqual((code, y["回した島の数"], y["延ばす"], y["結果の無かった島の数"]), (0, 3, False, 1))
        code, y = self._run("wariate.py", ["--model", kyotsu.TOY, "--numa", "2"])
        self.assertEqual(code, 0)
        self.assertEqual(len(set(y["選択肢ごとの島の数"])), 1)
        code, y = self._run("jikantai.py", ["--model", JIKANTAI, "--jikantai", "ひる", "--seed", "1", "--n", "20",
                                            "--hyo", os.path.join(self.shima_out[11], "saiyo.tsv"),
                                            "--out", os.path.join(d, "jk")])
        self.assertEqual(code, 0)
        self.assertEqual([x["時間帯"] for x in y["時間帯ごと"]], ["あさ", "ひる", "よる"])
        self.assertEqual([x["探した時間帯"] for x in y["時間帯ごと"]], [False, True, False])
        for x in y["時間帯ごと"]:
            self.assertEqual(set(k for k, v in x.items() if v is not None),
                             {"時間帯", "探した時間帯", "評価できた", "途中で終えた割合", "全滅のあった割合", "エラー"})
            self.assertTrue(x["評価できた"])
        code, y = self._run("jikantai.py", ["--model", kyotsu.TOY, "--seed", "1", "--n", "20",
                                            "--hyo", os.path.join(self.shima_out[11], "saiyo.tsv"),
                                            "--out", os.path.join(d, "jk2")])
        self.assertEqual(code, 4)                 # 時間帯の無いモデル


def _settei(d, honsu=64, yoyuu=2.0, naka=None, na="settei_jun.json"):
    """測りの台本に渡す探索の決めのファイルを書く（版 0.6.3: 罰の本数と余裕は、字で書く。naka を渡すと、その中身をそのまま）。"""
    sp = os.path.join(d, na)
    with io.open(sp, "w", encoding="utf-8") as f:
        json.dump({"罰の本数": honsu, "罰の余裕": yoyuu} if naka is None else naka, f, ensure_ascii=False)
    return sp


class TestHakaruJun(unittest.TestCase):
    """測り直しの口（2-1）: 速さと数だけを出す。決め 9 の式に使う数を、必ず出す。"""

    _run = TestIriguchi._run

    def test_runs_and_prints_only_numbers(self):
        d = kyotsu.ichiji()
        code, y = self._run("hakaru_jun.py", ["--model", kyotsu.TOY, "--out", d, "--shima", "2", "--workers", "0",
                                              "--byo", "3", "--waku-shurui", "最初のポケモン", "--ukagau-sen", "nashi",
                                              "--settei", _settei(d)])
        self.assertEqual((code, y["終わり方"]), (0, "終わり"))
        for na in ("問われた鍵を回す巡の1巡の秒の真ん中", "問われた鍵の数（選択肢ごとの平均の平均）", "でたらめの候補の割合",
                   "ひと回りの秒の見積もり（問われた鍵の数 × 1 巡の秒の真ん中）", "合わせた通しの本数／秒",
                   "葉 1 つの大きさの見積もり（バイト。島の真ん中）"):
            self.assertIsInstance(y[na], (int, float))
        self.assertEqual(y["止まった理由"], [])
        self.assertIsNone(y["伺う線"])
        self.assertEqual(y["罰の単位の最大が、途中で打ち切った区間から出た島の数"], 0)
        with io.open(os.path.join(d, y["ファイル"]), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("最良", text)
        self.assertNotIn("曲線", text)
        res = json.loads(text)
        self.assertEqual(res["罰の単位の最大が、途中で打ち切った区間から出た（島ごと）"], [False, False])
        # 本物の値のファイル（作り物の印の無い物）も受け付ける（Z09 の (4)）
        jp = os.path.join(d, "jk.json")
        data = kyotsu.jk_data()
        data["作り物"] = False
        with io.open(jp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        code, y = self._run("hakaru_jun.py", ["--model", kyotsu.TOY, "--out", d, "--jk", jp, "--shima", "1",
                                              "--workers", "0", "--byo", "3", "--ukagau-sen", "nashi", "--settei", _settei(d)])
        self.assertEqual(code, 0)
        # 通しを終えられる表の無いモデルでは、止める（Z08。終わりの値 3）。表が無い子は「子が止まった」に数えない（X36-1）
        code, y = self._run("hakaru_jun.py", ["--model", kyotsu.SHUKAI, "--out", d, "--shima", "1", "--workers", "0",
                                              "--byo", "1", "--ukagau-sen", "nashi", "--settei", _settei(d)])
        self.assertEqual((code, y["止まった理由"]), (3, ["通しを終えられる表が無い"]))

    # ---- 止める条件（版 0.6.1・0.6.2。その 2 の 12-5） ----
    _MUSHI = object()

    def _jun(self, model, honsu=16, sen="nashi", extra=(), settei=True, naka=_MUSHI):
        """settei: True ＝ 書いたファイルを渡す／False ＝ 無いファイルを渡す／None ＝ --settei を省く。
        naka: 渡すと、決めのファイルの中身を、それにする。"""
        d = kyotsu.ichiji()
        sp = _settei(d, honsu, 2.0, None if naka is self._MUSHI else naka)
        if naka is not self._MUSHI and naka is None:
            with io.open(sp, "w", encoding="utf-8") as f:
                f.write("null")
        args = ["--model", model, "--out", d, "--shima", "2", "--workers", "0", "--byo", "3", "--ukagau-sen", sen]
        if settei is not None:
            args += ["--settei", sp if settei else os.path.join(d, "nai.json")]
        code, y = self._run("hakaru_jun.py", args + list(extra))
        res = None
        if "ファイル" in y:
            with io.open(os.path.join(d, y["ファイル"]), encoding="utf-8") as f:
                res = json.load(f)
        return code, y, res

    def test_ichibu_tochu_wa_tomenai(self):
        """(ア) 罰のもとの回の一部だけ途中で終えたら、止めない（終わりの値 0）。数と知らせを書く。"""
        code, y, res = self._jun("tansaku.tsukurimono.shukai:TochuToyModel")
        self.assertEqual((code, y["止まった理由"], res["止まった理由"]), (0, [], []))
        self.assertEqual((y["罰の本数"], res["罰の本数"]), (16, 16))
        mikan = res["罰のもとで途中で終えた本数（島ごと）"]
        self.assertEqual(y["罰のもとで途中で終えた本数（島ごと）"], mikan)
        self.assertEqual(len(mikan), 2)
        self.assertTrue(all(0 < m < 16 for m in mikan), mikan)
        self.assertEqual(len(res["知らせ"]), 2)
        self.assertEqual(y["知らせの数"], 2)
        self.assertIn("罰のもとの 16 回のうち", res["知らせ"][0])
        self.assertIn("（止めない。結果と論文に書く）", res["知らせ"][0])
        self.assertTrue(all(k["罰の本数"] == 16 for k in res["島ごと"]))
        self.assertTrue(all(isinstance(u, bool) for u in res["罰の単位の最大が、途中で打ち切った区間から出た（島ごと）"]))
        # 伺う線（X36-3）: 線が途中で終えた本数以下なら止める（「以上」）。線の上なら止めない
        m = mikan[0]
        code, y, res = self._jun("tansaku.tsukurimono.shukai:TochuToyModel", sen=str(m))
        self.assertEqual(code, 3)
        self.assertEqual(y["止まった理由"], ["罰のもとで途中で終えた回数が、伺う線以上だった"])
        self.assertEqual(y["伺う線"], m)
        self.assertIn("（記録する）", res["知らせ"][0])
        code, y, res = self._jun("tansaku.tsukurimono.shukai:TochuToyModel", sen=str(m + 1))
        self.assertEqual((code, y["止まった理由"]), (0, []))

    def test_zenbu_tochu_wa_tomeru(self):
        """(イ) 罰のもとの回が、全部、途中で終えたら、止める（終わりの値 3）。"""
        code, y, res = self._jun("tansaku.tsukurimono.shukai:ZenbuTochuToyModel")
        self.assertEqual(code, 3)
        self.assertEqual(y["止まった理由"], ["罰のもとのシミュレーションが、全部、途中で終えた"])
        self.assertEqual(res["罰のもとで途中で終えた本数（島ごと）"], [16, 16])
        self.assertEqual(res["知らせ"], [])

    def test_hyo_ga_nai_wa_tomeru(self):
        """(ウ) 通しを終えられる表が無ければ、止める（終わりの値 3）。「表が無い」だけを出す（X36-1）。"""
        code, y, res = self._jun(kyotsu.SHUKAI)
        self.assertEqual((code, y["止まった理由"]), (3, ["通しを終えられる表が無い"]))
        self.assertEqual([k.get("通しを終えられる表がある") for k in res["島ごと"]], [False, False])

    def test_error_wa_tomeru(self):
        """(エ) 評価のエラーが 1 件でもあれば、止める（終わりの値 3）。エラーの全文は出さない。"""
        code, y, res = self._jun("tansaku.tsukurimono.chiisai:IroiroShippaiModel")
        self.assertEqual(code, 3)
        self.assertIn("評価のエラーがあった", y["止まった理由"])
        self.assertNotIn("作り物の中身の字", json.dumps(res, ensure_ascii=False))

    def test_ochita_ko_wa_hyo_ga_nai_to_iwanai(self):
        """X36-1 の再現の 2 つの形: 表はあるのに、一覧が読めない／--waku-shurui に無い名前 → 「子が止まった」だけ。"""
        for model, extra in (("tansaku.tsukurimono.shukai:KatarogguNaiModel", ()),
                             (kyotsu.TOY, ("--waku-shurui", "作り物に無い名前"))):
            code, y, res = self._jun(model, extra=extra)
            self.assertEqual((code, y["止まった理由"]), (3, ["子が止まった"]), model)
            self.assertEqual([k.get("通しを終えられる表がある") for k in res["島ごと"]], [True, True])

    def test_iriguchi_no_ayamari(self):
        """X36-6・X36-3: 探索の決めのファイルが無い／伺う線の形が違う → 子を立てずに、入口の誤り 4。線を省くと 2。"""
        code, y, res = self._jun(kyotsu.TOY, settei=False)
        self.assertEqual((code, y["終わり方"], res), (4, "入口の誤り", None))
        code, y, res = self._jun(kyotsu.TOY, sen="-1")
        self.assertEqual((code, y["終わり方"]), (4, "入口の誤り"))
        d = kyotsu.ichiji()
        gp = os.path.join(d, "gyo.json")
        with io.open(gp, "w", encoding="utf-8") as f:
            json.dump([1, 2], f)
        code, y, res = self._jun(kyotsu.TOY, extra=("--gyo", gp))
        self.assertEqual((code, y["終わり方"]), (4, "入口の誤り"))
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(SCRIPTS, "hakaru_jun.py"),
                            "--model", kyotsu.TOY, "--out", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 2)
        # X37C-01: 探索の決めの中身の形 → 4（結果のファイルは書かない。既定の値で、黙って測らない）
        for naka in (None, {"罰の本数": []}, {"罰の本数": 16}, {"罰の余裕": 3.0}, {"罰の本数": True, "罰の余裕": 3.0},
                     {"罰の本数": 0, "罰の余裕": 3.0}, {"罰の本数": 16, "罰の余裕": 0}, {"罰の本数": 16, "罰の余裕": "3"},
                     [16, 3.0]):
            code, y, res = self._jun(kyotsu.TOY, naka=naka)
            self.assertEqual((code, y["終わり方"], res), (4, "入口の誤り", None), naka)
        code, y, res = self._jun(kyotsu.TOY, settei=None)
        self.assertEqual((code, y["終わり方"], res), (4, "入口の誤り", None))
        # X37C-07: 伺う線に、埋める所の字（数でも nashi でもない字）を、そのまま渡すと 4
        code, y, res = self._jun(kyotsu.TOY, sen="〈伺う線の回数。その 2 の 12-5〉")
        self.assertEqual((code, y["終わり方"], res), (4, "入口の誤り", None))
        # ひな形には、決まった値（その 2 の 12-5-9 ＝ 13）が、引用符で囲んで、字で書いてある（2026-12-06 に統括が入れた）
        with io.open(os.path.join(SCRIPTS, "hakaru_jun_job.sh.hinagata"), encoding="utf-8") as f:
            hina = f.read()
        self.assertEqual(re.findall(r'--ukagau-sen "([^"]+)"', hina), ["13"])

    def test_jun_no_error_mo_utsusu(self):
        """X37C-02: 罰のもとは通り、探索の最初の巡の評価でエラーが出る作り物 → 3 と、「評価のエラーがあった」「子が止まった」。"""
        code, y, res = self._jun("tansaku.tsukurimono.shukai:JunErrorToyModel")
        self.assertEqual(code, 3)
        self.assertEqual(y["止まった理由"], ["評価のエラーがあった", "子が止まった"])
        self.assertEqual(res["罰のもとで途中で終えた本数（島ごと）"], [0, 0])     # 罰のもとは通った
        self.assertTrue(all(k.get("エラーの種類と件数") for k in res["島ごと"]))
        self.assertTrue(all("罰のもとで評価のエラーがあった" not in k for k in res["島ごと"]))
        self.assertNotIn("作り物の中身の字", json.dumps(res, ensure_ascii=False))

    def test_saidai_wa_uchikiri(self):
        """X37C-08: 罰の単位の最大が、途中で打ち切った区間から出たかの印。"""
        from tansaku import hyoka as _hy

        class R:
            def __init__(self, owari, kukan):
                self.owari, self.kukan = owari, kukan
        f = tansaku._saidai_wa_uchikiri
        OE, ZE, MI = _hy.OETA, _hy.ZENMETSU, _hy.MIKAN
        # 打ち切った区間だけが最大 → 真
        self.assertTrue(f(R([OE, ZE], [[3.0, 9.0, 4.0], [5.0, 10.0]])))
        self.assertTrue(f(R([OE, MI], [[3.0, 9.0, 4.0], [10.0]])))
        # ほかの区間と同じ値 → 偽
        self.assertFalse(f(R([OE, ZE], [[3.0, 10.0, 4.0], [5.0, 10.0]])))
        # 途中で終えた回の、打ち切る前の区間が最大（打ち切った区間ではない）→ 偽
        self.assertFalse(f(R([OE, ZE], [[3.0, 9.0, 4.0], [11.0, 2.0]])))
        # 途中で終えた回が無い → 偽
        self.assertFalse(f(R([OE, OE], [[3.0, 9.0, 4.0], [5.0, 10.0, 1.0]])))

    def _hj(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("_hj", os.path.join(SCRIPTS, "hakaru_jun.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    @staticmethod
    def _ko(i, mikan, **kw):
        k = {"島": i, "通しを終えられる表がある": True, "罰の本数": 128, "罰のもとで途中で終えた本数": mikan,
             "探索の段の巡の秒の並び": [1.0], "問われた鍵の数": 10, "葉 1 つの大きさの見積もり（バイト）": 100.0}
        k.update(kw)
        return k

    def test_tomeru_ka(self):
        """X36-11: 止める・止めないの決めを、作った子の結果の並びで試す（境と、取り違えの形）。"""
        f = self._hj().tomeru_ka
        ko = self._ko
        # (ア) 罰の本数 − 1 回 → 止めない（線 nashi）
        t, s = f([ko(0, 127), ko(1, 0)], 128, None)
        self.assertEqual(t, [])
        self.assertEqual(len(s), 1)
        self.assertIn("（止めない。結果と論文に書く）", s[0])
        # (イ) 罰の本数の回 → 止める
        t, s = f([ko(0, 128), ko(1, 0)], 128, None)
        self.assertEqual(t, ["罰のもとのシミュレーションが、全部、途中で終えた"])
        # (ウ) 欄の無い子（落ちた子）→「子が止まった」だけ
        t, s = f([{"島": 0, "止まった": "RuntimeError"}, ko(1, 0)], 128, None)
        self.assertEqual(t, ["子が止まった"])
        t, s = f([ko(0, 0), ko(1, 0)], 128, None, codes=[0, 1])
        self.assertEqual(t, ["子が止まった"])
        # (エ) 表が無いと書いた子 →「表が無い」だけ
        t, s = f([{"島": 0, "通しを終えられる表がある": False}, ko(1, 0)], 128, None)
        self.assertEqual(t, ["通しを終えられる表が無い"])
        # (オ) 罰のもとは通り、探索の段の評価だけでエラー
        t, s = f([ko(0, 0, **{"エラーの種類と件数": {"KeyError": 1}}), ko(1, 0)], 128, None)
        self.assertEqual(t, ["評価のエラーがあった"])
        # (カ) 伺う線: 線 − 1 回 → 止めない、線の回 → 止める（線の上下とも、知らせの括弧が合う）
        t, s = f([ko(0, 12), ko(1, 12)], 128, 13)
        self.assertEqual((t, len(s)), ([], 2))
        t, s = f([ko(0, 13), ko(1, 12)], 128, 13)
        self.assertEqual(t, ["罰のもとで途中で終えた回数が、伺う線以上だった"])
        self.assertTrue(all("（記録する）" in x for x in s))
        t, s = f([ko(0, 128), ko(1, 0)], 128, 200)
        self.assertEqual(t, ["罰のもとのシミュレーションが、全部、途中で終えた"])   # 全部の条件は、線に依らない
        # (キ) 式に要る数が null → 止める
        for na in ("探索の段の巡の秒の並び", "問われた鍵の数", "葉 1 つの大きさの見積もり（バイト）"):
            kos = [ko(0, 0), ko(1, 0)]
            for k in kos:
                del k[na]
            t, s = f(kos, 128, None)
            self.assertEqual(t, ["式に要る数が出ていない"], na)
        # 数の無い子（表があり、止まっていない）→「罰のもとの結果が無い」
        t, s = f([ko(0, None), ko(1, 0)], 128, None)
        self.assertEqual(t, ["罰のもとの結果が無い"])
        # 伺う線の読み
        sen = self._hj().sen_wo_yomu
        self.assertEqual((sen("nashi"), sen("0"), sen("13")), (None, 0, 13))
        for bad in ("-1", "1.5", "", "なし"):
            with self.assertRaises(ValueError):
                sen(bad)

    def test_toi_no_heikin(self):
        """問われた鍵の数は、選択肢ごとにまとめてから平均する（Z09 の (1)）。もとの値の出し直し（Z09 の (2)）と同じ数。"""
        import importlib.util
        spec = importlib.util.spec_from_file_location("_hj", os.path.join(SCRIPTS, "hakaru_jun.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        kos = [{"島": i, "問われた鍵の数": v} for i, v in enumerate((584, 149, 143, 580))]
        mean, per = mod.toi_no_heikin(kos, 3)
        self.assertEqual(per, [582.0, 149.0, 143.0])
        self.assertAlmostEqual(mean, 291.3333, places=3)
        self.assertEqual(mod.toi_no_heikin(kos, None)[0], 364.0)


class TestJkTsukuri(unittest.TestCase):
    """値のファイルづくり（決め 14）。作り物の型の表で試す。"""

    def _kata(self, extra_rows, tsuika=""):
        d = kyotsu.ichiji()
        path = os.path.join(d, "kata.csv")
        lines = ["型,入力,押すと縮む,根拠", "# 説明の行"]
        for t in jikkosha.KATA_NO_KUMI:
            lines.append("%s,%s,%s,既定" % (t, "要る", "縮む" if t == "text" else ("分からない" if t == "battle_text"
                                                                                   else "縮まない")))
        lines += extra_rows
        with io.open(path, "w", encoding="utf-8") as f:
            f.write("﻿" + "\n".join(lines) + "\n" + tsuika)
        return d, path

    def _atai(self):
        a = {no: {"下": 0.1 * i, "中央": 0.2 * i, "上": 0.3 * i} for i, no in
             enumerate(sorted(jk_tsukuri.ATAI_NO_NA), 1)}
        a["2-9"] = 4
        return a

    def test_build_and_check(self):
        d, path = self._kata(["other:かいだん,要らない,縮まない,記憶", "other:pre_text,要る,縮まない,既定",
                              "other:ぽちぽち,要る,縮まない,文書", "other:おしゃべり,要る,縮む,文書"])
        self.assertEqual(jk_tsukuri.miru(path), {"列の名前": list(jk_tsukuri.RETSU),
                                                 "行の数": len(jikkosha.KATA_NO_KUMI) + 4})
        data, yo = jk_tsukuri.tsukuru(self._atai(), path, tsukurimono=True)
        self.assertEqual(data["足した型"], {"other:かいだん": "ゲームだけ", "other:pre_text": "文字",
                                          "other:ぽちぽち": "入力", "other:おしゃべり": "文字"})
        self.assertEqual(data["押すと縮む"], {"text": True, "battle_text": False, "other:pre_text": False,
                                           "other:おしゃべり": True})
        self.assertEqual(yo["押すと縮むが分からなかった数"], 1)
        self.assertEqual(data["値"]["入力"], {"下": 0.1, "中央": 0.2, "上": 0.3})
        self.assertEqual(data["値"]["歩数の係数:walk_step"], {"下": 1.0, "中央": 1.0, "上": 1.0})
        self.assertEqual(data["確かめの入力の数"], 4)
        jikkosha.Jikkosha(data)
        data2, _ = jk_tsukuri.tsukuru(self._atai(), path, wakaranai=True, tsukurimono=True)
        self.assertTrue(data2["押すと縮む"]["battle_text"])
        # 台本: 確かめの形は列の名前と行の数だけ。作る形は上書きしない
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        sc = os.path.join(SCRIPTS, "jk_wo_tsukuru.py")
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", sc, "--kata", path, "--miru"], stdout=subprocess.PIPE, env=env)
        self.assertEqual(set(json.loads(p.stdout.decode("utf-8"))), {"列の名前", "行の数"})
        ap = os.path.join(d, "atai.json")
        with io.open(ap, "w", encoding="utf-8") as f:
            json.dump(self._atai(), f)
        outp = os.path.join(d, "jk.json")
        for want in (0, 4):
            p = subprocess.run([sys.executable, "-X", "utf8", "-B", sc, "--kata", path, "--atai", ap, "--out", outp],
                               stdout=subprocess.PIPE, env=env)
            self.assertEqual(p.returncode, want)          # 2 回目は、上書きしないので止まる
        with io.open(outp, encoding="utf-8") as f:
            self.assertFalse(json.load(f)["作り物"])

    def test_bad_tables(self):
        d, path = self._kata([], "battle_wild,要る,縮まない,既定\n")      # 同じ型が 2 行
        self.assertRaises(ValueError, jk_tsukuri.tsukuru, self._atai(), path)
        d, path = self._kata(["sonota,要る,縮まない,既定"])               # 形の違う型
        self.assertRaises(ValueError, jk_tsukuri.tsukuru, self._atai(), path)
        d, path = self._kata([])
        bad = self._atai()
        del bad["2-9"]
        self.assertRaises(ValueError, jk_tsukuri.tsukuru, bad, path)


class TestFumeiNoKaisu(unittest.TestCase):
    def test_two_counts_in_summary(self):
        from tansaku import hyoka as H
        model = yakusoku.moderu(kyotsu.KARI)
        ev = H.Hyoka(model, kyotsu.jk())
        r = ev.hyoka(Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(6))
        m = H.matome(r, H.Settei(10.0, 10.0))
        self.assertEqual(m["仮の値を当てた回数"], sum(r.kari))
        self.assertEqual(m["0秒のまま数えた回数"], sum(r.hoka))
        self.assertGreater(m["仮の値を当てた回数"], 0)
        self.assertEqual(sum(r.hoka), ev.kazu()["組5でない仮置きの回数"])   # 走りごとの数の合計が、評価器の数と合う


if __name__ == "__main__":
    unittest.main()
