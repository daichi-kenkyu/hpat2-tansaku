# -*- coding: utf-8 -*-
"""ジョブの入口（統括の側の道具。不老・弐の計算ノードで、1 本のジョブの中で動かす）。

(a) shima      … 1 つの島を回す（--hoshiki detarame_no_sairyo で、比べる相手「でたらめの最良」）。続きからの再開は、
                 --out に途中の保存（tochu.json）があれば、自動で続きから（始めた時の印を照らす。版 0.6）。
                 --shokai を付けると、前の保存があれば止まる。途中の作戦を、決めた時点で残す（決め 12）。
(b) saigo      … 島の結果を集めて、最後の選びをする（島 → T0 → B0 の並び。決め 6・11、軽 4）。
(c) mitsumori  … 選んだ表の見積もり（T0 も同じ組で評価し、差を出す。版 0.6。Z29）。
(d) haba       … 操作の時間の幅で評価し直す（候補は、最後の選びと同じ集まり。決め 1、軽 3）。
(e) jikantai   … 選んだ表を、すべての時間帯でも回し、途中で終える割合とエラーの件数だけを出す（決め 4）。
(f) hajime     … 最初のポケモンの選択肢ごとの出発点の表を、数回だけ回し、エラーの種類と件数だけを出す（決め 7 の (3)）。
(g) jiten      … 島ごとに残した途中の作戦を評価し、「1 ノード 1 時間で足りたか」を決まった式で出す（決め 12）。
(h) nobasu     … 延ばすかの判定（島の結果の 2 つの欄と終わり方だけを読む。決め 8）。
(i) wariate    … 島の数の割り当て（最初のポケモンの選択肢の数 × m。決め 13）。
(j) hikaku     … 比べる相手（でたらめの最良）と島の、最良どうし・島ごとの対の比べ（決め 5）。
(k) nokori     … 島の経った時間と、残りの時間（回し直しの島の時間）を出す（版 0.6。Z03）。

出す物は、--out の下の結果のファイル（JSON と、採った表の文字のファイル）と、標準出力の 1 行の要約（終わり方・数・エラーの
種類と件数・割合・判定）だけ。エラーの全文や、作戦の表の中身や、シミュレーションの中の時間の値を、標準出力に出さない。
入口の間は、標準出力・標準エラーを捨て、警告を出さない（モデルの字が出ないように。要約の 1 行だけを、もとの標準出力に
書く。版 0.6。Z16）。例外の種類の名前は、標準の基のクラスの名前に直して出す（モデルが作ったクラスの名前を出さない）。
終わりの値: 0 ＝ 終わった、2 ＝ 時間切れ（途中の保存から、次のジョブで続ける）、3 ＝ 止まった（約束を破るモデル・
選べなかった、など）、4 ＝ 入口の誤り（引数・ファイル・途中の保存の印が違う）、5 ＝ 働き手の失敗（時間切れでない失敗と、
働き手の準備の時間切れ。決め 7、Z17 の (3)）。
"""
import argparse
import functools
import io
import json
import math
import os
import sys
import time
import warnings
from typing import Any, Dict, List, Optional, Tuple

from . import HAN, erabu, heiretsu, henkou, hyoka, jikkosha, kirikae, ransu, tansaku, yakusoku
from .hyo import Hyo

TOCHU = "tochu.json"
TORANAI = "採らない.txt"      # 版 0.7.2: ジョブの台本が、走った後の照らし（7-6）が合わなかった島に置く印
KEKKA = "kekka.json"
HYO = "saiyo.tsv"
JITEN = "jiten.json"
JITEN_KITEI = "0.5,1,2,4"      # 途中の作戦を残す時点（島を始めてからの時間。決め 12 の直し。統括の 2026-12-03 の足し 1-1）
UKERU_OWARI = ("終わり", "時間切れ")   # 最後の選びなどの候補にしてよい島の終わり方（Z01。「時間切れ」で始まる物）

KODO = {"終わり": 0, "時間切れ": 2, "止まった": 3, "入口の誤り": 4, "働き手の失敗": 5}

_HONTO = [None]   # type: List[Any]   入口の間の、もとの標準出力（要約の 1 行だけを書く）


# ---- 小さな道具 ----------------------------------------------------------------------------------
def _na(e: BaseException) -> str:
    """例外の種類の名前（標準の基のクラスの名前に直す。働き手と同じ。Z16）。"""
    return heiretsu._shurui(type(e))


def _kaku_json(path: str, obj: Any) -> None:
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=1)
    os.replace(tmp, path)


def _yomu_json(path: Optional[str]) -> Any:
    if not path:
        return {}
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _settei_wo_yomu(path: Optional[str]) -> Any:
    """探索の決めのファイルを読む（版 0.6.3。X37C-01 の広がりの、小さな守り）: 渡されたファイルの中身が辞書でなければ
    （null・並び・数など）、ValueError（入口の誤り）。省いたとき（path が無い）は、今までどおり {}（既定の値）。"""
    d = _yomu_json(path)
    if path and not isinstance(d, dict):
        raise ValueError("探索の決めは JSON の物（辞書）")
    return d


def _hyo_wo_yomu(A: Any, path: str) -> List[tuple]:
    with io.open(path, encoding="utf-8") as f:
        return [tuple(r) for r in A.parse_policy(f.read())]


def _hyo_wo_kaku(A: Any, path: str, rows: List[tuple]) -> None:
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(A.format_policy(rows))
    os.replace(tmp, path)


def _json_ni(x: Any) -> Any:
    return json.loads(json.dumps(x, ensure_ascii=False, sort_keys=True))


def _onaji(a: Any, b: Any) -> bool:
    """JSON に書いた物どうしとして同じか（数の型や、並びとタプルの違いを、JSON を通して消してから比べる）。"""
    return json.dumps(_json_ni(a), ensure_ascii=False, sort_keys=True) == \
        json.dumps(_json_ni(b), ensure_ascii=False, sort_keys=True)


def _err_kazu(bad: Dict[int, str]) -> Dict[str, int]:
    """失敗した候補ごとに数えた、種類ごとの件数（Z26: 同じ種類の失敗が 2 つあれば 2）。"""
    out = {}   # type: Dict[str, int]
    for k in bad.values():
        out[k] = out.get(k, 0) + 1
    return out


def _ichi(s: Optional[str]) -> Any:
    if s is None:
        return None
    if s in jikkosha.ICHI:
        return s
    return json.loads(s)


def _yoyaku(d: Dict[str, Any]) -> None:
    out = _HONTO[0] or sys.stdout
    out.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")
    out.flush()


def _shizuka(fn: Any) -> Any:
    """入口を包む: 間は標準出力・標準エラーを捨て、警告を出さない。引数の誤りは「入口の誤り」の 1 行にする（Z16）。"""
    @functools.wraps(fn)
    def wrap(argv: List[str]) -> int:
        if any(x in ("-h", "--help") for x in argv):
            return fn(argv)
        moto = (sys.stdout, sys.stderr)
        f = open(os.devnull, "w")
        _HONTO[0] = moto[0]
        sys.stdout = sys.stderr = f
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    return fn(argv)
                except SystemExit as e:
                    if e.code in (0, None):
                        return 0
                    _yoyaku({"終わり方": "入口の誤り", "種類": "引数"})
                    return KODO["入口の誤り"]
        finally:
            sys.stdout, sys.stderr = moto
            _HONTO[0] = None
            f.close()
    return wrap


def _hitsuyo(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", required=True, help="<モジュール>:<クラス>")
    p.add_argument("--model-root", default=None, help="モデルのモジュールを探す場所")
    p.add_argument("--yakusoku", default=None, help="約束の置き場（api/ を持つフォルダ）")
    p.add_argument("--jk", default=None, help="操作の時間の値の JSON（無ければ、作り物の値）")
    p.add_argument("--ichi", default=None, help="値の位置（下・中央・上、か JSON）")
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--jikantai", default=None, help="モデルの時刻帯（time_bands の名前。--kyotsu があれば、そちらから）")
    p.add_argument("--batsu", default=None, help="罰の数を「基本,区間あたり」で渡す（無ければ、決まった式で出す）")
    p.add_argument("--game-dake", action="store_true", help="人の時間を足さない（比べる相手 B3）")
    p.add_argument("--settei", default=None, help="探索の決めの JSON（無い項目は既定。罰の本数と余裕も、ここから。どの入口にも同じ物を渡す）")
    p.add_argument("--gyo", default=None, help="作戦の形の決めの JSON（gyo_max・gyo_tsuika・joken_max・kizami。どの入口にも同じ物）")
    p.add_argument("--max-byte", type=int, default=None, help="働き手 1 つあたりの覚えの上限（--kyotsu があれば、そちらから）")
    p.add_argument("--kyotsu", default=None,
                   help="共通の設定の JSON（{\"時間帯\": 名前, \"覚えの上限\": 数}。Z11: 測り・島・島の外の入口が同じ物を読む）")


def _kyotsu_wo_ateru(a: Any) -> None:
    """共通の設定（--kyotsu）を、引数に当てる。引数でも別の値を渡していたら、入口の誤り（Z11）。"""
    if not getattr(a, "kyotsu", None):
        return
    k = _yomu_json(a.kyotsu)
    if not isinstance(k, dict) or set(k) - {"時間帯", "覚えの上限"}:
        raise ValueError("共通の設定の形が違う")
    if "時間帯" in k:
        if a.jikantai is not None and a.jikantai != k["時間帯"]:
            raise ValueError("--jikantai が、共通の設定と違う")
        a.jikantai = k["時間帯"]
    if "覚えの上限" in k and hasattr(a, "max_byte"):
        if a.max_byte is not None and a.max_byte != k["覚えの上限"]:
            raise ValueError("--max-byte が、共通の設定と違う")
        a.max_byte = int(k["覚えの上限"])


def _junbi(a: Any, jikantai: Any = "") -> Dict[str, Any]:
    _kyotsu_wo_ateru(a)
    A = yakusoku.yomu(a.yakusoku)
    jk_path = a.jk or os.path.join(os.path.dirname(os.path.abspath(jikkosha.__file__)), "jikkosha_tsukurimono.json")
    jk_data = _yomu_json(jk_path)
    jk = jikkosha.Jikkosha(jk_data, not a.game_dake, _ichi(a.ichi))
    band = a.jikantai if jikantai == "" else jikantai
    gd = _yomu_json(getattr(a, "gyo", None))
    # 版 0.7.2（X64-06）: 形の決めを渡したなら、どの入口でも、モデルを作る前に、型・項目・種類の名前・値域を照らす
    if getattr(a, "gyo", None):
        henkou.gyo_kensa(gd)
    # 版 0.7: 比べの切り替え（形の決めの「切り替え」）を、モデルを読み込む前に当てる（働き手にも、環境で渡る）
    kk = kirikae.tsukuru(gd if isinstance(gd, dict) else None)
    kirikae.yakusoku_to_terasu(A, kk)
    kirikae.oku(kk)
    model = yakusoku.moderu(a.model, a.model_root, band)
    moto_kirikae = {} if not kk["切り替え"] else {"切り替え": kirikae.kiroku(kk)}
    return {"A": A, "jk": jk, "jk_data": jk_data, "model": model, "gd": gd,
            "moto": dict(moto_kirikae, **{"探索の版": HAN,"モデル": yakusoku.moderu_no_na(model), "モデルのコード": yakusoku.moderu_no_hash(model),
                     "約束": A.API_VERSION, "約束の指紋": yakusoku.shimon(), "実行者モデル": jk.shimon()[:16],
                     "値のファイルの指紋": yakusoku.file_no_shimon(jk_path),
                     "作り物の値": jk.tsukurimono, "人の時間を足した": jk.ningen, "値の位置": dict(jk.ichi),
                     "時刻帯": band})}


def _narabi(a: Any, j: Dict[str, Any], jikantai: Any = "") -> Any:
    """働き手を立てる。準備の失敗（時間切れを含む）は、働き手の失敗（Z17 の (3)。呼ぶ側で 5 にする）。"""
    opts = {}
    if getattr(a, "max_byte", None):
        opts["max_byte"] = int(a.max_byte)
    band = a.jikantai if jikantai == "" else jikantai
    try:
        return heiretsu.Narabi(a.model, j["jk_data"], a.workers, ningen=not a.game_dake, model_root=a.model_root,
                               ichi=_ichi(a.ichi), jikantai=band, hyoka_opts=opts)
    except heiretsu.NarabiError as e:
        raise _JunbiShippai(str(e))


class _JunbiShippai(RuntimeError):
    """働き手の準備の失敗（時間切れでも、働き手の失敗にする）。"""


def _shippai_no_owari(e: BaseException) -> Tuple[str, int]:
    """評価の途中の失敗の終わり方と、終わりの値（決め 7: 待つ限りを過ぎた時間切れと、ほかの失敗を分ける。
    準備の失敗は、時間切れでも、働き手の失敗。Z17 の (3)）。"""
    if isinstance(e, _JunbiShippai):
        return "働き手の失敗（準備）", KODO["働き手の失敗"]
    if "TimeoutError" in str(e):
        return "時間切れ（待ちの途中）", KODO["時間切れ"]
    return "働き手の失敗", KODO["働き手の失敗"]


_narabi_no_shippai = _shippai_no_owari    # 版 0.5 の名前（試験が使う）


def _batsu(a: Any, nb: Any, rows: List[tuple], st: Any, model: Any = None) -> hyoka.Settei:
    if a.batsu:
        x, y = (float(v) for v in a.batsu.split(","))
        return hyoka.Settei(x, y)
    # 罰の数のもとは、モデルが約束で渡す「通しを終えられる表」（through_rows）。無ければ止まる（区切り 4）
    if model is not None and model.through_rows() is None:
        raise ValueError("通しを終えられる表（through_rows）が無いので、罰の数を決められない（--batsu で渡す）")
    yoyuu = getattr(a, "batsu_yoyuu", None) or st["罰の余裕"]
    n = getattr(a, "batsu_honsu", None) or st["罰の本数"]
    return tansaku.batsu_wo_kimeru(nb, rows, n, yoyuu)


def _hajime(A: Any, model: Any, how: str) -> List[tuple]:
    if how == "kara":
        return []
    rows = model.through_rows()
    # 版 0.7: 比べの切り替えで除く選択肢の行と、変えてよい種類の外の行は、消す（切り替えが無ければ、そのまま）
    return [] if rows is None else kirikae.hyo_wo_kezuru([tuple(r) for r in rows])


def _waku(A: Any, model: Any, spec: str, kotei: List[tuple]) -> Any:
    """島の分け方: 一覧（catalog）の、その種類の鍵（「*」の無い物が 1 つだけ）の選択肢から、番号で 1 つ選んで固定する。"""
    kind, _, ban = spec.rpartition(":")
    ban_i = int(ban)
    keys = []
    for e in model.catalog()[0]:
        if "*" in e.key or e.key.split(A.KEY_SEP, 1)[0] != kind:
            continue
        A.parse_key(e.key)
        names = [o for o in e.options if type(o) is str and "*" not in o]
        if names and e.key not in [k for k, _ in keys]:
            keys.append((e.key, names))
    if len(keys) != 1:
        raise ValueError("その種類の鍵が、一覧に 1 つだけではない")
    key, names = keys[0]
    row = (key, "いつも", None, names[ban_i % len(names)], 0)
    return [r for r in kotei if r[0] != key] + [row], {"種類": kind, "番号": ban_i, "選択肢の数": len(names),
                                                       "選んだ位置": ban_i % len(names)}


def _shima_no_katachi(A: Any, model: Any, gd: Dict[str, Any], waku_spec: Optional[str], kotei: List[tuple],
                      shurui: Optional[str], hajime_how: str = "tooshi") -> Dict[str, Any]:
    """島の出発点・固定の行・形の決め（出発点の許しを置いた後）を作る（島と、島を照らす入口で、同じ作り方。Z07）。"""
    waku = None
    if waku_spec:
        kotei, waku = _waku(A, model, waku_spec, kotei)
    sh = None if not shurui else shurui.split(",")
    # 版 0.7: 「最初の手順書と同じ種類だけにする」の切り替え。版 0.7.2: 「外す種類」（トレーナーを全部戦うに固定）も
    sh = kirikae.kaeteyoi_shurui(A, sh)
    gyo = henkou.gyo_settei_kara(gd, shurui=sh, kotei=[r[0] for r in kotei])
    kk = {k[0] for k in kotei}
    tooshi = kotei + [r for r in _hajime(A, model, "tooshi") if r[0] not in kk]
    hajime = kotei + [r for r in _hajime(A, model, hajime_how) if r[0] not in kk] if hajime_how != "detarame" else None
    if hajime is not None:
        gyo.kijun_wo_oku(hajime)
    return {"kotei": kotei, "waku": waku, "gyo": gyo, "tooshi": tooshi, "hajime": hajime}


def _waku_spec(waku: Any) -> Optional[str]:
    return None if not waku else "%s:%d" % (waku["種類"], waku["番号"])


def _jiten_wo_yomu(s: str) -> List[float]:
    xs = sorted(set(float(x) for x in s.split(",") if x.strip()))
    if not xs or xs[0] <= 0.0:
        raise ValueError("時点は、正の時間（時）を読点「,」で区切って渡す")
    return xs


def _jiten_no_na(h: float) -> str:
    return ("%g" % h) + "時間"


class _Jiten:
    """島を始めてからの時間（経った秒は、ジョブをまたいで足す）が、決めた時点を過ぎたら、その時の採った作戦を残す
    （決め 12。探索の結果には効かない。残した表は saiyo_<時点>.tsv、時点の記録は jiten.json。残した表の指紋も書く）。
    島の時間（--jiten-made。既定は --hours）より長い時点は、飛ばす。始めた時の印を書き、続きの前に照らす（Z02）。
    続きから回したとき、時計は、最後の記録から進む（Z17 の (2)。その間に回った分だけ遅れる。遅れは経った秒で分かる）。"""

    def __init__(self, A: Any, out: str, jiten: List[float], made_h: float, t0: float, shirushi: Any):
        self.A, self.out, self.t0 = A, out, t0
        self.path = os.path.join(out, JITEN)
        d = _yomu_json(self.path) if os.path.exists(self.path) else {}
        self.shirushi = _json_ni(shirushi)
        if d and d.get("始めた時の印") != self.shirushi:
            raise ValueError("時点の記録の、始めた時の印が違う")
        self.mae = float(d.get("経った秒", 0.0))
        self.jobs = int(d.get("ジョブの数", 0)) + 1
        self.nokoshita = dict(d.get("残した時点", {}))
        self.jiten = [h for h in jiten if h <= made_h + 1e-9]
        self.tobashita = [_jiten_no_na(h) for h in jiten if h > made_h + 1e-9]
        self.made_h = made_h

    def katta(self) -> float:
        return self.mae + (time.monotonic() - self.t0)

    def _nokosu(self, sh: Any, h: float, how: str) -> None:
        na = _jiten_no_na(h)
        rows = sh.saiyo()
        _hyo_wo_kaku(self.A, os.path.join(self.out, "saiyo_%s.tsv" % na), rows)
        self.nokoshita[na] = {"経った秒": round(self.katta(), 1), "巡": sh.jotai["巡"],
                              "模擬の本数": sh.jotai["模擬の本数"], "どう残したか": how,
                              "表の指紋": Hyo(rows, self.A).shimon()}

    def __call__(self, sh: Any) -> None:
        el = self.katta()
        for h in self.jiten:
            if _jiten_no_na(h) not in self.nokoshita and el >= h * 3600.0:
                self._nokosu(sh, h, "時点を過ぎた最初の巡の終わり")
        self.kaku()

    def owari(self, sh: Any) -> None:
        """島が自分で終わったら、まだ来ていない時点の作戦も、終わった時の作戦（その後は変わらない）として残す。"""
        for h in self.jiten:
            if _jiten_no_na(h) not in self.nokoshita:
                self._nokosu(sh, h, "島が終わった後（終わった時の作戦）")
        self.kaku()

    def kaku(self) -> None:
        _kaku_json(self.path, {"経った秒": round(self.katta(), 1), "残した時点": self.nokoshita,
                               "時点の並び": [_jiten_no_na(h) for h in self.jiten], "飛ばした時点": self.tobashita,
                               "島の時間（時）": self.made_h, "ジョブの数": self.jobs, "始めた時の印": self.shirushi})


def _shima_no_shirushi(j: Dict[str, Any], a: Any, st: Any, kata: Dict[str, Any], batsu: Any, A: Any) -> Dict[str, Any]:
    """島の始めた時の印（Z02。続きの前に照らす。島の時間と時点の上限は、入れない）。"""
    m = j["moto"]
    return _json_ni({"探索の版": HAN, "方式": a.hoshiki, "モデル": m["モデル"], "モデルのコード": m["モデルのコード"],
                     "約束の指紋": m["約束の指紋"], "値のファイルの指紋": m["値のファイルの指紋"], "実行者モデル": m["実行者モデル"],
                     "値の位置": m["値の位置"], "人の時間を足した": m["人の時間を足した"], "時刻帯": m["時刻帯"],
                     "探索の決め": st.kiroku(), "形の決め": kata["gyo"].kiroku(), "罰": batsu.kiroku(),
                     "固定の行": [list(r) for r in kata["kotei"]], "出発点": a.hajime,
                     "出発点の表の指紋": None if kata["hajime"] is None else Hyo(kata["hajime"], A).shimon(),
                     "変えてよい種類": a.shurui, "枠": kata["waku"], "元の種": a.seed,
                     "切り替え": m.get("切り替え")})


def _aite_wo_yomu(a: Any, j: Dict[str, Any], st: Any, kata: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """比べる相手（でたらめの最良）の、相手の島（--aite）を読む。返り: （目標の本数, 相手の島の要約）。
    決め 5: 種 ＝ 100 ＋ 島の種。最初のポケモンの固定・設定・形の決め・出発点・変えてよい種類・モデル・約束・
    実行者モデル・値のファイルは、その島と同じ（Z07）。目標 ＝ その島の全部の模擬の本数（Z06）。"""
    k = _yomu_json(os.path.join(a.aite, KEKKA))
    if not isinstance(k, dict) or k.get("方式") != "探索":
        raise ValueError("相手の島が、探索の結果でない")
    if not str(k.get("終わり方", "")).startswith(UKERU_OWARI):
        raise ValueError("相手の島の終わり方が、比べられる物でない")
    if a.seed != 100 + int(k["元の種"]):
        raise ValueError("種が、100 ＋ 相手の島の種でない")
    for na in ("探索の版", "モデル", "モデルのコード", "約束の指紋", "実行者モデル", "値のファイルの指紋", "時刻帯"):   # 版 0.7.2: 探索の版も
        if k.get(na) != j["moto"][na]:
            raise ValueError("相手の島と、%sが違う" % na)
    if not _onaji(k.get("切り替え"), j["moto"].get("切り替え")):     # 版 0.7
        raise ValueError("相手の島と、切り替えが違う")
    if not _onaji(k.get("探索の決め"), st.kiroku()):
        raise ValueError("相手の島と、探索の決めが違う")
    if _waku_spec(k.get("枠")) != (a.waku or None):
        raise ValueError("相手の島と、最初のポケモンの固定（--waku）が違う")
    if not _onaji(k.get("形の決め"), kata["gyo"].kiroku()):
        raise ValueError("相手の島と、形の決めが違う")
    if k.get("出発点") != "tooshi" or a.hajime != "tooshi":
        raise ValueError("出発点が、通しを終えられる表でない")
    if k.get("変えてよい種類") is not None or a.shurui:
        raise ValueError("変えてよい種類を狭めている")
    return int(k["全部の模擬の本数"]), {"相手の島": os.path.abspath(a.aite), "相手の島の種": int(k["元の種"]),
                                       "相手の島の終わり方": k.get("終わり方"), "相手の島の罰": k.get("罰"),
                                       "相手の島の全部の模擬の本数": int(k["全部の模擬の本数"]),
                                       "相手の島の採った表の指紋": k.get("採った表の指紋")}


@_shizuka
def main_shima(argv: List[str]) -> int:
    p = argparse.ArgumentParser(description="1 つの島を回す")
    _hitsuyo(p)
    p.add_argument("--hours", type=float, default=1.0)
    p.add_argument("--hajime", choices=("tooshi", "kara", "detarame"), default="tooshi",
                   help="出発点: tooshi ＝ モデルの through_rows()（無ければ空）、kara ＝ 空の表、"
                        "detarame ＝ でたらめな出発点（封じる計画からは外した。決め 5。確かめでない試しのときだけ）")
    p.add_argument("--kotei", default=None, help="固定する行の表（文字のファイル。島の分け方）")
    p.add_argument("--shurui", default=None, help="変えてよい種類（読点「,」で区切る。比べる相手 B1）")
    p.add_argument("--hoshiki", choices=("tansaku", "detarame_no_sairyo"), default="tansaku",
                   help="tansaku ＝ 探索。detarame_no_sairyo ＝ 同じ模擬の本数で、でたらめに作った作戦の中の最良（比べる相手）")
    p.add_argument("--yosan", type=int, default=0, help="detarame_no_sairyo の模擬の本数（--aite を渡すときは渡さない）")
    p.add_argument("--aite", default=None,
                   help="detarame_no_sairyo の相手の島の --out（全部の模擬の本数を、その島の結果から読む。延ばした分も。決め 5）")
    p.add_argument("--max-jun", type=int, default=None, help="（試し用）このジョブで回す巡の上限")
    p.add_argument("--waku", default=None,
                   help="島の分け方「<種類>:<番号>」（例 最初のポケモン:0）。一覧のその種類の鍵 1 つの選択肢のうち、番号 % 数 番目を"
                        "「いつも」の行で固定する（名前は出さない。番号と選択肢の数だけを結果に書く）")
    p.add_argument("--jiten", default=JITEN_KITEI,
                   help="途中の作戦を残す時点（島を始めてからの時間〔時〕を「,」で区切る。決め 12）")
    p.add_argument("--jiten-made", type=float, default=None,
                   help="島の時間（時）。これより長い時点は飛ばす（既定は --hours。延ばすジョブでも、最初の島の時間を渡す）")
    p.add_argument("--shokai", action="store_true",
                   help="初回のジョブ: 出力先に前の途中の保存・時点の記録・結果があれば、止まる（Z02）")
    p.add_argument("--tsuzuki", action="store_true",
                   help="延長と回し直しのジョブ（版 0.7.2。X64-07）: 出力先の途中の保存（tochu.json）から続ける。保存が無いか、"
                        "始めた時の印が合わなければ、止まる（最初から回さない）")
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        if a.shokai and a.tsuzuki:
            raise ValueError("--shokai と --tsuzuki は、どちらか 1 つ")
        if a.shokai and any(os.path.exists(os.path.join(a.out, f)) for f in (TOCHU, JITEN, KEKKA)):
            raise ValueError("初回なのに、出力先に前の保存がある")
        if a.tsuzuki and (a.hoshiki != "tansaku" or not os.path.exists(os.path.join(a.out, TOCHU))):
            raise ValueError("続きからなのに、途中の保存が無い")
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
        kotei = _hyo_wo_yomu(A, a.kotei) if a.kotei else []
        kata = _shima_no_katachi(A, model, j["gd"], a.waku, kotei, a.shurui, a.hajime)
        gyo, waku = kata["gyo"], kata["waku"]
        cat = model.catalog()       # 一覧が読めなければ、止まる（Z30）
        catalog, enables = list(cat[0]), list(cat[1])
        if a.hajime == "detarame":
            hajime = tansaku.detarame_na_shuppatsu(model, a.seed, gyo, kata["tooshi"], catalog, st["問いを集める本数"])
            kata["hajime"] = hajime
        else:
            hajime = kata["hajime"]
        aite = None
        if a.hoshiki == "detarame_no_sairyo":
            if a.aite:
                if a.yosan:
                    raise ValueError("--aite と --yosan は、どちらか 1 つ")
                a.yosan, aite = _aite_wo_yomu(a, j, st, kata)
            if a.yosan <= 0:
                raise ValueError("--yosan か --aite が要る")
        jiten = _jiten_wo_yomu(a.jiten)
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    owari, code = "終わり", 0
    nb = None
    tochu = os.path.join(a.out, TOCHU)
    try:
        nb = _narabi(a, j)
        # 罰の数は、出発点にも固定の行にも依らず、いつも through_rows() の表から決める（島の間で同じ数にするため）
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        if a.hoshiki == "detarame_no_sairyo":
            if aite is not None and not _onaji(aite["相手の島の罰"], batsu.kiroku()):
                raise ValueError("相手の島と、罰が違う")
            machi = max(60.0, a.hours * 3600.0)
            made = t0 + max(60.0, a.hours * 3600.0 - min(600.0, 0.05 * a.hours * 3600.0))
            rows, info = tansaku.detarame_no_sairyo(nb, model, a.seed, st, gyo, batsu, hajime, catalog, a.yosan,
                                                    machi, made)
            kek = dict(j["moto"])
            kek.update({"方式": "でたらめの最良", "採った表の指紋": Hyo(rows, A).shimon(), "採った表の行の数": len(rows),
                        "罰": batsu.kiroku(), "探索の決め": st.kiroku(), "働き手の数": a.workers, "枠": waku,
                        "出発点": a.hajime, "変えてよい種類": a.shurui, "固定の行": [list(r) for r in kata["kotei"]],
                        "比べる模擬の本数": a.yosan, "秒": round(time.monotonic() - t0, 1)})
            kek.update(info)
            if aite is not None:
                kek.update({k_: v for k_, v in aite.items() if k_ != "相手の島の罰"})
            nb.owaru()
            nb = None
            _hyo_wo_kaku(A, os.path.join(a.out, HYO), rows)
            _kaku_json(os.path.join(a.out, KEKKA), kek)
            _yoyaku({"終わり方": info["終わり方"], "模擬の本数": info["模擬の本数"],
                     "届かなかった模擬の本数": info["届かなかった模擬の本数"], "届かなかった割合": info["届かなかった割合"],
                     "目標を超えた模擬の本数": info["目標を超えた模擬の本数"], "エラー": info["エラー"]})
            return {"終わり": 0, "時間切れ": KODO["時間切れ"]}.get(info["終わり方"], KODO["止まった"])
        shirushi = _shima_no_shirushi(j, a, st, kata, batsu, A)
        sh = tansaku.Shima(nb, model, a.seed, st, gyo, batsu, hajime, enables, catalog, shirushi)
        tsuzuki_no_jun = None
        try:
            if os.path.exists(tochu):
                sh.saikai(tochu)
                tsuzuki_no_jun = sh.jotai.get("巡")
            elif a.tsuzuki:
                raise ValueError("続きからなのに、途中の保存が無い")
            jt = _Jiten(A, a.out, jiten, a.hours if a.jiten_made is None else a.jiten_made, t0, shirushi)
        except ValueError as e:
            nb.owaru()
            nb = None
            _yoyaku({"終わり方": "入口の誤り", "種類": "途中の保存の印が違う"})
            return KODO["入口の誤り"]
        made = t0 + max(60.0, a.hours * 3600.0 - min(600.0, 0.05 * a.hours * 3600.0))
        jt.kaku()
        owari = sh.mawasu(made, tochu, a.max_jun, jt)
        if owari == "終わり":
            jt.owari(sh)
        code = 0 if owari == "終わり" else KODO["時間切れ"]
    except tansaku.TansakuTomaru as e:
        owari, code = "止まった:" + str(e).split(":")[0], KODO["止まった"]
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        owari, code = _shippai_no_owari(e)
    except Exception as e:
        owari, code = "止まった:" + _na(e), KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    try:
        kek = dict(j["moto"])
        if "sh" in locals():
            # 時間切れ・働き手の失敗で終わったときは、結果の数を、最後の途中の保存の物にそろえる（Z17 の (4)）
            if code in (KODO["時間切れ"], KODO["働き手の失敗"]) and os.path.exists(tochu):
                sh.saikai(tochu)
            kek.update(sh.kekka())
            _hyo_wo_kaku(A, os.path.join(a.out, HYO), sh.saiyo())
        kek["終わり方"] = owari
        kek["方式"] = "探索" if a.hoshiki == "tansaku" else "でたらめの最良"
        kek["出発点"] = a.hajime
        kek["変えてよい種類"] = a.shurui
        kek["固定の行"] = [list(r) for r in kata["kotei"]]
        kek["枠"] = waku
        kek["働き手の数"] = a.workers
        kek["秒"] = round(time.monotonic() - t0, 1)
        if locals().get("tsuzuki_no_jun") is not None:     # 版 0.7.2（X64-07）: 続きから回した時の、続けた巡（保存の巡）
            kek["続きに使った巡"] = tsuzuki_no_jun
        _kaku_json(os.path.join(a.out, KEKKA), kek)
        _yoyaku({**({"続きに使った巡": kek["続きに使った巡"]} if "続きに使った巡" in kek else {}),
                 "終わり方": owari, "種": a.seed, "巡": kek.get("巡"), "模擬の本数": kek.get("模擬の本数"),
                 "全部の模擬の本数": kek.get("全部の模擬の本数"), "入れ替えた数": kek.get("入れ替えた数"),
                 "エラー": kek.get("エラー", {})})
    except Exception as e:
        _yoyaku({"終わり方": "結果を書けなかった", "種類": _na(e)})
        return KODO["止まった"]
    return code


# ---- 島の結果を集める（最後の選び・数え直し・途中の作戦の評価・比べで、同じ確かめ。決め 7・11、軽 3・4、Z01・Z07・Z19） --
def _shima_wo_atsumeru(dirs: List[str], j: Dict[str, Any], st: Any, batsu: hyoka.Settei, A: Any = None
                       ) -> Tuple[List[Tuple[int, str, Dict[str, Any], List[tuple]]], Dict[str, int], Dict[str, int]]:
    """島のフォルダの並びから、候補にしてよい島を、種の小さい順に返す（同じ種なら、フォルダの名前の順）。
    返り: （[(種, フォルダ, 結果の要約, 採った表)], 外した理由 → 数, 終わり方 → 数）。
    外す: 結果が無い・読めない・形が違う／終わり方が「終わり」「時間切れ」でない（働き手の失敗・止まった。Z01）／
    探索の結果でない／モデル・約束・実行者モデル・値のファイル・時刻帯・探索の決め・罰・形の決め・出発点・
    変えてよい種類・固定の行が違う（決め 11、Z07、Z11）／表が無い・読めない・指紋が合わない（Z19）。"""
    A = A or j["A"]
    ok, hazushita, owari_kazu = [], {}, {}
    moto = j["moto"]
    st_k, ba_k = st.kiroku(), batsu.kiroku()
    for d in dirs:
        why = None
        k = {}   # type: Any
        rows = None
        p = os.path.join(d, KEKKA)
        if os.path.exists(os.path.join(d, TORANAI)):      # 版 0.7.2（X64-04）: 走った後の照らしが合わなかった島
            why = "採らない印がある"
        elif not os.path.exists(p):
            why = "結果が無い"
        else:
            try:
                k = _yomu_json(p)
                if not isinstance(k, dict):
                    why = "結果の形が違う"
            except Exception:
                why = "結果が読めない"
        if why is None:
            ow = str(k.get("終わり方", ""))
            owari_kazu[ow] = owari_kazu.get(ow, 0) + 1
            if not ow.startswith(UKERU_OWARI):
                why = "終わり方が候補にできない物（%s）" % ("働き手の失敗" if ow.startswith("働き手の失敗")
                                                          else ("止まった" if ow.startswith("止まった") else "そのほか"))
            elif k.get("方式") != "探索":
                why = "探索の結果でない"
            elif k.get("モデルのコード") != moto["モデルのコード"] or k.get("モデル") != moto["モデル"]:
                why = "モデルが違う"
            elif k.get("約束の指紋") != moto["約束の指紋"]:
                why = "約束が違う"
            elif k.get("実行者モデル") != moto["実行者モデル"] or k.get("値のファイルの指紋") != moto["値のファイルの指紋"]:
                why = "実行者モデルか値のファイルが違う"
            elif k.get("時刻帯") != moto["時刻帯"]:
                why = "時刻帯が違う"
            elif k.get("探索の版") != moto["探索の版"]:     # 版 0.7.1: 違う版のプログラムで回した島を混ぜない
                why = "探索の版が違う"
            elif not _onaji(k.get("切り替え"), moto.get("切り替え")):     # 版 0.7: 比べの切り替えが違う島を混ぜない
                why = "切り替えが違う"
            elif not _onaji(k.get("探索の決め"), st_k):
                why = "探索の決めが違う"
            elif not _onaji(k.get("罰"), ba_k):
                why = "罰が違う"
            elif type(k.get("元の種")) is not int:
                why = "種が無い"
            elif k.get("出発点") != "tooshi" or k.get("変えてよい種類") is not None:
                why = "出発点か変えてよい種類が違う"
            else:
                try:
                    kata = _shima_no_katachi(A, j["model"], j["gd"], _waku_spec(k.get("枠")), [], None, "tooshi")
                    if not _onaji(k.get("形の決め"), kata["gyo"].kiroku()) or \
                            not _onaji(k.get("固定の行"), [list(r) for r in kata["kotei"]]):
                        why = "形の決めか固定の行が違う"
                except Exception:
                    why = "形の決めを照らせない"
            if why is None:
                hp = os.path.join(d, HYO)
                if not os.path.exists(hp):
                    why = "表が無い"
                else:
                    try:
                        rows = _hyo_wo_yomu(A, hp)
                        if Hyo(rows, A).shimon() != k.get("採った表の指紋"):
                            why = "表の指紋が合わない"
                    except Exception:
                        why = "表が読めない"
        if why:
            hazushita[why] = hazushita.get(why, 0) + 1
            continue
        ok.append((k["元の種"], d, k, rows))
    ok.sort(key=lambda x: (x[0], os.path.basename(os.path.normpath(x[1])), x[1]))
    return ok, hazushita, owari_kazu


def _kouho_wo_tsukuru(A: Any, model: Any, shima: List[Tuple[int, str, Dict[str, Any], List[tuple]]]
                      ) -> List[Tuple[str, List[tuple]]]:
    """候補の並び: 島（種の小さい順）→ T0（通しを終えられる表）。B0（既定の作戦）は、erabu が最後に足す。"""
    out = [("島%d" % s, rows) for s, _, _, rows in shima]
    out.append(("T0", _hajime(A, model, "tooshi")))
    return out


@_shizuka
def main_saigo(argv: List[str]) -> int:
    p = argparse.ArgumentParser(description="島の結果を集めて、最後の選びをする")
    _hitsuyo(p)
    p.add_argument("--shima", nargs="+", required=True, help="島の --out のフォルダ（いくつでも。並べる順は問わない）")
    p.add_argument("--n", type=int, default=2000, help="最後の選びの本数")
    p.add_argument("--mikan-max", type=float, default=0.01, help="途中で終えた割合の上限")
    p.add_argument("--koeta-toki", choices=("erabanai", "saisho"), default="erabanai",
                   help="どの候補も上限を超えたとき: erabanai ＝ 選ばない、saisho ＝ 割合のいちばん小さい物を選ぶ")
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        # 前の選びの結果と表を、退ける（消さない。名を替える。Z20: 今回の選びが成らなかったとき、古い表を使わないため）
        stamp = time.strftime("%Y%m%d_%H%M%S")
        for f in (KEKKA, HYO):
            fp = os.path.join(a.out, f)
            if os.path.exists(fp):
                os.replace(fp, "%s.mae_%s_%d" % (fp, stamp, os.getpid()))
        j = _junbi(a)
        A, model = j["A"], j["model"]
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        shima, hazushita, owari_kazu = _shima_wo_atsumeru(list(a.shima), j, st, batsu)
        kouho = _kouho_wo_tsukuru(A, model, shima)
        machi = None if a.hours is None else max(60.0, a.hours * 3600.0 - (time.monotonic() - t0))
        out, rows = erabu.saigo_no_erabi(nb, A, kouho, a.seed, a.n, batsu, a.mikan_max, "平均", machi, a.koeta_toki)
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    out.update(j["moto"])
    out["終わり方"] = "選んだ" if rows is not None else "選べなかった"
    out["外した島"] = hazushita
    out["外した島の数"] = sum(hazushita.values())
    out["島の終わり方ごとの数"] = owari_kazu
    out["渡した島の数"] = len(a.shima)
    out["候補にした島"] = [{"種": s, "フォルダ": os.path.abspath(d)} for s, d, _, _ in shima]
    out["探索の決め"] = st.kiroku()
    out["秒"] = round(time.monotonic() - t0, 1)
    if rows is not None:
        _hyo_wo_kaku(A, os.path.join(a.out, HYO), rows)
    _kaku_json(os.path.join(a.out, KEKKA), out)
    _yoyaku({"終わり方": out["終わり方"], "候補の数": len(out["候補"]),
             "外した島": hazushita, "エラー": out["エラー"], "同じ表の島の割合": out.get("同じ表の島の割合"),
             "上限を超えた中から選んだ": out.get("上限を超えた中から選んだ")})
    return 0 if rows is not None else KODO["止まった"]


def _saigo_no_hyo(A: Any, d: str) -> List[tuple]:
    """最後の選びの結果のフォルダから、選んだ表を読む。選びが成っていて、表の指紋が結果と合うときだけ（Z20）。"""
    k = _yomu_json(os.path.join(d, KEKKA))
    if not isinstance(k, dict) or k.get("終わり方") != "選んだ" or not k.get("選んだ表の指紋"):
        raise ValueError("最後の選びが成っていない")
    rows = _hyo_wo_yomu(A, os.path.join(d, HYO))
    if Hyo(rows, A).shimon() != k["選んだ表の指紋"]:
        raise ValueError("選んだ表の指紋が、結果と合わない")
    return rows


def _hyo_no_hikisu(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--saigo", default=None, help="最後の選びの --out（選びが成ったことと、表の指紋を確かめて読む。Z20）")
    g.add_argument("--hyo", default=None, help="表のファイル（試し用）")


def _bun_i_matome(xs: List[float]) -> Dict[str, Any]:
    s = sorted(xs)
    return {"本数": len(s), "平均": ransu.heikin(s), "下の1割": ransu.bun_i(s, 0.1), "中央": ransu.bun_i(s, 0.5),
            "上の1割": ransu.bun_i(s, 0.9)}


@_shizuka
def main_mitsumori(argv: List[str]) -> int:
    """(c) 見積もりを出す入口。選んだ表を、「見積もり」の組（選ぶのに使っていない組）で n 本模擬し、全体と区間ごとの時間
    （本ごとの値）と、途中で終えた割合を、結果のファイルに出す。同じ組・同じ本数で、通しを終えられる表（T0）も評価し、
    選んだ表との差（T0 − 選んだ表）と標準誤差を出す（選びには使わない。版 0.6。Z29: 選ぶのに使った組の差は、
    大きい側に偏るため、探索の前後の差は、こちらを主に示す）。
    標準出力には、時間の値を出さない（本数と終わり方だけ）。"""
    p = argparse.ArgumentParser(description="見積もりを出す")
    _hitsuyo(p)
    _hyo_no_hikisu(p)
    p.add_argument("--n", type=int, default=2000, help="本数")
    p.add_argument("--ban", type=int, default=0, help="見積もりの組の番号（回ごとに替えるなら）")
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        rows = _saigo_no_hyo(A, a.saigo) if a.saigo else _hyo_wo_yomu(A, a.hyo)
        tansaku.TansakuSettei(_settei_wo_yomu(a.settei))     # 版 0.6.3: 決めの形の誤りは、入口の誤り（4）
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        machi = None if a.hours is None else max(60.0, a.hours * 3600.0)
        seed = hyoka.kumi_no_tane(a.seed, "見積もり", a.ban)
        t0_rows = _hajime(A, model, "tooshi")
        res, bad = nb.hyoka([rows, t0_rows], seed, range(a.n), True, machi)
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    if 0 in bad or res[0] is None:
        _yoyaku({"終わり方": "評価できなかった", "エラー": _err_kazu(bad)})
        return KODO["止まった"]
    r = res[0]
    m = hyoka.matome(r, batsu)
    K = r.K
    kukan = []
    for k in range(K):
        xs = [sec[k] for sec in r.kukan if len(sec) > k]
        kukan.append(_bun_i_matome(xs) if xs else {"本数": 0})
    t0_sa = None
    if res[1] is not None:
        d = hyoka.sa(res[1], r, batsu)
        t0_sa = {"差の平均（T0 − 選んだ表）": d["差の平均"], "標準誤差": d["標準誤差"],
                 "T0 の途中で終えた割合": hyoka.matome(res[1], batsu)["途中で終えた割合"],
                 # 版 0.6.2（X36-4 の (2)）: 回数でも出す（差には、T0 の途中で終えた回の罰が入るため、並べて書く）
                 "T0 の途中で終えた本数": sum(1 for o in res[1].owari if o != hyoka.OETA)}
    out = dict(j["moto"])
    out.update({
        "表の指紋": Hyo(rows, A).shimon(), "組": "見積もり", "組の番号": a.ban, "本数": a.n, "罰": batsu.kiroku(),
        "まとめ": m, "全体（罰なし）": _bun_i_matome(list(r.T)),
        "区間ごと（入った本だけ）": kukan,
        "本ごと": {"走り": list(r.runs), "時間（罰なし）": list(r.T), "終えた区間の数": list(r.susumi),
                 "終わり方": list(r.owari), "全滅の回数": list(r.zenmetsu), "区間ごとの時間": [list(s) for s in r.kukan],
                 "仮の値を当てた回数": list(r.kari), "0秒のまま数えた回数": list(r.hoka)},
        "仮の値を当てた回数": m["仮の値を当てた回数"], "当てる値が作れなかった回数": m["当てる値が作れなかった回数"],
        "0秒のまま数えた回数": m["0秒のまま数えた回数"],
        "T0との差（見積もりの組）": t0_sa, "エラー": _err_kazu(bad),
        "途中で終えた割合": m["途中で終えた割合"], "秒": round(time.monotonic() - t0, 1),
        # 版 0.6.3（X37C-05 の材料）: 選んだ表の途中で終えた本数（回数だけ。割合と同じ終わり方の区分で数える）
        "途中で終えた本数": sum(1 for o in r.owari if o != hyoka.OETA),
    })
    _kaku_json(os.path.join(a.out, "mitsumori.json"), out)
    _yoyaku({"終わり方": "書いた", "本数": a.n, "途中で終えた本数": a.n - m["終えた本数"],
             "T0を評価できた": t0_sa is not None})
    return 0


@_shizuka
def main_haba(argv: List[str]) -> int:
    """(d) 操作の時間の幅で評価し直す入口（主張案 4-5 の (3)）。候補は、最後の選びと同じ集まり（同じ確かめで選んだ島
    〔種の小さい順〕→ T0 → B0。軽 3）。「最後の選び」の組で、値の位置ごと（jikkosha.haba_no_kumi）に評価し直し（模擬は 1 回）、
    位置ごとの目的の値と、位置ごとにいちばん良い表が、中央で選ばれた表と同じかを、結果のファイルに出す。
    罰は、中央の値で出した物を、どの位置でも使う（軽 3）。選び方は、最後の選びと同じ（erabu.erabu_ichi）。
    中央の値で選べる候補が無いときは「選べなかった」、中央で、どれも上限を超えた中から選んだときは「確かめられなかった」
    と出し、どちらも、変わった位置の数を出さない（null。決め 1、Z13）。"""
    p = argparse.ArgumentParser(description="操作の時間の幅で評価し直す")
    _hitsuyo(p)
    p.add_argument("--shima", nargs="+", required=True, help="島の --out のフォルダ（saiyo.tsv を読む）")
    p.add_argument("--n", type=int, default=2000, help="本数（最後の選びと同じ組・同じ本数）")
    p.add_argument("--mikan-max", type=float, default=0.01)
    p.add_argument("--koeta-toki", choices=("erabanai", "saisho"), default="erabanai",
                   help="最後の選びと同じ物を渡す（中央で、どれも上限を超えたときの扱い）")
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        shima, hazushita, owari_kazu = _shima_wo_atsumeru(list(a.shima), j, st, batsu)
        tables, fps, froms = [], [], []
        for name, rows in _kouho_wo_tsukuru(A, model, shima) + [("B0", [])]:
            fp = Hyo(rows, A).shimon()
            if fp in fps:
                froms[fps.index(fp)].append(name)
                continue
            fps.append(fp)
            tables.append(rows)
            froms.append([name])
        kumi = jikkosha.haba_no_kumi(j["jk"])
        machi = None if a.hours is None else max(60.0, a.hours * 3600.0)
        res, bad = nb.hyoka_fukusu(tables, hyoka.kumi_no_tane(a.seed, "最後の選び", 0), range(a.n),
                                   [jk for _, jk in kumi], False, machi)
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    ichi = []
    chuo = None
    chuo_koeta = False
    for v, (name, _) in enumerate(kumi):
        per = [None if res[i] is None else res[i][v] for i in range(len(tables))]
        vals = [None if r is None else hyoka.mokuteki(r, batsu) for r in per]
        best, koeta = erabu.erabu_ichi(per, range(len(tables)), batsu, a.mikan_max, "平均", a.koeta_toki)
        if v == 0:
            chuo, chuo_koeta = best, koeta
        ichi.append({"位置": name, "目的の値": vals, "いちばん良い表": None if best is None else fps[best],
                     "上限を超えた中から選んだ": koeta})
    for x in ichi:
        x["中央と同じ表"] = None if chuo is None else (x["いちばん良い表"] == fps[chuo])
    out = dict(j["moto"])
    if chuo is None:
        owari = "選べなかった"            # 決め 1
        n_kawatta = None
    elif chuo_koeta:
        owari = "確かめられなかった"      # どれも上限を超えた道（Z13: 変わった位置の数は出さない）
        n_kawatta = None
    else:
        owari = "書いた"
        n_kawatta = sum(1 for x in ichi if not x["中央と同じ表"])
    out.update({"表": [{"表の指紋": fps[i], "出所": froms[i]} for i in range(len(tables))], "本数": a.n,
                "罰": batsu.kiroku(), "位置ごと": ichi, "エラー": _err_kazu(bad),
                "外した島": hazushita, "外した島の数": sum(hazushita.values()), "島の終わり方ごとの数": owari_kazu,
                "終わり方": owari, "選びが変わった位置の数": n_kawatta, "秒": round(time.monotonic() - t0, 1)})
    _kaku_json(os.path.join(a.out, "haba.json"), out)
    _yoyaku({"終わり方": owari, "位置の数": len(ichi), "選びが変わった位置の数": n_kawatta, "表の数": len(tables),
             "外した島": hazushita})
    return 0 if chuo is not None else KODO["止まった"]


def _mikan_to_zen(r: Any) -> Dict[str, Any]:
    n = len(r.T)
    return {"本数": n, "途中で終えた割合": sum(1 for o in r.owari if o != hyoka.OETA) / n if n else None,
            "全滅のあった割合": sum(1 for z in r.zenmetsu if z > 0) / n if n else None}


@_shizuka
def main_jikantai(argv: List[str]) -> int:
    """(e) 時間帯の確かめ（決め 4）: 選んだ表を、モデルの time_bands のすべての時間帯（探した時間帯も、並べるために含める）で、
    「最後の選び」の組（--seed。本番は 1000）で n 本ずつ回し、時間帯ごとに、評価できたか・途中で終えた割合・全滅のあった割合・
    エラーの件数だけを出す。時間の値は出さない。選びは変えない。評価できない時間帯があれば、終わりの値は 3（Z26）。"""
    p = argparse.ArgumentParser(description="選んだ表を、すべての時間帯でも回す")
    _hitsuyo(p)
    _hyo_no_hikisu(p)
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        rows = _saigo_no_hyo(A, a.saigo) if a.saigo else _hyo_wo_yomu(A, a.hyo)
        bands = list(getattr(type(model), "time_bands", ()))
        if not bands:
            raise ValueError("モデルに時間帯（time_bands）が無い")
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    out_b = []
    code = 0
    for band in bands:
        nb = None
        item = {"時間帯": band, "探した時間帯": band == a.jikantai, "評価できた": False}   # type: Dict[str, Any]
        try:
            nb = _narabi(a, j, band)
            machi = None if a.hours is None else max(60.0, a.hours * 3600.0)
            res, bad = nb.hyoka([rows], hyoka.kumi_no_tane(a.seed, "最後の選び", 0), range(a.n), False, machi)
            item["エラー"] = _err_kazu(bad)
            if res[0] is not None:
                item.update(_mikan_to_zen(res[0]))
                item["評価できた"] = True
            else:
                code = max(code, KODO["止まった"])
        except (heiretsu.NarabiError, _JunbiShippai) as e:
            item["止まった"], c = _shippai_no_owari(e)
            code = max(code, c)
        except Exception as e:
            item["止まった"] = _na(e)
            code = max(code, KODO["止まった"])
        finally:
            if nb is not None:
                nb.owaru()
        out_b.append(item)
    out = dict(j["moto"])
    out.update({"表の指紋": Hyo(rows, A).shimon(), "本数": a.n, "時間帯ごと": out_b, "秒": round(time.monotonic() - t0, 1)})
    _kaku_json(os.path.join(a.out, "jikantai.json"), out)
    _yoyaku({"終わり方": "書いた" if code == 0 else "欠けがある",
             "時間帯ごと": [{k: x.get(k) for k in ("時間帯", "探した時間帯", "評価できた", "途中で終えた割合", "全滅のあった割合",
                                                   "エラー", "止まった")} for x in out_b]})
    return code


@_shizuka
def main_hajime(argv: List[str]) -> int:
    """(f) 出発点の確かめ（決め 7 の (3)）: 最初のポケモンの選択肢ごとに、島と同じ出発点の表（通しを終えられる表の、
    その種類の行だけを差し替えた表）を、n 本だけ回し、選択肢の番号ごとに、評価できたかと、エラーの種類だけを出す
    （名前と時間の値は出さない）。エラーの出る番号の島は、回さずに外す（決め 7 の (3)）。"""
    p = argparse.ArgumentParser(description="最初のポケモンの選択肢ごとの出発点の表を、数回だけ回す")
    _hitsuyo(p)
    p.add_argument("--waku-shurui", default="最初のポケモン")
    p.add_argument("--n", type=int, default=8)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        _, w0 = _waku(A, model, "%s:0" % a.waku_shurui, [])
        n_opt = w0["選択肢の数"]
        tables = []
        for i in range(n_opt):
            tables.append(_shima_no_katachi(A, model, j["gd"], "%s:%d" % (a.waku_shurui, i), [], None)["hajime"])
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        res, bad = nb.hyoka(tables, ransu.tane(a.seed, "出発点の確かめ", 0), range(a.n))
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    items = [{"番号": i, "評価できた": res[i] is not None, "エラーの種類": bad.get(i)} for i in range(n_opt)]
    shurui = _err_kazu(bad)
    out = dict(j["moto"])
    out.update({"種類": a.waku_shurui, "選択肢の数": n_opt, "本数": a.n, "番号ごと": items, "エラーの種類と件数": shurui,
                "エラーの出た番号": [i for i in range(n_opt) if i in bad], "秒": round(time.monotonic() - t0, 1)})
    _kaku_json(os.path.join(a.out, "hajime.json"), out)
    _yoyaku({"終わり方": "書いた", "選択肢の数": n_opt, "エラーの出た番号": out["エラーの出た番号"],
             "エラーの種類と件数": shurui})
    return 0


def jiten_hantei(d: Optional[float], se: Optional[float]) -> str:
    """「1 ノード 1 時間で足りたか」の判定の式（ここ 1 か所。Z15）: d ＝ 時点の最良 − 最後の最良（平均の差）、se ＝ その差の
    標準誤差。d ≦ 2 × se なら「足りた」（d が負のときも足りた）。超えたら「足りなかった」。"""
    if d is None:
        return "選べなかった"
    se = 0.0 if se is None or se != se else se
    return "足りた" if d <= 2.0 * se else "足りなかった"


@_shizuka
def main_jiten(argv: List[str]) -> int:
    """(g) 途中の作戦の評価（決め 12）。島ごとに残した時点ごとの作戦（saiyo_<時点>.tsv。記録した指紋と照らす）と、
    最後の作戦（saiyo.tsv）と、T0・B0 を、「最後の選び」の組（--seed。本番は 1000）で n 本ずつ、同じ走りで評価する。
    時点ごとに、その時点の島の作戦と T0・B0 から、最後の選びと同じ決まり（erabu.erabu_ichi）で 1 つを選び、最後の最良
    との、罰つきの時間の平均の差（時点の最良 − 最後の最良）と、その標準誤差を出す。
    判定（--ichi-jikan の時点。1 ノード 1 時間分の計算に当たる時点 ＝ 8 ÷ NUMA の数 時間）: jiten_hantei の式。
    その時点の作戦を残した島が 1 本も無ければ「その時点の作戦が無い」（Z15。「足りた」「足りなかった」と出さない）。
    その時点が、残す時点の並びに無ければ「その時点が無い」（NUMA を増やしたときなど。文書では「測れない」と書く）。
    標準出力には、判定と数だけを出す（差の値は、結果のファイルだけ）。"""
    p = argparse.ArgumentParser(description="島の途中の作戦を評価する")
    _hitsuyo(p)
    p.add_argument("--shima", nargs="+", required=True)
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--mikan-max", type=float, default=0.01)
    p.add_argument("--koeta-toki", choices=("erabanai", "saisho"), default="erabanai")
    p.add_argument("--ichi-jikan", type=float, required=True,
                   help="1 ノード 1 時間分の計算に当たる時点（島を始めてからの時間〔時〕。島で残した時点の 1 つ）")
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
        hantei_na = _jiten_no_na(a.ichi_jikan)
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        shima, hazushita, owari_kazu = _shima_wo_atsumeru(list(a.shima), j, st, batsu)
        names = []   # type: List[str]
        jt_of = {}
        for s, d, _, _ in shima:
            jp = os.path.join(d, JITEN)
            try:
                jt = _yomu_json(jp) if os.path.exists(jp) else {}
                jt_of[d] = jt if isinstance(jt, dict) else {}
            except Exception:
                jt_of[d] = {}
            for na in jt_of[d].get("時点の並び", []):
                if na not in names:
                    names.append(na)
        names.sort(key=lambda na: float(na[:-2]))
        tables, fps = [], []    # type: List[List[tuple]], List[str]

        def _ban(rows: List[tuple]) -> int:
            fp = Hyo(rows, A).shimon()
            if fp not in fps:
                fps.append(fp)
                tables.append(rows)
            return fps.index(fp)
        kouho = {}      # 時点の名前 → [候補の番号]（島の種の順 → T0 → B0）
        kaketa = {}     # 時点の名前 → 表の無かった・合わなかった島の数
        n_shima = {}    # 時点の名前 → 表を候補にできた島の数
        for na in names + ["最後"]:
            idx, nai = [], 0
            for s, d, _, rows_f in shima:
                if na == "最後":
                    idx.append(_ban(rows_f))
                    continue
                rec = jt_of[d].get("残した時点", {}).get(na)
                path = os.path.join(d, "saiyo_%s.tsv" % na)
                try:
                    if not rec or not os.path.exists(path):
                        raise ValueError("無い")
                    rows = _hyo_wo_yomu(A, path)
                    if Hyo(rows, A).shimon() != rec.get("表の指紋"):
                        raise ValueError("指紋が合わない")
                except Exception:
                    nai += 1
                    continue
                idx.append(_ban(rows))
            n_shima[na] = len(idx)
            idx.append(_ban(_hajime(A, model, "tooshi")))
            idx.append(_ban([]))
            kouho[na], kaketa[na] = idx, nai
        machi = None if a.hours is None else max(60.0, a.hours * 3600.0)
        res, bad = nb.hyoka(tables, hyoka.kumi_no_tane(a.seed, "最後の選び", 0), range(a.n), False, machi)
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    saigo_best, _ = erabu.erabu_ichi(res, kouho["最後"], batsu, a.mikan_max, "平均", a.koeta_toki)
    jiten = []
    for na in names + ["最後"]:
        best, koeta = erabu.erabu_ichi(res, kouho[na], batsu, a.mikan_max, "平均", a.koeta_toki)
        item = {"時点": na, "候補の数": len(kouho[na]), "表を候補にできた島の数": n_shima[na],
                "表の無かった島の数": kaketa[na], "選べた": best is not None,
                "上限を超えた中から選んだ": koeta}   # type: Dict[str, Any]
        if best is not None:
            m = hyoka.matome(res[best], batsu)
            item.update({"選んだ表の指紋": fps[best], "平均（罰つき）": m["平均（罰つき）"], "標準誤差": m["標準誤差"],
                         "途中で終えた割合": m["途中で終えた割合"], "全滅のあった割合": m["全滅のあった割合"]})
            if saigo_best is not None:
                d = hyoka.sa(res[best], res[saigo_best], batsu)
                item["最後の最良との差"] = d["差の平均"]
                item["差の標準誤差"] = d["標準誤差"]
        jiten.append(item)
    h_item = [x for x in jiten if x["時点"] == hantei_na]
    if not h_item:
        hantei = "その時点が無い"
    elif h_item[0]["表を候補にできた島の数"] == 0:
        hantei = "その時点の作戦が無い"
    elif not h_item[0]["選べた"] or saigo_best is None:
        hantei = "選べなかった"
    else:
        hantei = jiten_hantei(h_item[0]["最後の最良との差"], h_item[0]["差の標準誤差"])
    out = dict(j["moto"])
    out.update({"本数": a.n, "罰": batsu.kiroku(), "時点ごと": jiten, "判定の時点": hantei_na, "判定": hantei,
                "判定の式": "時点の最良 − 最後の最良 の平均の差 ≦ 2 × その差の標準誤差 なら 足りた（負のときも）",
                "外した島": hazushita, "外した島の数": sum(hazushita.values()), "島の終わり方ごとの数": owari_kazu,
                "島の数": len(shima), "エラー": _err_kazu(bad), "秒": round(time.monotonic() - t0, 1)})
    _kaku_json(os.path.join(a.out, "jiten_hyoka.json"), out)
    _yoyaku({"終わり方": "書いた", "判定": hantei, "判定の時点": hantei_na, "時点の数": len(names), "島の数": len(shima),
             "外した島": hazushita, "表の無かった島の数": {x["時点"]: x["表の無かった島の数"] for x in jiten}})
    return 0


@_shizuka
def main_hikaku(argv: List[str]) -> int:
    """(j) 比べる相手の評価（決め 5）。島の採った表と、比べる相手（でたらめの最良。--aite のフォルダ）の採った表を、
    「最後の選び」の組（--seed。本番は 1000）で n 本ずつ、同じ走りで評価し、(i) 最良どうし（島の中から、相手の中から、
    それぞれ最後の選びと同じ決まり〔平均・1% の線・--koeta-toki〕で選んだ物）、(ii) 島ごとの対（相手の島の種で組にする。
    線は当てない）の、罰つきの時間の差（相手 − 島。走りごとに組にした差）と標準誤差を、結果のファイルに出す。
    相手は、相手の「比べる模擬の本数」が島のいまの全部の模擬の本数と同じで、相手の島の採った表の指紋が島のいまの物と
    同じときだけ使う（Z07: 延ばす前に作った相手を、延ばした後の島と組にしない）。届かなかった本数と割合を並べる（Z05）。
    標準出力は、数だけ（差が 2 × 標準誤差を超えて島が良い対・相手が良い対・偶然の幅に入る対の数）。
    比べる相手の結果では、最初の手順書を替えない。"""
    p = argparse.ArgumentParser(description="比べる相手の評価")
    _hitsuyo(p)
    p.add_argument("--shima", nargs="+", required=True)
    p.add_argument("--aite", nargs="+", required=True, help="比べる相手の --out のフォルダ")
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--mikan-max", type=float, default=0.01)
    p.add_argument("--koeta-toki", choices=("erabanai", "saisho"), default="erabanai")
    p.add_argument("--hours", type=float, default=None)
    t0 = time.monotonic()
    try:
        a = p.parse_args(argv)
        os.makedirs(a.out, exist_ok=True)
        j = _junbi(a)
        A, model = j["A"], j["model"]
        st = tansaku.TansakuSettei(_settei_wo_yomu(a.settei))
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    nb = None
    try:
        nb = _narabi(a, j)
        batsu = _batsu(a, nb, _hajime(A, model, "tooshi"), st, model)
        shima, hazushita, owari_kazu = _shima_wo_atsumeru(list(a.shima), j, st, batsu)
        by_seed = {s: k for s, _, k, _ in shima}
        aite, hazu_a = [], {}
        moto = j["moto"]
        for d in a.aite:
            pth = os.path.join(d, KEKKA)
            why = None
            k = None   # type: Any
            rows = None
            try:
                k = _yomu_json(pth) if os.path.exists(pth) else None
            except Exception:
                why = "結果が読めない"
            if why is None and not isinstance(k, dict):
                why = "結果が無い" if k is None else "結果の形が違う"
            elif why is None and k.get("方式") != "でたらめの最良":
                why = "比べる相手の結果でない"
            elif why is None and any(k.get(na) != moto[na] for na in
                                     ("モデル", "モデルのコード", "約束の指紋", "実行者モデル", "値のファイルの指紋", "時刻帯")):
                why = "モデルか約束か実行者モデルか時刻帯が違う"
            elif why is None and (k.get("探索の版") != moto["探索の版"]
                                  or not _onaji(k.get("切り替え"), moto.get("切り替え"))):   # 版 0.7.2（X64-08）
                why = "探索の版か切り替えが違う"
            elif why is None and (not _onaji(k.get("探索の決め"), st.kiroku()) or not _onaji(k.get("罰"), batsu.kiroku())):
                why = "探索の決めか罰が違う"
            elif why is None and "相手の島の種" not in k:
                why = "相手の島の種が無い"
            elif why is None and int(k["相手の島の種"]) not in by_seed:
                why = "相手の島が候補に無い"
            elif why is None:
                ks = by_seed[int(k["相手の島の種"])]
                if k.get("比べる模擬の本数") != ks.get("全部の模擬の本数") or \
                        k.get("相手の島の採った表の指紋") != ks.get("採った表の指紋"):
                    why = "相手の島が、相手を作った後に変わった"
                elif not _onaji(k.get("形の決め"), ks.get("形の決め")) or k.get("枠") != ks.get("枠"):
                    why = "形の決めか固定が島と違う"
            if why is None:
                try:
                    rows = _hyo_wo_yomu(A, os.path.join(d, HYO))
                    if Hyo(rows, A).shimon() != k.get("採った表の指紋"):
                        why = "表の指紋が合わない"
                except Exception:
                    why = "表が読めない"
            if why:
                hazu_a[why] = hazu_a.get(why, 0) + 1
                continue
            aite.append((int(k["相手の島の種"]), d, k, rows))
        aite.sort(key=lambda x: (x[0], x[1]))
        tables = [rows for _, _, _, rows in shima] + [rows for _, _, _, rows in aite]
        machi = None if a.hours is None else max(60.0, a.hours * 3600.0)
        res, bad = nb.hyoka(tables, hyoka.kumi_no_tane(a.seed, "最後の選び", 0), range(a.n), False, machi)
    except (heiretsu.NarabiError, _JunbiShippai) as e:
        _yoyaku({"終わり方": _shippai_no_owari(e)[0]})
        return _shippai_no_owari(e)[1]
    except Exception as e:
        _yoyaku({"終わり方": "止まった:" + _na(e)})
        return KODO["止まった"]
    finally:
        if nb is not None:
            nb.owaru()
    ns = len(shima)
    i_s, _ = erabu.erabu_ichi(res, range(ns), batsu, a.mikan_max, "平均", a.koeta_toki)
    i_a, _ = erabu.erabu_ichi(res, range(ns, len(tables)), batsu, a.mikan_max, "平均", a.koeta_toki)

    def _sa(ia: Optional[int], is_: Optional[int]) -> Optional[Dict[str, Any]]:
        if ia is None or is_ is None or res[ia] is None or res[is_] is None:
            return None
        d = hyoka.sa(res[ia], res[is_], batsu)
        se = 0.0 if d["標準誤差"] != d["標準誤差"] else d["標準誤差"]
        kekka = "島が良い" if d["差の平均"] > 2.0 * se else ("相手が良い" if d["差の平均"] < -2.0 * se else "偶然の幅")
        return {"差の平均（相手 − 島）": d["差の平均"], "標準誤差": d["標準誤差"], "読み": kekka}
    seed_ban = {s: i for i, (s, _, _, _) in enumerate(shima)}
    tsui = []
    todokanai = []
    for q, (s, d, k, _) in enumerate(aite):
        x = _sa(ns + q, seed_ban[s])
        tsui.append({"島の種": s, "比べ": x, "届かなかった模擬の本数": k.get("届かなかった模擬の本数"),
                     "届かなかった割合": k.get("届かなかった割合"), "相手の終わり方": k.get("終わり方")})
        if k.get("届かなかった割合") is not None:
            todokanai.append(k["届かなかった割合"])
    kazu = {"島が良い": 0, "相手が良い": 0, "偶然の幅": 0, "比べられない": 0}
    for t in tsui:
        kazu["比べられない" if t["比べ"] is None else t["比べ"]["読み"]] += 1
    out = dict(j["moto"])
    out.update({"本数": a.n, "罰": batsu.kiroku(), "最良どうし": _sa(i_a, i_s), "島ごとの対": tsui, "対の読みの数": kazu,
                "届かなかった割合の最大": max(todokanai) if todokanai else None,
                "届かなかった相手の数": sum(1 for x in todokanai if x > 0),
                "外した島": hazushita, "外した相手": hazu_a, "エラー": _err_kazu(bad),
                "秒": round(time.monotonic() - t0, 1)})
    _kaku_json(os.path.join(a.out, "hikaku.json"), out)
    best = out["最良どうし"]
    _yoyaku({"終わり方": "書いた", "島の数": ns, "相手の数": len(aite), "対の数": len(tsui), "対の読みの数": kazu,
             "最良どうしの読み": None if best is None else best["読み"], "外した島": hazushita, "外した相手": hazu_a,
             "届かなかった相手の数": out["届かなかった相手の数"], "届かなかった割合の最大": out["届かなかった割合の最大"]})
    return 0


def nobasu_hantei(kekka_list: List[Optional[Dict[str, Any]]], saigo_wariai: float = 0.2
                  ) -> Dict[str, Any]:
    """延ばすかの判定（決め 8。ここ 1 か所）。kekka_list は、回した島ごとの結果（無い・読めない島は None）。
    読む欄は、「終わり方」「模擬の本数」「入れ替えた時の模擬の本数」の 3 つだけ。
    - 分母 ＝ 回した島の数（None も入れる）。
    - 「最後の 2 割に入れ替えた」島 ＝ 時間で止まった島（終わり方が「時間切れ」で始まる）のうち、入れ替えた時の模擬の本数の
      どれかが、模擬の本数 ×（1 − saigo_wariai）より大きい物。自分で終わった島・落ちた島・止まった島は、「入れ替えていない」と数える。
    - 延ばす ＝ その数 × 2 ＞ 分母（半分より多い）。延ばすのは、時間で止まった島だけ（続きから）。"""
    n = len(kekka_list)
    ireta, jikangire = [], []
    for i, k in enumerate(kekka_list):
        if not k:
            continue
        ow = str(k.get("終わり方", ""))
        if not ow.startswith("時間切れ"):
            continue
        jikangire.append(i)
        tot = k.get("模擬の本数") or 0
        if any(x > tot * (1.0 - saigo_wariai) for x in (k.get("入れ替えた時の模擬の本数") or [])):
            ireta.append(i)
    nobasu = len(ireta) * 2 > n
    return {"回した島の数": n, "最後の2割に入れ替えた島の数": len(ireta), "時間で止まった島の数": len(jikangire),
            "延ばす": nobasu, "延ばす島の番号": jikangire if nobasu else [], "最後の割合": saigo_wariai}


@_shizuka
def main_nobasu(argv: List[str]) -> int:
    """(h) 延ばすかの判定（決め 8）。島の結果のファイルの 3 つの欄だけを読み、数だけを出す（時間の値は読まない・出さない）。"""
    p = argparse.ArgumentParser(description="延ばすかの判定")
    p.add_argument("--shima", nargs="+", required=True, help="回した島の --out のフォルダ（全部。落ちた島も）")
    p.add_argument("--saigo-wariai", type=float, default=0.2)
    p.add_argument("--out", default=None, help="判定を書く JSON の場所（無ければ、書かない）")
    try:
        a = p.parse_args(argv)
        ks = []
        for d in a.shima:
            path = os.path.join(d, KEKKA)
            k = None
            if os.path.exists(path):
                try:
                    full = _yomu_json(path)
                    if isinstance(full, dict):
                        k = {na: full.get(na) for na in ("終わり方", "模擬の本数", "入れ替えた時の模擬の本数")}
                    del full
                except Exception:
                    k = None
            ks.append(k)
        out = nobasu_hantei(ks, a.saigo_wariai)
        out["延ばす島"] = [os.path.abspath(a.shima[i]) for i in out["延ばす島の番号"]]
        out["結果の無かった島の数"] = sum(1 for k in ks if k is None)
        if a.out:
            _kaku_json(a.out, out)
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    _yoyaku(out)
    return 0


def shima_no_kazu(n_opt: int, waku: int) -> Dict[str, int]:
    """決め 13: 島の数 ＝ 選択肢の数 × m。m は、枠（NUMA の数 × 4）に収まる最大の整数（選択肢ごとに同じ数）。"""
    if n_opt < 1 or waku < 1:
        raise ValueError("選択肢の数と枠は 1 以上")
    m = waku // n_opt
    if m < 1:
        raise ValueError("枠が、選択肢の数より小さい（選択肢ごとに 1 本も当たらない）")
    return {"選択肢の数": n_opt, "m": m, "島の数": n_opt * m, "枠": waku, "余った枠": waku - n_opt * m}


def iru_numa(n_opt: int, shima_per_numa: int = 4) -> int:
    """選択肢ごとに 1 本以上の島が収まる、いちばん少ない NUMA の数（Z21）。"""
    return int(math.ceil(n_opt / float(shima_per_numa)))


def wariate(n_shima: int, n_opt: int) -> List[int]:
    """島の種 1..n_shima に当てる、選択肢の位置（種 s → (s − 1) % 選択肢の数。--waku <種類>:<s − 1> と同じ）。"""
    return [(s - 1) % n_opt for s in range(1, n_shima + 1)]


@_shizuka
def main_wariate(argv: List[str]) -> int:
    """(i) 島の数の割り当て（決め 13）。選択肢の数は、モデルの一覧から読む（名前は出さない）。選択肢が枠より多いときは、
    止まり、島が収まる NUMA の数を出す（Z21）。"""
    p = argparse.ArgumentParser(description="島の数の割り当て")
    p.add_argument("--model", required=True)
    p.add_argument("--model-root", default=None)
    p.add_argument("--yakusoku", default=None)
    p.add_argument("--jikantai", default=None)
    p.add_argument("--kyotsu", default=None)
    p.add_argument("--waku-shurui", default="最初のポケモン")
    p.add_argument("--numa", type=int, required=True, help="使う NUMA の数")
    p.add_argument("--shima-per-numa", type=int, default=4)
    try:
        a = p.parse_args(argv)
        _kyotsu_wo_ateru(a)
        A = yakusoku.yomu(a.yakusoku)
        model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
        _, w0 = _waku(A, model, "%s:0" % a.waku_shurui, [])
        n_opt = w0["選択肢の数"]
        if n_opt > a.numa * a.shima_per_numa:
            _yoyaku({"終わり方": "枠が足りない", "選択肢の数": n_opt, "枠": a.numa * a.shima_per_numa,
                     "島が収まる NUMA の数": iru_numa(n_opt, a.shima_per_numa)})
            return KODO["入口の誤り"]
        out = shima_no_kazu(n_opt, a.numa * a.shima_per_numa)
        w = wariate(out["島の数"], out["選択肢の数"])
        out["選択肢ごとの島の数"] = [w.count(i) for i in range(out["選択肢の数"])]
        out["島の種"] = "1〜%d（種 s の島に --waku %s:<s − 1>）" % (out["島の数"], a.waku_shurui)
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    _yoyaku(out)
    return 0


@_shizuka
def main_nokori(argv: List[str]) -> int:
    """(k) 島の経った時間と残りの時間（Z03・Z05）。島の --out の時点の記録（jiten.json）の「経った秒」と「ジョブの数」を読み、
    残りの時間 ＝ 最初の島の時間（--shima-jikan）− 経った時間（0 より小さければ 0）を、時の単位で出す（回し直しの
    --hours に使う）。経った時間の合計は、比べる相手の --hours に使う（延ばした分も入る）。"""
    p = argparse.ArgumentParser(description="島の経った時間と残りの時間")
    p.add_argument("--shima", required=True, help="島の --out")
    p.add_argument("--shima-jikan", type=float, required=True, help="最初の島の時間（時）")
    p.add_argument("--kazu-dake", choices=("nokori", "katta"), default=None,
                   help="1 つの数だけを出す（ひな形で --hours に渡すため）: nokori ＝ 残りの時間、katta ＝ 経った時間")
    try:
        a = p.parse_args(argv)
        jp = os.path.join(a.shima, JITEN)
        d = _yomu_json(jp) if os.path.exists(jp) else {}
        if not isinstance(d, dict):
            raise ValueError("時点の記録の形が違う")
        katta_h = float(d.get("経った秒", 0.0)) / 3600.0
        out = {"経った時間（時）": round(katta_h, 4), "残りの時間（時）": round(max(0.0, a.shima_jikan - katta_h), 4),
               "ジョブの数": int(d.get("ジョブの数", 0)), "時点の記録がある": bool(d)}
    except Exception as e:
        _yoyaku({"終わり方": "入口の誤り", "種類": _na(e)})
        return KODO["入口の誤り"]
    if a.kazu_dake:
        hon = _HONTO[0] or sys.stdout
        hon.write("%s\n" % out["残りの時間（時）" if a.kazu_dake == "nokori" else "経った時間（時）"])
        hon.flush()
        return 0
    _yoyaku(out)
    return 0
