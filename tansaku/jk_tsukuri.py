# -*- coding: utf-8 -*-
"""人の側の時間の値のファイル（実行者モデル jikkosha-4 の JSON）を作る（決め 14。統括の側の道具）。

何のためか: 探索の前に決めること（その 1）の 2 節の値（統括が置く仮の値。中央・下・上）と、不老の AI の型の表
（export/型の入力.csv の、受け渡しの検査を通った写し）から、評価に渡す JSON を、人の手を通さずに作る。
型の表の中身は、統括も、この道具を作った役も、読まない（この道具が写す。出すのは、列の名前・行の数・件数だけ）。

写し方（ここ 1 か所。封じる物の一部。統括の案ではなく、この道具を作った役が置いた決まり。記録 28 節で、統括に確かめる）:
- 値（その 1 の 2 節 → jikkosha-4 の名前）: 2-1 → 入力／2-2 → 文字の箱／2-3 → 文字の応答／2-4 → ターンの考える分／
  2-5 → 移動の上乗せ／2-6 → 見る_a／2-7 → 見る_a0／2-8 → 見る_b／2-9 → 確かめの入力の数（数 1 つ）。
  歩数の係数（walk_step・run_step・other_step）は、2-10 のとおり、下・中央・上とも 1.0。
- 「押すと縮む」（文字の型〔text・battle_text と、文字の組に入れた足した型〕ごと）: 型の表の「押すと縮む」が
  縮む → true、縮まない → false、分からない → wakaranai の値（既定 false ＝ 縮まないと数える）。
- 足した型（other:<名前>）の入れ先（組）:
  (1) other:pre_<名前> は、<名前> の型（約束の語彙か、足した型）と同じ組（BUILD_SPEC §4.6.3 の「前の分」の決まり）。
  (2) ほかは、型の表の列から: 押すと縮む が「縮む」→ 文字／入力 が「要る」→ 入力／ほか（要らない・混ざる・分からない）→
      ゲームだけ（人の上乗せを足さない側。件数を出す）。移動とターンには、写さない（型の表に、それを決める列が無いため）。
- 仮の値: 決め方「組5の中央」、位置「中央」（その 1 の 4-4-1）。
"""
import csv
import io
import json
from typing import Any, Dict, List, Tuple

from . import jikkosha

RETSU = ("型", "入力", "押すと縮む", "根拠")
ATAI_NO_NA = {"2-1": "入力", "2-2": "文字の箱", "2-3": "文字の応答", "2-4": "ターンの考える分", "2-5": "移動の上乗せ",
              "2-6": "見る_a", "2-7": "見る_a0", "2-8": "見る_b"}
KAKUNIN = "2-9"
HOSU_NO_KEISU = ("歩数の係数:walk_step", "歩数の係数:run_step", "歩数の係数:other_step")
KUMI_NO_NA = {1: "移動", 2: "文字", 3: "入力", 4: "ターン", 5: "ゲームだけ"}


def kata_wo_yomu(path: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """型の表（CSV）を読む（「#」で始まる行と、空の行は飛ばす。先頭の BOM も飛ばす）。返り: （列の名前, 行）。"""
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip() and not ln.startswith("#")]
    rd = csv.reader(lines)
    head = next(rd)
    rows = [dict(zip(head, r)) for r in rd]
    return head, rows


def miru(path: str) -> Dict[str, Any]:
    """確かめの形: 列の名前と、行の数だけ（中身は出さない）。"""
    head, rows = kata_wo_yomu(path)
    return {"列の名前": head, "行の数": len(rows)}


def _kumi(typ: str, by: Dict[str, Dict[str, str]], seen: Tuple[str, ...] = ()) -> str:
    if typ in jikkosha.KATA_NO_KUMI:
        return KUMI_NO_NA[jikkosha.KATA_NO_KUMI[typ]]
    if typ in seen:
        raise ValueError("足した型の「前の分」が、輪になっている")
    if typ.startswith(jikkosha.EXTRA + "pre_"):
        base = typ[len(jikkosha.EXTRA + "pre_"):]
        if base not in jikkosha.KATA_NO_KUMI:
            base = jikkosha.EXTRA + base
        if base in jikkosha.KATA_NO_KUMI or base in by:
            return _kumi(base, by, seen + (typ,))
    r = by[typ]
    if r["押すと縮む"] == "縮む":
        return "文字"
    if r["入力"] == "要る":
        return "入力"
    return "ゲームだけ"


def tsukuru(atai: Dict[str, Any], kata_path: str, wakaranai: bool = False, tsukurimono: bool = False,
            setsumei: str = "") -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """返り: （実行者モデルの JSON の中身, 数だけの要約）。atai は、その 1 の 2 節の値
    （{"2-1": {"下", "中央", "上"}, …, "2-8": {…}, "2-9": 数}）。"""
    if set(atai) != set(ATAI_NO_NA) | {KAKUNIN}:
        raise ValueError("値の表の番号が合わない（2-1〜2-9 が要る）")
    head, rows = kata_wo_yomu(kata_path)
    if tuple(head) != RETSU:
        raise ValueError("型の表の列が合わない")
    by = {}   # type: Dict[str, Dict[str, str]]
    for r in rows:
        if r["型"] in by:
            raise ValueError("型の表に、同じ型の行が 2 つある")
        by[r["型"]] = r
    nai = [t for t in jikkosha.KATA_NO_KUMI if t not in by]
    if nai:
        raise ValueError("型の表に、約束の語彙の型の行が無い（%d 個）" % len(nai))
    ne = {}
    for no, na in ATAI_NO_NA.items():
        v = atai[no]
        ne[na] = {"下": v["下"], "中央": v["中央"], "上": v["上"]}
    for na in HOSU_NO_KEISU:
        ne[na] = {"下": 1.0, "中央": 1.0, "上": 1.0}
    tashita = {}
    for t in by:
        if t in jikkosha.KATA_NO_KUMI:
            continue
        if not t.startswith(jikkosha.EXTRA):
            raise ValueError("型の表に、約束の語彙にも足した型の形にも無い型がある")
        tashita[t] = _kumi(t, by)
    moji = list(jikkosha.MOJI) + sorted(t for t, g in tashita.items() if g == "文字")
    chijimu = {}
    n_wakaranai = 0
    for t in moji:
        s = by[t]["押すと縮む"]
        if s == "縮む":
            chijimu[t] = True
        elif s == "縮まない":
            chijimu[t] = False
        elif s == "分からない":
            chijimu[t] = bool(wakaranai)
            n_wakaranai += 1
        else:
            raise ValueError("型の表の「押すと縮む」の語が違う")
    data = {"形の版": jikkosha.KATACHI, "作り物": bool(tsukurimono),
            "説明": setsumei or ("探索の前に決めること（その 1）の 2 節の値（統括が置いた仮の値）と、不老の AI の型の表から、"
                                 "jk_tsukuri.py で写した物。録画から読んだ値・ほかの人の値・文献の値ではない。"),
            "値": ne, "確かめの入力の数": atai[KAKUNIN], "押すと縮む": chijimu, "足した型": tashita,
            "仮の値": {"決め方": "組5の中央", "位置": "中央"}}
    jikkosha.Jikkosha(data)        # 形の検査（通らなければ止まる）
    kumi_kazu = {}
    for g in tashita.values():
        kumi_kazu[g] = kumi_kazu.get(g, 0) + 1
    yoyaku = {"型の表の行の数": len(rows), "足した型の数": len(tashita), "足した型の組ごとの数": kumi_kazu,
              "文字の型の数": len(moji), "縮むとした数": sum(1 for v in chijimu.values() if v),
              "押すと縮むが分からなかった数": n_wakaranai, "分からないの扱い": "縮む" if wakaranai else "縮まない",
              "作り物": bool(tsukurimono)}
    return data, yoyaku


def kaku(path: str, data: Dict[str, Any]) -> None:
    with io.open(path, "x", encoding="utf-8") as f:     # 上書きしない（研究の決まり §1.2・§4）
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
