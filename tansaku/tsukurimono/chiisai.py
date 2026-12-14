# -*- coding: utf-8 -*-
"""試験のための、作り物の小さなモデル（名前も値も作り物。どのゲームの物でもない）。

何のためか: 約束のフォルダの作り物の例（example_toy）に無い形を、使い回しと、プロセスを並べた評価の試験で通す。
- ChiisaiModel（4 区間）:
    区間 0 … 問いが 1 つも無い（乱数で歩数が変わる）
    区間 1 … 店（数の選択肢）、道の分かれ目（左右で、物を拾う順が逆になる。中身は同じ状態になる）、鍛える（数）、拾う
    区間 2 … 状態によっては、問いが 0 個。戦闘の手の選択肢に、何も起きない技（選び続けると、ターンの上限で「計算を
              終えなかった」になる）。全滅を重ねると、上限で途中で終える
    区間 3 … 問いの前に、全滅を上限まで重ねて途中で終えることがある。区間 1 と同じ鍵（拾う）を、もう一度問う
- HajimeNarabiModel  … 初めの状態の dict の並びで、問う鍵が変わる（区間 0 の入口の渡し方の試験用）
- ChiisaiYomuModel   … 画面の量を読むたびに、状態と乱数が進む（読む回数が、進み方に効く）
- ChiisaiNarabiModel … 入口の状態を正規化しない（dict の並びで、選択肢の並びが変わる ＝ 約束の S02 に反する形）。評価器が、
                        区間の境目で状態を保存した形から読み戻すので、使い回しても結果が変わらないことの試験に使う
- ZureModel          … zure を真にすると、同じ入力でも、区間 3 で初めに問う鍵が変わる（約束に反する。H01 の試験用）
- NashiModel・HitotsuModel … 同じ入力でも、区間 3 の問いが無くなる・減る（約束に反する。H01 のほかの道の試験用）
- KeikokuModel       … 模擬のたびに、警告を 1 つ出す（働き手が、警告を外に出さずに数えることの試験用）
- IroiroShippaiModel … 走りによって違う種類の例外を出す（失敗の報告が、働き手の数で変わらないことの試験用）
- NamaeModel         … 自分で作った種類の例外と警告を出す（種類の名前が、外に出ないことの試験用）
- OshaberiModel      … 標準出力・標準エラーに字を書き、表を返すたびに警告を出す（外に出ないことの試験用）
- DeruModel          … SystemExit を出す（ふつうの例外でない失敗の扱いの試験用）
- OsoiModel          … 模擬のたびに、少し待つ（受け取りの時間の上限の試験用）
- TashitaModel       … 語彙に足した型（other:…）を 1 つ持つ（実行者モデルの「足した型」との突き合わせの試験用）
"""
import copy
import sys
import time
import warnings

from tansaku import yakusoku

A = yakusoku.yomu()
from api.example_toy import ToyModel   # noqa: E402  （約束を読み込んだ後に、作り物の例を読む）

MATSU = "技:まつ"            # 何も起きない技
TURN_NO_JOGEN = 20          # 区間 2 の戦闘の、ターンの上限（達したら、計算を終えなかった）


class ChiisaiModel(A.SectionModel):
    version = "chiisai-1"
    SEIRI = True             # 入口の状態を、保存した形に直してから使うか
    YOMU_TO_KAWARU = False   # 画面の量を読むと、進みが変わるか

    def __init__(self, time_band=None):
        super().__init__(time_band)
        self._table = A.make_time_table([
            ("walk_step", 0.25, "既定", A.GT_MOVE_SEG), ("text", 0.8, "既定", A.GT_TEXT),
            ("transition", 1.0, "既定", A.GT_OTHER), ("cursor", 0.0, "既定", A.GT_OTHER),
            ("confirm", 0.0, "既定", A.GT_OTHER), ("turn", 0.0, "既定", A.GT_OTHER),
            ("battle_text", 1.0, "既定", A.GT_TEXT), ("battle_wild", 6.0, "既定", A.GT_OTHER),
            ("battle_end", 2.5, "既定", A.GT_OTHER), ("heal", 0.0, "不明", A.GT_OTHER),
            ("event", 5.0, "既定", A.GT_OTHER), ("menu_open", 0.3, "既定", A.GT_OTHER),
            ("battle_anim", 0.0, "不明", A.GT_OTHER),
        ])

    def n_sections(self):
        return 4

    def initial_state(self):
        return {"金": 300, "道具": {}, "lv": 3, "hp": 20, "済": [], "見た": 0}

    def segments(self, k):
        return ()

    def events(self, k):
        return ()

    def time_table(self):
        return self._table

    def observe(self, state):
        return {"所持金": state["金"]}

    def catalog(self):
        return ((), ())

    def key_text(self, key):
        return key

    def option_text(self, key, option, n=0):
        return option

    def _saisho(self, k, st, ask, obs, tally):
        """区間 3 の問いの前に呼ぶ（ZureModel が、ここで別の鍵を先に問う）。"""

    def simulate(self, k, state, ask, rng, tally):
        st = A.load_state(A.dump_state(state)) if self.SEIRI else copy.deepcopy(state)
        oev = rng.event("そのほか", "読む")
        cnt = [0]

        def obs(name):
            if self.YOMU_TO_KAWARU:
                st["見た"] += 1
                cnt[0] += 1
                if oev.chance(1, 2, cnt[0], "読む"):
                    st["金"] += 1
            base, _, q = name.partition(":")
            if base == "所持金":
                return st["金"]
            if base == "道具の数":
                return st["道具"].get(q, 0)
            if base == "先頭のレベル":
                return st["lv"]
            if base == "手持ちの種類":
                return ("ゼータ",)
            if base == "自分のHPの色":
                return "緑" if st["hp"] > 10 else ("黄" if st["hp"] > 4 else "赤")
            return None

        ev = rng.event("道", "s%d" % k)
        if k == 0:
            tally.count("walk_step", 5 + ev.below(10, 0, "歩"), off=True)
            tally.count("text", 3)
            if ev.chance(1, 3, 1, "金"):
                st["金"] += 50
            return st
        if k == 1:
            for item, price in (("薬B", 40), ("玉C", 70)):
                have, can = st["道具"].get(item, 0), st["金"] // price
                if can <= 0:
                    continue
                opt, n = ask("店/店A/%s" % item, ("買わない", ("数", have + can), "買えるだけ"), obs)
                want = 0 if opt == "買わない" else (can if opt == "買えるだけ" else n - have)
                if want > 0:
                    tally.count("cursor", want)
                    tally.count("confirm", 2)
                    st["金"] -= want * price
                    st["道具"][item] = have + want
            opt, _ = ask("道/分かれ目1", ("左", "右"), obs)
            order = ("P", "Q") if opt == "左" else ("Q", "P")      # どちらでも、拾う物は同じ（並びだけが違う）
            for x in order:
                st["道具"][x] = st["道具"].get(x, 0) + 1
                tally.count("text", 1)
            tally.count("walk_step", 8 if opt == "左" else 11, off=True)
            opt, n = ask("鍛える/草1", ("上げない", ("レベル", 12)), obs)
            if opt == "レベル":
                while st["lv"] < n:
                    tally.count("battle_wild")
                    tally.count("battle_text", 2)
                    tally.count("battle_anim", 1)
                    st["lv"] += 1
            if "箱R" not in st["済"]:
                opt, _ = ask("拾う/箱R", ("拾わない", "拾う"), obs)
                if opt == "拾う":
                    st["済"].append("箱R")
                    tally.count("text", 2)
            tally.count("transition", 1)
            return st
        if k == 2:
            if st["lv"] >= 9:
                tally.count("text", 2)        # 強いので、問わずに通る
                return st
            bev = rng.event("戦闘", "ゼータ")
            for seat in range(TURN_NO_JOGEN):
                opts = ("技:たいあたり", MATSU) + tuple("道具:" + name for name in st["道具"]) + ("逃げる",)
                act, _ = ask("戦闘の手/野生/ゼータ/個体1", opts, obs)
                tally.count("turn")
                tally.count("cursor", opts.index(act))
                tally.count("confirm")
                if act == "逃げる":
                    tally.count("battle_text")
                    return st
                if act.startswith("道具:"):
                    name = act[3:]
                    st["道具"][name] -= 1
                    if st["道具"][name] == 0:
                        del st["道具"][name]
                    st["hp"] += {"P": 3, "Q": 1, "薬B": 8, "玉C": 0}[name]
                    tally.count("battle_text")
                elif act != MATSU:
                    tally.count("battle_anim", 1)
                    if bev.chance(st["lv"], 12, seat, "当たり"):
                        tally.count("battle_end")
                        return st
                st["hp"] -= 1 + bev.below(4, seat, "痛み")
                tally.count("battle_text", 2)
                if st["hp"] <= 0:
                    if tally.wipe("野生"):
                        return None
                    st["hp"] = 20
                    tally.count("text", 4)
            tally.stop_unfinished()
            return None
        # k == 3
        if ev.chance(1, 4, 0, "罠"):
            for _ in range(A.MAX_WIPES):
                tally.count("text", 1)
                if tally.wipe("罠"):
                    return None
        self._saisho(k, st, ask, obs, tally)
        if "箱R" not in st["済"]:
            opt, _ = ask("拾う/箱R", ("拾わない", "拾う"), obs)     # 区間 1 と同じ鍵
            if opt == "拾う":
                st["済"].append("箱R")
        opt, _ = ask("回復/宿1", ("寄らない", "寄る"), obs)
        if opt == "寄る":
            tally.count("heal")
            tally.count("text", 2)
        return st


class HajimeNarabiModel(A.SectionModel):
    """初めの状態の dict の並びで、問う鍵が変わる（わざと。区間 0 の入口の渡し方が、約束の run_through と同じことの試験用）。"""
    version = "hajime-1"

    def __init__(self, time_band=None):
        super().__init__(time_band)
        self._table = A.make_time_table([("text", 0.8, "既定", A.GT_TEXT)])

    def n_sections(self):
        return 2

    def initial_state(self):
        return {"ゼ": 1, "ア": 2}          # 字の順でない並び

    def segments(self, k):
        return ()

    def events(self, k):
        return ()

    def time_table(self):
        return self._table

    def observe(self, state):
        return {}

    def catalog(self):
        return ((), ())

    def key_text(self, key):
        return key

    def option_text(self, key, option, n=0):
        return option

    def simulate(self, k, state, ask, rng, tally):
        st = dict(state)                     # 並びを保った写し
        opt, _ = ask("道具を使う/町Q/%s" % next(iter(st)), ("使わない", "使う"))
        tally.count("text", 1 if opt == "使わない" else 3)
        return st


class ChiisaiYomuModel(ChiisaiModel):
    version = "chiisai-1-yomu"
    YOMU_TO_KAWARU = True


class ChiisaiNarabiModel(ChiisaiModel):
    """区間 2 の選択肢の並びが、入口の状態の dict の並びに依る（わざと、約束の S02 に反する形）。"""
    version = "chiisai-1-narabi"
    SEIRI = False


class ZureModel(ChiisaiModel):
    version = "chiisai-1-zure"
    zure = False

    def _saisho(self, k, st, ask, obs, tally):
        if self.zure:
            ask("回復/宿2", ("寄らない", "寄る"), obs)


class NashiModel(ChiisaiModel):
    """nashi を真にすると、区間 3 で 1 つも問わなくなる（同じ入口で、前は問いがあったのに。約束に反する。H01 の試験用）。"""
    version = "chiisai-1-nashi"
    nashi = False

    def simulate(self, k, state, ask, rng, tally):
        if k == 3 and self.nashi:
            tally.count("text", 1)
            return A.load_state(A.dump_state(state))
        return ChiisaiModel.simulate(self, k, state, ask, rng, tally)


class HitotsuModel(ChiisaiModel):
    """hitotsu を真にすると、区間 3 の問いが、2 つから 1 つに減る（同じ入口・同じ行の中身で。約束に反する。H01 の試験用）。"""
    version = "chiisai-1-hitotsu"
    hitotsu = False

    def simulate(self, k, state, ask, rng, tally):
        if k == 3:
            st = A.load_state(A.dump_state(state))
            ask("拾う/箱R", ("拾わない", "拾う"))
            if not self.hitotsu:
                ask("回復/宿1", ("寄らない", "寄る"))
            return st
        return ChiisaiModel.simulate(self, k, state, ask, rng, tally)


class KeikokuModel(ToyModel):
    version = "toy-60-keikoku"

    def simulate(self, k, state, ask, rng, tally):
        warnings.warn("作り物の警告")
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class IroiroShippaiModel(ToyModel):
    """走りによって、違う種類の例外を出す（約束に反する。失敗の報告が、働き手の数で変わらないことの試験用）。"""
    version = "toy-60-iroiro"

    def simulate(self, k, state, ask, rng, tally):
        x = rng.event("そのほか", "わざと").below(12, 0, "e")
        if k == 1 and x == 0:
            raise KeyError("作り物の中身の字")
        if k == 1 and x == 1:
            raise A.ContractError("O01", "わざと")
        if k == 2 and x == 2:
            raise ZeroDivisionError()
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class 作り物の箱が無いError(Exception):
    """名前に、作り物の字を持つ例外の種類（種類の名前が、外に出ないことの試験用）。"""


class 作り物の草むらWarning(UserWarning):
    """名前に、作り物の字を持つ警告の種類。"""


class NamaeModel(ToyModel):
    """区間 1 で、自分で作った種類の例外を出し、模擬のたびに、自分で作った種類の警告を出す。"""
    version = "toy-60-namae"

    def simulate(self, k, state, ask, rng, tally):
        warnings.warn("作り物の文", 作り物の草むらWarning)
        if k == 1:
            raise 作り物の箱が無いError("作り物の中身の字")
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class OshaberiModel(ToyModel):
    """時間の定数の表を返すたびに警告を出し、模擬の中で、標準出力と標準エラーに字を書く（約束に反する）。"""
    version = "toy-60-oshaberi"

    def time_table(self):
        warnings.warn("作り物の表の文")
        return ToyModel.time_table(self)

    def simulate(self, k, state, ask, rng, tally):
        print("作り物の中身の字 %d" % k)
        sys.stderr.write("作り物の中身の字\n")
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class DeruModel(ToyModel):
    """区間 2 で SystemExit を出す（ふつうの例外でない形）。"""
    version = "toy-60-deru"

    def simulate(self, k, state, ask, rng, tally):
        if k == 2:
            raise SystemExit("作り物の中身の字")
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class OsoiModel(ToyModel):
    version = "toy-60-osoi"
    MATSU_BYO = 0.25

    def simulate(self, k, state, ask, rng, tally):
        time.sleep(self.MATSU_BYO)
        return ToyModel.simulate(self, k, state, ask, rng, tally)


class TashitaModel(ToyModel):
    """語彙に足した型を 1 つ持つ（区間ごとに 2 回数える。ゲーム側の時間は 1 回 0.75 秒）。"""
    version = "toy-60-tashita"
    extra_count_types = ("other:きらきら",)

    def __init__(self, time_band=None):
        super().__init__(time_band)
        table = dict(ToyModel.time_table(self))
        table.update(A.make_time_table([("other:きらきら", 0.75, "既定", A.GT_OTHER)]))
        self._table3 = table

    def time_table(self):
        return self._table3

    def simulate(self, k, state, ask, rng, tally):
        tally.count("other:きらきら", 2)
        return ToyModel.simulate(self, k, state, ask, rng, tally)
