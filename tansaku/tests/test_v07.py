# -*- coding: utf-8 -*-
"""版 0.7（下書き）で足した所の試験（2026-12-10）。値は、どれも作り物（約束の作り物の例のモデル）。

確かめること:
- 何も入れないときは、候補の並びが、版 0.6.3 の作り方と同じ（形の決めの記録も、前の欄だけ）。
- 20: 種類ごとの刻み（1 ずつ）と、鍵を回す時の数の幅。
- 17: 初めの手の候補の形（k ＝ 1 は条件つきの行 1 つ、k ＝ 2 は 2 行）、約束の形の検査を通る、上限を守る。
- 19: 条件つきの行を「戦闘と相手」で数える。
- 切り替え: 名前が未定なら止まる／除く選択肢を、候補と表の読みの両方から除く／出発点の表を削る。
- 新しい形を全部入れた島が、最後まで回り、数を記録する。
"""
import json
import os
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import heiretsu, henkou, kirikae, tansaku, toi, yakusoku
from tansaku.hyo import Hyo

ST = {"段の本数": [8, 32], "残す数": [6], "確かめの本数": 32, "でたらめの数": 6, "巡の上限": 10, "仕上げの巡の上限": 2,
      "曲線の本数": 32, "罰の本数": 32}
NM = kirikae.namae()["約束の名前"]


def _kiru():
    kirikae.oku(kirikae.tsukuru(None))


class TestV07Henkou(unittest.TestCase):
    def setUp(self):
        _kiru()
        self.model = yakusoku.moderu(kyotsu.TOY)
        self.t = toi.atsumeru(self.model, Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(4))
        self.rows = list(T.THROUGH_ROWS)

    def test_default_is_same_as_before(self):
        g = henkou.GyoSettei()
        hk = henkou.Henkou(self.t, g, self.model.catalog()[1], self.model.catalog()[0])
        for key in hk.keys:
            old = []
            for name, n in hk.sentaku(key):            # 版 0.6.3 の作り方（rows を渡さない並び）
                old.append(hk.oku(self.rows, key, name, n))
            if any(r[0] == key for r in self.rows):
                old.append(hk.kesu_kagi(self.rows, key))
            old = [c for c in old if hk.seigen_ok(c)]
            self.assertEqual(hk.kagi_no_kouho(self.rows, key), old)
            self.assertEqual(hk.kouho_17, [])
            self.assertEqual(hk.kouho_20, [])
        self.assertNotIn("初めの手", g.kiroku())
        self.assertNotIn("種類ごとの刻み", g.kiroku())
        self.assertEqual(henkou.gyo_settei_kara({"gyo_max": 80, "gyo_tsuika": 40, "joken_max": 3}).kiroku(),
                         henkou.GyoSettei(gyo_max=80, gyo_tsuika=40, joken_max=3).kiroku())

    def test_unknown_key_in_gyo_json_stops(self):
        with self.assertRaises(ValueError):
            henkou.gyo_settei_kara({"gyo_maxx": 1})

    def test_kizami_per_kind(self):
        g = henkou.GyoSettei(kizami_shurui={"鍛える": "1ずつ"})
        hk = henkou.Henkou(self.t, g)
        keys = [k for k in hk.keys if k.startswith("鍛える/") and hk.kazu.get(k)]
        self.assertTrue(keys)
        for k in keys:
            for name, lim in hk.kazu[k].items():
                nums = [n for nm, n in hk.sentaku(k) if nm == name]
                self.assertEqual(nums, list(range(1, lim[1] + 1)))
        others = [k for k in hk.keys if not k.startswith("鍛える/") and hk.kazu.get(k)]
        for k in others:
            for name, lim in hk.kazu[k].items():
                self.assertEqual([n for nm, n in hk.sentaku(k) if nm == name], hk._mae_no_kizami(lim[1]))

    def test_mawasu_haba(self):
        g = henkou.GyoSettei(kizami_shurui={"鍛える": "1ずつ"}, mawasu_haba={"鍛える": 1})
        hk = henkou.Henkou(self.t, g)
        k = [k for k in hk.keys if k.startswith("鍛える/") and hk.kazu.get(k)][0]
        name, lim = sorted(hk.kazu[k].items())[0]
        hi = lim[1]
        rows = hk.oku(self.rows, k, name, 7 if hi >= 8 else max(1, hi - 1))
        cur = [r[4] for r in rows if r[0] == k and r[1] == "いつも"][0]
        nums = [n for nm, n in hk.sentaku(k, rows) if nm == name]
        want = set(hk._mae_no_kizami(hi)) | {x for x in (cur - 1, cur, cur + 1) if 1 <= x <= hi}
        self.assertEqual(nums, sorted(want))
        # 前の刻みに無い数の候補は、20 の候補として数える
        cs = hk.kagi_no_kouho(rows, k)
        for c in hk.kouho_20:
            self.assertIn(c, cs)

    def test_hajime_te(self):
        g = henkou.GyoSettei(gyo_max=200, hajime_te={"k": [1, 2]})
        hk = henkou.Henkou(self.t, g)
        keys = [k for k in hk.keys if k.startswith(NM["戦闘の手の種類"] + "/")]
        self.assertTrue(keys)
        n1 = n2 = 0
        for k in keys:
            cs = hk.kagi_no_kouho(self.rows, k)
            for c in hk.kouho_17:
                self.assertIn(c, cs)
                A.Policy(c)
                self.assertTrue(hk.seigen_ok(c))
                added = len(c) - len(self.rows)
                words = [r[1] for r in c if r[0] == k]
                if NM["相手への最初の行動"] in words and added == 1:
                    n1 += 1
                elif NM["相手への行動が回目以降"] in words and added == 2:
                    n2 += 1
                    i = [r[1] for r in c].index(NM["相手への行動が回目以降"])
                    self.assertEqual(c[i][2], 3)           # k ＝ 2 → 3 回目以降は基本の手
                    self.assertEqual(c[i + 1][1], "いつも")
                else:
                    self.fail("初めの手の候補の形が違う")
        self.assertGreater(n1, 0)
        self.assertGreater(n2, 0)
        # 上限が詰まっていれば、作らない
        g2 = henkou.GyoSettei(gyo_max=len(self.rows), joken_max=0, hajime_te={"k": [1, 2]})
        g2.kijun_wo_oku(self.rows)
        hk2 = henkou.Henkou(self.t, g2)
        for k in keys:
            hk2.kagi_no_kouho(self.rows, k)
            self.assertEqual(hk2.kouho_17, [])

    def test_joken_tani(self):
        k1, k2 = "戦闘の手/某/相手イ/個体1", "戦闘の手/某/相手ロ/個体1"
        rows = [(k1, "自分のHPが赤", None, "逃げる", 0), (k2, "自分のHPが赤", None, "逃げる", 0)]
        self.assertEqual(henkou.joken_no_kazu(rows, "戦闘"), {"某": 2})
        self.assertEqual(henkou.joken_no_kazu(rows, "戦闘と相手"), {"某/相手イ": 1, "某/相手ロ": 1})
        g = henkou.GyoSettei(joken_max=1, joken_tani="戦闘と相手")
        hk = henkou.Henkou(self.t, g)
        self.assertTrue(hk.seigen_ok(rows))
        g0 = henkou.GyoSettei(joken_max=1)
        self.assertFalse(henkou.Henkou(self.t, g0).seigen_ok(rows))
        with self.assertRaises(ValueError):
            henkou.GyoSettei(joken_tani="ほか")


class TestV07Kirikae(unittest.TestCase):
    def tearDown(self):
        _kiru()

    def test_mitei_stops(self):
        with self.assertRaises(ValueError):
            kirikae.tsukuru({"切り替え": ["録画の向きから作った避け方を除く"]})
        k = kirikae.tsukuru({"切り替え": ["録画の向きから作った避け方を除く"], "未定を許す": True})
        self.assertEqual(k["未定のまま"], ["録画の向きから作った避け方を除く"])
        with self.assertRaises(ValueError):
            kirikae.tsukuru({"切り替え": ["無い名前"]})

    def _nozoku_toy(self, pattern):
        """作り物の名前ファイルで、トレーナーの選択肢 pattern を除く決まりを当てる。"""
        k = kirikae.tsukuru(None)
        k.update({"切り替え": ["通る時を合わせる避け方を除く"],
                  "除く選択肢": [{"種類": "トレーナー", "正規表現": pattern}]})
        kirikae.oku(k)

    def test_policy_filters_and_default_falls_back(self):
        self._nozoku_toy("避ける.*")
        key = "トレーナー/誰か＠どこか"
        pol = kirikae.policy(A, [])
        self.assertEqual(pol.choose(key, ("戦う", "避ける")), ("戦う", 0, -1))     # 既定（避ける）を除いた後は、残りの先頭
        pol2 = kirikae.policy(A, [(key, "いつも", None, "避ける", 0)])
        self.assertEqual(pol2.choose(key, ("戦う", "避ける"))[0], "戦う")
        _kiru()
        self.assertEqual(kirikae.policy(A, []).choose(key, ("戦う", "避ける"))[0], "避ける")   # 切り替えが無ければ前のまま
        self.assertEqual(type(kirikae.policy(A, [])), A.Policy)

    def test_hyo_wo_kezuru_and_kinds(self):
        self._nozoku_toy("避ける.*")
        rows = [("トレーナー/a＠b", "いつも", None, "避ける", 0), ("トレーナー/c＠d", "いつも", None, "戦う", 0),
                ("回復/x", "いつも", None, "寄る", 0)]
        self.assertEqual(kirikae.hyo_wo_kezuru(rows), rows[1:])
        k = kirikae.tsukuru({"切り替え": ["最初の手順書と同じ種類だけにする"]})
        k["種類"] = ["トレーナー"]
        kirikae.oku(k)
        self.assertEqual(kirikae.hyo_wo_kezuru(rows), rows[:2])
        _kiru()
        self.assertEqual(kirikae.hyo_wo_kezuru(rows), rows)

    def test_env_is_set_for_workers(self):
        k = kirikae.tsukuru({"切り替え": ["最初の手順書と同じ種類だけにする"]})
        kirikae.oku(k)
        self.assertIn(kirikae.ENV, os.environ)
        self.assertEqual(json.loads(os.environ[kirikae.ENV])["切り替え"], ["最初の手順書と同じ種類だけにする"])
        _kiru()
        self.assertNotIn(kirikae.ENV, os.environ)


def _kakunin_mod():
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "nozoku_kakunin.py")
    spec = importlib.util.spec_from_file_location("nozoku_kakunin_shiken", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class TestV07Kakunin(unittest.TestCase):
    """除く選択肢の確かめの台本（scripts/nozoku_kakunin.py）と、約束 0.7.0 の口（版 0.7 で足した。2026-12-13）。"""

    def tearDown(self):
        _kiru()

    def test_nozoku_kakunin_counts(self):
        m = _kakunin_mod()
        model = yakusoku.moderu(kyotsu.TOY)
        k = kirikae.tsukuru(None)
        k.update({"切り替え": ["通る時を合わせる避け方を除く"], "除く選択肢": [{"種類": "トレーナー", "正規表現": "避ける.*"}]})
        out = m.kazoeru(model, k, 4, 1)
        self.assertGreater(out["除く選択肢が出た鍵の数"], 0)          # 作り物のモデルの「避ける」に合う
        self.assertGreater(out["除く選択肢が出た問いの回数"], 0)
        self.assertEqual(out["除く選択肢が選ばれた回数"], 0)          # 切り替えを入れると、1 度も選ばれない
        self.assertGreater(out["選ばれた回数"], 0)
        k2 = kirikae.tsukuru(None)
        k2.update({"切り替え": ["通る時を合わせる避け方を除く"], "除く選択肢": [{"種類": "トレーナー", "正規表現": "合わない名前"}]})
        out2 = m.kazoeru(model, k2, 4, 1)
        self.assertEqual(out2["除く選択肢が出た鍵の数"], 0)          # 名前が合わなければ 0 と出る（写し違いが分かる）

    def test_api07_names(self):
        if not hasattr(A, "MOVE_ORDERS"):
            self.skipTest("約束が 0.7.0 より前（move_order と、通る時を合わせる避け方の名前が無い）")
        k = kirikae.tsukuru({"切り替え": ["基本の技を前の形に戻す", "通る時を合わせる避け方を除く"]})
        self.assertEqual(k["モデルの引数"], {"move_order": "一覧"})
        kirikae.yakusoku_to_terasu(A, k)                       # 写した名前が、約束と合う
        kirikae.oku(k)
        model = yakusoku.moderu(kyotsu.TOY)
        self.assertEqual(model.move_order, "一覧")
        self.assertTrue(kirikae.nozoku("トレーナー", "避ける:x" + A.AVOID_TIMED_SUFFIX))
        self.assertFalse(kirikae.nozoku("トレーナー", "避ける:x"))
        _kiru()
        self.assertEqual(yakusoku.moderu(kyotsu.TOY).move_order, A.MOVE_ORDER_DEFAULT)

    def test_api06_refuses_new_names(self):
        if hasattr(A, "AVOID_TIMED_SUFFIX"):
            self.skipTest("約束が 0.7.0")
        k = kirikae.tsukuru({"切り替え": ["通る時を合わせる避け方を除く"]})
        with self.assertRaises(ValueError):
            kirikae.yakusoku_to_terasu(A, k)


class TestV07Tsuzuki(unittest.TestCase):
    """鍵を回す巡の続き（下書き 4。2026-12-13）。"""

    def setUp(self):
        _kiru()

    def _shima(self, gd, max_jun=None):
        model = yakusoku.moderu(kyotsu.TOY)
        g = henkou.gyo_settei_kara(gd)
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            st = tansaku.TansakuSettei(ST)
            rows = list(T.THROUGH_ROWS)
            batsu = tansaku.batsu_wo_kimeru(nb, rows, st["罰の本数"], st["罰の余裕"])
            sh = tansaku.Shima(nb, model, 11, st, g, batsu, rows, model.catalog()[1], model.catalog()[0])
            sh.mawasu(None, None, max_jun)
        return sh

    def test_off_makes_no_tsuzuki(self):
        """続きを切ると、続きの候補が作られない（版 0.6.3 と同じ探索かは、dougu/toy_hikaku.py で、封じた版と照らす）。"""
        a = self._shima({"gyo_max": 80, "gyo_tsuika": 40, "joken_max": 3}, 6)
        self.assertNotIn("鍵を回す巡の続き", a.gyo.kiroku())
        self.assertEqual(a.jotai["新しい形の候補"].get("続き", 0), 0)

    def test_tsuzuki_runs_and_counts(self):
        kinds = [k for k, asked in A.KIND_ASKED.items() if asked]
        sh = self._shima({"gyo_max": 200, "gyo_tsuika": 100, "joken_max": 3,
                          "kagi_no_tsuzuki": {"種類": kinds, "先の種類": "限らない", "数": 4}})
        j = sh.jotai
        self.assertEqual(j["段"], "終わり")
        self.assertEqual(j["エラー"], {})
        self.assertGreater(j["新しい形の候補"].get("続き", 0), 0)     # 変えた後に新しく現れた鍵・選択肢を使う候補が出る
        self.assertEqual(sh.gyo.kiroku()["鍵を回す巡の続き"], {"種類": sorted(kinds), "先の種類": "限らない", "数": 4})
        A.Policy(sh.saiyo())
        with self.assertRaises(ValueError):
            henkou.gyo_settei_kara({"kagi_no_tsuzuki": {"種類": [], "先の種類": ["技を覚える"], "数": 4}})


class TestV07Shima(unittest.TestCase):
    def setUp(self):
        _kiru()

    def test_all_new_shapes_run(self):
        model = yakusoku.moderu(kyotsu.TOY)
        g = henkou.gyo_settei_kara({"gyo_max": 120, "gyo_tsuika": 60, "joken_max": 3, "joken_tani": "戦闘と相手",
                                    "kizami_shurui": {"鍛える": "1ずつ"}, "mawasu_haba": {"鍛える": 3},
                                    "hajime_te": {"k": [1, 2]}})
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            st = tansaku.TansakuSettei(ST)
            rows = list(T.THROUGH_ROWS)
            batsu = tansaku.batsu_wo_kimeru(nb, rows, st["罰の本数"], st["罰の余裕"])
            sh = tansaku.Shima(nb, model, 11, st, g, batsu, rows, model.catalog()[1], model.catalog()[0])
            sh.mawasu(None, None, None)
        j = sh.jotai
        self.assertEqual(j["段"], "終わり")
        self.assertEqual(j["エラー"], {})
        self.assertGreater(j["新しい形の候補"]["17"], 0)
        k = sh.kekka()
        for na in ("新しい形の候補", "新しい形で入れ替えた", "採った表の新しい形"):
            self.assertIn(na, k)
        self.assertEqual(k["採った表の新しい形"]["行の数"], len(sh.saiyo()))
        A.Policy(sh.saiyo())


if __name__ == "__main__":
    unittest.main()
