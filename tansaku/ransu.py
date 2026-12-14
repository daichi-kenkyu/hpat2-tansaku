# -*- coding: utf-8 -*-
"""実行者の側の乱数と、どの計算機でも同じ値になる計算。

何のためか:
- 作戦を比べるとき、人の側のばらつき（回ごとの調子、区間ごとのばらつき）を、候補の間で共通にする。そのために、
  乱数を「種と名前から決まる数」にする（生成器の状態を持たない。呼ぶ順に依らない。プロセスに依らない）。
- この PC（Python 3.12）と、計算ノード（Python 3.9）で、結果を 1 ビットまで同じにする。そのために、
  exp・log を、足す・引く・掛ける・割る・平方根だけで作る（この 5 つは、どの計算機でも同じ値に丸まる。
  math.exp・math.log は、計算機の数学の部品に依って、最後の 1 ビットが違うことがある）。
- 組み込みの sum() は、Python 3.12 から小数の足し方が変わった。小数の和には、fsum（正しく丸めた和）か、
  順を決めた足し算を使う（このファイルの wa）。

ゲームのモデルの側の乱数は、約束のファイルの Streams だけが作る。このファイルの乱数は、実行者の側と、
探索の側（候補の作り方、bootstrap）だけに使う。名前の空間（person）を分けてあるので、2 つは重ならない。
部品 kukan の rng.py は numpy に依るので、ここでは使わない（考え方 ＝ 種と鍵から決まる流れ、は同じ）。
"""
import hashlib
import math
from typing import Iterable, List, Sequence

_PERSON = b"tansaku-ransu-01"     # 名前の空間（約束の Streams は b"sectionmodel060"）
_TWO52 = 4503599627370496.0       # 2 の 52 乗

# ---- どの計算機でも同じ値になる exp・log -------------------------------------------------------
_LN2_HI = 6.93147180369123816490e-01    # ln 2 の上の桁（下の 32 ビットが 0。整数を掛けても丸めが出ない）
_LN2_LO = 1.90821492927058770002e-10    # ln 2 の残り
_INV_LN2 = 1.44269504088896338700e+00
_SQRT_HALF = 0.70710678118654752440
_ODD_INV = tuple(1.0 / n for n in range(27, 1, -2))   # 1/27, 1/25, …, 1/3


def det_exp(x: float) -> float:
    """e の x 乗。足す・引く・掛ける・割るだけで計算する（どの計算機でも同じ値）。"""
    if x != x:
        return x
    if x > 709.0:
        raise OverflowError("det_exp: 大きすぎる")
    if x < -745.0:
        return 0.0
    k = math.floor(x * _INV_LN2 + 0.5)
    r = (x - k * _LN2_HI) - k * _LN2_LO          # |r| は 0.35 より小さい
    p = 1.0
    for n in (13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1):
        p = 1.0 + p * r / n
    return math.ldexp(p, k)


def det_log(x: float) -> float:
    """x の自然対数（x は正）。足す・引く・掛ける・割るだけで計算する。"""
    if not x > 0.0:
        raise ValueError("det_log: 正の数だけ")
    if x == float("inf"):
        return x
    m, e = math.frexp(x)                          # x = m × 2^e、0.5 ≤ m < 1（正確）
    if m < _SQRT_HALF:
        m *= 2.0
        e -= 1
    s = (m - 1.0) / (m + 1.0)
    z = s * s
    p = 0.0
    for c in _ODD_INV:
        p = (p + c) * z
    return e * _LN2_HI + (e * _LN2_LO + 2.0 * (s + s * p))


def det_pow(x: float, y: float) -> float:
    """x の y 乗（x は正）。"""
    if y == 0.0 or x == 1.0:
        return 1.0
    return det_exp(y * det_log(x))


# ---- 標準正規の分位（一様な数 → 正規の数。Acklam の有理式。相対の誤差は 1e-9 ほど） ----------------
_A = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
_B = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01)
_C = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
_D = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00)
_P_LOW = 0.02425


def inv_norm(p: float) -> float:
    """標準正規分布の分位（0 < p < 1）。"""
    if not 0.0 < p < 1.0:
        raise ValueError("inv_norm: 0 と 1 の間だけ")
    if p < _P_LOW:
        q = math.sqrt(-2.0 * det_log(p))
        return (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
               ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    if p <= 1.0 - _P_LOW:
        q = p - 0.5
        r = q * q
        return (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q / \
               (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0)
    q = math.sqrt(-2.0 * det_log(1.0 - p))
    return -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
           ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)


# ---- 種と名前から決まる数 ----------------------------------------------------------------------
def bits64(tag: str, *nums: int) -> int:
    """（用途の名前, 整数の並び）から決まる 64 ビットの数。プロセスにも、呼ぶ順にも依らない。"""
    data = tag.encode("utf-8") + b"|" + b"/".join(b"%d" % n for n in nums)
    return int.from_bytes(hashlib.blake2b(data, digest_size=8, person=_PERSON).digest(), "big")


def ichiyo(tag: str, *nums: int) -> float:
    """0 より大きく 1 より小さい一様な数（0 と 1 には、ならない）。"""
    return ((bits64(tag, *nums) >> 12) + 0.5) / _TWO52


def seiki(tag: str, *nums: int) -> float:
    """標準正規の数。"""
    return inv_norm(ichiyo(tag, *nums))


def bairitsu(sd: float, tag: str, *nums: int) -> float:
    """中央が 1 の対数正規の倍率（対数の広がり sd）。sd が 0 なら、ちょうど 1。"""
    if sd == 0.0:
        return 1.0
    return det_exp(sd * seiki(tag, *nums))


def miman(n: int, tag: str, *nums: int) -> int:
    """0 以上 n 未満の整数（n は 1 以上）。"""
    return (bits64(tag, *nums) * n) >> 64


def tane(master: int, tag: str, *nums: int) -> int:
    """元の種と、用途の名前から、別の種を作る（0 以上 2^62 未満）。乱数の組を、用途ごとに分けるのに使う。"""
    return bits64("tane:" + tag, master, *nums) >> 2


# ---- 小数の和・平均・分位（版と計算機に依らない） ------------------------------------------------
def wa(xs: Iterable[float]) -> float:
    """小数の和（正しく丸めた和。足す順に依らない）。組み込みの sum() は使わない（版で結果が変わる）。"""
    return math.fsum(xs)


def heikin(xs: Sequence[float]) -> float:
    if not xs:
        raise ValueError("heikin: 空")
    return math.fsum(xs) / len(xs)


def bunsan(xs: Sequence[float]) -> float:
    """不偏の分散（2 個以上）。"""
    n = len(xs)
    if n < 2:
        raise ValueError("bunsan: 2 個以上")
    m = math.fsum(xs) / n
    return math.fsum((x - m) * (x - m) for x in xs) / (n - 1)


def bun_i(sorted_xs: Sequence[float], q: float) -> float:
    """分位（昇順に並べた列から。順位の間は、まっすぐに補う）。"""
    n = len(sorted_xs)
    if n == 0:
        raise ValueError("bun_i: 空")
    if not 0.0 <= q <= 1.0:
        raise ValueError("bun_i: 0 から 1")
    h = (n - 1) * q
    lo = int(math.floor(h))
    hi = min(lo + 1, n - 1)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (h - lo)


def narabi(n: int, tag: str, *nums: int) -> List[int]:
    """0..n-1 の、決まった並べ替え（Fisher–Yates。種と名前から決まる）。"""
    idx = list(range(n))
    for i in range(n - 1, 0, -1):
        j = miman(i + 1, tag, i, *nums)
        idx[i], idx[j] = idx[j], idx[i]
    return idx
