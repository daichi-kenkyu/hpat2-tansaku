# -*- coding: utf-8 -*-
"""jikkosha.py（人の時間の層）の試験。値は、どれも作り物。"""
import unittest

from . import kyotsu
from .kyotsu import A, T
from tansaku import jikkosha as J
from tansaku import ransu, yakusoku
from tansaku.hyo import Hyo


class FakeOut:
    def __init__(self, cnt, gtt, game_time, unk=None, decisions=()):
        self.cnt, self.gt_by_type, self.game_time = cnt, gtt, game_time
        self.unknown_cnt = unk or {}
        self.decisions = list(decisions)


class FakeModel:
    def __init__(self, rows, events):
        self._t = A.make_time_table(rows)
        self._ev = events

    def time_table(self):
        return self._t

    def n_sections(self):
        return len(self._ev)

    def events(self, k):
        return self._ev[k]


ROWS = [
    ("戦闘の手/かしら/*", "自分のHPが赤", None, "道具:薬A", 0),
    ("戦闘の手/かしら/オメガ/個体1", "先頭のレベルが未満", 12, "技:技イ", 0),
    ("戦闘の手/かしら/オメガ/個体1", "道具を持っている", "薬A", "技:赤の技", 0),
    ("戦闘の手/かしら/オメガ/個体1", "先頭のレベルが未満", 20, "技:技ハ", 0),
    ("回復/町2", "いつも", None, "寄る", 0),
]
OMEGA = "戦闘の手/かしら/オメガ/個体1"
DECISIONS = [
    ("回復/町2", "寄る", 0, 4),
    ("拾う/箱1", "拾わない", 0, -1),
    (OMEGA, "技:赤の技", 0, 2),
    (OMEGA, "技:赤の技", 0, 2),
    ("次に出す/かしら/オメガ", "個体2", 0, -1),
    (OMEGA, "技:技イ", 0, -1),
    ("戦闘の手/かしら/イプシロン/個体1", "道具:薬A", 0, 0),
]
# 鍵の 2 つ目の欄が「戦闘」の種類（約束の KINDS を読んで、ここに書き写した。jikkosha.py とは別の書き方にするため）
SENTO_NO_MAE = ("トレーナー", "並び")                          # 戦闘の前の問い（欄が「戦闘」だけ）
SENTO_NO_NAKA = ("戦闘の手", "相手の交代の時", "次に出す")       # 戦闘の中の問い（欄が「戦闘」「相手」…）
SENTO_NO_SHURUI = SENTO_NO_MAE + SENTO_NO_NAKA


def naive_yomi(decisions, policy):
    """別の書き方: 問うた並びを、先に「続き」の塊に切ってから、塊ごと・鍵ごとに数える。"""
    chunks = []
    last = None
    for d in decisions:
        parts = d[0].split("/")
        tag = ("戦闘", parts[1]) if parts[0] in SENTO_NO_SHURUI else ("鍵", d[0])
        saisen = parts[0] in SENTO_NO_MAE and chunks and any(x[0].split("/")[0] in SENTO_NO_NAKA for x in chunks[-1])
        if tag != last or saisen:        # 戦闘の中の問いの後に、戦闘の前の問いが来たら、新しい戦闘
            chunks.append([])
            last = tag
        chunks[-1].append(d)
    n_toi = n_toi0 = n_gyo = n_chk = 0
    for chunk in chunks:
        for key in sorted(set(d[0] for d in chunk)):
            rows = policy.rows_for(key)
            if not rows:
                n_toi0 += 1
                continue
            n_toi += 1
            n_gyo += len(rows)
            looked = set()
            for d in chunk:
                if d[0] != key:
                    continue
                for i in rows:
                    word, arg = policy.rows[i][1], policy.rows[i][2]
                    q = A.COND_OBS[word]
                    if q is not None and A.OBS_WHERE[q] == "メニュー":
                        looked.add((q, arg if word == "道具を持っている" else None))
                    if i == d[3]:
                        break
            n_chk += len(looked)
    return n_toi, n_toi0, n_gyo, n_chk


def naive_time(jk, out, policy, P_by_type):
    """別の書き方で作った、区間の時間（突き合わせ用。型の表と JSON から直に組む）。"""
    d = jk._data
    names = {name: d["値"][name][jk.ichi[name]] for name in J.THETA}
    g = out.game_time
    t = g[0] + g[1] + g[2] + g[3]
    for typ, n in out.unknown_cnt.items():
        if typ in P_by_type:
            t += P_by_type[typ] * n
    if not jk.ningen:
        return t
    num = den = 0.0
    for typ in J.HOSU:
        gt = out.gt_by_type.get(typ, 0.0)
        num += names["歩数の係数:" + typ] * gt
        den += gt
    if den > 0.0:
        t += (num / den - 1.0) * g[A.GT_MOVE_SEG]
    human = {grp: 0.0 for grp in ("移動", "文字", "入力", "ターン", "見る")}
    for typ, n in out.cnt.items():
        grp = J.KATA_NO_KUMI.get(typ)
        if typ == "transition":
            human["移動"] += names["移動の上乗せ"] * n
        elif grp == 2:
            if d["押すと縮む"][typ]:
                t -= out.gt_by_type.get(typ, 0.0)
                human["文字"] += names["文字の箱"] * n
            else:
                human["文字"] += names["文字の応答"] * n
        elif grp == 3:
            human["入力"] += names["入力"] * n
        elif grp == 4:
            human["ターン"] += names["ターンの考える分"] * n
    n_toi, n_toi0, n_gyo, n_chk = naive_yomi(out.decisions, policy)
    human["見る"] += names["見る_a"] * n_toi + names["見る_a0"] * n_toi0 + names["見る_b"] * n_gyo
    human["入力"] += names["入力"] * d["確かめの入力の数"] * n_chk
    h = 0.0
    for grp in ("移動", "文字", "入力", "ターン", "見る"):
        h += human[grp]
    return t + h


class TestKata(unittest.TestCase):
    def test_table_matches_contract_vocabulary(self):
        J.kata_wo_tashikameru(A)
        self.assertEqual(set(J.KATA_NO_KUMI), set(A.VOCAB_IDS))
        self.assertEqual(sorted(set(J.KATA_NO_KUMI.values())), [1, 2, 3, 4, 5])
        self.assertEqual(len(J.KUMI5), 11)

    def test_battle_kinds_are_read_from_contract(self):
        jk = kyotsu.jk()
        self.assertEqual(sorted(jk._sento_ran), sorted(SENTO_NO_SHURUI))
        self.assertEqual(set(jk._sento_ran.values()), {1})
        self.assertEqual(sorted(jk._sento_mae), sorted(SENTO_NO_MAE))


class TestYomikomi(unittest.TestCase):
    def test_toy_values_are_marked(self):
        jk = kyotsu.jk()
        self.assertTrue(jk.tsukurimono)
        self.assertIn("作り物", jk.setsumei)

    def test_strict_items(self):
        d = kyotsu.jk_data()
        d2 = dict(d)
        del d2["作り物"]
        self.assertRaises(ValueError, J.Jikkosha, d2)
        d3 = dict(d)
        d3["作り物"] = "いいえ"
        self.assertRaises(ValueError, J.Jikkosha, d3)
        d4 = dict(d)
        d4["知らない項目"] = 1
        self.assertRaises(ValueError, J.Jikkosha, d4)
        d5 = kyotsu.jk_data()
        d5["値"]["入力"]["下"] = -1.0
        self.assertRaises(ValueError, J.Jikkosha, d5)
        d5b = kyotsu.jk_data()
        d5b["値"]["入力"]["中央"] = 9.0                              # 下 ≦ 中央 ≦ 上 でない
        self.assertRaises(ValueError, J.Jikkosha, d5b)
        d5c = kyotsu.jk_data()
        d5c["値"]["入力"] = {"中央": 0.3, "広がり": 0.3}            # 1 回目の形（中央と広がり）は受け付けない
        self.assertRaises(ValueError, J.Jikkosha, d5c)
        d6 = kyotsu.jk_data()
        d6["押すと縮む"] = {"text": True}
        self.assertRaises(ValueError, J.Jikkosha, d6)
        d7 = kyotsu.jk_data()
        d7["足した型"] = {"other:きらきら": "見る"}                 # 入れ先に無い組
        self.assertRaises(ValueError, J.Jikkosha, d7)
        d7b = kyotsu.jk_data()
        d7b["足した型"] = {"きらきら": "入力"}                      # 前置き other: が無い
        self.assertRaises(ValueError, J.Jikkosha, d7b)
        d8 = kyotsu.jk_data()
        d8["形の版"] = "jikkosha-0"
        self.assertRaises(ValueError, J.Jikkosha, d8)
        d9 = kyotsu.jk_data()
        d9["調子の広がり"] = 0.15                                    # 1 回目の項目は、もう無い
        self.assertRaises(ValueError, J.Jikkosha, d9)
        d10 = kyotsu.jk_data()
        d10["値"]["入力"]["上"] = float("inf")
        self.assertRaises(ValueError, J.Jikkosha, d10)
        d11 = kyotsu.jk_data()
        d11["確かめの入力の数"] = float("nan")
        self.assertRaises(ValueError, J.Jikkosha, d11)
        self.assertRaises(ValueError, J.Jikkosha, kyotsu.jk_data(), True, "まん中")
        self.assertRaises(ValueError, J.Jikkosha, kyotsu.jk_data(), True, {"知らない値": "上"})

    def test_fingerprints(self):
        a, b = kyotsu.jk(), kyotsu.jk()
        self.assertEqual(a.shimon(), b.shimon())
        self.assertNotEqual(a.shimon(), a.kaeta(ichi="上").shimon())     # 位置が違えば、指紋も違う
        self.assertEqual(a.tokucho_no_kagi(), a.kaeta(ichi="上").tokucho_no_kagi())
        self.assertEqual(J.Jikkosha.kara_spec(a.kaeta(ichi={"入力": "下"}).spec()).shimon(),
                         a.kaeta(ichi={"入力": "下"}).shimon())
        d = kyotsu.jk_data()
        d["値"]["入力"]["中央"] = 0.31
        c = J.Jikkosha(d)
        self.assertNotEqual(a.shimon(), c.shimon())
        self.assertEqual(a.tokucho_no_kagi(), c.tokucho_no_kagi())       # 値だけ違う → 特徴は共有できる
        e = a.kaeta(押すと縮む={"text": False, "battle_text": False})
        self.assertNotEqual(a.tokucho_no_kagi(), e.tokucho_no_kagi())
        self.assertNotEqual(a.shimon(), a.kaeta(ningen=False).shimon())
        self.assertRaises(ValueError, a.kaeta, 無い項目=1)


class TestIchi(unittest.TestCase):
    """標準の実行者: 値は、選んだ位置（下・中央・上）の 1 つ。乱数を引かない。"""

    def test_positions(self):
        jk = kyotsu.jk()
        self.assertEqual(jk.th[J.TH_UWANOSE], 2.0)
        self.assertEqual(jk.th[J.TH_WALK], 1.0)
        self.assertEqual(kyotsu.jk(ichi="下").th[J.TH_UWANOSE], 1.0)
        self.assertEqual(kyotsu.jk(ichi="上").th[J.TH_UWANOSE], 3.0)
        one = kyotsu.jk(ichi={"入力": "上"})
        self.assertEqual(one.th[J.TH_NYURYOKU], 0.5)
        self.assertEqual(one.th[J.TH_UWANOSE], 2.0)
        self.assertEqual(jk.kaeta(ichi="上").ichi["入力"], "上")
        self.assertEqual(one.kaeta(ningen=False).ichi["入力"], "上")      # ichi を渡さなければ、位置のまま
        self.assertFalse(hasattr(jk, "hiku"))                            # 走りごとに値を引く口は、もう無い

    def test_width_variants(self):
        jk = kyotsu.jk()
        kumi = J.haba_no_kumi(jk)
        names = [n for n, _ in kumi]
        self.assertEqual(names[:3], ["中央", "全部を下", "全部を上"])
        self.assertNotIn("歩数の係数:walk_step:下", names)              # 下と上が同じ値の名前は、飛ばす
        self.assertIn("見る_b:上", names)
        self.assertIn("仮の値:下", names)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len({j.shimon() for _, j in kumi}), len(kumi))


class TestTokucho(unittest.TestCase):
    CNT = {"walk_step": 100, "run_step": 50, "transition": 3, "text": 10, "battle_text": 20, "cursor": 5,
           "confirm": 7, "menu_open": 1, "turn": 4, "battle_anim": 9, "other:zzz": 2, "face": 6}
    GTT = {"walk_step": 25.0, "run_step": 6.5, "text": 8.0, "battle_text": 20.0, "battle_anim": 13.5}
    UNK = {"battle_end": 2, "face": 1}

    def setUp(self):
        # ゲーム側の時間: 経路の区間の中の移動 31.5、外 0、そのほか 13.5、文字 28 ＝ 73
        self.out = FakeOut(dict(self.CNT), dict(self.GTT), [31.5, 0.0, 13.5, 28.0], dict(self.UNK))
        self.hyo = Hyo((), A)

    def _t(self, jk, out, P=None):
        f = jk.tokucho(out, self.hyo)
        return jk.jikan(f, P if P is not None else (0.0,) * len(jk.kumi5))

    def test_features(self):
        jk = kyotsu.jk_zero()
        f = jk.tokucho(self.out, self.hyo)
        self.assertEqual(len(f), J.N_TOKUCHO)
        self.assertEqual(f[J.F_G], 73.0)
        self.assertEqual(f[J.F_G_SEG], 31.5)
        self.assertEqual((f[J.F_GT_WALK], f[J.F_GT_RUN], f[J.F_GT_OTHER]), (25.0, 6.5, 0.0))
        self.assertEqual(f[J.F_KIRIKAE], 3)
        self.assertEqual((f[J.F_HAKO_CHIJIMU], f[J.F_GT_CHIJIMU], f[J.F_HAKO_HOKA]), (10, 8.0, 20))
        self.assertEqual(f[J.F_NYURYOKU], 13)
        self.assertEqual(f[J.F_TURN], 4)
        self.assertEqual(f[J.F_KARI5], ((jk.kumi5.index("battle_end"), 2),))
        self.assertEqual(f[J.F_KARI_HOKA], 1)
        self.assertEqual(f[J.F_SHIRANAI], 2)
        self.assertEqual((f[J.F_TOI], f[J.F_TOI0], f[J.F_GYO], f[J.F_TASHIKAME]), (0, 0, 0, 0))
        bad = FakeOut({}, {}, [1.0, 2.0, 3.0])
        self.assertRaises(RuntimeError, jk.tokucho, bad, self.hyo)      # 区分の数が違えば、止まる

    def test_time_by_hand(self):
        jk = kyotsu.jk_zero()
        P = (4.5,) * len(jk.kumi5)
        # 73（ゲーム側）− 8（縮む文字のゲーム側）＋ 9（仮の値 4.5 × 2）＋ 6（上乗せ 2 × 3）＋ 13（箱 0.5×10 ＋ 応答 0.4×20）
        # ＋ 3.9（入力 0.3 × 13）＋ 4（考える 1 × 4）
        self.assertAlmostEqual(self._t(jk, self.out, P), 100.9, delta=1e-9)
        game = jk.kaeta(ningen=False)
        self.assertEqual(self._t(game, self.out, P), 82.0)
        # 全部を上: 73 − 8 ＋ 9 ＋ 上乗せ 3 × 3 ＋（箱 0.8 × 10 ＋ 応答 0.6 × 20）＋ 入力 0.5 × 13 ＋ 考える 2 × 4
        self.assertAlmostEqual(self._t(jk.kaeta(ichi="上"), self.out, P), 73 - 8 + 9 + 9 + 20 + 6.5 + 8, delta=1e-9)

    def test_text_form_is_fixed(self):
        """縮まない印の文字は、ゲーム側の時間 ＋ 応答（引かない）。印は JSON から（録画からは決めない）。"""
        jk = kyotsu.jk_zero(押すと縮む={"text": False, "battle_text": False})
        # 引かない。文字は、どの箱も応答 0.4: 0.4 × 30 ＝ 12
        self.assertAlmostEqual(self._t(jk, self.out), 73 + 6 + 12 + 3.9 + 4, delta=1e-9)

    def test_step_coefficient(self):
        d = kyotsu.jk_zero_data()
        d["値"]["歩数の係数:walk_step"] = {"下": 1.2, "中央": 1.2, "上": 1.2}
        d["値"]["歩数の係数:run_step"] = {"下": 0.5, "中央": 0.5, "上": 0.5}
        jk = J.Jikkosha(d)
        base = 100.9 - 9                                   # 係数 1・仮の値 0 のときの時間
        # 歩きがすべて経路の区間の中: 歩行 25 秒 × 0.2 − 走行 6.5 秒 × 0.5
        self.assertAlmostEqual(self._t(jk, self.out), base + 0.2 * 25.0 - 0.5 * 6.5, delta=1e-9)
        # 経路の区間の外の歩き（探す・鍛える・戻る道）には、掛けない: 中 20 秒、外 11.5 秒。
        # 中の歩き方の割合は分からないので、全体の割合（歩行 25：走行 6.5）で重みを付けた係数 33.25 ÷ 31.5 を、中の 20 秒に掛ける
        out2 = FakeOut(dict(self.CNT), dict(self.GTT), [20.0, 11.5, 13.5, 28.0], dict(self.UNK))
        self.assertAlmostEqual(self._t(jk, out2), base + (33.25 / 31.5 - 1.0) * 20.0, delta=1e-9)
        # 歩き方が 1 つだけなら、正確: 歩行 25 秒のうち、中が 10 秒
        out3 = FakeOut({"walk_step": 100}, {"walk_step": 25.0}, [10.0, 15.0, 0.0, 0.0])
        self.assertAlmostEqual(self._t(jk, out3), 25.0 + 0.2 * 10.0, delta=1e-12)
        # 中の移動が無ければ、係数は効かない
        out4 = FakeOut({"walk_step": 100}, {"walk_step": 25.0}, [0.0, 25.0, 0.0, 0.0])
        self.assertEqual(self._t(jk, out4), 25.0)

    def test_extra_types(self):
        d = kyotsu.jk_data()
        d["足した型"] = {"other:zzz": "入力", "other:まとめ": "ゲームだけ", "other:もじ": "文字", "other:いどう": "移動",
                     "other:かんがえ": "ターン"}
        d["押すと縮む"] = {"text": True, "battle_text": False, "other:もじ": True}
        jk = J.Jikkosha(d)
        self.assertEqual(jk.tashita, ("other:zzz", "other:いどう", "other:かんがえ", "other:まとめ", "other:もじ"))
        self.out.cnt["other:もじ"] = 4
        self.out.gt_by_type["other:もじ"] = 2.0
        self.out.unknown_cnt["other:まとめ"] = 3
        self.out.cnt["other:いどう"] = 5
        self.out.cnt["other:かんがえ"] = 6
        f = jk.tokucho(self.out, self.hyo)
        self.assertEqual(f[J.F_NYURYOKU], 15)
        self.assertEqual(f[J.F_SHIRANAI], 0)
        self.assertEqual((f[J.F_HAKO_CHIJIMU], f[J.F_GT_CHIJIMU]), (14, 10.0))
        self.assertEqual(f[J.F_KIRIKAE], 3 + 5)            # 移動に入れた型は、画面の切り替えと同じ扱い
        self.assertEqual(f[J.F_TURN], 4 + 6)
        self.assertEqual(dict(f[J.F_KARI5]), {jk.kumi5.index("battle_end"): 2, jk.kumi5.index("other:まとめ"): 3})


class TestYomi(unittest.TestCase):
    def setUp(self):
        self.jk = kyotsu.jk()
        self.hyo = Hyo(ROWS, A)

    def test_reading_counts(self):
        hyo = self.hyo
        self.assertEqual(hyo.info(OMEGA)[1], (0, 1, 2, 3))
        self.assertEqual(hyo.info(OMEGA)[2], (0, 1, 2, 2))
        self.assertEqual(hyo.info("拾う/箱1"), ((), (), ()))
        # 回復（行 1）／拾う（行なし）／かしらとの戦闘: オメガ（行 4・確かめ 2）、次に出す（行なし）、イプシロン（行 1）
        self.assertEqual(self.jk.yomi(DECISIONS, hyo), (3, 2, 6, 2))
        self.assertEqual(self.jk.yomi([], hyo), (0, 0, 0, 0))
        self.assertEqual(naive_yomi(DECISIONS, hyo.policy), (3, 2, 6, 2))

    def test_two_at_a_time_battle_counts_each_key_once(self):
        """相手が 2 体ずつ出る戦闘では、2 つの鍵が交互に問われる。鍵ごとに 1 回だけ数える。"""
        hyo = Hyo([("戦闘の手/ふたり/*", "いつも", None, "技:技イ", 0)], A)
        k1, k2 = "戦闘の手/ふたり/アル＋ベー/個体1", "戦闘の手/ふたり/アル＋ベー/個体2"
        dec = []
        for _ in range(5):
            dec.append((k1, "技:技イ", 0, 0))
            dec.append((k2, "技:技イ", 0, 0))
        self.assertEqual(self.jk.yomi(dec, hyo), (2, 0, 2, 0))
        self.assertEqual(naive_yomi(dec, hyo.policy), (2, 0, 2, 0))

    def test_deeper_row_later_adds_only_the_increase(self):
        """同じ続きの中で、後の問いがもっと下の行まで見たら、メニューで確かめる数は、増えた分だけ足す。"""
        jk, hyo = self.jk, self.hyo
        first, second, third, dflt = (OMEGA, "道具:薬A", 0, 0), (OMEGA, "技:技イ", 0, 1), (OMEGA, "技:赤の技", 0, 2), \
            (OMEGA, "技:ほか", 0, -1)
        self.assertEqual(jk.yomi([first, third], hyo), (1, 0, 4, 2))
        self.assertEqual(jk.yomi([third, first], hyo), (1, 0, 4, 2))
        self.assertEqual(jk.yomi([first, second], hyo), (1, 0, 4, 1))
        self.assertEqual(jk.yomi([first, second, third, dflt], hyo), (1, 0, 4, 2))
        self.assertEqual(jk.yomi([first], hyo), (1, 0, 4, 0))
        for dec in ([first, third], [third, first], [first, second], [first, second, third, dflt], [first]):
            self.assertEqual(naive_yomi(dec, hyo.policy), jk.yomi(dec, hyo))

    def test_a_run_of_questions_ends_when_another_question_comes(self):
        jk, hyo = self.jk, self.hyo
        one = [(OMEGA, "技:赤の技", 0, 2)]
        heal = [("回復/町2", "寄る", 0, 4)]
        box = [("拾う/箱1", "拾わない", 0, -1)]
        # 同じ戦闘の問いが続く間は 1 回。間に、戦闘でない別の問いが入ると、数え直す
        self.assertEqual(jk.yomi(one + one + one, hyo), (1, 0, 4, 2))
        self.assertEqual(jk.yomi(one + heal + one, hyo), (3, 0, 9, 4))
        # 戦闘でない鍵は、同じ鍵が続く間だけ 1 回
        self.assertEqual(jk.yomi(heal + heal, hyo), (1, 0, 1, 0))
        self.assertEqual(jk.yomi(heal + box + heal, hyo), (2, 1, 2, 0))
        # 同じ戦闘の中の、別の種類の問い（次に出す）は、続きを切らない
        self.assertEqual(jk.yomi(one + [("次に出す/かしら/オメガ", "個体2", 0, -1)] + one, hyo), (1, 1, 4, 2))
        # 弱み（説明に書いた）: 野生との戦闘は、戦闘の名前がどれも同じなので、ほかの問いを挟まずに続く別々の戦闘は、
        # 1 つの続きになる
        w = [("戦闘の手/野生/ガンマ/個体1", "技:技イ", 0, -1)]
        self.assertEqual(jk.yomi(w + w + w + w, hyo), (0, 1, 0, 0))
        for dec in (one + heal + one, heal + box + heal, w + w + one + w):
            self.assertEqual(naive_yomi(dec, hyo.policy), jk.yomi(dec, hyo))

    def test_rematch_starts_a_new_run_when_a_pre_battle_question_comes(self):
        """全滅の後の再戦: 戦闘の中の問いの後に、同じ戦闘の、戦闘の前の問い（並び・トレーナー）が来たら、続きを切る。"""
        jk, hyo = self.jk, self.hyo
        one = [(OMEGA, "技:赤の技", 0, 2)]
        narabi = [("並び/かしら", "そのまま", 0, -1)]
        tr = [("トレーナー/かしら", "戦う", 0, -1)]
        # 並び → 戦闘 →（全滅）→ 並び → 戦闘: 2 つの続き（オメガの行 4・確かめ 2 を、2 回数える）
        self.assertEqual(jk.yomi(narabi + one + one + narabi + one, hyo), (2, 2, 8, 4))
        # 戦闘の前の問いが続くだけなら、切らない（トレーナー → 並び → 戦闘の手 は、1 つの続き）
        self.assertEqual(jk.yomi(tr + narabi + one, hyo), (1, 2, 4, 2))
        self.assertEqual(jk.yomi(tr + narabi + one + tr + narabi + one, hyo), (2, 4, 8, 4))
        # 弱み（説明に書いた）: 戦闘の前の問いが出ない再戦は、切れない（1 つの続きのまま）
        self.assertEqual(jk.yomi(one + one, hyo), (1, 0, 4, 2))
        # 場所の名前の「並び」（鍛えるの前）は、それだけで 1 つの続き
        w = [("戦闘の手/野生/ガンマ/個体1", "技:技イ", 0, -1)]
        seq = [("並び/草むら9", "そのまま", 0, -1), ("鍛える/草むら9", "レベル", 9, -1)] + w + w
        self.assertEqual(jk.yomi(seq, hyo), (0, 3, 0, 0))
        for dec in (narabi + one + one + narabi + one, tr + narabi + one + tr + narabi + one, one + one, seq,
                    narabi + narabi + one + narabi):
            self.assertEqual(naive_yomi(dec, hyo.policy), jk.yomi(dec, hyo))

    def test_same_content_gives_same_signature(self):
        a = Hyo(ROWS, A)
        b = Hyo(list(reversed(ROWS[:1])) + [ROWS[4]] + ROWS[1:4], A)     # 別の鍵の行の順だけ違う
        self.assertEqual(a.info(OMEGA)[0], b.info(OMEGA)[0])
        c = Hyo(ROWS[1:], A)
        self.assertNotEqual(a.info(OMEGA)[0], c.info(OMEGA)[0])
        self.assertNotEqual(a.shimon(), b.shimon())
        self.assertEqual(a.shimon(), A.policy_digest(ROWS))               # 約束の指紋と同じ値

    def test_reading_time_in_formula(self):
        jk = kyotsu.jk_zero()
        out = FakeOut({}, {}, [0.0, 0.0, 0.0, 0.0], decisions=DECISIONS)
        f = jk.tokucho(out, Hyo(ROWS, A))
        t = jk.jikan(f, (0.0,) * len(jk.kumi5))
        # 見る: a 2 × 3 ＋ a0 2 × 2 ＋ b 1 × 6 ＝ 16。確かめ: 入力 0.3 × 4 × 2 ＝ 2.4
        self.assertAlmostEqual(t, 18.4, delta=1e-9)


class TestKari(unittest.TestCase):
    ROWS = (
        ("battle_anim", 0.0, "不明", A.GT_OTHER), ("battle_anim:長い", 3.0, "既定", A.GT_OTHER),
        ("battle_anim:短い", 1.0, "記憶", A.GT_OTHER), ("battle_end", 2.0, "既定", A.GT_OTHER),
        ("heal", 0.0, "不明", A.GT_OTHER), ("event", 5.0, "既定", A.GT_OTHER), ("ev1", 10.0, "文書", A.GT_OTHER),
        ("ev2", 0.0, "不明", A.GT_OTHER), ("walk_step", 0.25, "既定", A.GT_MOVE_SEG), ("text", 0.8, "既定", A.GT_TEXT),
        ("other:きらきら", 7.0, "既定", A.GT_OTHER), ("transition:全滅", 25.0, "既定", A.GT_OTHER),
    )
    EVENTS = [(A.Event("ev1", "あ"),), (A.Event("ev2", "い"),)]

    def test_group_median(self):
        m = FakeModel(self.ROWS, self.EVENTS)
        jk = kyotsu.jk()
        k = jk.kari_no_atai(m, A)
        self.assertEqual(k["定数の数"], 5)                      # 1, 2, 3, 5, 10
        self.assertEqual(set(k["P"]), {3.0})
        self.assertEqual(set(jk.kaeta(仮の値={"決め方": "組5の中央", "位置": "下"}).kari_no_atai(m, A)["P"]), {2.0})
        self.assertEqual(set(jk.kaeta(仮の値={"決め方": "組5の中央", "位置": "上"}).kari_no_atai(m, A)["P"]), {5.0})

    def test_per_type(self):
        m = FakeModel(self.ROWS, self.EVENTS)
        jk = kyotsu.jk(仮の値={"決め方": "型ごと", "位置": "中央"})
        P = dict(zip(jk.kumi5, jk.kari_no_atai(m, A)["P"]))
        self.assertEqual(P["battle_anim"], 2.0)
        self.assertEqual(P["battle_end"], 2.0)
        self.assertEqual(P["event"], 7.5)
        self.assertEqual(P["heal"], 3.0)

    def test_extra_type_and_empty(self):
        m = FakeModel(self.ROWS, self.EVENTS)
        d = kyotsu.jk_data()
        d["足した型"] = {"other:きらきら": "ゲームだけ"}
        k = J.Jikkosha(d).kari_no_atai(m, A)
        self.assertEqual(k["定数の数"], 6)
        self.assertEqual(set(k["P"]), {4.0})
        empty = FakeModel((("heal", 0.0, "不明", A.GT_OTHER), ("text", 1.0, "既定", A.GT_TEXT)), [()])
        k2 = kyotsu.jk().kari_no_atai(empty, A)
        self.assertTrue(k2["無い"])
        self.assertEqual(set(k2["P"]), {0.0})

    def test_toy_median(self):
        k = kyotsu.jk().kari_no_atai(yakusoku.moderu(kyotsu.TOY), A)
        self.assertGreater(k["定数の数"], 0)
        self.assertFalse(k["無い"])


class TestTsukiawase(unittest.TestCase):
    """本物の形の結果（作り物のモデルの模擬）で、式を、別の書き方の実装と突き合わせる。"""

    def _check(self, spec, jk, rows, n_runs):
        model = yakusoku.moderu(spec)
        hyo = Hyo(rows, A)
        kari = jk.kari_no_atai(model, A)
        P_by_type = dict(zip(jk.kumi5, kari["P"]))
        n = 0
        for run in range(n_runs):
            for k, out in enumerate(A.run_through(model, hyo.policy, kyotsu.SEED, run)):
                got = jk.jikan(jk.tokucho(out, hyo), kari["P"])
                want = naive_time(jk, out, hyo.policy, P_by_type)
                self.assertAlmostEqual(got, want, delta=1e-9 * max(1.0, abs(want)))
                self.assertEqual(jk.yomi(out.decisions, hyo), naive_yomi(out.decisions, hyo.policy))
                n += 1
        self.assertGreater(n, n_runs)

    def test_toy(self):
        for rows in ((), T.THROUGH_ROWS, T.VARIANT_ROWS):
            self._check(kyotsu.TOY, kyotsu.jk(), rows, 12)
        cond = list(T.VARIANT_ROWS) + [("鍛える/草むら1", "所持金が以上", 1, "レベル", 9),
                                       ("回復/町2", "手持ちにいる", "デルタ", "寄る", 0)]
        self._check(kyotsu.TOY, kyotsu.jk(), cond, 12)
        self._check(kyotsu.TOY, kyotsu.jk(押すと縮む={"text": False, "battle_text": True}), T.VARIANT_ROWS, 6)
        self._check(kyotsu.TOY, kyotsu.jk(ningen=False), T.VARIANT_ROWS, 6)
        self._check(kyotsu.TOY, kyotsu.jk(ichi="上"), T.VARIANT_ROWS, 6)
        self._check(kyotsu.TOY, kyotsu.jk(ichi={"見る_a0": "下", "入力": "上"}), T.VARIANT_ROWS, 6)

    def test_step_coefficients_on_toy(self):
        d = kyotsu.jk_data()
        d["値"]["歩数の係数:walk_step"] = {"下": 1.3, "中央": 1.3, "上": 1.3}
        d["値"]["歩数の係数:run_step"] = {"下": 0.8, "中央": 0.8, "上": 0.8}
        d["値"]["歩数の係数:other_step"] = {"下": 1.1, "中央": 1.1, "上": 1.1}
        self._check(kyotsu.TOY, J.Jikkosha(d), T.VARIANT_ROWS, 12)

    def test_random_tables(self):
        """でたらめな表（まとめて指す行、メニューの条件、数の選択肢を含む）でも、2 つの書き方が合う。"""
        for spec in (kyotsu.TOY, kyotsu.CHIISAI):
            model = yakusoku.moderu(spec)
            base = ((), T.THROUGH_ROWS, T.VARIANT_ROWS) if spec == kyotsu.TOY else ((),)
            tables, z = kyotsu.detarame_na_hyo(model, base, 40, range(6), "tsukiawase")
            self.assertGreater(z.n_menu, 0)
            self.assertGreater(z.n_wide, 0)
            for rows in tables:
                self._check(spec, kyotsu.jk(), rows, 3)

    def test_placeholders(self):
        self._check(kyotsu.KARI, kyotsu.jk(), T.THROUGH_ROWS, 8)
        self._check(kyotsu.KARI, kyotsu.jk(仮の値={"決め方": "型ごと", "位置": "上"}), T.THROUGH_ROWS, 8)
        model = yakusoku.moderu(kyotsu.KARI)
        jk = kyotsu.jk()
        out = A.run_through(model, A.Policy(T.THROUGH_ROWS), kyotsu.SEED, 0)[0]
        f = jk.tokucho(out, Hyo(T.THROUGH_ROWS, A))
        self.assertGreater(len(f[J.F_KARI5]), 0)
        self.assertEqual(f[J.F_KARI_HOKA], out.unknown_cnt.get("text", 0))
        self.assertGreater(f[J.F_KARI_HOKA], 0)


if __name__ == "__main__":
    unittest.main()
