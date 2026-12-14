# -*- coding: utf-8 -*-
"""探索: 1 つの島（1 本のジョブ ＝ 1 つの出直し）の中の局所の探索。

何のためか: 作戦の表を少しずつ変えては評価し、かかった時間（標準の実行者の時間。罰つきの平均）が短くなる変更を取り入れる。

形（2026-12-03 の統括の指示: 1 回目の記録 9-2-1 の勧めの形で、まず作る。割合などの数は、設定で替えられ、いまの値は仮の値）:
- 骨は「鍵を 1 つずつ、問われた順に回す」形: 巡ごとに、いまの最良の表で問われた鍵を 1 つ取り上げ、その鍵の選べる物を
  全部試す（kagi_no_kouho）。探索の段で回すのは、問われた鍵だけ（版 0.5。決め 2。一覧にしかない鍵は、でたらめの候補の
  2 割と、仕上げに任せる。回し方は _tsugi_no_kagi）。仕上げでは、一覧の鍵も含めて、すべての鍵を回す。
- それに、でたらめに 1〜3 か所を変えた候補（henkou の (ア)〜(カ)）を、決めた数（n_detarame）だけ混ぜる。
- 一覧の「増やす関係」の元に当たる変更の候補には、変えた後に新しく現れた鍵・選択肢を使う行を足した候補も作る（続けて試す）。
- 段階の選び抜き: 候補を、いまの最良と同じ乱数の組で評価し、走りごとに組にした差（罰つき）で比べる。どの段でも、
  「はっきり悪い」物（差 − z × 標準誤差 ＞ 0）と、差がちょうど 0 の物を落とす。最後の段の前は、差の小さい順に決めた数だけ残す。
  最後の段で、差 ＋ z × 標準誤差 ＜ 0 の中で差がいちばん小さい物を、入れ替えの候補にする。
- 入れ替えの前の確かめ直し: 選ぶのに使っていない乱数の組（探索の組の別の番号）で、最良と候補を評価し直し、良いときだけ入れ替える
  （多くの候補から選ぶと、良く見え過ぎるため）。
- 仕上げ: でたらめの候補を止め、鍵を 1 つずつ回すだけにする。1 巡（すべての鍵）で入れ替えが無ければ、終える。
- 途中の保存: 巡の終わりごとに、状態（JSON）を書く。乱数は（元の種, 巡の番号, 用途）だけで決まり、覚え（使い回し）は結果に
  効かないので、続きから再開しても、通して回したのと同じ結果になる。
- 乱数の組: 探索の組は kumi_no_tane(元の種, "探索", 番号)。番号 1 以上 ＝ 巡ごとの選び抜き（kumi_kaeru 巡ごとに替える）、
  1000000 以上 ＝ 確かめ直し、-1 ＝ 曲線（巡ごとの最良の値を測る決まった組）。罰の数を決める組は、島に依らない決まった種。
- 出す物は、結果のファイル（JSON と、採った表の文字のファイル）と、エラーの種類と件数だけ。標準出力に、表の中身を出さない。
"""
import io
import json
import math
import os
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import HAN, henkou as _hk, hyoka as _hy, ransu, toi as _toi, yakusoku
from .hyo import Hyo

KATACHI = "tansaku-jotai-4"     # 途中の保存の形の版（4: 版 0.7 で、新しい形の候補と入れ替えの数を足した。2: 版 0.5 で、回した鍵とひと回りの数を足した。3: 版 0.6 で、
                                # 始めた時の印・曲線の模擬の本数・問いを集めた表・仕上げの並びを足した）
KARA_NO_TABA_JOGEN = 20         # でたらめの最良で、候補が 1 つも作れない束が、この数だけ続いたら止まる（決め 5）
BATSU_TANE = ransu.tane(0, "罰の数", 0)    # 罰の数を決める乱数の組の種（島に依らない、決まった種）


class TansakuSettei:
    """探索の決め（封じる物の一部。いまの値は、どれも仮の値）。"""

    KITEI = {
        "段の本数": [8, 32, 128],          # 段階の選び抜きの、段ごとの走りの本数
        "落とすz": 2.0,                     # 差 − z × 標準誤差 ＞ 0 なら、はっきり悪いとして落とす
        "残す数": [16, 4],                  # 最後の段の前の段で、差の小さい順に残す数（段の数 − 1 個）
        "入れるz": 1.0,                     # 最後の段で、差 ＋ z × 標準誤差 ＜ 0 の物だけを、入れ替えの候補にする
        "確かめの本数": 128,               # 入れ替えの前の確かめ直しの本数
        "確かめのz": 0.0,                   # 確かめ直しで、差 ＋ z × 標準誤差 ＜ 0 なら入れ替える
        "目的": "平均",                     # 平均（罰つき）か、遅い回（統括の決め 3-1: 平均）
        "でたらめの数": 16,                 # 巡ごとに混ぜる、でたらめに 1〜3 か所を変えた候補の数
        "変える数の上限": 3,
        "続けて試す数": 4,                  # 巡ごとの、続けて試す候補の数の上限
        "問いを集める本数": 4,              # 最良の表で、問われた鍵と選択肢を集める走りの本数
        "組を替える巡": 1,                  # 何巡ごとに、選び抜きの乱数の組を替えるか
        "巡の上限": 200,                    # 探索の段の巡の上限（その後、仕上げ）
        "仕上げの巡の上限": 5,              # 仕上げの、すべての鍵を回す巡（1 巡 ＝ 鍵の数の巡）の上限
        "曲線の本数": 64,
        "罰の本数": 64,                     # 罰の数を決めるために模擬する本数
        "罰の余裕": 2.0,                    # 罰 ＝ 区間 1 つの時間の最大 × この倍率（統括の決め 3-2: 式で機械的に出す）
        "模擬の上限": 0,                    # 0 でなければ、通しの模擬の本数がこれを超えたら、探索の段を終える（比べる相手 B4 用）
        "形": "混ぜる",                     # 探索の段の本体: 混ぜる／鍵だけ（でたらめを混ぜない）／でたらめだけ（鍵を回さない）
        "仕上げ": True,                     # 探索の段の後に、仕上げをするか
    }

    def __init__(self, d: Optional[Dict[str, Any]] = None):
        v = dict(self.KITEI)
        for key, val in (d or {}).items():
            if key not in v:
                raise ValueError("探索の決めに無い項目: %s" % key)
            v[key] = val
        if len(v["残す数"]) != len(v["段の本数"]) - 1 or not v["段の本数"]:
            raise ValueError("残す数は、段の数 − 1 個")
        if list(v["段の本数"]) != sorted(v["段の本数"]):
            raise ValueError("段の本数は、小さい順")
        if v["目的"] not in ("平均", "遅い回"):
            raise ValueError("目的は 平均 か 遅い回")
        if v["形"] not in ("混ぜる", "鍵だけ", "でたらめだけ"):
            raise ValueError("形は 混ぜる・鍵だけ・でたらめだけ のどれか")
        self.v = v

    def __getitem__(self, key: str) -> Any:
        return self.v[key]

    def kiroku(self) -> Dict[str, Any]:
        return dict(self.v)


class TansakuTomaru(RuntimeError):
    """探索を止める（約束を破るモデル〔Fuseigo〕、最良の表そのものが評価できない、など）。種類の名前だけを持つ。"""


# ---- 比べ ------------------------------------------------------------------------------------
def _sa(a: _hy.Kekka, b: _hy.Kekka, st: _hy.Settei, mokuteki: str) -> Tuple[float, float, bool]:
    """（a − b の差, 標準誤差, すべて 0 か）。目的が平均なら、走りごとに組にした差。遅い回なら bootstrap。"""
    d = _hy.sa(a, b, st)
    se = d["標準誤差"]
    if mokuteki == "平均":
        return d["差の平均"], (0.0 if se != se else se), d["すべて0"]
    bs = _hy.sa_bootstrap(a, b, st, "遅い回", 200, 0)
    return bs["差"], (0.0 if bs["標準誤差"] != bs["標準誤差"] else bs["標準誤差"]), d["すべて0"]


def batsu_wo_kimeru(nb: Any, rows: Sequence[tuple], n: int, yoyuu: float) -> _hy.Settei:
    """途中で終えた回の罰の数を、決まった式で出す（統括の決め 3-2。人が値を見て決めない）。

    式: 出発点の表を、島に依らない決まった乱数の組で n 本模擬し、入った区間 1 つの時間の最大を M として、
    罰の基本 ＝ 罰の区間あたり ＝ M × 余裕。M が 0 なら（模擬が何も進まない）、1 秒とする。
    """
    res, bad = nb.hyoka([list(rows)], BATSU_TANE, range(n), True)
    if bad or res[0] is None:
        raise TansakuTomaru("罰の数を決める模擬が失敗した: %s" % ",".join(sorted(set(bad.values()))))
    m = 0.0
    for sec in res[0].kukan:
        for t in sec:
            if t > m:
                m = t
    if m <= 0.0:
        m = 1.0
    x = m * float(yoyuu)
    out = _hy.Settei(x, x)
    out.moto_mikan = sum(1 for o in res[0].owari if o != _hy.OETA)   # type: ignore
    out.moto_saidai_uchikiri = _saidai_wa_uchikiri(res[0])           # type: ignore
    return out


def _saidai_wa_uchikiri(r: Any) -> bool:
    """罰の単位の最大が、途中で打ち切った区間（途中で終えた回の、最後に入った区間。途中までの時間）から出たか（版 0.6.2。
    X36-4 の (1)。測りの結果に出す印だけで、罰の単位の値は変えない。記録〔kiroku〕にも入れない）。
    同じ値が、最後まで通った区間にもあれば、偽と数える（その値は、打ち切りが無くても出るため）。"""
    m_tooshi, m_uchi = 0.0, 0.0
    for o, sec in zip(r.owari, r.kukan):
        for i, t in enumerate(sec):
            if o != _hy.OETA and i == len(sec) - 1:
                m_uchi = max(m_uchi, t)
            else:
                m_tooshi = max(m_tooshi, t)
    return m_uchi > m_tooshi


# ---- 島 -------------------------------------------------------------------------------------
class Shima:
    """1 つの島。nb は heiretsu.Narabi（評価）、model はこのプロセスの中のモデル（問いを集めるだけに使う）。"""

    def __init__(self, nb: Any, model: Any, master: int, settei: TansakuSettei, gyo: _hk.GyoSettei,
                 batsu: _hy.Settei, hajime: Sequence[tuple], enables: Sequence[Any] = (), catalog: Sequence[Any] = (),
                 shirushi: Optional[Dict[str, Any]] = None):
        """shirushi … 始めた時の印（モデル・約束・値のファイル・探索の決め・形の決め・罰・固定の鍵・出発点・時間帯・版など。
        入口が作る）。途中の保存に書き、続きから回す前に照らす（違えば ValueError。版 0.6。X34 の Z02）。"""
        self.nb, self.model, self.master = nb, model, int(master)
        self.st, self.gyo, self.batsu = settei, gyo, batsu
        self.A = yakusoku.yomu()
        self.enables = list(enables)
        self.catalog = list(catalog)
        self.gyo.kijun_wo_oku([tuple(r) for r in hajime])     # 出発点が上限を超えていても、候補が作れるように（区切り 4）
        self._toi_oboe = {}    # type: Dict[str, Any]   表の指紋 → 集めた問い（同じ表なら同じ物になる）
        self.jotai = {
            "形": KATACHI, "探索の版": HAN, "元の種": self.master, "巡": 0, "段": "探索",
            "最良": [list(r) for r in hajime], "鍵の番": 0, "変わらない巡": 0,
            "回した鍵": [], "終えたひと回り": 0, "鍵を回した候補の数": 0, "でたらめの候補の数": 0,
            "仕上げの巡": 0, "仕上げで変わった": False, "仕上げの並び": [],
            "模擬の本数": 0, "問いの模擬の本数": 0, "曲線の模擬の本数": 0, "問いを集めた表": None,
            "候補の数": 0, "入れ替えた数": 0, "確かめで戻した数": 0,
            # 版 0.7: 新しい形（17 ＝ 初めの手、20 ＝ 前の刻みに無い数、19 ＝ 前の上限を超えた表）が、候補になった数と、
            # 入れ替えに使われた数（効いたかを、数だけで見るため。探索の結果には効かない）
            "新しい形の候補": {"17": 0, "20": 0, "19": 0}, "新しい形で入れ替えた": {"17": 0, "20": 0, "19": 0},
            "曲線": [], "エラー": {},
            "始めた時の印": json.loads(json.dumps(shirushi, ensure_ascii=False, sort_keys=True)),
        }   # type: Dict[str, Any]

    def zenbu_no_honsu(self) -> int:
        """この島が使ったシミュレーションの全部の回数（候補の評価 ＋ 問われる鍵を集める ＋ 曲線。罰を決める分は入れない。
        版 0.6。X34 の Z06: 比べる相手は、これを目標にする）。"""
        j = self.jotai
        return int(j["模擬の本数"]) + int(j["問いの模擬の本数"]) + int(j["曲線の模擬の本数"])

    # ---- 途中の保存と再開 ----
    def hozon(self, path: str) -> None:
        tmp = path + ".tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.jotai, f, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, path)

    def saikai(self, path: str) -> None:
        with io.open(path, encoding="utf-8") as f:
            j = json.load(f)
        if j.get("形") != KATACHI or j.get("元の種") != self.master:
            raise ValueError("途中の保存の形か、元の種が違う")
        if j.get("始めた時の印") != self.jotai["始めた時の印"]:
            raise ValueError("途中の保存の、始めた時の印が違う")
        self.jotai = j

    def saiyo(self) -> List[tuple]:
        return [tuple(r) for r in self.jotai["最良"]]

    def owatta(self) -> bool:
        return self.jotai["段"] == "終わり"

    # ---- 小さな道具 ----
    def _toi(self, rows: Sequence[tuple]) -> Any:
        h = Hyo(rows, self.A)
        fp = h.shimon()
        t = self._toi_oboe.get(fp)
        if t is None:
            if len(self._toi_oboe) > 64:
                self._toi_oboe = {}
            t = _toi.atsumeru(self.model, h, ransu.tane(self.master, "問い", 0), range(self.st["問いを集める本数"]))
            self._toi_oboe[fp] = t
        # 数え方（版 0.6）: 問いを集めた表が、前に集めた表と違うときだけ数える（覚えは続きから回すと空になるので、覚えに
        # 依らずに数え、通して回しても、続きから回しても、同じ数にするため）
        if self.jotai["問いを集めた表"] != fp:
            self.jotai["問いを集めた表"] = fp
            self.jotai["問いの模擬の本数"] += self.st["問いを集める本数"]
        return t

    def _err(self, bad: Dict[int, str]) -> None:
        e = self.jotai["エラー"]
        for kind in bad.values():
            e[kind] = e.get(kind, 0) + 1
            if kind.startswith("Fuseigo"):
                raise TansakuTomaru("Fuseigo")

    def _hyoka(self, cands: List[List[tuple]], seed: int, n: int, machi: Optional[float]) -> Tuple[list, dict]:
        res, bad = self.nb.hyoka(cands, seed, range(n), False, machi)
        self.jotai["模擬の本数"] += n * len(cands)
        return res, bad

    def _mokuteki(self, r: _hy.Kekka) -> float:
        return _hy.mokuteki(r, self.batsu, self.st["目的"])

    def kyokusen(self, machi: Optional[float]) -> None:
        """いまの最良を、曲線の決まった組で評価して、（巡, 模擬の本数, 目的の値, 途中で終えた割合, 全滅のあった割合）を
        残す（後の 2 つは、版 0.5 で足した。決め 10: 最初のポケモンごとの、途中で終わる割合の移り変わりを示すため）。"""
        res, bad = self.nb.hyoka([self.saiyo()], _hy.kumi_no_tane(self.master, "探索", -1), range(self.st["曲線の本数"]),
                                 False, machi)
        if bad:
            self._err(bad)
            raise TansakuTomaru("最良の表が評価できない")
        self.jotai["曲線の模擬の本数"] += self.st["曲線の本数"]
        m = _hy.matome(res[0], self.batsu)
        self.jotai["曲線"].append([self.jotai["巡"], self.jotai["模擬の本数"], self._mokuteki(res[0]),
                                  m["途中で終えた割合"], m["全滅のあった割合"]])

    # ---- 段階の選び抜き ----
    def erabinuki(self, best: List[tuple], cands: List[List[tuple]], seed: int,
                  machi: Optional[float]) -> Optional[int]:
        st = self.st
        alive = list(range(len(cands)))
        dan = st["段の本数"]
        for j, n in enumerate(dan):
            if not alive:
                return None
            res, bad = self._hyoka([best] + [cands[i] for i in alive], seed, n, machi)
            if 0 in bad:
                self._err({0: bad[0]})
                raise TansakuTomaru("最良の表が評価できない")
            self._err(bad)
            base = res[0]
            scored = []
            for pos, i in enumerate(alive):
                r = res[pos + 1]
                if r is None:
                    continue
                d, se, zero = _sa(r, base, self.batsu, st["目的"])
                if zero or d - st["落とすz"] * se > 0.0:
                    continue
                scored.append((d, se, i))
            scored.sort(key=lambda x: (x[0], x[2]))
            if j < len(dan) - 1:
                alive = [i for _, _, i in scored[:st["残す数"][j]]]
            else:
                ok = [(d, i) for d, se, i in scored if d + st["入れるz"] * se < 0.0]
                return ok[0][1] if ok else None
        return None

    # ---- 探索の段で、次に回す鍵 ----
    def _tsugi_no_kagi(self, mawasu_kagi: Sequence[str]) -> str:
        """探索の段で、次に、選べる物を全部試す鍵（決め 2）。

        形（統括に任された所。記録 28 節）: 回す鍵の並びは、いまの最良で問われた鍵（問われた順）。いまの最良が同じなら、
        問いは同じになる（種で決まる）ので、この並びが変わるのは、採った作戦を入れ替えた時だけである。「ひと回り」は、
        その並びの鍵を 1 回ずつ回すこと。ひと回りの間に入れ替えが起きたら、新しい並び（入れ替えた後に問われた鍵）のうち、
        このひと回りでまだ回していない鍵を、その順に回し続ける（すでに回した鍵は、次のひと回りまで回さない）。
        まだ回していない鍵が無くなったら、ひと回りを終え、その時の並びで、次のひと回りを始める。"""
        j = self.jotai
        done = set(j["回した鍵"])
        nokori = [k for k in mawasu_kagi if k not in done]
        if not nokori:
            j["回した鍵"] = []
            j["終えたひと回り"] += 1
            nokori = list(mawasu_kagi)
        key = nokori[0]
        j["回した鍵"].append(key)
        return key

    def _shiage_no_kagi(self, keys: Sequence[str]) -> str:
        """仕上げで、次に回す鍵。仕上げは、一覧の鍵も含めて、すべての鍵を回す。ひと回りの始め（鍵の番が 0）に並びを決め、
        途中で入れ替えがあって、いまの鍵の並びが変わっても、決めた並びを最後まで回す（版 0.6。X34 の Z22: 並びが変わって、
        鍵を飛ばす・2 回試すことを無くすため。入れ替えがあったら、もう 1 回ひと回りする。上限は、仕上げの巡の上限）。"""
        j = self.jotai
        if j["鍵の番"] == 0 or not j["仕上げの並び"]:
            j["仕上げの並び"] = list(keys)
        return j["仕上げの並び"][j["鍵の番"] % len(j["仕上げの並び"])]

    # ---- 版 0.7: 新しい形の候補か（効いたかを数えるだけ。選びには使わない） ----
    def _atarashii_katachi(self, hk: Any, uniq: List[List[tuple]]) -> List[List[str]]:
        """候補ごとに、版 0.7 の新しい形の名前の並び（17 ＝ 鍵を回す巡の初めの手の候補、20 ＝ 前の刻みに無い数の候補、
        19 ＝ 前の上限〔行の数、または前の単位の条件つきの行〕を超える表）。"""
        g = self.gyo
        f17 = {Hyo(c, self.A).shimon() for c in hk.kouho_17}
        f20 = {Hyo(c, self.A).shimon() for c in hk.kouho_20}
        ftz = {Hyo(c, self.A).shimon() for c in getattr(hk, "kouho_tz", [])}   # 下書き 4: 鍵を回す巡の続き
        mae_gyo = max(_hk.MAE_NO_KATACHI["gyo_max"], g.kijun_gyo + _hk.MAE_NO_KATACHI["gyo_tsuika"])
        kaeta = (g.gyo_max, g.gyo_tsuika, g.joken_max, g.joken_tani) != (
            _hk.MAE_NO_KATACHI["gyo_max"], _hk.MAE_NO_KATACHI["gyo_tsuika"], _hk.MAE_NO_KATACHI["joken_max"], "戦闘")
        out = []
        cnt = self.jotai.setdefault("新しい形の候補", {"17": 0, "20": 0, "19": 0})
        for c in uniq:
            na = []
            if f17 or f20 or ftz:
                fp = Hyo(c, self.A).shimon()
                if fp in f17:
                    na.append("17")
                if fp in ftz:
                    na.append("続き")
                if fp in f20:
                    na.append("20")
            if kaeta:
                per = _hk.joken_no_kazu(c, "戦闘")
                # 版 0.7.2（X64-20）: 出発点の許しも、前の単位（戦闘）で数えた物と比べる
                if len(c) > mae_gyo or any(v > _hk.MAE_NO_KATACHI["joken_max"] and v > g.kijun_joken_mae.get(b, 0)
                                           for b, v in per.items()):
                    na.append("19")
            for x in na:
                cnt[x] = cnt.get(x, 0) + 1
            out.append(na)
        return out

    # ---- 1 巡 ----
    def jun(self, machi: Optional[float] = None) -> None:
        j = self.jotai
        st = self.st
        if self.owatta():
            return
        if not j["曲線"]:
            self.kyokusen(machi)
        r = j["巡"]
        best = self.saiyo()
        toi = self._toi(best)
        hk = _hk.Henkou(toi, self.gyo, self.enables, self.catalog)
        keys = hk.keys
        cands = []   # type: List[List[tuple]]
        katachi = st["形"]
        mawasu_kagi = hk.toikeys or keys     # 探索の段で順に回す鍵（決め 2: 問われた鍵だけ。無いときだけ、すべての鍵）
        if keys and (katachi != "でたらめだけ" or j["段"] == "仕上げ"):
            if j["段"] == "探索":
                key = self._tsugi_no_kagi(mawasu_kagi)
            else:
                key = self._shiage_no_kagi(keys)
            cands.extend(hk.kagi_no_kouho(best, key))
            # 版 0.7（下書き 4）: 鍵を回す巡の続き。決めた種類の鍵（例: 道具を使う）を変えた候補ごとに、変えた後の模擬で
            # 新しく現れた鍵・選択肢（例: その後に続く「技を覚える」）を使う行を足した候補も作る（一覧の「増やす関係」に
            # 依らない。数の上限は「数」）。でたらめの候補とは別の乱数の出どころを使う（前の版の並びを変えないため）
            # 版 0.7.2（決め 15〜17）: 続きの先は「先の種類」の鍵だけ（既定と同じ選択肢・除く選択肢・変えた鍵そのものは
            # 使わない）。行は、先に当たる行より前に入れる。枠（数）は、新しい物を出した変えた候補に、でたらめな順
            # （種と巡から決まる）で 1 つずつ、順に割り当てる（1 つの候補が使い切らない）
            tz = self.gyo.kagi_no_tsuzuki
            if tz and (tz["種類"] is None or _hk.kagi_no_shurui(key) in tz["種類"]):
                sai_t = _hk.Sai("鍵の続き", self.master, r)
                saki = None if tz["先の種類"] is None else frozenset(tz["先の種類"])
                narabi = []   # type: List[List[List[tuple]]]
                for c in list(cands):
                    new_toi = _toi.atsumeru(self.model, Hyo(c, self.A), ransu.tane(self.master, "問い", 0), range(2))
                    j["問いの模擬の本数"] += 2
                    l2 = hk.kagi_tsuzuke(c, key, new_toi, sai_t, saki)
                    if l2:
                        narabi.append(l2)
                for c2 in _hk.junban_ni_wariateru(narabi, tz["数"], self.master, r):
                    cands.append(c2)
                    hk.kouho_tz.append(c2)
        j["鍵を回した候補の数"] += len(cands)        # 同じ表を除く前の数（測りの材料。2-1）
        n_kagi_kouho = len(cands)
        if j["段"] == "探索" and katachi != "鍵だけ":
            sai = _hk.Sai("候補", self.master, r)
            n_tsuzuke = 0
            for _ in range(st["でたらめの数"]):
                c = hk.detarame(best, sai, 1 + sai.below(st["変える数の上限"]))
                if c is None:
                    continue
                cands.append(c)
                if n_tsuzuke < st["続けて試す数"] and hk.tsuzukeru_ka(best, c):
                    new_toi = _toi.atsumeru(self.model, Hyo(c, self.A), ransu.tane(self.master, "問い", 0), range(2))
                    j["問いの模擬の本数"] += 2
                    for c2 in hk.tsuzuke(c, new_toi, sai, st["続けて試す数"] - n_tsuzuke):
                        cands.append(c2)
                        n_tsuzuke += 1
        j["でたらめの候補の数"] += len(cands) - n_kagi_kouho     # でたらめの候補と、続けて試す候補
        # 同じ表を除く（最良と同じ物も）
        seen = {Hyo(best, self.A).shimon()}
        uniq = []
        for c in cands:
            fp = Hyo(c, self.A).shimon()
            if fp not in seen:
                seen.add(fp)
                uniq.append(c)
        j["候補の数"] += len(uniq)
        shin = self._atarashii_katachi(hk, uniq)
        seed = _hy.kumi_no_tane(self.master, "探索", 1 + r // max(1, int(st["組を替える巡"])))
        win = self.erabinuki(best, uniq, seed, machi) if uniq else None
        ireta = False
        if win is not None:
            kseed = _hy.kumi_no_tane(self.master, "探索", 1000000 + r)
            res, bad = self._hyoka([best, uniq[win]], kseed, st["確かめの本数"], machi)
            if 0 in bad:
                self._err({0: bad[0]})
                raise TansakuTomaru("最良の表が評価できない")
            self._err(bad)
            if res[1] is not None:
                d, se, zero = _sa(res[1], res[0], self.batsu, st["目的"])
                if not zero and d + st["確かめのz"] * se < 0.0:
                    j["最良"] = [list(x) for x in uniq[win]]
                    j["入れ替えた数"] += 1
                    ireta = True
                    for na in shin[win]:
                        d_ = j.setdefault("新しい形で入れ替えた", {"17": 0, "20": 0, "19": 0})
                        d_[na] = d_.get(na, 0) + 1
                else:
                    j["確かめで戻した数"] += 1
        j["巡"] = r + 1
        j["鍵の番"] += 1
        if ireta:
            j["変わらない巡"] = 0
            if j["段"] == "仕上げ":
                j["仕上げで変わった"] = True
            self.kyokusen(machi)
        else:
            j["変わらない巡"] += 1
        n_keys = max(1, len(keys))
        if j["段"] == "探索":
            over = st["模擬の上限"] and j["模擬の本数"] >= st["模擬の上限"]
            n_toi = max(1, len(mawasu_kagi))   # 順に回す鍵（問われた鍵）の数
            if j["巡"] >= st["巡の上限"] or over or (keys and j["変わらない巡"] >= 2 * n_toi) or not keys:
                j["段"] = "仕上げ" if st["仕上げ"] else "終わり"
                j["鍵の番"] = 0
                j["仕上げの巡"] = 0
                j["仕上げで変わった"] = False
                j["変わらない巡"] = 0
                j["回した鍵"] = []
        elif j["段"] == "仕上げ":
            if j["鍵の番"] >= max(1, len(j["仕上げの並び"]) if j["仕上げの並び"] else n_keys):   # 決めた並びを 1 巡した
                j["仕上げの巡"] += 1
                if not j["仕上げで変わった"] or j["仕上げの巡"] >= st["仕上げの巡の上限"]:
                    j["段"] = "終わり"
                j["鍵の番"] = 0
                j["仕上げで変わった"] = False
                j["仕上げの並び"] = []
            if not keys:
                j["段"] = "終わり"

    def mawasu(self, made: Optional[float] = None, hozon_saki: Optional[str] = None,
               max_jun: Optional[int] = None, hokku: Any = None) -> str:
        """終わるか、時刻 made（time.monotonic の値）を過ぎるか、max_jun 巡を回すまで、巡を回す。返り: 終わり方。
        hokku は、巡の終わりごとに呼ぶ物（引数は、この島。途中の作戦を残すのに使う。探索の結果には効かない）。"""
        n = 0
        while not self.owatta():
            if made is not None and time.monotonic() >= made:
                return "時間切れ"
            if max_jun is not None and n >= max_jun:
                return "巡の数"
            machi = None if made is None else max(1.0, made - time.monotonic())
            self.jun(machi)
            n += 1
            if hozon_saki:
                self.hozon(hozon_saki)
            if hokku is not None:
                hokku(self)
        return "終わり"

    def kekka(self) -> Dict[str, Any]:
        """結果の要約（表の中身は入れない。表の指紋と行の数だけ）。"""
        j = self.jotai
        rows = self.saiyo()
        return {"探索の版": HAN, "元の種": self.master, "段": j["段"], "巡": j["巡"], "採った表の指紋": Hyo(rows, self.A).shimon(),
                "採った表の行の数": len(rows), "模擬の本数": j["模擬の本数"], "問いの模擬の本数": j["問いの模擬の本数"],
                "候補の数": j["候補の数"], "入れ替えた数": j["入れ替えた数"], "確かめで戻した数": j["確かめで戻した数"],
                "曲線の模擬の本数": j["曲線の模擬の本数"], "全部の模擬の本数": self.zenbu_no_honsu(),
                "始めた時の印": j["始めた時の印"],
                "曲線": j["曲線"], "曲線の欄": ["巡", "模擬の本数", "目的の値", "途中で終えた割合", "全滅のあった割合"],
                "入れ替えた時の模擬の本数": [c[1] for c in j["曲線"][1:]],
                "終えたひと回り": j["終えたひと回り"], "このひと回りで回した鍵の数": len(j["回した鍵"]),
                "鍵を回した候補の数": j["鍵を回した候補の数"], "でたらめの候補の数": j["でたらめの候補の数"],
                "エラー": j["エラー"], "探索の決め": self.st.kiroku(), "形の決め": self.gyo.kiroku(),
                "罰": self.batsu.kiroku(),
                "新しい形の候補": j.get("新しい形の候補"), "新しい形で入れ替えた": j.get("新しい形で入れ替えた"),
                "採った表の新しい形": _hk.atarashii_katachi_no_kazu(rows, self.gyo)}


# ---- 比べる相手のための道具 ---------------------------------------------------------------------
def detarame_na_shuppatsu(model: Any, master: int, gyo: _hk.GyoSettei, hajime: Sequence[tuple],
                          catalog: Sequence[Any] = (), n_toi: int = 4) -> List[tuple]:
    """でたらめな出発点（比べる相手 B4）: 出発点の表で問われた鍵（と一覧の鍵）の半分に、でたらめな選択肢の「いつも」の
    行を置いた表。固定の鍵の行は、出発点のまま残す。種と名前だけで決まる。"""
    A = yakusoku.yomu()
    t = _toi.atsumeru(model, Hyo(hajime, A), ransu.tane(master, "問い", 0), range(n_toi))
    hk = _hk.Henkou(t, gyo, (), catalog)
    sai = _hk.Sai("出発点", master)
    kotei = [tuple(r) for r in hajime if r[0] in gyo.kotei]
    rows = list(kotei)
    keys = list(hk.keys)
    order = ransu.narabi(len(keys), "出発点の鍵", master)
    for p in order[:max(1, len(keys) // 2)]:
        ch = hk.sentaku(keys[p])
        if ch:
            name, n = sai.choice(ch)
            rows = hk.oku(rows, keys[p], name, n)
    while rows and not hk.seigen_ok(rows):
        rows = rows[:-1]
    return rows


def detarame_no_sairyo(nb: Any, model: Any, master: int, settei: TansakuSettei, gyo: _hk.GyoSettei,
                       batsu: _hy.Settei, hajime: Sequence[tuple], catalog: Sequence[Any], yosan: int,
                       machi: Optional[float] = None, made: Optional[float] = None
                       ) -> Tuple[List[tuple], Dict[str, Any]]:
    """同じ模擬の本数（yosan）で、でたらめに作った作戦の中の最良（比べる相手。決め 5: 比べる相手は、これ 1 つだけ。
    同じ計算の量で、でたらめに探すより、探索のやり方が良いかを見るため）。

    作り方: 出発点の表（島と同じ: 通しを終えられる表の、最初のポケモンの行だけを差し替えた表）に、でたらめな変え方を
    1〜8 か所当てた表を、16 個ずつ作り、探索の組（番号 −2）の「確かめの本数」の走りで評価して、罰つきの平均が
    いちばん小さい物を残す。模擬の本数が yosan に達したら終える。
    行の上限の許し（出発点の行の数）は、島と同じに置く（版 0.5。置かないと、出発点が上限を超えるとき、候補が作れない）。
    候補が 1 つも作れない束が KARA_NO_TABA_JOGEN だけ続いたら、止まる（終わり方「候補が作れない」）。
    時刻 made（time.monotonic の値）を過ぎたら、止まる（終わり方「時間切れ」。それまでの最良を返す）。
    """
    A = yakusoku.yomu()
    gyo.kijun_wo_oku([tuple(r) for r in hajime])
    t = _toi.atsumeru(model, Hyo(hajime, A), ransu.tane(master, "問い", 0), range(settei["問いを集める本数"]))
    hk = _hk.Henkou(t, gyo, (), catalog)
    n = settei["確かめの本数"]
    seed = _hy.kumi_no_tane(master, "探索", -2)
    best, best_v = [tuple(r) for r in hajime], None    # type: List[tuple], Optional[float]
    # 数え方（版 0.6。X34 の Z06）: 島の「全部の模擬の本数」と同じに、問われる鍵を集めるシミュレーションも数える
    used = int(settei["問いを集める本数"])
    taba_max = 0
    n_tables = 0
    err = {}    # type: Dict[str, int]
    b = 0
    kara = 0
    owari = "終わり"
    while used < yosan:
        if made is not None and time.monotonic() >= made:
            owari = "時間切れ"
            break
        sai = _hk.Sai("でたらめの最良", master, b)
        b += 1
        batch = []
        for _ in range(16):
            c = hk.detarame([tuple(r) for r in hajime], sai, 1 + sai.below(8))
            if c is not None:
                batch.append(c)
        if not batch:
            kara += 1
            if kara >= KARA_NO_TABA_JOGEN:
                owari = "候補が作れない"
                break
            continue
        kara = 0
        if best_v is None:
            batch = [best] + batch
        res, bad = nb.hyoka(batch, seed, range(n), False, machi)
        used += n * len(batch)
        taba_max = max(taba_max, n * len(batch))
        n_tables += len(batch)
        for kind in bad.values():
            err[kind] = err.get(kind, 0) + 1
            if kind.startswith("Fuseigo"):
                raise TansakuTomaru("Fuseigo")
        for c, r in zip(batch, res):
            if r is None:
                continue
            v = _hy.mokuteki(r, batsu, settei["目的"])
            if best_v is None or v < best_v:
                best, best_v = list(c), v
    return best, {"模擬の本数": used, "全部の模擬の本数": used, "作った表の数": n_tables, "エラー": err, "終わり方": owari,
                  "元の種": master, "束の数": b, "形の決め": gyo.kiroku(),
                  "目標を超えた模擬の本数": max(0, used - yosan), "届かなかった模擬の本数": max(0, yosan - used),
                  "届かなかった割合": max(0, yosan - used) / yosan if yosan > 0 else None,
                  "束 1 つの模擬の本数の最大": taba_max}
