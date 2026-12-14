# -*- coding: utf-8 -*-
"""決まった評価を回して、結果の指紋を出す（Python の版・計算機・プロセスをまたいで、同じ結果かを比べるため）。

何のためか: この PC（Python 3.12）と、計算ノード（Python 3.9・別の OS）で、評価の結果が 1 ビットまで同じかを、
値を出さずに確かめる。出すのは、指紋（SHA-256）だけ。モデルも値も作り物（約束のフォルダの作り物の例と、
tsukurimono/ の作り物）。指紋には、走りごとの値と、まとめの数（平均・標準誤差・分位）が入っている。
"""
import hashlib
import io
import json
import os
from typing import Dict

from . import HAN, hyoka, jikkosha, ransu, yakusoku
from .hyo import Hyo

SEED = 20261202
ST = hyoka.Settei(1800.0, 900.0)       # 作り物の罰の数（試験と、指紋のためだけ）
TOY = "api.example_toy:ToyModel"
# 作り物の小さなモデル（tsukurimono/chiisai.py）の表。名前は、どれも作り物
CH_ROWS = (
    (),
    (("鍛える/草1", "いつも", None, "レベル", 7), ("店/店A/薬B", "所持金が以上", 100, "数", 2),
     ("戦闘の手/野生/*", "自分のHPが黄以下", None, "道具:薬B", 0), ("拾う/箱R", "いつも", None, "拾う", 0)),
    (("戦闘の手/野生/ゼータ/個体1", "いつも", None, "技:まつ", 0),),
    (("道/分かれ目1", "いつも", None, "右", 0), ("戦闘の手/野生/ゼータ/個体1", "道具を持っている", "Q", "道具:Q", 0),
     ("回復/宿1", "先頭のレベルが未満", 9, "寄る", 0)),
)


def jk_no_basho() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "jikkosha_tsukurimono.json")


def yakusoku_no_shimon() -> Dict[str, str]:
    """読み込んだ約束のファイルと、作り物の例のファイルの指紋（指紋を取った時の約束と、同じかを比べる）。

    改行の形（CRLF・LF）に依らない指紋にする（計算機の間でファイルを送る道で、改行だけが変わっても、同じ指紋になるように）。
    """
    root = yakusoku.basho()
    out = {}
    for name, fn in (("約束", "section_model_api.py"), ("作り物の例", "example_toy.py")):
        out[name] = yakusoku.file_no_shimon(os.path.join(root, "api", fn))
    return out


def keisan(mijikai: bool = False) -> Dict[str, str]:
    """決まった評価を回して、名前 → 指紋 を返す（mijikai が真なら、短い 1 つだけ）。"""
    A = yakusoku.yomu()
    from api import example_toy as T
    with io.open(jk_no_basho(), encoding="utf-8") as f:
        jk = jikkosha.Jikkosha(json.load(f))
    tables = ((), T.THROUGH_ROWS, T.VARIANT_ROWS)
    fp = hyoka.kekka_no_shimon
    out = {}
    toy = yakusoku.moderu(TOY)
    ev = hyoka.Hyoka(toy, jk)
    out["toy_mijikai"] = fp([ev.hyoka(Hyo(r, A), SEED, range(8), True) for r in tables], ST)
    if mijikai:
        return out
    ev = hyoka.Hyoka(toy, jk)
    out["toy"] = fp([ev.hyoka(Hyo(r, A), SEED, range(200), True) for r in tables], ST)
    out["toy_game"] = fp([ev.hyoka(Hyo(r, A), SEED, range(200), True, jk.kaeta(ningen=False)) for r in tables], ST)
    out["toy_ichi"] = fp([r for t in tables for r in ev.hyoka_fukusu(
        Hyo(t, A), SEED, range(60), [jk.kaeta(ichi="下"), jk.kaeta(ichi="上"), jk.kaeta(ichi={"見る_b": "上"})], True)],
        ST)
    sh = hyoka.Hyoka(yakusoku.moderu("tansaku.tsukurimono.shukai:ShukaiModel"), jk)
    out["shukai"] = fp([sh.hyoka(Hyo(r, A), SEED, range(60), True) for r in tables], ST)
    ka = hyoka.Hyoka(yakusoku.moderu("tansaku.tsukurimono.shukai:KariToyModel"), jk)
    out["kari"] = fp([ka.hyoka(Hyo(r, A), SEED, range(60), True) for r in tables], ST)
    out["kari_kata_goto"] = fp([ka.hyoka(Hyo(r, A), SEED, range(60), True,
                                         jk.kaeta(仮の値={"決め方": "型ごと", "位置": "上"})) for r in tables], ST)
    ch = hyoka.Hyoka(yakusoku.moderu("tansaku.tsukurimono.chiisai:ChiisaiModel"), jk)
    res = [ch.hyoka(Hyo(r, A), SEED, range(80), True) for r in CH_ROWS]
    out["chiisai"] = fp(res, ST)
    out["chiisai_osoi_kai"] = hashlib.sha256(json.dumps(
        [[hyoka.mokuteki(r, ST, "遅い回"), hyoka.sa_bootstrap(r, res[0], ST, "遅い回", 50, 7)] for r in res],
        sort_keys=True).encode("ascii")).hexdigest()
    # 探索の島 1 つ（小さな決めで、通して回す）の状態の指紋（不老で、探索の結果も、この PC と同じかを見るため）
    from . import heiretsu, henkou, tansaku
    st = tansaku.TansakuSettei({"段の本数": [8, 32], "残す数": [6], "確かめの本数": 32, "でたらめの数": 6, "巡の上限": 10,
                                "仕上げの巡の上限": 2, "曲線の本数": 32, "罰の本数": 32})
    with heiretsu.Narabi(TOY, jk._data, 0) as nb:
        batsu = tansaku.batsu_wo_kimeru(nb, T.THROUGH_ROWS, st["罰の本数"], st["罰の余裕"])
        cat = toy.catalog()
        sh = tansaku.Shima(nb, toy, 11, st, henkou.GyoSettei(), batsu, T.THROUGH_ROWS, cat[1], cat[0])
        sh.mawasu()
    out["shima"] = hashlib.sha256(json.dumps(sh.jotai, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    nums = [ransu.seiki("s", i) for i in range(2000)] + [ransu.det_exp(i * 0.01 - 10) for i in range(2000)]
    out["ransu"] = hashlib.sha256(json.dumps(nums).encode("ascii")).hexdigest()
    return out


def mae_oki() -> Dict[str, str]:
    """指紋に添える、版の名前（値は入らない）。"""
    return {"探索の版": HAN, "約束の版": yakusoku.yomu().API_VERSION}
