# -*- coding: utf-8 -*-
"""版 0.7.2（点検 X64 の直し。2026-12-13）の試験。値と名前は、どれも作り物（約束の作り物の例のモデルか、作り物の問い）。

確かめること（番号は、その 3 の下書き 6 の決めと、点検 X64 の指摘）:
- 決め 15（X64-01）: 続きの行は、先に当たる行（「/*」の行）より前に入り、表を読むと、変えた行と続きの行の両方の答えが
  選ばれる。最初の変更の行を上書きする候補は作らない。
- 決め 16（X64-10）: 枠は、新しい物を出した変えた候補に、1 つずつ順に割り当てる（1 つの候補が使い切らない）。
- 決め 17 の (1)（X64-11）: 続きの先は「先の種類」だけ。既定と同じ選択肢（例「覚えない」）は使わない。
- X64-02: 比べの切り替えで除く選択肢は、続きにも、版 0.6.3 からの「続けて試す」にも、「新しい」として入らない。
- 批判役の再現 3 つ（scratchpad の saigen_tsuzuke.py の R1〜R3）が、もう起きない。
- X64-06: 形の決めの JSON の型・値域の照らし。an/ の JSON は全部通る。
- X64-07: --tsuzuki は、途中の保存が無ければ止まる（最初から回さない）。
- X64-08: 切り替えの記録は中身を持つ（同じ件数で中身を替えれば、違う記録になる）。刻みの中身も記録する。
- X64-16: 働き手の応答に版の字が無ければ止まる。
- 決め 18 の (ア): 「トレーナーを全部戦うに固定」。
- 決め 18（X64-13）: 「使っているか」は、表の行でなく、表を模擬して選ばれた回数（既定の分を含む）で数える。
"""
import glob
import io
import json
import os
import tempfile
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import heiretsu, henkou, iriguchi, kirikae, toi as _toi, yakusoku
from tansaku.hyo import Hyo

AN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "an")

# 作り物の問い（批判役の再現 saigen_tsuzuke.py と同じ形。ゲームの中身ではない）
TR = "トレーナー/人A＠場所1"
TR_OPTS = ["戦う", "避ける", "避ける:北（向きを見て）"]
DG = "道具を使う/場所1の前/道具1"
DG_OPTS = ["使わない", "個体1", "個体2"]
WZ = "技を覚える/個体1/技X"
WZ_OPTS = ["覚えない", "忘れる:技A", "忘れる:技B", "忘れる:技C", "忘れる:技D"]
WZ2 = "技を覚える/個体2/技X"


def _kiru():
    kirikae.oku(kirikae.tsukuru(None))


def mk_toi(qs):
    t = _toi.Toi()
    for key, opts in qs:
        t.sentakushi[key] = {o: None for o in opts}
        t.kazu[key] = {}
        t.kukan[key] = 0
        t.hashiri[key] = 1
        t.kaisu[key] = 1
    t.n_hashiri = 1
    return t


def _timed_ok():
    return hasattr(A, "AVOID_TIMED_SUFFIX")


class TestV072Tsuzuki(unittest.TestCase):
    def setUp(self):
        _kiru()
        for key, opts in ((TR, TR_OPTS), (DG, DG_OPTS), (WZ, WZ_OPTS), (WZ2, WZ_OPTS)):
            if not _timed_ok() and key == TR:
                continue
            A.check_question(key, opts if (key != TR or _timed_ok()) else opts[:2])

    def tearDown(self):
        _kiru()

    def _hk(self, saki=("技を覚える",)):
        best = mk_toi([(TR, TR_OPTS), (DG, DG_OPTS)])
        st = henkou.GyoSettei(gyo_max=640, gyo_tsuika=320,
                              kagi_no_tsuzuki={"種類": ["道具を使う"],
                                               "先の種類": list(saki) if saki else "限らない", "数": 4})
        return henkou.Henkou(best, st)

    def test_row_goes_before_wildcard_and_both_answers_are_chosen(self):
        """決め 15: 「技を覚える/*」の行がある表で、「使う」（個体1）と「忘れる:<技>」の両方が選ばれる。"""
        hk = self._hk()
        base = [("技を覚える/*", "いつも", None, "覚えない", 0)]
        after = hk.oku(base, DG, "個体1", 0)
        new_toi = mk_toi([(DG, DG_OPTS), (WZ, WZ_OPTS)])
        outs = hk.kagi_tsuzuke(after, DG, new_toi, henkou.Sai("鍵の続き", 1, 0), frozenset(["技を覚える"]))
        self.assertTrue(outs)
        for c in outs:
            pol = A.Policy(c)
            self.assertEqual(pol.choose(DG, tuple(DG_OPTS))[0], "個体1")
            got = pol.choose(WZ, tuple(WZ_OPTS))[0]
            self.assertTrue(got.startswith("忘れる:"), got)
            i_new = [i for i, r in enumerate(c) if r[0] == WZ][0]
            i_wild = [i for i, r in enumerate(c) if r[0] == "技を覚える/*"][0]
            self.assertLess(i_new, i_wild)
        # 前の作り（末尾に置く oku）では、「/*」の行に隠れて「覚えない」が選ばれる（直した所の確かめ）
        old = hk.oku(after, WZ, "忘れる:技A", 0)
        self.assertEqual(A.Policy(old).choose(WZ, tuple(WZ_OPTS))[0], "覚えない")

    def test_no_wildcard_appends_and_never_overwrites_first_change(self):
        hk = self._hk(saki=None)
        after = hk.oku([], DG, "個体1", 0)
        new_toi = mk_toi([(DG, DG_OPTS + ["個体3"]), (WZ, WZ_OPTS)])     # 同じ鍵に新しい選択肢が出ても、使わない
        outs = hk.kagi_tsuzuke(after, DG, new_toi, henkou.Sai("鍵の続き", 1, 0), None)
        self.assertTrue(outs)
        for c in outs:
            self.assertEqual([r for r in c if r[0] == DG], [(DG, "いつも", None, "個体1", 0)])
            self.assertEqual(c[0], (DG, "いつも", None, "個体1", 0))          # 当たる行が無ければ、末尾に足す
            self.assertEqual(len(c), 2)

    def test_only_target_kind_and_no_default_option(self):
        """決め 17 の (1)・R3: 先の種類だけ。既定と同じ「覚えない」は使わない。"""
        hk = self._hk()
        after = hk.oku([], DG, "個体1", 0)
        tr2 = "トレーナー/人B＠場所2"
        new_toi = mk_toi([(DG, DG_OPTS), (WZ, WZ_OPTS), (tr2, ["戦う", "避ける"])])
        outs = hk.kagi_tsuzuke(after, DG, new_toi, henkou.Sai("鍵の続き", 1, 0), frozenset(["技を覚える"]))
        added = [r for c in outs for r in c if r not in after]
        self.assertEqual(len(outs), 4)                                   # 「忘れる:技A〜D」の 4 つ
        self.assertTrue(all(r[0] == WZ for r in added))
        self.assertFalse(any(r[3] == A.DEFAULTS["技を覚える"] for r in added))

    def test_nozoku_not_new_in_tsuzuki_and_tsuzuke(self):
        """X64-02・R1: 除く選択肢は、続き（先の種類を限らない時）にも、版 0.6.3 からの続けて試すにも入らない。"""
        if not _timed_ok():
            self.skipTest("約束が 0.7.0 より前（通る時を合わせる形が無い）")
        kirikae.oku(kirikae.tsukuru({"切り替え": ["通る時を合わせる避け方を除く"]}))
        hk = self._hk(saki=None)
        self.assertNotIn("避ける:北（向きを見て）", hk.sentakushi[TR])
        after = hk.oku([], DG, "個体1", 0)
        new_toi = mk_toi([(TR, TR_OPTS), (DG, DG_OPTS), (WZ, WZ_OPTS)])
        outs = hk.kagi_tsuzuke(after, DG, new_toi, henkou.Sai("鍵の続き", 1, 0), None)
        outs2 = hk.tsuzuke(after, new_toi, henkou.Sai("鍵の続き", 1, 0), 20)
        for c in outs + outs2:
            self.assertFalse(any(r[0] == TR and kirikae.nozoku("トレーナー", r[3]) for r in c))

    def test_round_robin(self):
        """決め 16・R2: 4 つの枠は、新しい物を出した 2 つの候補に、2 つずつ。順は種と巡で決まり、同じなら同じ。"""
        a = [("a", i) for i in range(4)]
        b = [("b", i) for i in range(4)]
        got = henkou.junban_ni_wariateru([a, b], 4, 7, 3)
        self.assertEqual(sorted(x[0] for x in got), ["a", "a", "b", "b"])
        self.assertEqual(got, henkou.junban_ni_wariateru([a, b], 4, 7, 3))
        self.assertEqual(henkou.junban_ni_wariateru([a[:1], b], 4, 7, 3).count(("a", 0)), 1)
        self.assertEqual(len(henkou.junban_ni_wariateru([a[:1], b[:1]], 4, 7, 3)), 2)
        firsts = {henkou.junban_ni_wariateru([a, b], 1, 7, r)[0][0] for r in range(20)}
        self.assertEqual(firsts, {"a", "b"})                               # 巡で順が変わる
        self.assertEqual(henkou.junban_ni_wariateru([], 4, 7, 3), [])

    def test_saigen_r1_r2_r3(self):
        """批判役の再現（saigen_tsuzuke.py の R1〜R3）を、直した作りで: 2 つの変えた候補（個体1・個体2）。"""
        for kiri in ([], ["通る時を合わせる避け方を除く"]):
            if kiri and not _timed_ok():
                continue
            kirikae.oku(kirikae.tsukuru({"切り替え": kiri}))
            hk = self._hk()
            narabi = []
            for ind, wz in (("個体1", WZ), ("個体2", WZ2)):
                after = hk.oku([], DG, ind, 0)
                new_toi = mk_toi([(TR, TR_OPTS), (DG, DG_OPTS), (wz, WZ_OPTS)])
                l2 = hk.kagi_tsuzuke(after, DG, new_toi, henkou.Sai("鍵の続き", 1, 0), frozenset(["技を覚える"]))
                narabi.append(l2)
            got = henkou.junban_ni_wariateru(narabi, 4, 1, 0)
            rows = [r for c in got for r in c]
            self.assertFalse(any(r[0] == TR for r in rows))                                   # R1
            self.assertEqual(sorted(sum(1 for c in got if (DG, "いつも", None, ind, 0) in c)
                                    for ind in ("個体1", "個体2")), [2, 2])                  # R2
            self.assertFalse(any(r[0].startswith("技を覚える/") and r[3] == "覚えない" for r in rows))   # R3
            _kiru()


class TestV072Json(unittest.TestCase):
    def test_bad_values_stop(self):
        bad = [None, [], {"hajime_te": {"kk": [2]}}, {"kagi_no_tsuzuki": {"種類": ["道具を使う"], "先の種類": ["技を覚える"], "数": 4.9}},
               {"kagi_no_tsuzuki": {"種類": "道具を使う", "先の種類": ["技を覚える"], "数": 4}},
               {"kagi_no_tsuzuki": {"種類": ["道具を使う"], "数": 4}},
               {"kagi_no_tsuzuki": {"種類": ["無い種類"], "先の種類": ["技を覚える"], "数": 4}},
               {"未定を許す": "false"}, {"gyo_max": True}, {"gyo_max": 0}, {"gyo_max": 80.0}, {"kizami": []},
               {"kizami_shurui": {"鍛える": "2ずつ"}}, {"mawasu_haba": {"鍛える": -1}}, {"切り替え": "x"},
               {"joken_tani": "相手"}, {"説明": 3}]
        for gd in bad:
            with self.assertRaises(ValueError, msg=repr(gd)):
                henkou.gyo_kensa(gd)
        with self.assertRaises(ValueError):
            kirikae.tsukuru({"未定を許す": "false", "切り替え": []})
        with self.assertRaises(ValueError):
            kirikae.tsukuru({"切り替え": "最初の手順書と同じ種類だけにする"})

    def test_good_values_pass_and_all_an_json_pass(self):
        henkou.gyo_kensa({})
        henkou.gyo_kensa({"kagi_no_tsuzuki": {"種類": "限らない", "先の種類": ["技を覚える"], "数": 4}})
        names = sorted(glob.glob(os.path.join(AN, "gyo_*.json")))
        self.assertTrue(names)
        for p in names:
            with io.open(p, encoding="utf-8") as f:
                henkou.gyo_kensa(json.load(f))

    def test_kizami_content_is_recorded(self):
        self.assertNotIn("刻み", henkou.GyoSettei().kiroku())
        a = henkou.GyoSettei(kizami=[1, 2, 3]).kiroku()
        b = henkou.GyoSettei(kizami=[1, 2, 4]).kiroku()
        self.assertEqual(a["刻みの数"], b["刻みの数"])
        self.assertNotEqual(a, b)


class TestV072Kiroku(unittest.TestCase):
    def tearDown(self):
        _kiru()

    def test_kirikae_kiroku_has_content(self):
        k1 = kirikae.tsukuru(None)
        k1.update({"切り替え": ["通る時を合わせる避け方を除く"], "除く選択肢": [{"種類": "トレーナー", "正規表現": "避ける.*"}]})
        k2 = json.loads(json.dumps(k1, ensure_ascii=False))
        k2["除く選択肢"] = [{"種類": "トレーナー", "正規表現": "避ける:.*"}]
        self.assertNotEqual(kirikae.kiroku(k1), kirikae.kiroku(k2))
        self.assertEqual(kirikae.kiroku(k1), kirikae.kiroku(json.loads(json.dumps(k1, ensure_ascii=False))))

    def test_worker_han_missing_or_different(self):
        from tansaku import HAN
        self.assertEqual(heiretsu.han_no_chigai({"探索の版": HAN}, HAN), "")
        self.assertTrue(heiretsu.han_no_chigai({}, HAN))
        self.assertTrue(heiretsu.han_no_chigai({"探索の版": None}, HAN))
        self.assertTrue(heiretsu.han_no_chigai(None, HAN))
        self.assertTrue(heiretsu.han_no_chigai({"探索の版": "tansaku-0.6.3"}, HAN))


class TestV072Sentaku(unittest.TestCase):
    def tearDown(self):
        _kiru()

    def test_trainer_fixed_to_fight(self):
        """決め 18 の (ア): トレーナーの行を消して「トレーナー/*」→ 戦う を置き、変えてよい種類から外す。"""
        kirikae.oku(kirikae.tsukuru({"切り替え": ["トレーナーを全部戦うに固定"]}))
        rows = [("トレーナー/a＠b", "いつも", None, "避ける", 0), ("回復/x", "いつも", None, "寄る", 0)]
        out = kirikae.hyo_wo_kezuru(rows)
        self.assertEqual(out, [rows[1], ("トレーナー/*", "いつも", None, "戦う", 0)])
        pol = A.Policy(out)
        self.assertEqual(pol.choose("トレーナー/c＠d", ("戦う", "避ける"))[0], "戦う")
        sh = kirikae.kaeteyoi_shurui(A, None)
        self.assertNotIn("トレーナー", sh)
        self.assertEqual(len(sh), len(A.KIND_NAMES) - 1)
        self.assertEqual(kirikae.kiroku()["外す種類"], ["トレーナー"])
        # 作り物のモデルで、島の形を作ると、トレーナーの鍵は変える候補に入らない
        model = yakusoku.moderu(kyotsu.TOY)
        kata = iriguchi._shima_no_katachi(A, model, {}, None, [], None)
        self.assertIn(("トレーナー/*", "いつも", None, "戦う", 0), kata["hajime"])
        t = _toi.atsumeru(model, Hyo(kata["hajime"], A), kyotsu.SEED, range(2))
        hk = henkou.Henkou(t, kata["gyo"], model.catalog()[1], model.catalog()[0])
        self.assertFalse(any(k.startswith("トレーナー/") for k in hk.keys))

    def test_tsukatta_kazu_counts_default(self):
        """X64-13: 表に行が無くても、既定で選ばれた分を数える。"""
        import importlib.util
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "nozoku_kakunin.py")
        spec = importlib.util.spec_from_file_location("nozoku_kakunin_shiken2", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        model = yakusoku.moderu(kyotsu.TOY)
        k = kirikae.tsukuru(None)
        k.update({"切り替え": ["通る時を合わせる避け方を除く"], "除く選択肢": [{"種類": "トレーナー", "正規表現": "避ける.*"}]})
        rows = [r for r in T.THROUGH_ROWS if not r[0].startswith("トレーナー")]
        out = m.tsukatta_kazu(model, k, rows, 4, 1)
        self.assertEqual(out["決まりに合う選択肢を取る行の数"], 0)
        self.assertGreater(out["決まりに合う選択肢が選ばれた回数"], 0)       # 行が 0 でも、既定の「避ける」で使っている
        self.assertEqual(out["決まりに合う選択肢が選ばれた回数"], out["そのうち既定で選ばれた回数"])


class TestV072Tsuzukikara(unittest.TestCase):
    def test_tsuzuki_without_save_stops(self):
        d = tempfile.mkdtemp(prefix="tansaku_")     # 一時の置き場（消さない。不老では TMPDIR を logs の下にして走らせる）
        out = os.path.join(d, "shima")
        base = ["--model", "api.example_toy:ToyModel", "--seed", "3", "--out", out, "--workers", "0", "--hours", "0.01"]
        self.assertEqual(iriguchi.main_shima(base + ["--tsuzuki"]), iriguchi.KODO["入口の誤り"])
        self.assertFalse(os.path.exists(os.path.join(out, iriguchi.KEKKA)))
        self.assertEqual(iriguchi.main_shima(base + ["--tsuzuki", "--shokai"]), iriguchi.KODO["入口の誤り"])


if __name__ == "__main__":
    unittest.main()
