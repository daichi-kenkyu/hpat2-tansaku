# -*- coding: utf-8 -*-
"""比べのための切り替え（版 0.7 の下書きで足した。2026-12-10）。

何のためか: 最後の手順書の探索の後に、「選択肢だけを除いて、同じモデル・同じ探索の版・同じ置き数で探し直した作戦」との
差を、シミュレーションで示す（研究の決まり 1 の 7、2.1 の 11、細目 4 節）。そのための口を、ここ 1 か所にする。

切り替えの名前（作戦の形の決め〔--gyo の JSON〕の「切り替え」に、並びで書く）:
  基本の技を前の形に戻す           … モデルの側の切り替え（環境変数）を置く。モデルを読み込む前に置く
  通る時を合わせる避け方を除く     … 決まりに合う選択肢を、探索の候補と、表を読む時の両方から除く
  録画の向きから作った避け方を除く … 同じ形
  最初の手順書と同じ種類だけにする … 変えてよい種類を狭め、ほかの種類の行を出発点の表から消す
名前（不老の AI が出す印の名前・環境変数の名前など）は、an/namae_v2_an_2026-12-10.json の 1 か所に置く。
「<未定>」が残った切り替えを入れると、止まる（試しのときだけ、形の決めの「未定を許す」を真にして通す。記録に残る）。

働き手（別のプロセス）にも同じ決まりを当てるため、選んだ決まりを環境変数 TANSAKU_KIRIKAE_V2 に JSON で置く
（働き手は spawn で立つので、親の環境を受け取る）。何も入れないときは、表の読み方も探索も、版 0.6.3 と同じになる。
"""
import io
import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence

ENV = "TANSAKU_KIRIKAE_V2"
MITEI = "<未定>"
NAMAE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "an", "namae_v2_an_2026-12-10.json")
NAMAE = ("基本の技を前の形に戻す", "通る時を合わせる避け方を除く", "録画の向きから作った避け方を除く",
         "最初の手順書と同じ種類だけにする", "後から足した録画の事実で直した値を外す",
         "トレーナーを全部戦うに固定")     # 版 0.7.2（決め 18 の (ア)）: 外す種類と、固定の行

_kisoku_cache = None    # type: Optional[Dict[str, Any]]
_cls_cache = {}         # type: Dict[int, Any]


def namae(path: Optional[str] = None) -> Dict[str, Any]:
    with io.open(path or NAMAE_FILE, encoding="utf-8") as f:
        return json.load(f)


def _mitei_ga_aru(x: Any) -> bool:
    if isinstance(x, str):
        return MITEI in x
    if isinstance(x, dict):
        return any(_mitei_ga_aru(k) or _mitei_ga_aru(v) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return any(_mitei_ga_aru(v) for v in x)
    return False


def tsukuru(gd: Optional[Dict[str, Any]], path: Optional[str] = None) -> Dict[str, Any]:
    """形の決め（gd）の「切り替え」から、当てる決まり（JSON にできる dict）を作る。何も入れないときは空の決まり。"""
    gd = gd or {}
    erabu = gd.get("切り替え", [])
    # 版 0.7.2（X64-06）: 型を照らす（字の真偽・字だけの名前は止める）
    if type(erabu) is not list or any(type(n) is not str for n in erabu) or len(set(erabu)) != len(erabu):
        raise ValueError("切り替えは、名前の並び（重なり無し）")
    mi = gd.get("未定を許す", False)
    if type(mi) is not bool:
        raise ValueError("未定を許す は、JSON の真偽だけ")
    erabu = list(erabu)
    for n in erabu:
        if n not in NAMAE:
            raise ValueError("切り替えの名前が違う")
    k = {"切り替え": erabu, "除く選択肢": [], "環境変数": {}, "モデルの引数": {}, "種類": None, "未定を許す": mi,
         "未定のまま": [], "外す種類": [], "固定の行": []}
    if not erabu:
        return k
    nm = namae(path)["切り替え"]
    for n in erabu:
        d = nm[n]
        if _mitei_ga_aru({x: y for x, y in d.items() if x != "何をするか"}):
            if not k["未定を許す"]:
                raise ValueError("切り替えの名前が、まだ決まっていない（<未定>）")
            k["未定のまま"].append(n)
        for r in d.get("除く選択肢", []):
            k["除く選択肢"].append({"種類": r["種類"], "正規表現": r["正規表現"]})
        for e, v in d.get("環境変数", {}).items():
            if MITEI in e or MITEI in str(v):
                continue                      # 名前が決まっていない環境変数は置かない（未定を許したときだけ、ここに来る）
            k["環境変数"][e] = str(v)
        for e, v in d.get("モデルの引数", {}).items():    # 版 0.7: モデルを作る時の引数（約束 0.7.0 の move_order など）
            if MITEI in e or MITEI in str(v):
                continue
            k["モデルの引数"][e] = v
        if "種類" in d:
            k["種類"] = sorted(d["種類"]) if k["種類"] is None else sorted(set(k["種類"]) & set(d["種類"]))
        for x in d.get("外す種類", []):        # 版 0.7.2: 変えてよい種類から外し、出発点の表からその種類の行を消す
            if x not in k["外す種類"]:
                k["外す種類"].append(x)
        for r in d.get("固定の行", []):        # 版 0.7.2: 出発点の表の末尾に置く行（変えない種類の行）
            k["固定の行"].append(list(r))
    k["外す種類"].sort()
    return k


def kaeteyoi_shurui(A: Any, sh: Optional[List[str]]) -> Optional[List[str]]:
    """変えてよい種類（sh。None ＝ すべて）に、いまの切り替えの「種類」と「外す種類」を当てた物（版 0.7.2）。"""
    k = kisoku()
    ks = k.get("種類")
    if ks is not None:
        sh = list(ks) if sh is None else [x for x in sh if x in ks]
    soto = k.get("外す種類") or []
    if soto:
        sh = [x for x in (list(A.KIND_NAMES) if sh is None else sh) if x not in soto]
    return sh


def yakusoku_to_terasu(A: Any, k: Dict[str, Any], path: Optional[str] = None) -> None:
    """名前の置き場に写した約束の名前が、読み込んだ約束と合うかを照らす（合わなければ止まる。版 0.7）。"""
    if "通る時を合わせる避け方を除く" in k.get("切り替え", []):
        suf = namae(path)["約束の名前"]["通る時を合わせる避け方の後ろの字"]
        if getattr(A, "AVOID_TIMED_SUFFIX", None) != suf:
            raise ValueError("約束に、通る時を合わせる避け方の名前の形が無いか、写した字と違う")
    if k.get("モデルの引数", {}).get("move_order") is not None:
        if k["モデルの引数"]["move_order"] not in tuple(getattr(A, "MOVE_ORDERS", ())):
            raise ValueError("約束に、その技の並べ方が無い")


def oku(k: Dict[str, Any]) -> None:
    """決まりを、このプロセスと、後で立てる働き手に当てる（モデルを読み込む前に呼ぶ）。"""
    global _kisoku_cache
    for e, v in k["環境変数"].items():
        os.environ[e] = v
    if k["切り替え"]:
        os.environ[ENV] = json.dumps(k, ensure_ascii=False, sort_keys=True)
    else:
        os.environ.pop(ENV, None)
    _kisoku_cache = None
    _cls_cache.clear()


def kisoku() -> Dict[str, Any]:
    """いま当たっている決まり（環境変数から読む。働き手でも同じ）。"""
    global _kisoku_cache
    if _kisoku_cache is None:
        s = os.environ.get(ENV)
        _kisoku_cache = json.loads(s) if s else {"切り替え": [], "除く選択肢": [], "環境変数": {}, "種類": None}
    return _kisoku_cache


def kiroku(k: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """効いている切り替えの中身を、正規の形で記録する（版 0.7.2。X64-08: 件数だけでは、同じ件数で中身を差し替えても
    見分けられないため。島・相手・最後の選び・比べ・続きからの印で、この形どうしを照らす）。"""
    k = k or kisoku()
    return {"切り替え": list(k.get("切り替え", [])),
            "除く選択肢": sorted([r["種類"], r["正規表現"]] for r in k.get("除く選択肢", [])),
            "環境変数": dict(sorted((k.get("環境変数") or {}).items())),
            "モデルの引数": dict(sorted((k.get("モデルの引数") or {}).items())),
            "種類": None if k.get("種類") is None else sorted(k["種類"]),
            "外す種類": sorted(k.get("外す種類") or []),
            "固定の行": [list(r) for r in (k.get("固定の行") or [])],
            "未定のまま": list(k.get("未定のまま", []))}


def nozoku(kind: str, name: Any) -> bool:
    """その種類の、その選択肢（名前）を除くか。"""
    if type(name) is not str:
        return False
    for r in kisoku().get("除く選択肢", []):
        if r["種類"] == kind and re.fullmatch(r["正規表現"], name):
            return True
    return False


def _kind_of(key: str) -> str:
    return key.split("/", 1)[0]


def hyo_wo_kezuru(rows: Sequence[tuple]) -> List[tuple]:
    """出発点の表から、除く選択肢の行と、変えてよい種類の外の行を消す（切り替えを入れないときは、そのまま返す）。"""
    k = kisoku()
    if not k.get("切り替え"):
        return list(rows)
    sh = k.get("種類")
    soto = set(k.get("外す種類") or [])
    out = []
    for r in rows:
        kind = _kind_of(r[0])
        if nozoku(kind, r[3]):
            continue
        if sh is not None and kind not in sh:
            continue
        if kind in soto:
            continue
        out.append(r)
    for r in k.get("固定の行") or []:      # 版 0.7.2: 外した種類の代わりの、固定の行（例「トレーナー/*」→ 戦う）
        out.append(tuple(r))
    return out


def policy(A: Any, rows: Sequence[tuple]) -> Any:
    """作戦の表を読む物（約束の Policy）。除く選択肢があれば、問いの選択肢から除いてから読む形に包む。"""
    if not kisoku().get("除く選択肢"):
        return A.Policy(rows)
    cls = _cls_cache.get(id(A))
    if cls is None:
        cls = _tsutsumu(A)
        _cls_cache[id(A)] = cls
    return cls(rows)


def _tsutsumu(A: Any) -> Any:
    class NozokuPolicy(A.Policy):
        """除く選択肢を、問いの選択肢から除いて読む（残りが無ければ、除かずに読む）。既定は、残りで決める。"""

        def choose(self, key, options, obs=None):
            kind = key.split(A.KEY_SEP, 1)[0]
            opts = [o for o in options if not (type(o) is str and nozoku(kind, o))]
            if len(opts) == len(options) or not opts:
                return A.Policy.choose(self, key, options, obs)
            for idx in self.rows_for(key):
                _, word, arg, option, n = self.rows[idx]
                ok = False
                for o in opts:
                    if o == option:
                        ok = (n == 0)
                        break
                    if type(o) is tuple and o[0] == option:
                        ok = (1 <= n <= o[1])
                        break
                if ok and A._cond_holds(word, arg, obs):
                    return option, n, idx
            try:
                d = A.default_of(kind, opts)
            except Exception:
                d = next((o for o in opts if type(o) is str), opts[0][0])
            return d, 0, -1
    return NozokuPolicy
