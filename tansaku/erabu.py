# -*- coding: utf-8 -*-
"""島の結果を集めて、最後に 1 つを選ぶ（段 3）。

何のためか: 島ごとの最良は、選ぶのに使った乱数の組の上では、良く見え過ぎる。だから、探索にも選ぶのにも使っていない
乱数の組（「最後の選び」の組）で、多い本数を模擬し直して、1 つを選ぶ（設計の案 8-4、チャートの回の計画 3-1-3）。

決まり（いまの値は仮の値。封じる物の一部）:
- 候補 ＝ 島ごとの採った表（同じ表は 1 つにまとめ、どの島から来たかを残す）。既定の作戦（行の無い表。B0）も並べて評価する
  （選ぶ候補にも入れる。探索は既定も含めた中から選ぶので）。版 0.5 から、呼ぶ側（入口）が、島の後に、通しを
  終えられる表（T0）も候補に入れる（決め 6）。並びは、島（種の小さい順）→ T0 → B0。同じ値なら、並びの先の物（軽 4）。
- 目的は、罰つきの平均（統括の決め 3-1）。途中で終えた割合の上限（仮の値 1%）は、ここでだけ当てる（統括の決め 3-2）。
  上限を超えた候補は選ばない。
- 遅い回の平均は、並べて出す（選びには使わない）。
- 島が同じ作戦に集まった割合（測り 3-5 の材料）: 選んだ表と同じ表の島の割合と、差が偶然の幅（2 × 標準誤差）に入る島の割合。
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import HAN, hyoka as _hy
from .hyo import Hyo


def _shima_ka(name: str) -> bool:
    """候補の出所の名前が、島か（T0〔通しを終えられる表〕と B0〔既定の作戦〕は、島でない）。"""
    return name not in ("B0", "T0")


def erabu_ichi(res: Sequence[Any], idxs: Sequence[int], batsu: _hy.Settei, mikan_max: float, mokuteki: str,
               koeta: str) -> Tuple[Optional[int], bool]:
    """最後の選びの決まり（ここ 1 か所）: idxs の並びの候補（res の番号）から 1 つを選ぶ。返り: （選んだ番号か None,
    上限を超えた中から選んだか）。
    - 途中で終えた割合が mikan_max 以下の物のうち、目的の値がいちばん小さい物。同じ値なら、idxs の並びの先の物（軽 4）。
    - どれも超えたとき: koeta が saisho なら、割合がいちばん小さい物（同じなら目的の値の小さい物、それも同じなら並びの先）。
      erabanai なら選ばない。"""
    best = None   # type: Optional[int]
    bv = None
    for i in idxs:
        r = res[i]
        if r is None:
            continue
        ok = _hy.matome(r, batsu)["途中で終えた割合"] <= mikan_max
        val = _hy.mokuteki(r, batsu, mokuteki)
        if ok and (best is None or val < bv):
            best, bv = i, val
    if best is None and koeta == "saisho":
        ok_i = [(p, i) for p, i in enumerate(idxs) if res[i] is not None]
        if ok_i:
            best = min(ok_i, key=lambda pi: (_hy.matome(res[pi[1]], batsu)["途中で終えた割合"],
                                             _hy.mokuteki(res[pi[1]], batsu, mokuteki), pi[0]))[1]
            return best, True
    return best, False


def saigo_no_erabi(nb: Any, A: Any, kouho: Sequence[Tuple[str, Sequence[tuple]]], master: int, n: int,
                   batsu: _hy.Settei, mikan_max: float = 0.01, mokuteki: str = "平均",
                   machi: Optional[float] = None, koeta: str = "erabanai"
                   ) -> Tuple[Dict[str, Any], Optional[List[tuple]]]:
    """kouho は（出所の名前, 行の並び）の並び。返り: （結果の要約, 選んだ表〔選べなければ None〕）。
    koeta … どの候補も途中で終えた割合の上限を超えたときの扱い: erabanai ＝ 選ばない／saisho ＝ 割合のいちばん小さい物。"""
    if koeta not in ("erabanai", "saisho"):
        raise ValueError("koeta は erabanai か saisho")
    tables = []      # type: List[List[tuple]]
    fps = []         # type: List[str]
    froms = []       # type: List[List[str]]
    for name, rows in list(kouho) + [("B0", ())]:
        fp = Hyo(rows, A).shimon()
        if fp in fps:
            froms[fps.index(fp)].append(name)
        else:
            fps.append(fp)
            tables.append([tuple(r) for r in rows])
            froms.append([name])
    seed = _hy.kumi_no_tane(master, "最後の選び", 0)
    res, bad = nb.hyoka(tables, seed, range(n), False, machi)
    out = {"探索の版": HAN, "本数": n, "目的": mokuteki, "途中で終えた割合の上限": mikan_max, "罰": batsu.kiroku(),
           "候補": [], "エラー": {}}   # type: Dict[str, Any]
    for kind in bad.values():
        out["エラー"][kind] = out["エラー"].get(kind, 0) + 1
    best, koeta_kara = erabu_ichi(res, range(len(res)), batsu, mikan_max, mokuteki, koeta)
    out["上限を超えた中から選んだ"] = koeta_kara
    out["上限を超えたときの扱い"] = koeta
    for i, r in enumerate(res):
        item = {"表の指紋": fps[i], "出所": froms[i], "行の数": len(tables[i]), "評価できた": r is not None}  # type: Dict[str, Any]
        if r is not None:
            m = _hy.matome(r, batsu)
            item.update({"平均（罰つき）": m["平均（罰つき）"], "標準誤差": m["標準誤差"], "遅い回の平均": m["遅い回の平均"],
                         "途中で終えた割合": m["途中で終えた割合"], "全滅のあった割合": m["全滅のあった割合"],
                         "上限を超えた": m["途中で終えた割合"] > mikan_max,
                         # 「不明」の 2 つの回数（軽 10。走りの合計）
                         "仮の値を当てた回数": m["仮の値を当てた回数"], "0秒のまま数えた回数": m["0秒のまま数えた回数"],
                         "当てる値が作れなかった回数": m["当てる値が作れなかった回数"]})
            if best is not None:
                d = _hy.sa(r, res[best], batsu)
                item["選んだ表との差"] = d["差の平均"]
                item["差の標準誤差"] = d["標準誤差"]
        out["候補"].append(item)
    if best is None:
        out["選んだ表の指紋"] = None
        return out, None
    out["選んだ表の指紋"] = fps[best]
    # 探索の前後の差（決め 6）: 選んだ表と、通しを終えられる表（T0）の差（T0 − 選んだ表。走りごとに組にした差）
    t0 = [i for i, f in enumerate(froms) if "T0" in f]
    if t0 and res[t0[0]] is not None:
        d = _hy.sa(res[t0[0]], res[best], batsu)
        out["T0との差"] = {"差の平均": d["差の平均"], "標準誤差": d["標準誤差"], "同じ表": t0[0] == best}
    else:
        out["T0との差"] = None
    shima = [nm for f in froms for nm in f if _shima_ka(nm)]
    same = len([nm for nm in froms[best] if _shima_ka(nm)])
    near = 0
    for i, f in enumerate(froms):
        k = len([nm for nm in f if _shima_ka(nm)])
        it = out["候補"][i]
        if k and it.get("評価できた") and "選んだ表との差" in it:
            se = it["差の標準誤差"]
            if it["選んだ表との差"] == 0.0 or (se == se and abs(it["選んだ表との差"]) <= 2.0 * se):
                near += k
    out["島の数"] = len(shima)
    out["同じ表の島の割合"] = same / len(shima) if shima else None
    out["偶然の幅に入る島の割合"] = near / len(shima) if shima else None
    return out, tables[best]
