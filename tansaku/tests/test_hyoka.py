# -*- coding: utf-8 -*-
"""hyoka.py（評価と、区間ごとの結果の使い回し）の試験。値は、どれも作り物。"""
import json
import math
import os
import subprocess
import sys
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import hyoka as H
from tansaku import jikkosha as J
from tansaku import kakunin, ransu, toi, yakusoku
from tansaku.hyo import Hyo

ST = H.Settei(1800.0, 900.0)
N = 24
ZURE = "tansaku.tsukurimono.chiisai:ZureModel"
TASHITA = "tansaku.tsukurimono.chiisai:TashitaModel"


class TestTsukaimawashi(unittest.TestCase):
    """使い回しても、結果が 1 ビットも変わらないこと。"""

    def _same(self, spec, base_rows, n_runs, limit):
        model = yakusoku.moderu(spec)
        jk = kyotsu.jk()
        cands = [list(base_rows)] + [c[2] for c in kyotsu.kouho(model, base_rows, kyotsu.SEED, range(4), limit)]
        hyos = [Hyo(r, A) for r in cands]
        plain = H.Hyoka(model, jk, tsukaimawashi=False)
        want = [plain.hyoka(h, kyotsu.SEED, range(n_runs), True).gyo() for h in hyos]
        reuse = H.Hyoka(model, jk, tashikame=1)
        got = [reuse.hyoka(h, kyotsu.SEED, range(n_runs), True).gyo() for h in hyos]
        self.assertEqual(got, want)
        self.assertGreater(sum(reuse.n_habuki), 0)
        self.assertEqual(reuse.n_tashikame, sum(reuse.n_habuki))          # 使い回した回を、ぜんぶ確かめた
        # 評価の順を変えても（覚えの中身が違っても）、同じ
        other = H.Hyoka(model, jk)
        order = ransu.narabi(len(hyos), "jun", 1)
        got2 = {i: other.hyoka(hyos[i], kyotsu.SEED, range(n_runs), True).gyo() for i in order}
        self.assertEqual([got2[i] for i in range(len(hyos))], want)
        return len(hyos)

    def test_toy(self):
        for rows in ((), T.THROUGH_ROWS, T.VARIANT_ROWS):
            self.assertGreater(self._same(kyotsu.TOY, rows, 10, 30), 10)

    def test_shukai(self):
        self.assertGreater(self._same(kyotsu.SHUKAI, T.THROUGH_ROWS, 5, 24), 10)

    def test_placeholder_model(self):
        self._same(kyotsu.KARI, T.THROUGH_ROWS, 5, 12)

    def _detarame(self, spec, base, n_tables, runs, check_paths=False, tag="detarame"):
        """でたらめな表（まとめて指す行・メニューの条件・数の選択肢・行の順・2〜3 か所の変更・1 つの欄だけの変更）で、
        使い回しあり・なしを比べる。tag は、表づくりの乱数の名前（下で確かめる道を、通る物を選んである）。"""
        model = yakusoku.moderu(spec)
        jk = kyotsu.jk()
        tables, z = kyotsu.detarame_na_hyo(model, base, n_tables, range(8), tag)
        self.assertGreater(min(z.n_wide, z.n_menu, z.n_kazu), 0)
        self.assertGreater(min(z.n_hikisu, z.n_kazu_dake, z.n_kotoba), 0)   # 1 つの欄だけが違う表も、入っている
        hyos = [Hyo(r, A) for r in tables]
        plain = H.Hyoka(model, jk, tsukaimawashi=False)
        res = [plain.hyoka(h, kyotsu.SEED, runs, True) for h in hyos]
        want = [r.gyo() for r in res]
        # 使い回した葉のうち、行のある問いを含む物・メニューの確かめを含む物を数える（その道が、通ったか）
        ev = H.Hyoka(model, jk, tashikame=1)
        hit = {"行": 0, "確かめ": 0, "問いなし": 0}
        inner = ev._kukan

        def spy(hyo, seed, run, k, sbytes, skey):
            before = ev.n_habuki[k]
            ha = inner(hyo, seed, run, k, sbytes, skey)
            if ev.n_habuki[k] > before:
                f = ha[H.L_TOKUCHO]
                hit["行"] += 1 if f[J.F_GYO] > 0 else 0
                hit["確かめ"] += 1 if f[J.F_TASHIKAME] > 0 else 0
                hit["問いなし"] += 1 if not ha[H.L_KAGI] else 0
            return ha
        ev._kukan = spy
        self.assertEqual([ev.hyoka(h, kyotsu.SEED, runs, True).gyo() for h in hyos], want)
        self.assertGreater(hit["行"], 0)
        self.assertGreater(hit["確かめ"], 0)
        # 逆の順
        rev = H.Hyoka(model, jk)
        got = {i: rev.hyoka(hyos[i], kyotsu.SEED, runs, True).gyo() for i in reversed(range(len(hyos)))}
        self.assertEqual([got[i] for i in range(len(hyos))], want)
        # 覚えを小さくして（数で・大きさで）、途中で忘れても同じ。忘れた後にも、使い回しが起きていること
        per = len(runs) * model.n_sections()
        for kw in ({"max_ha": 4 * per}, {"max_byte": 4 * per * 1200}):
            small = H.Hyoka(model, jk, **kw)
            self.assertEqual([small.hyoka(h, kyotsu.SEED, runs, True).gyo() for h in hyos], want)
            self.assertGreater(small.n_wasure, 0, msg=str(kw))
            self.assertGreater(sum(small.n_habuki), 0, msg=str(kw))
            if "max_ha" in kw:
                self.assertLessEqual(small.kazu()["覚えている結果"], 4 * per)
            else:
                self.assertLess(small.kazu()["覚えの大きさの見積もり"], 4 * per * 1200 + 100000)
        if check_paths:
            owari = [x for r in res for x in r.owari]
            self.assertIn(H.ZENMETSU, owari)
            self.assertGreater(hit["問いなし"], 0)
        return res

    def test_random_tables_toy(self):
        self._detarame(kyotsu.TOY, ((), T.THROUGH_ROWS, T.VARIANT_ROWS), 120, list(range(6)), tag="detarame7")

    def test_random_tables_shukai(self):
        self._detarame(kyotsu.SHUKAI2, ((), T.THROUGH_ROWS, T.VARIANT_ROWS), 50, list(range(4)), tag="detarame7")

    def test_random_tables_small_model(self):
        """作り物の例に無い形: 問いが 0 個の区間、問う前に途中で終える区間、区間をまたぐ同じ鍵。"""
        res = self._detarame(kyotsu.CHIISAI, ((),) + kakunin.CH_ROWS[1:], 150, list(range(10)), True)
        self.assertIn(H.MIKAN, [x for r in res for x in r.owari])
        self._detarame("tansaku.tsukurimono.chiisai:ChiisaiYomuModel", ((),), 80, list(range(8)))

    def test_state_order_does_not_matter(self):
        """入口の状態の dict の並びで動きが変わるモデル（約束の S02 に反する形）でも、使い回しで結果が変わらない
        （評価器が、区間の境目で、状態を保存した形から読み戻すので）。"""
        self._detarame("tansaku.tsukurimono.chiisai:ChiisaiNarabiModel", ((),) + kakunin.CH_ROWS[1:], 150, list(range(10)))


class TestHyoka(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = yakusoku.moderu(kyotsu.TOY)
        cls.jk = kyotsu.jk()

    def test_same_seed_same_result_and_seed_matters(self):
        h = Hyo(T.THROUGH_ROWS, A)
        a = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED, range(N))
        b = H.Hyoka(yakusoku.moderu(kyotsu.TOY), kyotsu.jk()).hyoka(h, kyotsu.SEED, range(N))
        c = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED + 1, range(N))
        self.assertEqual(a.gyo(), b.gyo())
        self.assertNotEqual(a.gyo(), c.gyo())
        self.assertEqual(a.runs, list(range(N)))
        self.assertTrue(a.meta["作り物の値"])
        self.assertEqual(a.meta["表"], h.shimon())
        self.assertEqual(H.kekka_no_shimon([a], ST), H.kekka_no_shimon([b], ST))
        self.assertNotEqual(H.kekka_no_shimon([a], ST), H.kekka_no_shimon([c], ST))

    def test_runs_can_be_split_and_order_is_kept(self):
        h = Hyo(T.VARIANT_ROWS, A)
        ev = H.Hyoka(self.model, self.jk)
        whole = ev.hyoka(h, kyotsu.SEED, range(N)).gyo()
        ev2 = H.Hyoka(self.model, self.jk)
        parts = ev2.hyoka(h, kyotsu.SEED, range(N // 2, N)).gyo() + ev2.hyoka(h, kyotsu.SEED, range(N // 2)).gyo()
        self.assertEqual(sorted(parts), whole)
        order = [5, 2, 9, 0]
        r = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED, order)
        self.assertEqual(r.runs, order)
        self.assertEqual(r.gyo(), [whole[i] for i in order])
        self.assertRaises(ValueError, ev.hyoka, h, kyotsu.SEED, [1, 2, 1])

    def test_counts_of_simulated_and_reused_sections(self):
        h = Hyo(T.THROUGH_ROWS, A)
        ev = H.Hyoka(self.model, self.jk)
        r = ev.hyoka(h, kyotsu.SEED, range(N))
        visited = sum(min(s + 1, 3) for s in r.susumi)
        self.assertEqual(sum(ev.n_moshi), visited)
        self.assertEqual(sum(ev.n_habuki), 0)
        ev.kazu_wo_modosu()
        ev.hyoka(h, kyotsu.SEED, range(N))
        self.assertEqual(sum(ev.n_moshi), 0)
        self.assertEqual(sum(ev.n_habuki), visited)
        self.assertEqual(ev.kazu()["覚えている結果"], visited)
        self.assertGreater(ev.kazu()["覚えの大きさの見積もり"], 0)
        ev.wasureru()
        ev.kazu_wo_modosu()
        ev.hyoka(h, kyotsu.SEED, range(N))
        self.assertEqual(sum(ev.n_moshi), visited)

    def test_row_for_unasked_key_reuses_everything(self):
        base = Hyo(T.THROUGH_ROWS, A)
        ghost = Hyo(list(T.THROUGH_ROWS) + [("拾う/どこにも無い物", "いつも", None, "拾う", 0)], A)
        ev = H.Hyoka(self.model, self.jk)
        a = ev.hyoka(base, kyotsu.SEED, range(N))
        ev.kazu_wo_modosu()
        b = ev.hyoka(ghost, kyotsu.SEED, range(N))
        self.assertEqual(sum(ev.n_moshi), 0)
        d = H.sa(b, a, ST)
        self.assertTrue(d["すべて0"])
        self.assertEqual(d["差の平均"], 0.0)

    def test_change_in_last_section_reuses_the_front(self):
        base = Hyo(T.THROUGH_ROWS, A)
        t = toi.atsumeru(self.model, base, kyotsu.SEED, range(N))
        K = self.model.n_sections()
        last = [key for key in t.kagi() if t.kukan[key] == K - 1 and len(t.sentakushi[key]) > 1]
        self.assertTrue(last)
        key = last[0]
        ev = H.Hyoka(self.model, self.jk)
        ev.hyoka(base, kyotsu.SEED, range(N))
        for name in t.sentakushi[key]:
            ev.kazu_wo_modosu()
            ev.hyoka(Hyo([(key, "いつも", None, name, 0)] + list(T.THROUGH_ROWS), A), kyotsu.SEED, range(N))
            self.assertEqual(sum(ev.n_moshi[:K - 1]), 0)
            self.assertEqual(ev.n_habuki[0], N)

    def test_stopped_runs_are_kept_with_penalty(self):
        h = Hyo((), A)
        r = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED, range(60), True)
        self.assertEqual(len(r.T), 60)
        stopped = [i for i in range(60) if r.owari[i] != H.OETA]
        self.assertTrue(stopped)                                   # 既定だけの表では、途中で終える回が出る
        self.assertTrue(all(r.owari[i] == H.ZENMETSU and r.zenmetsu[i] >= A.MAX_WIPES for i in stopped))
        pen = r.batsu_tsuki(ST)
        for i in range(60):
            if r.owari[i] == H.OETA:
                self.assertEqual(r.susumi[i], 3)
                self.assertEqual(pen[i], r.T[i])
                self.assertEqual(len(r.kukan[i]), 3)
            else:
                self.assertLess(r.susumi[i], 3)
                self.assertEqual(pen[i], r.T[i] + 1800.0 + 900.0 * (3 - r.susumi[i]))
                self.assertEqual(len(r.kukan[i]), r.susumi[i] + 1)  # 途中で終えた区間の時間も入っている
            t = 0.0
            for x in r.kukan[i]:
                t += x
            self.assertEqual(t, r.T[i])
        m = H.matome(r, ST)
        self.assertEqual(m["本数"], 60)
        self.assertEqual(m["終えた本数"] + len(stopped), 60)
        self.assertEqual(m["全滅が上限に達した本数"], len(stopped))
        self.assertAlmostEqual(m["途中で終えた割合"], len(stopped) / 60.0)
        self.assertEqual(m["平均（罰つき）"], H.mokuteki(r, ST))
        self.assertGreater(m["平均（罰つき）"], m["平均（終えた回だけ）"])   # 除くと短く見える、を数で
        self.assertGreaterEqual(H.mokuteki(r, ST, "遅い回"), m["平均（罰つき）"])
        self.assertRaises(ValueError, H.mokuteki, r, ST, "中央")
        self.assertEqual(m["標準誤差"], math.sqrt(ransu.bunsan(pen) / 60))

    def test_unfinished_runs_are_kept_with_penalty(self):
        """計算を終えなかった回（戦闘のターンの上限）も、除かずに、罰を足す。"""
        model = yakusoku.moderu(kyotsu.CHIISAI)
        r = H.Hyoka(model, self.jk).hyoka(Hyo(kakunin.CH_ROWS[2], A), kyotsu.SEED, range(12))
        self.assertEqual(r.owari, [H.MIKAN] * 12)
        self.assertEqual(r.susumi, [2] * 12)
        pen = r.batsu_tsuki(ST)
        self.assertEqual(pen, [r.T[i] + 1800.0 + 900.0 * 2 for i in range(12)])
        m = H.matome(r, ST)
        self.assertEqual((m["計算を終えなかった本数"], m["全滅が上限に達した本数"], m["終えた本数"]), (12, 0, 0))
        self.assertIsNone(m["平均（終えた回だけ）"])
        self.assertEqual(m["途中で終えた割合"], 1.0)

    def test_other_executor_on_same_simulations(self):
        h = Hyo(T.THROUGH_ROWS, A)
        ev = H.Hyoka(self.model, self.jk)
        a = ev.hyoka(h, kyotsu.SEED, range(N))
        ev.kazu_wo_modosu()
        g = ev.hyoka(h, kyotsu.SEED, range(N), jk=self.jk.kaeta(ningen=False))
        self.assertEqual(sum(ev.n_moshi), 0)                       # 模擬し直さない
        # ゲーム側だけ ＝ ゲーム側の時間 ＋ 仮の値 × 仮置きの回数（v0.9 の作り物の例には、仮置きの出来事が 1 つある）
        P0 = set(ev._jk_no(self.jk.kaeta(ningen=False))[1])
        self.assertEqual(len(P0), 1)
        P0 = P0.pop()
        for i in range(N):
            self.assertAlmostEqual(g.T[i], g.G[i] + P0 * g.kari[i], delta=1e-9)
        self.assertEqual(g.G, a.G)
        self.assertFalse(g.meta["人の時間を足した"])
        self.assertTrue(all(a.T[i] > g.T[i] for i in range(N)))
        other = self.jk.kaeta(押すと縮む={"text": False, "battle_text": False})
        self.assertRaises(ValueError, ev.hyoka, h, kyotsu.SEED, range(2), False, other)

    def test_placeholder_counts_and_width(self):
        model = yakusoku.moderu(kyotsu.KARI)
        ev = H.Hyoka(model, self.jk)
        h = Hyo(T.THROUGH_ROWS, A)
        mid = ev.hyoka(h, kyotsu.SEED, range(6))
        self.assertTrue(all(x > 0 for x in mid.kari))
        self.assertGreater(ev.kazu()["組5でない仮置きの回数"], 0)       # 作り物では text を仮置きにしてある
        self.assertEqual(ev.kazu()["表に無い型の回数"], 0)
        self.assertEqual(H.matome(mid, ST)["仮の値を当てた回数の平均"], sum(mid.kari) / 6)
        self.assertFalse(mid.meta["仮の値が作れない"])
        ev.kazu_wo_modosu()
        lo = ev.hyoka(h, kyotsu.SEED, range(6), jk=self.jk.kaeta(仮の値={"決め方": "組5の中央", "位置": "下"}))
        hi = ev.hyoka(h, kyotsu.SEED, range(6), jk=self.jk.kaeta(仮の値={"決め方": "組5の中央", "位置": "上"}))
        self.assertEqual(sum(ev.n_moshi), 0)                           # 幅を替えても、模擬し直さない
        self.assertTrue(all(lo.T[i] < mid.T[i] < hi.T[i] for i in range(6)))
        self.assertEqual(lo.meta["仮の値の位置"], "下")
        toy = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED, range(6))
        self.assertGreater(sum(toy.kari), 0)          # v0.9 の作り物の例は、仮置きの出来事を 1 つ持つ（「event:待ち」）

    def test_no_learning_and_deterministic_person(self):
        """標準の実行者: 習熟の入力は無い。同じ表・同じゲームの乱数なら、何度評価しても同じ（人の側は決定的）。"""
        h = Hyo(T.THROUGH_ROWS, A)
        self.assertRaises(TypeError, H.Hyoka, self.model, self.jk, keiken={0: 3})
        a = H.Hyoka(self.model, self.jk, tsukaimawashi=False).hyoka(h, kyotsu.SEED, range(N))
        b = H.Hyoka(self.model, self.jk).hyoka(h, kyotsu.SEED, list(reversed(range(N))))
        self.assertEqual(a.T, list(reversed(b.T)))

    def test_several_executors_at_once(self):
        """hyoka_fukusu: 模擬は 1 回で、実行者モデルごとの結果が、1 つずつ評価したのと同じ。"""
        h = Hyo(T.VARIANT_ROWS, A)
        jks = [self.jk, self.jk.kaeta(ichi="上"), self.jk.kaeta(ichi={"見る_b": "下"}), self.jk.kaeta(ningen=False)]
        ev = H.Hyoka(self.model, self.jk)
        many = ev.hyoka_fukusu(h, kyotsu.SEED, range(N), jks, True)
        n_moshi = sum(ev.n_moshi)
        for j, jk in enumerate(jks):
            one = H.Hyoka(self.model, jk).hyoka(h, kyotsu.SEED, range(N), True)
            self.assertEqual(many[j].gyo(), one.gyo())
            self.assertEqual(many[j].meta["値の位置"], dict(jk.ichi))
        self.assertLessEqual(n_moshi, 3 * N)                       # 区間の模擬は、走り 1 本あたり、区間の数まで
        self.assertTrue(all(many[1].T[i] > many[0].T[i] for i in range(N)))

    def test_extra_types_must_be_in_executor_model(self):
        """モデルが足した型が、実行者モデルの「足した型」に無ければ、評価器を作る所で止まる。"""
        model = yakusoku.moderu(TASHITA)
        self.assertRaises(ValueError, H.Hyoka, model, kyotsu.jk_zero())
        h = Hyo(T.THROUGH_ROWS, A)
        res, kari = {}, {}
        for saki in ("ゲームだけ", "入力", "移動", "ターン"):
            ev = H.Hyoka(model, kyotsu.jk_zero(足した型={"other:きらきら": saki}))
            res[saki] = ev.hyoka(h, kyotsu.SEED, range(4), True)
            self.assertEqual(ev.kazu()["表に無い型の回数"], 0)
            P = set(ev._jk_no(ev.jk)[1])                               # 仮の値（組 5 の中央。足した型が組 5 に入ると変わる）
            self.assertEqual(len(P), 1)
            p0 = P.pop()
            kari[saki] = [p0 * res[saki].kari[i] for i in range(4)]
        n_sec = [len(x) for x in res["ゲームだけ"].kukan]             # 入った区間の数（区間ごとに 2 回数える作り物）
        for saki, per in (("入力", 0.3), ("移動", 2.0), ("ターン", 1.0)):   # 作り物の値（中央）: 1 回あたりの秒
            for i in range(4):
                d = (res[saki].T[i] - kari[saki][i]) - (res["ゲームだけ"].T[i] - kari["ゲームだけ"][i])
                self.assertAlmostEqual(d, per * 2 * n_sec[i], delta=1e-9)

    def test_paired_difference(self):
        ev = H.Hyoka(self.model, self.jk)
        a = ev.hyoka(Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, range(N))
        b = ev.hyoka(Hyo(T.VARIANT_ROWS, A), kyotsu.SEED, range(N))
        d = H.sa(a, b, ST)
        self.assertEqual(d["本数"], N)
        self.assertAlmostEqual(d["差の平均"], H.mokuteki(a, ST) - H.mokuteki(b, ST), delta=1e-9)
        self.assertEqual(d["aが短い本数"] + d["bが短い本数"] + d["差がちょうど0の本数"], N)
        self.assertFalse(d["すべて0"])
        bs = H.sa_bootstrap(a, b, ST, "平均", 100, 5)
        self.assertAlmostEqual(bs["差"], d["差の平均"], delta=1e-9)
        self.assertAlmostEqual(bs["標準誤差"], d["標準誤差"], delta=0.5 * d["標準誤差"])
        self.assertEqual(bs, H.sa_bootstrap(a, b, ST, "平均", 100, 5))
        c = ev.hyoka(Hyo(T.THROUGH_ROWS, A), kyotsu.SEED + 1, range(N))
        self.assertRaises(ValueError, H.sa, a, c, ST)
        self.assertRaises(ValueError, H.sa_bootstrap, a, b, ST, "中央")

    def test_slow_runs_objective_by_hand(self):
        """「遅い回の平均」と、その差の bootstrap を、別の書き方で確かめる。"""
        ev = H.Hyoka(self.model, self.jk)
        a = ev.hyoka(Hyo((), A), kyotsu.SEED, range(N))                 # 途中で終える回がある表
        b = ev.hyoka(Hyo(T.VARIANT_ROWS, A), kyotsu.SEED, range(N))
        pa, pb = a.batsu_tsuki(ST), b.batsu_tsuki(ST)
        n_osoi = 5                                                      # 24 本の 2 割 ＝ 4.8 → 5 本

        def slow(xs):
            return math.fsum(sorted(xs)[-n_osoi:]) / n_osoi
        self.assertEqual(H.mokuteki(a, ST, "遅い回"), slow(pa))
        self.assertEqual(H.matome(a, ST)["遅い回の平均"], slow(pa))
        bs = H.sa_bootstrap(a, b, ST, "遅い回", 30, 9)
        self.assertEqual(bs["差"], slow(pa) - slow(pb))
        ds = []
        for r in range(30):
            idx = [ransu.miman(N, "boot", 9, r, i) for i in range(N)]
            ds.append(slow([pa[i] for i in idx]) - slow([pb[i] for i in idx]))
        self.assertEqual(bs["標準誤差"], math.sqrt(ransu.bunsan(ds)))
        self.assertGreater(bs["標準誤差"], 0.0)
        self.assertEqual(H.mokuteki(a, H.Settei(1800.0, 900.0, 1.0), "遅い回"), H.mokuteki(a, ST, "平均"))

    def test_asked_keys_in_order(self):
        ev = H.Hyoka(self.model, self.jk)
        ks = ev.toota_kagi(Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, 0)
        self.assertEqual([k for k, _ in ks], sorted(k for k, _ in ks))
        self.assertEqual(len(set(key for _, key in ks)), len(ks))
        t = toi.atsumeru(self.model, Hyo(T.THROUGH_ROWS, A), kyotsu.SEED, [0])
        self.assertEqual(set(key for _, key in ks), set(t.sentakushi))
        # 途中で終える通しでも、そこまでに問われた鍵を返す（計算を終えなかった区間 2 まで）
        small = yakusoku.moderu(kyotsu.CHIISAI)
        ks2 = H.Hyoka(small, self.jk).toota_kagi(Hyo(kakunin.CH_ROWS[2], A), kyotsu.SEED, 0)
        self.assertEqual(max(k for k, _ in ks2), 2)
        self.assertIn("戦闘の手/野生/ゼータ/個体1", [key for _, key in ks2])

    def test_first_section_gets_the_initial_state_as_is(self):
        """区間 0 には、モデルの初めの状態をそのまま渡す（約束の run_through と同じ。初めの状態の dict の並びで動きが
        変わるモデルでも、run_through と同じ問いになる）。"""
        model = yakusoku.moderu("tansaku.tsukurimono.chiisai:HajimeNarabiModel")
        h = Hyo((), A)
        want = [o.decisions[0][0] for o in A.run_through(model, h.policy, kyotsu.SEED, 0, True)]
        self.assertNotEqual(want[0], want[1])                    # 区間 0 と区間 1 で、問う鍵が違う作り物
        for reuse in (True, False):
            ev = H.Hyoka(model, kyotsu.jk(), tsukaimawashi=reuse)
            self.assertEqual([key for _, key in ev.toota_kagi(h, kyotsu.SEED, 0)], want)
        self.assertEqual(toi.atsumeru(model, h, kyotsu.SEED, [0]).kagi(), want)
        self.assertEqual(toi.moshi_no_shimon(model, h, kyotsu.SEED, 0),
                         [A.outcome_digest(o) for o in A.run_through(model, h.policy, kyotsu.SEED, 0, True)])

    def test_no_person_side_cache(self):
        """標準の実行者は、走りごとの人の側の値を引かないので、その覚えも無い（1 回目の _ctx は外した）。"""
        ev = H.Hyoka(self.model, self.jk)
        self.assertFalse(hasattr(ev, "_ctx"))

    def test_empty_result_cannot_be_summarised(self):
        r = H.Hyoka(self.model, self.jk).hyoka(Hyo((), A), kyotsu.SEED, [])
        self.assertEqual(r.T, [])
        self.assertRaises(ValueError, H.matome, r, ST)

    def test_seed_families_do_not_overlap(self):
        seeds = {H.kumi_no_tane(1, y, b) for y in H.KUMI_YOTO for b in range(20)}
        self.assertEqual(len(seeds), 60)
        self.assertRaises(ValueError, H.kumi_no_tane, 1, "ほか")

    def test_settei(self):
        self.assertRaises(ValueError, H.Settei, -1.0, 0.0)
        self.assertRaises(ValueError, H.Settei, 1.0, 1.0, 0.0)
        self.assertRaises(ValueError, H.Settei, float("nan"), 1.0)
        self.assertRaises(ValueError, H.Settei, 1.0, float("inf"))
        self.assertRaises(ValueError, H.Settei, 1.0, 1.0, float("nan"))
        self.assertEqual(ST.kiroku()["罰の基本"], 1800.0)


class TestFuseigo(unittest.TestCase):
    def test_nondeterministic_model_is_caught(self):
        model = yakusoku.moderu("tansaku.tsukurimono.shukai:OkashiiToyModel")
        ev = H.Hyoka(model, kyotsu.jk(), tashikame=1)
        h = Hyo(T.THROUGH_ROWS, A)
        ev.hyoka(h, kyotsu.SEED, range(3))
        with self.assertRaises(H.Fuseigo) as cm:
            ev.hyoka(h, kyotsu.SEED, range(3))
        self.assertEqual(cm.exception.code, "H02")

    def test_sampled_check_is_chosen_by_entry_and_table(self):
        """どれを確かめるかは、種・走り・区間・入口の状態の鍵・表の指紋だけで決まる（評価の数えに依らない）。
        同じ入口でも、表が違えば、別々に選ぶ（選ばれなかった入口が、ずっと確かめられないままにならない）。"""
        model = yakusoku.moderu(kyotsu.TOY)
        ev = H.Hyoka(model, kyotsu.jk(), tashikame=3)
        hyos = [Hyo(r, A) for r in ((), T.THROUGH_ROWS, T.VARIANT_ROWS)]
        skey = ev._k0
        n = 7
        many = hyos + [Hyo(c[2], A) for c in kyotsu.kouho(model, T.THROUGH_ROWS, kyotsu.SEED, range(3), 12)]
        pick = [[ev._erabu(n, "tashikame", h, kyotsu.SEED, run, 0, skey) for run in range(700)] for h in many]
        amari = [h.shimon_no_kazu() % n for h in many]
        self.assertGreaterEqual(len(set(amari)), 3)                       # 表の指紋から来る数が、ばらけている
        for row in pick:
            self.assertAlmostEqual(sum(row) / 700.0, 1.0 / n, delta=0.05)
        for i in range(len(many)):
            for j in range(i):                                            # 選びが同じなのは、表の数の余りが同じ時だけ
                self.assertEqual(pick[i] == pick[j], amari[i] == amari[j])
        union = [any(pick[i][r] for i in range(len(many))) for r in range(700)]
        self.assertGreater(sum(union), 2 * sum(pick[0]))                  # 表が増えると、確かめられる入口が増える
        again = Hyo(T.THROUGH_ROWS, A)
        self.assertEqual(pick[1], [ev._erabu(n, "tashikame", again, kyotsu.SEED, run, 0, skey) for run in range(700)])
        counts = []
        for _ in range(2):                                                # 同じ順で 2 度 → 同じ数
            e2 = H.Hyoka(model, kyotsu.jk(), tashikame=3)
            for _ in range(2):
                for h in hyos:
                    e2.hyoka(h, kyotsu.SEED, range(12))
            counts.append(e2.n_tashikame)
        self.assertEqual(counts[0], counts[1])
        self.assertGreater(counts[0], 0)

    def test_tables_differing_in_one_field_are_not_mixed_up(self):
        """行の中身のうち、引数だけ・数だけ・条件の言葉だけ・選択肢だけが違う 2 つの表を、取り違えて使い回さない。"""
        model = yakusoku.moderu(kyotsu.CHIISAI)
        pairs = (
            ([("鍛える/草1", "先頭のレベルが未満", 4, "レベル", 9)], [("鍛える/草1", "先頭のレベルが未満", 2, "レベル", 9)]),
            ([("鍛える/草1", "いつも", None, "レベル", 9)], [("鍛える/草1", "いつも", None, "レベル", 6)]),
            ([("鍛える/草1", "先頭のレベルが未満", 2, "レベル", 9)], [("鍛える/草1", "所持金が以上", 2, "レベル", 9)]),
            ([("道/分かれ目1", "いつも", None, "左", 0)], [("道/分かれ目1", "いつも", None, "右", 0)]),
            ([("店/店A/薬B", "道具を持っている", "薬B", "数", 3)], [("店/店A/薬B", "道具を持っている", "玉C", "数", 3)]),
        )
        for a, b in pairs:
            plain = H.Hyoka(model, kyotsu.jk(), tsukaimawashi=False)
            want_a = plain.hyoka(Hyo(a, A), kyotsu.SEED, range(10)).gyo()
            want_b = plain.hyoka(Hyo(b, A), kyotsu.SEED, range(10)).gyo()
            ev = H.Hyoka(model, kyotsu.jk(), tashikame=0)
            self.assertEqual(ev.hyoka(Hyo(a, A), kyotsu.SEED, range(10)).gyo(), want_a)
            self.assertEqual(ev.hyoka(Hyo(b, A), kyotsu.SEED, range(10)).gyo(), want_b)
        # 上の 4 つ目までは、2 つの表で、本当に結果が違う（違わなければ、この試験は、取り違えを見つけられない）
        plain = H.Hyoka(model, kyotsu.jk(), tsukaimawashi=False)
        for a, b in pairs[:4]:
            self.assertNotEqual(plain.hyoka(Hyo(a, A), kyotsu.SEED, range(10)).gyo(),
                                plain.hyoka(Hyo(b, A), kyotsu.SEED, range(10)).gyo())

    def test_key_order_mismatch_is_caught(self):
        """同じ入口・同じ行の中身なのに、初めに問う鍵が変わるモデル（約束に反する）は、H01 で止まる。"""
        model = yakusoku.moderu(ZURE)
        ev = H.Hyoka(model, kyotsu.jk())
        ev.hyoka(Hyo((), A), kyotsu.SEED, range(8))
        model.zure = True
        with self.assertRaises(H.Fuseigo) as cm:
            ev.hyoka(Hyo([("回復/宿1", "いつも", None, "寄る", 0)], A), kyotsu.SEED, range(8))
        self.assertEqual(cm.exception.code, "H01")

    def test_missing_questions_are_caught(self):
        """同じ入口なのに、前は問いがあった所で、問いが無くなる・減るモデル（約束に反する）も、H01 で止まる。"""
        base = [("鍛える/草1", "いつも", None, "レベル", 9)]
        for spec, attr in (("tansaku.tsukurimono.chiisai:NashiModel", "nashi"),
                           ("tansaku.tsukurimono.chiisai:HitotsuModel", "hitotsu")):
            model = yakusoku.moderu(spec)
            ev = H.Hyoka(model, kyotsu.jk())
            ev.hyoka(Hyo(base, A), kyotsu.SEED, range(6))
            setattr(model, attr, True)
            with self.assertRaises(H.Fuseigo) as cm:
                ev.hyoka(Hyo(base + [("回復/宿1", "いつも", None, "寄る", 0)], A), kyotsu.SEED, range(6))
            self.assertEqual(cm.exception.code, "H01", msg=spec)

    def test_changed_model_is_caught(self):
        model = yakusoku.moderu(kyotsu.TOY)
        ev = H.Hyoka(model, kyotsu.jk())
        h = Hyo(T.THROUGH_ROWS, A)
        ev.hyoka(h, kyotsu.SEED, range(2))
        model.version = "toy-60-betsu"
        with self.assertRaises(H.Fuseigo) as cm:
            ev.hyoka(h, kyotsu.SEED, range(2))
        self.assertEqual(cm.exception.code, "H03")

    def test_contract_check_can_be_sampled(self):
        model = yakusoku.moderu(kyotsu.TOY)
        a = H.Hyoka(model, kyotsu.jk(), kensa=1).hyoka(Hyo(T.VARIANT_ROWS, A), kyotsu.SEED, range(4))
        b = H.Hyoka(model, kyotsu.jk()).hyoka(Hyo(T.VARIANT_ROWS, A), kyotsu.SEED, range(4))
        self.assertEqual(a.gyo(), b.gyo())


class TestToi(unittest.TestCase):
    def test_collector_runs_the_same_simulation(self):
        for spec, rows in ((kyotsu.TOY, T.VARIANT_ROWS), (kyotsu.CHIISAI, kakunin.CH_ROWS[1])):
            model = yakusoku.moderu(spec)
            h = Hyo(rows, A)
            for run in range(4):
                want = [A.outcome_digest(o) for o in A.run_through(model, h.policy, kyotsu.SEED, run, True)]
                self.assertEqual(toi.moshi_no_shimon(model, h, kyotsu.SEED, run), want)

    def test_collects_keys_and_options(self):
        model = yakusoku.moderu(kyotsu.TOY)
        t = toi.atsumeru(model, Hyo(T.VARIANT_ROWS, A), kyotsu.SEED, range(10))
        self.assertEqual(t.n_hashiri, 10)
        ks = t.kagi()
        self.assertEqual([t.kukan[k] for k in ks], sorted(t.kukan[k] for k in ks))
        self.assertEqual(t.hashiri[ks[0]], 10)
        for key in ks:
            A.parse_key(key)
            self.assertGreaterEqual(t.kaisu[key], t.hashiri[key])
            self.assertTrue(t.sentakushi[key] or t.kazu[key])
            for lim in t.kazu[key].values():
                self.assertLessEqual(lim[0], lim[1])


class TestBetsuNoProcess(unittest.TestCase):
    def test_other_process_gives_same_digest(self):
        """別のプロセス（文字列のハッシュの種を変えた物）でも、評価の結果が同じ。"""
        script = os.path.join(kyotsu.BUHIN, "tansaku", "scripts", "shimon.py")
        here = kakunin.keisan(True)["toy_mijikai"]
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "4242"
        env["PYTHONIOENCODING"] = "utf-8"
        out = subprocess.run([sys.executable, "-X", "utf8", "-B", script, "--mijikai"], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        self.assertEqual(out.returncode, 0)
        got = json.loads(out.stdout.decode("utf-8"))
        self.assertEqual(got["toy_mijikai"], here)


if __name__ == "__main__":
    unittest.main()
