# -*- coding: utf-8 -*-
"""作り物の例（約束のフォルダの example_toy.ToyModel）を、何周かつないだ、作り物のモデル。

何のためか: 作り物の例は 3 区間しか無い。区間の数と、決める所の数を増やして、区間ごとの結果の使い回しと、
探索を試すために、同じ世界を何周も回る形にした（1 周 ＝ 3 区間）。約束の例は書き換えない（包むだけ）。

作り物の決まり:
- 周をまたいで、手持ち（レベル・経験・HP・PP・技）・道具・所持金は、そのまま持ち越す。場所と、戻される所と、
  済んだ出来事（勝ったトレーナー、拾った物）は、周の初めに元に戻す。だから、前の周の選びが、後ろの周に効く。
- 2 周目から後の問いの鍵は、最初の欄に「＠<n>周」を付けて、周ごとに別の鍵にする（周ごとに別の決めができる）。
  付けない鍵: 最初のポケモン（欄が無い。どの周も同じ鍵で問う）、技を覚える・進化（個体の番号が、周をまたいで
  続くので、もとから別の鍵）、野生との戦闘の「戦闘の手」「次に出す」（約束のとおり、どの場所でも「野生」）。
- 周ごとに、最初のポケモンが 1 体ずつ増える（作り物の例の区間 0 が、毎回 1 体足すため）。相手は強くならないので、
  後ろの周ほど楽になる。良し悪しの形は本物と違う（計算の量と、仕組みの試しにだけ使う）。
"""
from tansaku import yakusoku

A = yakusoku.yomu()
from api.example_toy import ToyModel   # noqa: E402  （約束を読み込んだ後に、作り物の例を読む）

_NO_TAG = ("最初のポケモン", "技を覚える", "進化")
_WILD = ("戦闘の手", "次に出す")
_PER = 3   # 作り物の例の区間の数


def tsukeru(key: str, shu: int) -> str:
    """鍵に、周の印を付ける（shu は 0 から数える。0 周目は、そのまま）。"""
    if shu == 0:
        return key
    parts = key.split(A.KEY_SEP)
    if parts[0] in _NO_TAG or len(parts) < 2 or parts[1] == A.KEY_ANY:
        return key
    if parts[0] in _WILD and parts[1] == "野生":
        return key
    parts[1] = "%s＠%d周" % (parts[1], shu + 1)
    return A.KEY_SEP.join(parts)


class ShukaiModel(A.SectionModel):
    """作り物の例を SHU 周つないだ物（区間は 3 × SHU）。"""
    version = "shukai4-1"
    SHU = 4

    def __init__(self, time_band=None):
        super().__init__(time_band)
        self._toy = ToyModel()

    def n_sections(self):
        return _PER * self.SHU

    def initial_state(self):
        return {"周": 0, "内": self._toy.initial_state()}

    def segments(self, k):
        return self._toy.segments(k % _PER)

    def events(self, k):
        return self._toy.events(k % _PER)

    def time_table(self):
        return self._toy.time_table()

    def simulate(self, k, state, ask, rng, tally):
        shu, kk = divmod(k, _PER)
        inner = state["内"]
        if kk == 0 and shu > 0:
            inner = dict(inner)                      # 入口の状態を書き換えないように、上の段だけ写す
            inner["所"] = "はじまりの家"
            inner["戻"] = "はじまりの家"
            inner["済"] = []
        if shu == 0:
            ask2 = ask
        else:
            def ask2(key, options, obs=None):
                return ask(tsukeru(key, shu), options, obs)
        out = self._toy.simulate(kk, inner, ask2, rng, tally)
        if out is None:
            return None
        return {"周": shu, "内": out}

    def observe(self, state):
        return self._toy.observe(state["内"])

    def catalog(self):
        entries, enables = self._toy.catalog()
        out_e, out_n = [], []
        for shu in range(self.SHU):
            for e in entries:
                key = tsukeru(e.key, shu)
                if shu > 0 and key == e.key:
                    continue                          # 周の印が付かない鍵は、1 回だけ挙げる
                sec = e.section + _PER * shu if e.section >= 0 else -1
                out_e.append(A.CatalogEntry(key, e.options, sec))
        seen = set()
        for s_shu in range(self.SHU):
            for d_shu in range(s_shu, self.SHU):      # 前の周の選びは、後ろの周の選択肢も増やしうる
                for n in enables:
                    item = (tsukeru(n.src_key, s_shu), n.src_option, tsukeru(n.dst_key, d_shu), n.dst_option)
                    if item not in seen:
                        seen.add(item)
                        out_n.append(A.Enable(*item))
        return tuple(out_e), tuple(out_n)

    def key_text(self, key):
        return self._toy.key_text(key)

    def option_text(self, key, option, n=0):
        return self._toy.option_text(key, option, n)


class Shukai2Model(ShukaiModel):
    version = "shukai2-1"
    SHU = 2


class Shukai8Model(ShukaiModel):
    version = "shukai8-1"
    SHU = 8


class KariToyModel(ToyModel):
    """作り物の例の、時間の定数のいくつかを「仮置き（根拠が不明・0 秒）」に替えた物（仮の値を当てる計算の試験用）。"""
    version = "toy-60-kari"
    FUMEI = ("battle_anim", "battle_end", "heal", "text")

    def __init__(self, time_band=None):
        super().__init__(time_band)
        unknown = A.TIME_LABELS.index("不明")
        base = ToyModel.time_table(self)
        self._table2 = {ident: ((0.0, unknown, v[2]) if ident in self.FUMEI else v) for ident, v in base.items()}

    def time_table(self):
        return self._table2


class OkashiiToyModel(ToyModel):
    """わざと約束を破る物（同じ入力でも、呼ぶたびに結果が変わる）。使い回しの確かめが、これを見つけるかの試験用。"""
    version = "toy-60-okashii"

    def __init__(self, time_band=None):
        super().__init__(time_band)
        self._yobu = 0

    def simulate(self, k, state, ask, rng, tally):
        self._yobu += 1
        if self._yobu % 2 == 0:
            tally.count("text", 1)
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class JikantaiToyModel(ToyModel):
    """作り物の例に、時刻帯の名前を 3 つ持たせただけの物（時間帯の確かめの入口の試験用。中身は、どの帯でも同じ）。"""
    version = "toy-60-jikantai"
    time_bands = ("あさ", "ひる", "よる")


class TochuToyModel(ToyModel):
    """最後の区間を、およそ半分の回で、途中で終える物（版 0.6.1。測り直しの止める条件の試験用: 一部だけ途中で終えても止めない）。"""
    version = "toy-60-tochu"
    WARI = (1, 2)       # 途中で終える割合（分子, 分母）

    def simulate(self, k, state, ask, rng, tally):
        if k == 2 and rng.event("そのほか", "作り物の途中").chance(self.WARI[0], self.WARI[1], 0, "途中"):
            tally.stop_unfinished()
            return None
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class ZenbuTochuToyModel(TochuToyModel):
    """最後の区間を、どの回も、途中で終える物（版 0.6.1。全部途中で終えたら止めることの試験用）。"""
    version = "toy-60-zenbu-tochu"
    WARI = (1, 1)


class JunErrorToyModel(ToyModel):
    """模擬を GENDO 回呼んだ後は、いつも例外を投げる物（版 0.6.3。X37C-02 の試験用: 罰のもと〔罰の本数 16 なら、
    模擬は多くて 16 × 3 回〕は通り、その後の、探索の最初の巡の評価でエラーが出る）。働き手 0（このプロセスの中で評価）で使う。"""
    version = "toy-60-jun-error"
    GENDO = 64

    def __init__(self, time_band=None):
        super().__init__(time_band)
        self._yobu = 0

    def simulate(self, k, state, ask, rng, tally):
        self._yobu += 1
        if self._yobu > self.GENDO:
            raise KeyError("作り物の中身の字")
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class KatarogguNaiModel(ToyModel):
    """一覧（catalog）が読めない物（版 0.6。X34 の Z30: 一覧が読めなければ、島は止まることの試験用）。"""
    version = "toy-60-katarogu-nai"

    def catalog(self):
        raise RuntimeError("作り物の一覧の失敗")
