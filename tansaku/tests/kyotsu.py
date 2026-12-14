# -*- coding: utf-8 -*-
"""試験で共通に使う物（約束の読み込み、作り物のモデル、作り物の実行者モデル、候補の表づくり）。"""
import io
import json
import os
import sys

BUHIN = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import hyoka, jikkosha, ransu, toi, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                                 # noqa: E402

A = yakusoku.yomu()
from api import example_toy as T                            # noqa: E402

JK_PATH = os.path.join(os.path.dirname(os.path.abspath(jikkosha.__file__)), "jikkosha_tsukurimono.json")
TOY = "api.example_toy:ToyModel"
SHUKAI = "tansaku.tsukurimono.shukai:ShukaiModel"
SHUKAI2 = "tansaku.tsukurimono.shukai:Shukai2Model"
KARI = "tansaku.tsukurimono.shukai:KariToyModel"
CHIISAI = "tansaku.tsukurimono.chiisai:ChiisaiModel"
SEED = 20261202


def ichiji():
    """試験の一時フォルダを作る（消さない。研究の決まり §1.3）。場所は環境変数 TANSAKU_TMP（無ければ、Python の既定の
    一時の場所）。不老では、統括の側の物を /tmp に置かない決まりなので、TANSAKU_TMP を必ず渡す。"""
    import tempfile
    base = os.environ.get("TANSAKU_TMP")
    if base:
        os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix="tansaku_", dir=base or None)


def jk_data():
    with io.open(JK_PATH, encoding="utf-8") as f:
        return json.load(f)


def jk(ningen=True, ichi=None, **kw):
    d = jk_data()
    d.update(kw)
    return jikkosha.Jikkosha(d, ningen, ichi)


def jk_zero_data():
    """式を手で確かめるための実行者モデルの中身。標準の実行者（jikkosha-4）は乱数を引かないので、作り物の値そのもの
    （1 回目は、広がりを 0 にした物だった。中央の値は 1 回目と同じ）。"""
    return jk_data()


def jk_zero(**kw):
    d = jk_zero_data()
    d.update(kw)
    return jikkosha.Jikkosha(d)


def kouho(model, base_rows, seed, runs, limit=None, tag="kouho"):
    """元の表に 1 行を足した候補を作る（問われた鍵ごとに、問いに出た選択肢を 1 つずつ。行は表の先頭に足す）。

    元の表が取るのと同じ選択肢の行も入る（その候補は、ゲームの進みが元の表と同じになる）。
    返り: [(鍵, 初めて問われた区間, 行の並び)]。鍵や選択肢は、模擬で問われた物から作る（ここに書き込まない）。
    """
    h = Hyo(base_rows, A)
    t = toi.atsumeru(model, h, seed, runs)
    out = []
    for key in t.kagi():
        for name in t.sentakushi[key]:
            out.append((key, t.kukan[key], [(key, "いつも", None, name, 0)] + list(base_rows)))
        for name, lim in t.kazu[key].items():
            n = 1 + ransu.miman(lim[0], tag, len(out))
            out.append((key, t.kukan[key], [(key, "いつも", None, name, n)] + list(base_rows)))
    if limit is not None and len(out) > limit:
        pick = sorted(ransu.narabi(len(out), tag, seed)[:limit])
        out = [out[i] for i in pick]
    return out


class Saikoro:
    """種と名前から決まる、でたらめな数の出どころ（試験の表づくり用。Python の版にも、計算機にも依らない）。"""

    def __init__(self, tag, seed=0):
        self.tag, self.seed, self.i = tag, seed, 0

    def u(self):
        self.i += 1
        return ransu.ichiyo(self.tag, self.seed, self.i)

    def below(self, n):
        self.i += 1
        return ransu.miman(n, self.tag, self.seed, self.i)

    def between(self, lo, hi):
        return lo + self.below(hi - lo + 1)

    def choice(self, seq):
        return seq[self.below(len(seq))]


class HyoZukuri:
    """でたらめな作戦の表を作る。材料は、模擬で問われた鍵と選択肢（toi.Toi）。次の形を混ぜる:
    まとめて指す行（/*）、条件の言葉（メニューで確かめる条件を含む）、数の選択肢（範囲の外の数も）、その時に無い選択肢、
    どの問いにも合わない行（行の番号だけがずれる）、同じ行の重ね、行の入れ替え。
    鍵や選択肢の名前を、ここに書き込まない（どの問いにも合わない鍵だけは、作り物の名前で作る）。
    """

    def __init__(self, t, sai):
        self.t, self.s = t, sai
        self.keys = t.kagi()
        pool = set()
        for key in self.keys:
            pool.update(key.split("/")[1:])
            pool.update(t.sentakushi[key])
            pool.update(t.kazu[key])
        self.pool = sorted(x for x in pool if "*" not in x and "#" not in x and "/" not in x and len(x) <= 24)
        self.dummy = 0
        self.n_wide = self.n_menu = self.n_kazu = 0     # 作った行のうち、/* の行・メニューの条件の行・数の選択肢の行
        self.n_hikisu = self.n_kazu_dake = self.n_kotoba = 0   # 引数だけ・数だけ・条件の言葉だけを替えた回数

    def _nai_kagi(self):
        self.dummy += 1
        return "拾う/どこにも無い物%d" % self.dummy

    def _kagi(self):
        s = self.s
        key = s.choice(self.keys)
        parts = key.split("/")
        x = s.u()
        if x < 0.25 and len(parts) >= 2:
            m = s.between(1, len(parts) - 1)              # 種類と、欄の途中まで ＋ /*
            self.n_wide += 1
            return "/".join(parts[:m]) + "/*", key
        if x < 0.32:
            return self._nai_kagi(), None
        return key, key

    def _joken(self):
        s = self.s
        word, kind, obs = s.choice(A.CONDITIONS)
        if obs is not None and A.OBS_WHERE[obs] == "メニュー":
            self.n_menu += 1
        if kind is None:
            return word, None
        if kind == "int":
            return word, s.between(0, 25)
        return word, s.choice(self.pool)

    def gyo(self):
        s = self.s
        k, real = self._kagi()
        word, arg = ("いつも", None) if s.u() < 0.45 else self._joken()
        if real is not None and s.u() < 0.8:
            names = list(self.t.sentakushi[real])
            nums = sorted(self.t.kazu[real].items())
            if nums and (not names or s.u() < 0.5):
                name, lim = s.choice(nums)
                self.n_kazu += 1
                return (k, word, arg, name, s.between(0, lim[1] + 2))
            if names:
                return (k, word, arg, s.choice(names), 0 if s.u() < 0.9 else 1)
        return (k, word, arg, s.choice(self.pool), 0)

    def _hitotsu_dake(self, rows):
        """ある行の、引数だけ・数だけ・条件の言葉だけを替える（行の中身のうち、1 つの欄だけが違う表を作る）。
        替えられる行が無ければ、何もしない。"""
        s = self.s
        what = s.below(3)
        if what == 0:
            idx = [i for i, r in enumerate(rows) if r[2] is not None]
            if idx:
                i = s.choice(idx)
                key, word, arg, option, n = rows[i]
                if type(arg) is int:
                    new = max(0, arg + s.choice((-3, -2, -1, 1, 2, 3)))
                else:
                    new = s.choice(self.pool)
                if new != arg:
                    rows[i] = (key, word, new, option, n)
                    self.n_hikisu += 1
        elif what == 1:
            idx = [i for i, r in enumerate(rows) if r[4] > 0]
            if idx:
                i = s.choice(idx)
                key, word, arg, option, n = rows[i]
                rows[i] = (key, word, arg, option, max(1, n + s.choice((-2, -1, 1, 2))))
                self.n_kazu_dake += rows[i][4] != n
        else:
            if rows:
                i = s.below(len(rows))
                key, word, arg, option, n = rows[i]
                same = [w for w in A.COND_WORDS if A.COND_ARG[w] == A.COND_ARG[word] and w != word]
                if same:
                    rows[i] = (key, s.choice(same), arg, option, n)
                    self.n_kotoba += 1

    def kaeru(self, rows):
        """表を 1〜3 か所変えた、新しい表を返す。"""
        s = self.s
        rows = list(rows)
        for _ in range(s.between(1, 3)):
            op = s.u()
            if op < 0.30 or not rows:
                rows.insert(s.between(0, len(rows)), self.gyo())
            elif op < 0.42:
                del rows[s.below(len(rows))]
            elif op < 0.52:
                rows[s.below(len(rows))] = self.gyo()
            elif op < 0.60 and len(rows) > 1:
                i = s.below(len(rows) - 1)
                rows[i], rows[i + 1] = rows[i + 1], rows[i]
            elif op < 0.82:
                self._hitotsu_dake(rows)
            elif op < 0.93:
                rows.insert(0, (self._nai_kagi(), "いつも", None, "拾う", 0))      # 行の番号をずらす
            else:
                rows.append(rows[s.below(len(rows))])
        return rows


def detarame_na_hyo(model, base_tables, n_tables, gather_runs, tag="detarame"):
    """元の表の並びから、でたらめに変えた表を足して、n_tables 個にして返す（表の並び, 作り手）。"""
    t = None
    for rows in base_tables:
        t = toi.atsumeru(model, Hyo(rows, A), SEED, gather_runs, t)
    z = HyoZukuri(t, Saikoro(tag, 1))
    tables = [list(r) for r in base_tables]
    while len(tables) < n_tables:
        tables.append(z.kaeru(tables[z.s.below(len(tables))]))
    return tables, z
