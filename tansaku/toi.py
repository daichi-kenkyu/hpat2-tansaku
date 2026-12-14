# -*- coding: utf-8 -*-
"""問いを集める: ある作戦で通しを模擬して、問われた鍵と、その時に出た選択肢を覚える。

何のためか: 作戦を変えるには、「どの鍵に、どんな選択肢があるか」が要る。約束の結果（Outcome）には、取った選択肢しか
残らないので、問いの口（約束の Asker）に、覚えを足した物を使って、模擬をもう一度回す。モデルの中身は読まない
（問いに出た鍵と選択肢だけを覚える）。鍵や選択肢の名前を、このプログラムに書き込まない。

評価（hyoka.py）は、約束の run_section をそのまま使う。このファイルの模擬は、選択肢を集めるためだけに使い、
時間の評価には使わない（run_section と同じ結果になることは、試験で確かめる）。
区間の境目では、評価と同じく、出口の状態を保存した形（dump_state）から読み戻した物（load_state）を、次の区間に渡す。
区間 0 には、モデルの初めの状態をそのまま渡す（どちらも、約束の run_through の cut=True と同じ）。
"""
from typing import Any, Dict, Iterable, List, Tuple

from . import yakusoku
from .hyo import Hyo


class Toi:
    """集めた問い。鍵ごとに、選択肢（出た順）、数の選択肢の上限（見た中の最大と最小）、初めて問われた区間、問われた走りの数。"""

    def __init__(self) -> None:
        self.sentakushi = {}   # type: Dict[str, Dict[str, None]]   鍵 → 名前の選択肢（出た順）
        self.kazu = {}         # type: Dict[str, Dict[str, List[int]]]  鍵 → 数の選択肢の名前 → [上限の最小, 上限の最大]
        self.kukan = {}        # type: Dict[str, int]    鍵 → 初めて問われた区間（見た中でいちばん前）
        self.hashiri = {}      # type: Dict[str, int]    鍵 → その鍵が問われた走りの数
        self.kaisu = {}        # type: Dict[str, int]    鍵 → 問われた回数の合計
        self.n_hashiri = 0
        # 区間の境目で、約束の observe から読んだ画面の量（条件の引数の材料。2 回目で足した）。
        # 名前 → 見た値（出た順）。int の量は、値の並び。手持ちの種類は、名前の並び。道具の数は、道具の名前の並び
        self.mieta = {"所持金": {}, "先頭のレベル": {}, "手持ちの種類": {}, "道具": {}}   # type: Dict[str, Dict[Any, None]]

    def mieta_atai(self, name: str) -> List[Any]:
        """境目で見た画面の量の値（出た順）。"""
        return list(self.mieta.get(name, {}))

    def _miru(self, obs: Any, A: Any) -> None:
        if not isinstance(obs, dict):
            return
        for name in ("所持金", "先頭のレベル"):
            v = obs.get(name)
            if type(v) is int:
                self.mieta[name].setdefault(v, None)
        v = obs.get("手持ちの種類")
        if isinstance(v, (tuple, list)):
            for s in v:
                if type(s) is str:
                    self.mieta["手持ちの種類"].setdefault(s, None)
        pre = "道具の数" + A.QUAL_SEP
        for name, v in obs.items():
            if type(name) is str and name.startswith(pre) and type(v) is int and v > 0:
                self.mieta["道具"].setdefault(name[len(pre):], None)

    def kagi(self) -> List[str]:
        """鍵を、（初めて問われた区間, 初めて見た順）で並べて返す。"""
        order = {key: i for i, key in enumerate(self.sentakushi)}
        return sorted(self.sentakushi, key=lambda key: (self.kukan[key], order[key]))


def atsumeru(model: Any, hyo: Hyo, seed: int, runs: Iterable[int], into: Any = None) -> Toi:
    """作戦 hyo で、種 seed の走り runs を通して、問われた鍵と選択肢を集める（into を渡すと、そこに足す）。"""
    A = yakusoku.yomu()
    toi = into if into is not None else Toi()
    table = model.time_table()
    K = model.n_sections()

    class _Oboeru(A.Asker):
        __slots__ = ("k", "mita")

        def __call__(self, key: str, options: Any, obs: Any = None) -> Tuple[str, int]:
            names = toi.sentakushi.get(key)
            if names is None:
                names = toi.sentakushi[key] = {}
                toi.kazu[key] = {}
                toi.kukan[key] = self.k
                toi.kaisu[key] = 0
                toi.hashiri[key] = 0
            elif self.k < toi.kukan[key]:
                toi.kukan[key] = self.k
            toi.kaisu[key] += 1
            if key not in self.mita:
                self.mita.add(key)
                toi.hashiri[key] += 1
            for o in options:
                if type(o) is str:
                    if o not in names:
                        names[o] = None
                else:
                    lim = toi.kazu[key].get(o[0])
                    if lim is None:
                        toi.kazu[key][o[0]] = [o[1], o[1]]
                    else:
                        if o[1] < lim[0]:
                            lim[0] = o[1]
                        if o[1] > lim[1]:
                            lim[1] = o[1]
            return A.Asker.__call__(self, key, options, obs)

    for run in runs:
        toi.n_hashiri += 1
        state = model.initial_state()
        mita = set()   # type: set
        for k in range(K):
            tally = A.Tally(table, False, None)
            ask = _Oboeru(hyo.policy, False, None)
            ask.k = k
            ask.mita = mita
            ex = model.simulate(k, state, ask, A.Streams(seed, run, k), tally)
            out = tally.finish(ex, ask.log)
            if out.exit_state is None:
                break
            state = A.load_state(A.dump_state(out.exit_state))
            try:
                toi._miru(model.observe(state), A)      # 約束の口（画面で読める量）だけ
            except Exception:
                pass
    return toi


def moshi_no_shimon(model: Any, hyo: Hyo, seed: int, run: int) -> List[str]:
    """このファイルと同じ回し方（約束の Asker・Streams・Tally を直に使う）での、区間ごとの結果の指紋（試験用）。"""
    A = yakusoku.yomu()
    out_d = []
    state = model.initial_state()
    for k in range(model.n_sections()):
        tally = A.Tally(model.time_table(), False, None)
        ask = A.Asker(hyo.policy, False, None)
        ex = model.simulate(k, state, ask, A.Streams(seed, run, k), tally)
        out = tally.finish(ex, ask.log)
        out_d.append(A.outcome_digest(out))
        if out.exit_state is None:
            break
        state = A.load_state(A.dump_state(out.exit_state))
    return out_d
