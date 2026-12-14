# -*- coding: utf-8 -*-
"""評価: 1 つの作戦を、決めた乱数の組で N 本通して、本人の時間の分布を出す。

何のためか: 探索は、作戦を大量に比べる。比べる物差し（通しの時間）を出す所を、ここ 1 か所にする。

決まり:
- ゲームのモデルは、約束の口（run_section）だけから動かす。乱数の流れは（種, 走りの番号, 区間）で決まる（約束の Streams）。
- 区間の境目では、出口の状態を、約束の決まった形（dump_state）で保存し、次の区間には、それを読み戻した物（load_state）を
  渡す。区間 0 には、モデルの初めの状態（initial_state()）をそのまま渡す（どちらも、約束の run_through の cut=True と同じ）。
  状態の鍵は、保存した形の SHA-256。だから、評価の結果は、保存した形が同じなら同じになる（状態の中の並びなど、保存した形に
  出ない物には依らない）。
- 途中で終えた回（全滅が上限に達した・計算を終えなかった）を、除かない。そこまでの時間に、決めた罰の時間を足して、
  平均に入れる（除くと、途中で終えやすい危ない作戦ほど、平均が短く見えるため）。全滅の上限は約束の定数で、ここからは
  変えられない。繰り返しの上限（探す・鍛える）に達した回は、約束では先へ続くので、途中で終えた回ではない（印の数だけ残す）。
- 区間ごとの結果の使い回し: 同じ（種, 走りの番号, 区間, 入口の状態の鍵）で、その区間で問われた鍵に合う行の中身が
  すべて同じなら、模擬の結果も同じになる（モデルは、問いの答えと、入口の状態と、乱数だけで進むので）。だから、
  その結果を覚えておいて、模擬し直さない。覚え方は、入口ごとの木: 節 ＝「次に初めて問われる鍵」、枝 ＝「その鍵に合う
  行の中身」、葉 ＝ 区間の結果。前の方が同じ作戦どうしは、同じ枝をたどって、同じ葉に着く。
  モデルの中身は読まない（問われた並びだけを使う）。約束を守るモデルなら、使い回しても、結果は 1 ビットも変わらない
  （試験で確かめる。約束を破るモデルは、tashikame の確かめで見つける）。覚えの大きさは、速さにだけ効き、結果には効かない。
- 1 つの評価器は、1 つのモデルの 1 つの設定にだけ使う（モデルを替えたら、評価器を作り直す）。評価のたびに確かめるのは、
  モデルの名前・版・時刻帯だけである（約束は、模擬のしかたや値を変えたら、版を変えると決めている。版を変えずに、モデルの
  中の表だけを替えた物は、見分けられない）。
- 人の側は、標準の実行者（jikkosha.py。決定的で、乱数を引かない）。同じ乱数の組で評価した 2 つの作戦は、走りごとに
  組にして比べられる（違いは、ゲームの側の乱数で決まった進みと、作戦の違いだけ）。
- 小数の和に、組み込みの sum() を使わない（Python の版で結果が変わるため。ransu.wa を使う）。平方根は math.sqrt
  （正しく丸まる）。小数の累乗（**）は使わない。
"""
import hashlib
import json
import math
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from . import HAN, jikkosha as _jk, ransu, yakusoku
from .hyo import Hyo

OETA, ZENMETSU, MIKAN = 0, 1, 2      # 区間の終わり方: 終えた／全滅が上限に達した／計算を終えなかった
KUMI_YOTO = ("探索", "最後の選び", "見積もり")   # 乱数の組の用途（3 つに分ける。互いに重ならない種になる）。
# 1 回目の名前「予測」は、2026-12-03 の本人の決定（予測は作らない）で「見積もり」と読み替えた（種の値も変わった）
# 葉（区間の結果）の並び
L_TOKUCHO, L_DEGUCHI, L_DEGUCHI_KAGI, L_OWARI, L_ZENMETSU, L_TODOKAZU, L_KAGI = range(7)
# 覚えの大きさの見積もり（バイト。覚えの上限の勘定にだけ使う。結果には効かない。この PC の Python 3.9・3.12 で、
# 作り物のモデルの覚えを測った値〔記録の 5-6〕より、少し大きめに置いた）
_HA_NO_OMOSA = 700                   # 葉 1 つ（出口の状態の bytes と、木の節を除いた分）
_FUSHI_NO_OMOSA = 400                # 木の節 1 つ（次に問われる鍵 → 行の中身ごとの枝）
_GYO_NO_OMOSA = 100                  # 枝の名前（行の中身の並び）の、行 1 つ
_IRIGUCHI_NO_OMOSA = 200             # 入口 1 つ（種・走り・区間・入口の状態の鍵）


class Fuseigo(RuntimeError):
    """使い回しの前提が破れた（同じ入力なのに、モデルの進み方が違った）。符号だけを持つ（中身の値は持たない）。

    H01 … 同じ入口・同じ行の中身なのに、問われる鍵の並びが違った。H02 … 模擬し直したら、覚えた結果と違った。
    H03 … 評価器を作った後に、モデルの名前か版が変わった。
    """

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def kumi_no_tane(master: int, yoto: str, ban: int = 0) -> int:
    """乱数の組の種を、元の種・用途・番号から作る。用途が違えば、種が重ならない。"""
    if yoto not in KUMI_YOTO:
        raise ValueError("用途は %s のどれか" % "・".join(KUMI_YOTO))
    return ransu.tane(master, yoto, ban)


def _yuugen(x: Any) -> bool:
    return type(x) in (int, float) and x >= 0 and x < float("inf")


class Settei:
    """評価の決め（本物のモデルで走らせる前に、封じる物の一部）。

    batsu_kihon  … 途中で終えた回に足す、罰の時間の基本（秒）
    batsu_kukan  … 途中で終えた回に足す、終えられなかった区間 1 つあたりの罰の時間（秒）。先まで進んだ回ほど、
                   罰が小さくなる。「どこまで進んだかを先に見て、同じなら時間で比べる」と同じ順になるのは、この数が、
                   区間 1 つでかかりうる時間より大きいときだけである（小さいと、早く止まった回の方が短く見えることがある）
    osoi         … 「遅い回の平均」に入れる、遅い側の割合（目的を平均でなく遅い回にするときに使う）
    """

    def __init__(self, batsu_kihon: float, batsu_kukan: float, osoi: float = 0.2):
        if not _yuugen(batsu_kihon) or not _yuugen(batsu_kukan) or type(osoi) is not float or not 0.0 < osoi <= 1.0:
            raise ValueError("評価の決めの値が使えない")
        self.batsu_kihon, self.batsu_kukan, self.osoi = float(batsu_kihon), float(batsu_kukan), osoi

    def kiroku(self) -> Dict[str, Any]:
        out = {"罰の基本": self.batsu_kihon, "罰の区間あたり": self.batsu_kukan, "遅い側の割合": self.osoi}   # type: Dict[str, Any]
        if hasattr(self, "moto_mikan"):
            out["罰のもとの模擬で途中で終えた本数"] = getattr(self, "moto_mikan")
        return out


class Kekka:
    """1 つの作戦を、1 つの乱数の組で評価した結果（走りごとの値の並び。途中で終えた回も入っている）。"""
    __slots__ = ("seed", "runs", "K", "T", "susumi", "owari", "zenmetsu", "G", "todokazu", "kari", "hoka", "kukan",
                 "meta")

    def __init__(self, seed: int, K: int, meta: Optional[Dict[str, Any]] = None, kuwashiku: bool = False):
        self.seed, self.K = seed, K
        self.runs = []       # type: List[int]     走りの番号
        self.T = []          # type: List[float]   時間（秒）。途中で終えた回は、そこまで（罰は入っていない）
        self.susumi = []     # type: List[int]     終えた区間の数（通しを終えたら K）
        self.owari = []      # type: List[int]     OETA・ZENMETSU・MIKAN
        self.zenmetsu = []   # type: List[int]     全滅の回数
        self.G = []          # type: List[float]   ゲーム側の時間（秒）
        self.todokazu = []   # type: List[int]     繰り返しの上限に達して、目標に届かなかった印の数
        self.kari = []       # type: List[int]     時間が仮置きの型（組 5）に、仮の値を当てた回数
        self.hoka = []       # type: List[int]     組 5 でない仮置きの型を、0 秒のまま数えた回数（版 0.5 で足した。軽 10）
        self.kukan = [] if kuwashiku else None   # type: Optional[List[List[float]]]  区間ごとの時間（入った区間だけ）
        self.meta = meta or {}

    def tasu(self, row: tuple) -> None:
        run, T, susumi, owari, zen, G, todo, kari, hoka, sec = row
        self.runs.append(run)
        self.T.append(T)
        self.susumi.append(susumi)
        self.owari.append(owari)
        self.zenmetsu.append(zen)
        self.G.append(G)
        self.todokazu.append(todo)
        self.kari.append(kari)
        self.hoka.append(hoka)
        if self.kukan is not None:
            self.kukan.append(sec)

    def gyo(self) -> List[tuple]:
        """走りごとの行（プロセスの間で渡す形）。"""
        ks = self.kukan
        return [(self.runs[i], self.T[i], self.susumi[i], self.owari[i], self.zenmetsu[i], self.G[i],
                 self.todokazu[i], self.kari[i], self.hoka[i], None if ks is None else ks[i])
                for i in range(len(self.runs))]

    def narabekae(self, order: Iterable[int]) -> None:
        """走りを、渡された番号の並びの順に並べ直す（プロセスを並べて集めた後に）。"""
        by_run = {r[0]: r for r in self.gyo()}
        self.runs, self.T, self.susumi, self.owari, self.zenmetsu, self.G, self.todokazu = [], [], [], [], [], [], []
        self.kari, self.hoka = [], []
        if self.kukan is not None:
            self.kukan = []
        for run in order:
            self.tasu(by_run[run])

    def batsu_tsuki(self, st: Settei) -> List[float]:
        """罰つきの時間（途中で終えた回は、そこまでの時間 ＋ 罰）。"""
        K, T, su, ow = self.K, self.T, self.susumi, self.owari
        return [T[i] if ow[i] == OETA else T[i] + st.batsu_kihon + st.batsu_kukan * (K - su[i])
                for i in range(len(T))]


class Hyoka:
    """評価器。モデル 1 つ、実行者モデル 1 つ（特徴の取り出し方が同じなら、評価のときに別の実行者モデルも渡せる）。

    tsukaimawashi   … 区間ごとの結果の使い回しをするか（しなくても、結果は同じ）
    max_byte        … 覚えておく区間の結果の大きさの上限（バイトの見積もり。超えたら、全部を忘れる。結果には効かない）。
                      プロセスを並べるときは、働き手 1 つあたりの数（計算機のメモリ ÷ 働き手の数 より、十分に小さく）
    （1 回目にあった keiken〔習熟の入力〕は、標準の実行者が習熟を引かないので、外した）
    max_ha          … 覚えておく区間の結果の数の上限（同じく）
    tashikame       … 0 でなければ、使い回した回のおよそ「この数に 1 回」を、模擬し直して、同じかを確かめる
                      （違えば、Fuseigo H02 で止まる。約束を破るモデルを、黙って使い続けないため。既定は 500 に 1 回）
    kensa           … 0 でなければ、模擬のおよそ「この数に 1 回」を、約束の形の検査つきで行う（遅い）
    （どれを確かめるかは、種・走りの番号・区間・入口の状態の鍵・表の指紋で決まり、評価の数えには依らない。ただし、
      使い回しが起きるかどうかは、評価の順と、プロセスの分け方で変わるので、約束を破るモデルを見つける見込みは、
      それらで変わりうる。約束を守るモデルの結果は、変わらない）
    """

    def __init__(self, model: Any, jk: _jk.Jikkosha,
                 tsukaimawashi: bool = True, max_byte: int = 200000000, max_ha: int = 2000000,
                 tashikame: int = 500, kensa: int = 0):
        self.A = A = yakusoku.yomu()
        _jk.kata_wo_tashikameru(A)
        self.model = model
        self._na = yakusoku.moderu_no_na(model)
        self.K = int(model.n_sections())
        self.jk = jk
        self._fkey = jk.tokucho_no_kagi()
        nai = sorted(set(getattr(model, "extra_count_types", ())) - set(jk.tashita))
        if nai:
            raise ValueError("モデルが足した型が、実行者モデルの「足した型」に無い（%d 個）" % len(nai))
        s0 = model.initial_state()
        A.check_state(s0)
        self._b0 = A.dump_state(s0)
        self._k0 = hashlib.sha256(self._b0).digest()[:16]
        self._tsukau = bool(tsukaimawashi)
        self._max_byte, self._max_ha = int(max_byte), int(max_ha)
        self._tashikame = int(tashikame)
        self._kensa = int(kensa)
        self._eda = {}        # type: Dict[tuple, Any]   入口 →（節 か 葉）
        self._kagi = {}       # type: Dict[str, str]     鍵の文字列 → 同じ中身の、1 つの物
        self._n_ha = 0
        self._byte = 0
        self._P = {}          # type: Dict[str, tuple]
        self._meta_jk = {}    # type: Dict[str, Dict[str, Any]]
        self.kazu_wo_modosu()

    # ---- 数え ----
    def kazu_wo_modosu(self) -> None:
        self.n_moshi = [0] * self.K     # 模擬した区間の数（区間ごと）
        self.n_habuki = [0] * self.K    # 使い回しで省けた区間の数（区間ごと）
        self.t_moshi = 0.0              # 模擬（約束の run_section）にかかった時間（秒）
        self.n_wasure = 0               # 上限を超えて、覚えを全部忘れた回数
        self.n_kari_hoka = 0            # 組 5 でない型の仮置き（仮の値を当てない）の回数（評価した区間の合計）
        self.n_shiranai = 0             # 型の表に無い型の回数（人の時間を足していない。0 でなければ、表を直す）
        self.n_tashikame = 0            # 使い回しを、模擬し直して確かめた回数

    def kazu(self) -> Dict[str, Any]:
        return {"模擬した区間": list(self.n_moshi), "省けた区間": list(self.n_habuki), "模擬の秒": self.t_moshi,
                "覚えている結果": self._n_ha, "覚えの大きさの見積もり": self._byte, "忘れた回数": self.n_wasure,
                "組5でない仮置きの回数": self.n_kari_hoka, "表に無い型の回数": self.n_shiranai,
                "確かめた回数": self.n_tashikame}

    def wasureru(self) -> None:
        """覚えた区間の結果を、全部忘れる（乱数の組を替えるときなどに）。"""
        self._eda = {}
        self._n_ha = 0
        self._byte = 0

    def jk_no_shirushi(self, jk: Optional[_jk.Jikkosha] = None) -> Dict[str, Any]:
        """結果に書く、実行者モデルと仮の値の印（値そのものは入れない）。"""
        jk = jk or self.jk
        fp, _ = self._jk_no(jk)
        out = {"探索の版": HAN, "モデル": self._na, "約束": self.A.API_VERSION, "実行者モデル": fp[:16],
               "作り物の値": jk.tsukurimono, "人の時間を足した": jk.ningen, "値の位置": dict(jk.ichi)}
        out.update(self._meta_jk[fp])
        return out

    # ---- 仮の値 ----
    def _jk_no(self, jk: _jk.Jikkosha) -> Tuple[str, tuple]:
        fp = jk.shimon()
        P = self._P.get(fp)
        if P is None:
            if jk.tokucho_no_kagi() != self._fkey:
                raise ValueError("特徴の取り出し方が違う実行者モデルは、別の評価器で使う")
            kari = jk.kari_no_atai(self.model, self.A)
            P = self._P[fp] = kari["P"]
            self._meta_jk[fp] = {"仮の値の元の定数の数": kari["定数の数"], "仮の値が作れない": kari["無い"],
                                 "仮の値の決め方": kari["決め方"], "仮の値の位置": kari["位置"]}
        return fp, P

    # ---- 区間 1 つ（使い回しつき） ----
    def _erabu(self, n: int, tag: str, hyo: Hyo, seed: int, run: int, k: int, skey: bytes) -> bool:
        """およそ n 回に 1 回、真。種・走り・区間・入口の状態の鍵・表の指紋だけで決まる（評価の数えには依らない）。

        表の指紋を入れるのは、同じ入口を、別の表が使い回すたびに、別々に選ぶため（入口だけで選ぶと、選ばれなかった
        入口は、何度使い回しても確かめられず、一部の入口でだけ約束を破るモデルを見つけにくい）。
        """
        return (ransu.bits64(tag, seed, run, k) + int.from_bytes(skey[:6], "big") + hyo.shimon_no_kazu()) % n == 0

    def _moshi(self, hyo: Hyo, seed: int, run: int, k: int, sbytes: bytes, skey: bytes) -> tuple:
        A = self.A
        chk = self._kensa > 0 and self._erabu(self._kensa, "kensa", hyo, seed, run, k, skey)
        # 区間 0 には、モデルの初めの状態をそのまま渡す（約束の run_through と同じ）。ほかの区間には、保存した形から読み戻す
        state = self.model.initial_state() if k == 0 else A.load_state(sbytes)
        t0 = time.perf_counter()
        out = A.run_section(self.model, k, state, hyo.policy, seed, run, False, chk)
        self.t_moshi += time.perf_counter() - t0
        ex = out.exit_state
        if ex is None:
            owari, eb, ekey = (ZENMETSU if out.aborted else MIKAN), None, None
        else:
            eb = A.dump_state(ex)
            owari, ekey = OETA, hashlib.sha256(eb).digest()[:16]
        seen = set()
        dk = []
        hitotsu = self._kagi        # 同じ鍵の文字列を、1 つの物にまとめる（覚えの大きさを抑える）
        for d in out.decisions:
            key = d[0]
            if key not in seen:
                seen.add(key)
                dk.append(hitotsu.setdefault(key, key))
        return (self.jk.tokucho(out, hyo), eb, ekey, owari, out.n_wipes, len(out.unreached), tuple(dk))

    def _oboeru(self, bk: tuple, ha: tuple, hyo: Hyo) -> None:
        """区間の結果を、入口の木に足す。覚えの大きさの見積もりは、葉の分と、新しく作った節の分を足す。"""
        dk = ha[L_KAGI]
        eda = self._eda
        node = eda.get(bk)
        size = _HA_NO_OMOSA + 8 * len(dk) + (len(ha[L_DEGUCHI]) if ha[L_DEGUCHI] is not None else 0)
        if not dk:
            if node is None:
                eda[bk] = ha
                self._n_ha += 1
                self._byte += size + _IRIGUCHI_NO_OMOSA
            elif type(node) is list:
                raise Fuseigo("H01")
            return
        if node is None:
            node = eda[bk] = [dk[0], {}]
            size += _FUSHI_NO_OMOSA + _IRIGUCHI_NO_OMOSA
        last = len(dk) - 1
        for j, key in enumerate(dk):
            if type(node) is not list or node[0] != key:
                raise Fuseigo("H01")
            sig = hyo.info(key)[0]
            if j == last:
                old = node[1].get(sig)
                if old is None:
                    self._n_ha += 1
                    self._byte += size + _GYO_NO_OMOSA * len(sig)
                elif type(old) is list:
                    raise Fuseigo("H01")
                node[1][sig] = ha
            else:
                nxt = node[1].get(sig)
                if nxt is None:
                    nxt = node[1][sig] = [dk[j + 1], {}]
                    size += _FUSHI_NO_OMOSA + _GYO_NO_OMOSA * len(sig)
                elif type(nxt) is not list:
                    # ふつうは着かない（ここに葉があれば、_kukan のたどりが、先に、その葉を使い回している）。守りとして残す
                    raise Fuseigo("H01")
                node = nxt

    def _kukan(self, hyo: Hyo, seed: int, run: int, k: int, sbytes: bytes, skey: bytes) -> tuple:
        if not self._tsukau:
            self.n_moshi[k] += 1
            return self._moshi(hyo, seed, run, k, sbytes, skey)
        bk = (seed, run, k, skey)
        node = self._eda.get(bk)
        info = hyo.info
        while type(node) is list:
            node = node[1].get(info(node[0])[0])
        if node is not None:
            self.n_habuki[k] += 1
            if self._tashikame and self._erabu(self._tashikame, "tashikame", hyo, seed, run, k, skey):
                self.n_tashikame += 1
                again = self._moshi(hyo, seed, run, k, sbytes, skey)
                if again != node:
                    raise Fuseigo("H02")
            return node
        self.n_moshi[k] += 1
        ha = self._moshi(hyo, seed, run, k, sbytes, skey)
        if self._n_ha >= self._max_ha or self._byte >= self._max_byte:
            self.wasureru()
            self.n_wasure += 1
        self._oboeru(bk, ha, hyo)
        return ha

    # ---- 評価 ----
    def hyoka(self, hyo: Hyo, seed: int, runs: Iterable[int], kuwashiku: bool = False,
              jk: Optional[_jk.Jikkosha] = None) -> Kekka:
        """作戦の表 hyo を、種 seed の、走りの番号 runs で通して評価する（結果は、渡した走りの順。番号は重ねない）。"""
        return self.hyoka_fukusu(hyo, seed, runs, [jk or self.jk], kuwashiku)[0]

    def hyoka_fukusu(self, hyo: Hyo, seed: int, runs: Iterable[int], jks: List[_jk.Jikkosha],
                     kuwashiku: bool = False) -> List[Kekka]:
        """同じ表・同じ走りを、いくつかの実行者モデルで評価する（区間の模擬は 1 回だけ。結果は、jks の順）。

        操作の時間の値の位置を替えて評価し直す（幅の確かめ）ときに、模擬し直さずに済ませるため。
        特徴の取り出し方（押すと縮む・足した型）が違う実行者モデルは、渡せない（別の評価器で）。
        """
        if yakusoku.moderu_no_na(self.model) != self._na:
            raise Fuseigo("H03")
        runs = list(runs)
        if len(set(runs)) != len(runs):
            raise ValueError("走りの番号が重なっている")
        if not jks:
            raise ValueError("実行者モデルが 0 個")
        K = self.K
        Ps, ress, jikans = [], [], []
        for jk in jks:
            _, P = self._jk_no(jk)
            meta = self.jk_no_shirushi(jk)
            meta["表"] = hyo.shimon()
            Ps.append(P)
            ress.append(Kekka(seed, K, meta, kuwashiku))
            jikans.append(jk.jikan)
        J = len(jks)
        for run in runs:
            sbytes, skey = self._b0, self._k0
            T = [0.0] * J
            G = 0.0
            zen = todo = susumi = kari = hoka = 0
            owari = OETA
            secs = [[] for _ in range(J)] if kuwashiku else None
            for k in range(K):
                ha = self._kukan(hyo, seed, run, k, sbytes, skey)
                f = ha[L_TOKUCHO]
                for j in range(J):
                    t = jikans[j](f, Ps[j])
                    T[j] += t
                    if secs is not None:
                        secs[j].append(t)
                G += f[_jk.F_G]
                zen += ha[L_ZENMETSU]
                todo += ha[L_TODOKAZU]
                for _, n_kari in f[_jk.F_KARI5]:
                    kari += n_kari
                if f[_jk.F_KARI_HOKA] or f[_jk.F_SHIRANAI]:
                    hoka += f[_jk.F_KARI_HOKA]
                    self.n_kari_hoka += f[_jk.F_KARI_HOKA]
                    self.n_shiranai += f[_jk.F_SHIRANAI]
                if ha[L_OWARI] != OETA:
                    owari = ha[L_OWARI]
                    break
                susumi += 1
                sbytes, skey = ha[L_DEGUCHI], ha[L_DEGUCHI_KAGI]
            for j in range(J):
                ress[j].tasu((run, T[j], susumi, owari, zen, G, todo, kari, hoka, None if secs is None else secs[j]))
        return ress

    def toota_kagi(self, hyo: Hyo, seed: int, run: int) -> List[Tuple[int, str]]:
        """その作戦・その走りで、問われた鍵を、初めて問われた順に（区間, 鍵）で返す（探索が、変える所を選ぶのに使う）。"""
        out = []
        sbytes, skey = self._b0, self._k0
        seen = set()
        for k in range(self.K):
            ha = self._kukan(hyo, seed, run, k, sbytes, skey)
            for key in ha[L_KAGI]:
                if key not in seen:
                    seen.add(key)
                    out.append((k, key))
            if ha[L_OWARI] != OETA:
                break
            sbytes, skey = ha[L_DEGUCHI], ha[L_DEGUCHI_KAGI]
        return out


# ---- まとめと、比べ ---------------------------------------------------------------------------
def kekka_no_shimon(results: Iterable[Kekka], st: Optional[Settei] = None) -> str:
    """結果の並びの指紋（走りごとの値。st を渡すと、まとめの数も入れる）。値を出さずに、版・計算機・プロセスを
    またいで同じ結果かを比べるのに使う。"""
    results = list(results)
    body = [r.gyo() for r in results]     # type: Any
    if st is not None:
        body = [body, [matome(r, st) for r in results]]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode("ascii")).hexdigest()


def _n_osoi(st: Settei, n: int) -> int:
    """「遅い回」に入れる本数（割合 × 本数を、いちばん近い整数に。1 本以上）。"""
    return max(1, min(n, int(st.osoi * n + 0.5)))


def matome(res: Kekka, st: Settei) -> Dict[str, Any]:
    """走りの並びを、数にまとめる（途中で終えた回を、除かない）。"""
    n = len(res.T)
    if n == 0:
        raise ValueError("走りが 0 本")
    pen = res.batsu_tsuki(st)
    s = sorted(pen)
    done = [res.T[i] for i in range(n) if res.owari[i] == OETA]
    n_osoi = _n_osoi(st, n)
    return {
        "本数": n,
        "終えた本数": len(done),
        "途中で終えた割合": (n - len(done)) / n,
        "全滅が上限に達した本数": sum(1 for x in res.owari if x == ZENMETSU),
        "計算を終えなかった本数": sum(1 for x in res.owari if x == MIKAN),
        "平均（罰つき）": ransu.heikin(pen),
        "標準誤差": math.sqrt(ransu.bunsan(pen) / n) if n > 1 else float("nan"),
        "中央（罰つき）": ransu.bun_i(s, 0.5),
        "下の1割": ransu.bun_i(s, 0.1),
        "上の1割": ransu.bun_i(s, 0.9),
        "遅い回の平均": ransu.heikin(s[n - n_osoi:]),
        "平均（終えた回だけ）": ransu.heikin(done) if done else None,
        "全滅の回数の平均": sum(res.zenmetsu) / n,
        "全滅のあった割合": sum(1 for x in res.zenmetsu if x > 0) / n,
        "進んだ区間の平均": sum(res.susumi) / n,
        "ゲーム側の時間の平均": ransu.heikin(res.G),
        "届かなかった印の平均": sum(res.todokazu) / n,
        "仮の値を当てた回数の平均": sum(res.kari) / n,
        # その 1 の 4-4-3 の「不明」の 2 つの回数（軽 10。版 0.5）: 組 5 に仮の値を当てた回数と、組 5 でない仮置きを
        # 0 秒のまま数えた回数（どちらも、走りの合計）
        # 版 0.6（X34 の Z28）: ゲームの側だけの型に値の分かる物が 1 つも無く、真ん中の値が作れなかったとき
        # （実行者モデルの印「仮の値が作れない」）は、仮の値を当てていない（0 秒のまま）ので、別の欄に数える
        "仮の値を当てた回数": 0 if res.meta.get("仮の値が作れない") else sum(res.kari),
        "当てる値が作れなかった回数": sum(res.kari) if res.meta.get("仮の値が作れない") else 0,
        "0秒のまま数えた回数": sum(res.hoka),
    }


def mokuteki(res: Kekka, st: Settei, nani: str = "平均") -> float:
    """目的の値（小さいほど良い）。nani は「平均」（罰つきの時間の平均）か「遅い回」（遅い側の平均）。"""
    pen = res.batsu_tsuki(st)
    if nani == "平均":
        return ransu.heikin(pen)
    if nani == "遅い回":
        s = sorted(pen)
        return ransu.heikin(s[len(s) - _n_osoi(st, len(s)):])
    raise ValueError("目的は 平均 か 遅い回")


def _kumi_ka(a: Kekka, b: Kekka) -> None:
    if a.seed != b.seed or a.runs != b.runs:
        raise ValueError("同じ乱数の組（同じ種、同じ走りの並び）で評価した結果どうしを比べる")


def sa(a: Kekka, b: Kekka, st: Settei) -> Dict[str, Any]:
    """同じ乱数の組で評価した 2 つの作戦の、罰つきの時間の差（a − b）を、走りごとに組にして見る。"""
    _kumi_ka(a, b)
    pa, pb = a.batsu_tsuki(st), b.batsu_tsuki(st)
    d = [pa[i] - pb[i] for i in range(len(pa))]
    n = len(d)
    zero = sum(1 for x in d if x == 0.0)
    return {
        "本数": n,
        "差の平均": ransu.heikin(d),
        "標準誤差": math.sqrt(ransu.bunsan(d) / n) if n > 1 else float("nan"),
        "差がちょうど0の本数": zero,
        "すべて0": zero == n,
        "aが短い本数": sum(1 for x in d if x < 0.0),
        "bが短い本数": sum(1 for x in d if x > 0.0),
    }


def sa_bootstrap(a: Kekka, b: Kekka, st: Settei, nani: str = "平均", n_boot: int = 200, tane: int = 0) -> Dict[str, Any]:
    """目的の値の差（a − b）の標準誤差を、走りを組にした bootstrap で出す（遅い回の平均のような、平均でない目的に）。"""
    _kumi_ka(a, b)
    if nani not in ("平均", "遅い回"):
        raise ValueError("目的は 平均 か 遅い回")
    pa, pb = a.batsu_tsuki(st), b.batsu_tsuki(st)
    n = len(pa)

    def val(xs: List[float]) -> float:
        if nani == "平均":
            return ransu.heikin(xs)
        s = sorted(xs)
        return ransu.heikin(s[n - _n_osoi(st, n):])

    d0 = val(pa) - val(pb)
    ds = []
    for r in range(n_boot):
        idx = [ransu.miman(n, "boot", tane, r, i) for i in range(n)]
        ds.append(val([pa[i] for i in idx]) - val([pb[i] for i in idx]))
    return {"差": d0, "標準誤差": math.sqrt(ransu.bunsan(ds)) if n_boot > 1 else float("nan"), "回数": n_boot}
