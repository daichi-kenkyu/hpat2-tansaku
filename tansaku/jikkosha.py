# -*- coding: utf-8 -*-
"""人の時間の層（標準の実行者）。区間の模擬の結果を、「誰がやっても同じに数える」時間に直す。

何のためか: ゲームのモデルが返すのは、動作の型ごとの回数と、ゲーム側の時間である。作戦を比べる物差しは、かかった時間
（2026-12-03 の本人の決定: 誰がやっても同じに数える。本人の操作の速さには合わせない。操作の回数そのものは比べない）。
操作を、決まった時間に直して足すのは、時間を出すための計算である。式と、型のまとめ方は、このファイルの 1 か所にだけ書く
（定義がずれないように）。値は、このファイルに書かず、JSON から読む（JSON には「作り物」かどうかの印が要る）。

標準の実行者（形の版 jikkosha-4。2026-12-03 から）:
- 値は、種類ごとに 1 つ（JSON の「下」「中央」「上」の 3 つ。幅つき）。どの位置で数えるかは、作るときに選ぶ（既定は「中央」。
  種類ごとに替えてもよい）。録画から読んだ値・ほかの人の値・文献の値は使わない（値を置くのは統括）。
- 個人の調子・走りごとのばらつき・値の不確かさ・習熟を、引かない（1 回目の jikkosha-3 にあった物を外した）。だから、
  同じ作戦の表・同じゲームの側の乱数なら、人の側は、決定的になる。
- 標準の実行者は、送れる文字は、押して送る（「押すと縮む」印の文字の型は、ゲーム側の時間を引いて、箱ごとに 1 つの時間に
  置き換える）。印の無い文字の型は、ゲーム側の時間 ＋ 応答。どの型が「押すと縮む」かは、構成側の型の表から、統括が
  JSON に書く（1 回目の「早送りが見えた」の項目は、録画から決める物だったので、外した）。
- 歩数の係数の口は残す（値は 1.0 にする。幅を付けたければ、下・上に別の値を置ける）。

形（区間 k）:
    区間の時間 ＝ ゲーム側の時間 G
               ＋ (係数 − 1) × 経路の区間の中の移動の、ゲーム側の時間
               − （縮む文字の型の、ゲーム側の時間）
               ＋ Σ_仮置きの型 仮の値 × 仮置きの回数                           … 組 5 の型だけ
               ＋ 上乗せ × 画面の切り替えの回数
               ＋ 箱の時間 × 縮む箱の数 ＋ 応答 × 縮まない箱の数
               ＋ 入力の時間 × （入力の数 ＋ 確かめの入力の数 × メニューで確かめる数）
               ＋ 考える分 × ターンの数
               ＋ a × 行のある問い ＋ a0 × 行の無い問い ＋ b × 見る行の数
  歩数の係数は、歩行・走行・そのほかで 1 つずつ。約束の結果には、経路の区間の中の時間が歩き方ごとに分かれていないので、
  その区間の歩き方ごとの時間の割合で重みを付けた 1 つの係数を、経路の区間の中の移動の時間に掛ける（係数が 1.0 なら、
  この近似は効かない）。
  人の時間を足さない実行者（ningen=False。比べる相手 B3 ＝ ゲーム側の時間だけで選ぶ）は、G ＋ 仮の値の項だけ。

手順書を見る回数の数え方（yomi）: 1 回目（jikkosha-3）と同じ。問うた並びを「続き」に分け、1 つの続きの中では、鍵ごとに
  1 回だけ数える。続き ＝ 同じ戦闘についての問い（鍵の欄「戦闘」が同じ問い）が続く間、または、戦闘でない同じ鍵の問いが
  続く間。区間をまたいでは続きと見ない。戦闘の中の問いの後に、同じ戦闘の、戦闘の前の問い（トレーナー・並び）が来たら、
  そこで切る（全滅の後の再戦）。
  弱み（統括の決め 3-3 の (a) ＝ この数え方のまま、弱みを書く）: ほかの問いを挟まずに続く別々の戦闘は、1 つの続きになり、
  2 つ目からの戦闘の見る時間が数えられない。(1) 探す・鍛える間の野生との戦闘、(2) 全滅の後の再戦のうち、戦闘の前の問いが
  出ない物。(2) は、全滅しやすい作戦ほど、見る時間が短く見える向きに偏る（大きさは 1 回目の記録の 5-7）。
  種類「並び」の欄に場所の名前が入る問い（「鍛える」の前）は、それだけで 1 つの続きになる。

型のまとめ方（25 の型 → 5 つの組。足した型 other:… は、JSON の「足した型」で、移動・文字・入力・ターン・ゲームだけ、の
どれかに入れる。入れ先が無ければ、評価器を作る所で止まる）:
    組 1 移動     … 歩数（walk_step・run_step・other_step）は係数だけ。人の上乗せは、画面の切り替え 1 回あたり
    組 2 文字     … 箱 1 つあたり。「押すと縮む」印の型は、箱ごとに 1 つの時間（ゲーム側の時間と置き換える）
    組 3 入力     … 入力 1 つあたり（戦闘の中の押す分も、ここ）
    組 4 ターン   … 考える分だけ（押す分は組 3）
    組 5 ゲームだけ … 人の上乗せは 0。時間が仮置き（0 秒）の型には、決まった計算で、仮の値を当てる
"""
import hashlib
import io
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from . import ransu, yakusoku

KATACHI = "jikkosha-4"     # この式の形の版（式か、数え方を変えたら、必ず変える）

# ---- 25 の型 → 組（この 1 か所だけ） -------------------------------------------------------------
KUMI_MEI = {1: "移動", 2: "文字", 3: "入力", 4: "ターン", 5: "ゲームだけ"}
KATA_NO_KUMI = {
    "walk_step": 1, "run_step": 1, "other_step": 1, "face": 1, "transition": 1,
    "text": 2, "battle_text": 2,
    "menu_open": 3, "cursor": 3, "confirm": 3, "back": 3, "choice": 3, "name_char": 3,
    "turn": 4,
    "battle_wild": 5, "battle_trainer": 5, "battle_text_auto": 5, "battle_anim": 5, "ball": 5, "level_up": 5,
    "learn": 5, "evolve": 5, "battle_end": 5, "event": 5, "heal": 5,
}
HOSU = ("walk_step", "run_step", "other_step")          # 歩数の型（係数を掛ける）
KIRIKAE = "transition"                                  # 移動の上乗せの単位
MOJI = ("text", "battle_text")                          # 文字の型（決まった順）
KUMI5 = tuple(t for t in KATA_NO_KUMI if KATA_NO_KUMI[t] == 5)
TASHITA_SAKI = ("移動", "文字", "入力", "ターン", "ゲームだけ")   # 足した型を入れてよい組
EXTRA = "other:"

# 値の名前（並べ替えない。足すときは末尾に）
THETA = ("歩数の係数:walk_step", "歩数の係数:run_step", "歩数の係数:other_step", "移動の上乗せ", "文字の応答",
         "文字の箱", "入力", "ターンの考える分", "見る_a", "見る_a0", "見る_b")
TH_WALK, TH_RUN, TH_OTHER, TH_UWANOSE, TH_OTO, TH_HAKO, TH_NYURYOKU, TH_KANGAERU, TH_A, TH_A0, TH_B = range(11)
ICHI = ("下", "中央", "上")                             # 値の位置（幅の下・中央・上）
KARI_KIMEKATA = ("組5の中央", "型ごと")
KARI_ICHI = {"下": 0.25, "中央": 0.5, "上": 0.75}

# 区間の結果から取り出す量（特徴）の並び。値に依らないので、区間の結果と一緒に覚えておける
(F_G, F_G_SEG, F_GT_WALK, F_GT_RUN, F_GT_OTHER, F_KIRIKAE, F_HAKO_CHIJIMU, F_GT_CHIJIMU, F_HAKO_HOKA, F_NYURYOKU,
 F_TURN, F_TOI, F_TOI0, F_GYO, F_TASHIKAME, F_KARI5, F_KARI_HOKA, F_SHIRANAI) = range(18)
N_TOKUCHO = 18

_R_TRANS, _R_CHIJIMU, _R_HOKA, _R_NYURYOKU, _R_TURN, _R_NASHI = 1, 2, 3, 4, 5, 6
_SENTO = "戦闘"     # 鍵の欄の名前（約束の KINDS）。この欄を持つ種類の問いは、その戦闘の名前でまとめる


def kata_wo_tashikameru(A: Any) -> None:
    """型の表と、このファイルが寄りかかっている約束の形を確かめる（約束が変わったら、ここで止まる）。"""
    if set(KATA_NO_KUMI) != set(A.VOCAB_IDS) or len(A.VOCAB_IDS) != len(KATA_NO_KUMI):
        raise RuntimeError("型の表が、約束の語彙と合わない")
    if (A.N_GT, A.GT_MOVE_SEG, A.GT_MOVE_OFF, A.GT_OTHER, A.GT_TEXT) != (4, 0, 1, 2, 3):
        raise RuntimeError("ゲーム側の時間の区分が、この式の形と合わない")
    if "不明" not in A.TIME_LABELS or A.EXTRA_PREFIX != EXTRA:
        raise RuntimeError("時間の根拠の種類か、足した型の前置きが、約束と合わない")
    for word, name in A.COND_OBS.items():
        if name is not None and name not in A.OBS_WHERE:
            raise RuntimeError("条件の言葉が読む量が、画面の量の語彙に無い")


def _kazu(v: Any, what: str, lo: float = 0.0) -> float:
    if type(v) not in (int, float) or not (v >= lo) or v == float("inf"):
        raise ValueError("実行者モデルの値が使えない: %s" % what)
    return float(v)


def _ichi_wo_yomu(ichi: Union[str, Mapping[str, str], None]) -> Dict[str, str]:
    """値の位置（「中央」など 1 つ、か、名前 → 位置）を、名前ごとの位置にする（書いていない名前は「中央」）。"""
    if ichi is None:
        ichi = "中央"
    if isinstance(ichi, str):
        if ichi not in ICHI:
            raise ValueError("値の位置は %s のどれか" % "・".join(ICHI))
        return {name: ichi for name in THETA}
    out = {name: "中央" for name in THETA}
    for name, pos in dict(ichi).items():
        if name not in out or pos not in ICHI:
            raise ValueError("値の位置の名前か位置が違う")
        out[name] = pos
    return out


class Jikkosha:
    """標準の実行者（値の入れ物と、時間の式）。作った後は変えない。

    ichi … 値の位置。「下」「中央」「上」の 1 つか、名前 → 位置（書いていない名前は「中央」）。
    ningen … 偽なら、人の時間を足さない（ゲーム側の時間 ＋ 仮の値の項だけ。比べる相手 B3）。
    """

    def __init__(self, data: Mapping[str, Any], ningen: bool = True,
                 ichi: Union[str, Mapping[str, str], None] = None):
        want = {"形の版", "作り物", "説明", "値", "確かめの入力の数", "押すと縮む", "足した型", "仮の値"}
        if set(data) != want:
            raise ValueError("実行者モデルの項目が合わない: 余り %s、足りない %s"
                             % (sorted(set(data) - want), sorted(want - set(data))))
        if data["形の版"] != KATACHI:
            raise ValueError("実行者モデルの形の版が違う（%s の形で書く）" % KATACHI)
        if type(data["作り物"]) is not bool:
            raise ValueError("「作り物」は true か false で書く")
        self.tsukurimono = data["作り物"]
        self.setsumei = str(data["説明"])
        if set(data["値"]) != set(THETA):
            raise ValueError("「値」の項目が合わない")
        self.ichi = _ichi_wo_yomu(ichi)
        theta = []
        for name in THETA:
            item = data["値"][name]
            if set(item) != set(ICHI):
                raise ValueError("「値」は、下・中央・上で書く: %s" % name)
            lo, mid, hi = (_kazu(item[p], name) for p in ICHI)
            if not lo <= mid <= hi:
                raise ValueError("「値」は、下 ≦ 中央 ≦ 上: %s" % name)
            theta.append(_kazu(item[self.ichi[name]], name))
        self.th = tuple(theta)                       # 選んだ位置の値（式に入れる）
        self.kakunin = _kazu(data["確かめの入力の数"], "確かめの入力の数")
        tashita = dict(data["足した型"])
        for typ, saki in tashita.items():
            if not typ.startswith(EXTRA) or saki not in TASHITA_SAKI:
                raise ValueError("「足した型」は other:<名前> を、%s のどれかに" % "・".join(TASHITA_SAKI))
        chijimu = dict(data["押すと縮む"])
        moji_all = MOJI + tuple(sorted(t for t in tashita if tashita[t] == "文字"))
        if set(chijimu) != set(moji_all) or any(type(v) is not bool for v in chijimu.values()):
            raise ValueError("「押すと縮む」は、文字の型のすべてに true か false")
        kari = data["仮の値"]
        if set(kari) != {"決め方", "位置"} or kari["決め方"] not in KARI_KIMEKATA or kari["位置"] not in KARI_ICHI:
            raise ValueError("「仮の値」の決め方か位置が違う")
        self.kari_kimekata, self.kari_ichi = kari["決め方"], kari["位置"]
        self.ningen = bool(ningen)
        self._data = json.loads(json.dumps(data, ensure_ascii=False))     # 写し（外で書き換えられても変わらない）
        # 型 → 特徴の役
        role = {KIRIKAE: _R_TRANS, "turn": _R_TURN}
        for t in HOSU + ("face",):
            role[t] = _R_NASHI
        for t in moji_all:
            role[t] = _R_CHIJIMU if chijimu[t] else _R_HOKA
        for t, g in KATA_NO_KUMI.items():
            if g == 3:
                role[t] = _R_NYURYOKU
            elif g == 5:
                role[t] = _R_NASHI
        for t, saki in tashita.items():
            if saki == "入力":
                role[t] = _R_NYURYOKU
            elif saki == "ゲームだけ":
                role[t] = _R_NASHI
            elif saki == "移動":
                role[t] = _R_TRANS
            elif saki == "ターン":
                role[t] = _R_TURN
        self._role = role
        self.tashita = tuple(sorted(tashita))                              # JSON に書いてある、足した型の名前
        A = yakusoku.yomu()
        # 鍵の欄に「戦闘」を持つ種類 → その欄の位置。欄が「戦闘」だけの種類は、戦闘の前の問い（トレーナー・並び）
        self._sento_ran = {kind: fields.index(_SENTO) + 1 for kind, fields in A.KIND_FIELDS.items() if _SENTO in fields}
        self._sento_mae = frozenset(kind for kind, fields in A.KIND_FIELDS.items() if tuple(fields) == (_SENTO,))
        self._matomari = {}    # type: Dict[str, Tuple[str, int]]   鍵 →（続きの名前, 0 ＝ 戦闘でない／1 ＝ 戦闘の前／2 ＝ 戦闘の中）
        self._chijimu = tuple(t for t in moji_all if chijimu[t])          # 縮む文字の型（決まった順）
        self.kumi5 = KUMI5 + tuple(sorted(t for t in tashita if tashita[t] == "ゲームだけ"))
        self._kumi5_no = {t: i for i, t in enumerate(self.kumi5)}

    # ---- 作り方・指紋 ----
    @classmethod
    def yomu(cls, path: str, ningen: bool = True, ichi: Union[str, Mapping[str, str], None] = None) -> "Jikkosha":
        with io.open(path, encoding="utf-8") as f:
            return cls(json.load(f), ningen, ichi)

    def data(self) -> Dict[str, Any]:
        """JSON の中身の写し。"""
        return json.loads(json.dumps(self._data, ensure_ascii=False))

    def spec(self) -> Dict[str, Any]:
        """この実行者モデルを作り直すのに要る物（プロセスの間で渡す形）。kara_spec で戻す。"""
        return {"data": self.data(), "ningen": self.ningen, "ichi": dict(self.ichi)}

    @classmethod
    def kara_spec(cls, spec: Mapping[str, Any]) -> "Jikkosha":
        return cls(spec["data"], spec["ningen"], spec["ichi"])

    def kaeta(self, ningen: Optional[bool] = None, ichi: Union[str, Mapping[str, str], None] = None,
              **kw: Any) -> "Jikkosha":
        """項目を替えた、新しい実行者モデルを返す（自分は変えない）。例: kaeta(ichi="上")、
        kaeta(仮の値={"決め方": …, "位置": "上"})。ichi を渡さなければ、自分の位置のまま。"""
        d = json.loads(json.dumps(self._data, ensure_ascii=False))
        for key, v in kw.items():
            if key not in d:
                raise ValueError("知らない項目: %s" % key)
            d[key] = v
        return Jikkosha(d, self.ningen if ningen is None else ningen, dict(self.ichi) if ichi is None else ichi)

    def shimon(self) -> str:
        """値・位置・形の指紋（見積もりを記録するときに、どの実行者モデルで出したかを残す）。"""
        body = json.dumps({"d": self._data, "ningen": self.ningen, "kumi": KATA_NO_KUMI, "ichi": self.ichi},
                          ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()

    def tokucho_no_kagi(self) -> str:
        """特徴の取り出し方の鍵。これが同じ実行者モデルどうしは、覚えた区間の結果を共有できる。"""
        body = json.dumps({"k": KATACHI, "c": self._data["押すと縮む"], "t": self._data["足した型"],
                           "kumi": KATA_NO_KUMI}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]

    # ---- 区間の結果 → 特徴 ----
    def yomi(self, decisions: Sequence[Tuple[str, str, int, int]], hyo: Any) -> Tuple[int, int, int, int]:
        """問うた並びから、手順書を見る回数を数える: （行のある問い, 行の無い問い, 見る行の数, メニューで確かめる数）。

        メニューで確かめる数は、従った行まで（既定に落ちたなら、その鍵のすべての行）に出てくる、メニューを
        開かないと読めない量の種類の数。同じ続きの中で、後の問いがもっと下の行まで見たら、増えた分だけを足す。
        """
        n_toi = n_toi0 = n_gyo = n_chk = 0
        prev = None
        naka = False  # この続きの中で、戦闘の中の問いが、もうあったか
        seen = {}    # type: Dict[str, int]   この続きの中で数えた鍵 → そこまでに数えた、メニューで確かめる数
        matomari = self._matomari
        for key, _, _, idx in decisions:
            m = matomari.get(key)
            if m is None:
                parts = key.split("/")
                pos = self._sento_ran.get(parts[0])
                if pos is None:
                    m = (key, 0)
                else:
                    m = ("\x1f" + parts[pos], 1 if parts[0] in self._sento_mae else 2)
                matomari[key] = m
            grp, yaku = m
            if grp != prev or (yaku == 1 and naka):
                prev = grp
                seen = {}
                naka = False
            if yaku == 2:
                naka = True
            _, rows, cum = hyo.info(key)
            c = 0 if not rows else (cum[-1] if idx < 0 else cum[rows.index(idx)])
            old = seen.get(key)
            if old is None:
                seen[key] = c
                if rows:
                    n_toi += 1
                    n_gyo += len(rows)
                    n_chk += c
                else:
                    n_toi0 += 1
            elif c > old:
                n_chk += c - old
                seen[key] = c
        return n_toi, n_toi0, n_gyo, n_chk

    def tokucho(self, out: Any, hyo: Any) -> tuple:
        """区間の結果（約束の Outcome）と、その時の作戦の表から、時間の式に入る量を取り出す。"""
        cnt, gtt, unk = out.cnt, out.gt_by_type, out.unknown_cnt
        g = out.game_time
        if len(g) != 4:
            raise RuntimeError("ゲーム側の時間の区分の数が、この式の形と合わない")
        n_tr = n_ch = n_ho = n_ny = n_tu = n_sh = 0
        role = self._role
        for typ, n in cnt.items():
            r = role.get(typ)
            if r is None:
                n_sh += n
            elif r == _R_NYURYOKU:
                n_ny += n
            elif r == _R_HOKA:
                n_ho += n
            elif r == _R_CHIJIMU:
                n_ch += n
            elif r == _R_TURN:
                n_tu += n
            elif r == _R_TRANS:
                n_tr += n
        gt_ch = 0.0
        for typ in self._chijimu:
            gt_ch += gtt.get(typ, 0.0)
        kari5 = ()      # type: tuple
        n_kari_hoka = 0
        if unk:
            pairs = []
            for typ, n in unk.items():
                no = self._kumi5_no.get(typ)
                if no is None:
                    n_kari_hoka += n
                else:
                    pairs.append((no, n))
            pairs.sort()
            kari5 = tuple(pairs)
        n_toi, n_toi0, n_gyo, n_chk = self.yomi(out.decisions, hyo)
        return (g[0] + g[1] + g[2] + g[3], g[0], gtt.get("walk_step", 0.0), gtt.get("run_step", 0.0),
                gtt.get("other_step", 0.0), n_tr, n_ch, gt_ch, n_ho, n_ny, n_tu, n_toi, n_toi0, n_gyo, n_chk,
                kari5, n_kari_hoka, n_sh)

    # ---- 仮置きの型に当てる仮の値 ----
    def kari_no_atai(self, model: Any, A: Any) -> Dict[str, Any]:
        """時間が仮置き（根拠が「不明」で 0 秒）の、組 5 の型に当てる仮の値を、決まった計算で作る。

        計算: そのモデルの時間の定数の表のうち、仮置きでない、組 5 の型（と、強制のイベント）の定数の秒を集め、
        その分位（下 ＝ 下の 4 分の 1、中央、上 ＝ 上の 4 分の 1）を取る。決め方が「型ごと」なら、その型の定数が
        1 つでもあれば、その型の定数だけの分位を使う（無ければ、組 5 全体の分位）。
        中身の値は、プログラムが読むだけである（人は、件数と、仮の値が当たった回数だけを見る）。
        """
        table = model.time_table()
        unknown = A.TIME_LABELS.index("不明")
        ev_ids = set()
        for k in range(model.n_sections()):
            for e in model.events(k):
                ev_ids.add(e.id)
        by_type = {}    # type: Dict[str, List[float]]
        for ident in sorted(table):
            sec, li, _ = table[ident]
            if li == unknown:
                continue
            if ident in ev_ids:
                base = "event"
            elif ident.startswith(EXTRA):
                base = EXTRA + ident[len(EXTRA):].split(":", 1)[0]
            else:
                base = ident.split(":", 1)[0]
                if base in ev_ids:
                    base = "event"
            if base in self._kumi5_no:
                by_type.setdefault(base, []).append(float(sec))
        q = KARI_ICHI[self.kari_ichi]
        every = sorted(v for vs in by_type.values() for v in vs)
        zentai = ransu.bun_i(every, q) if every else 0.0
        per = []
        for typ in self.kumi5:
            vs = sorted(by_type.get(typ, ()))
            per.append(ransu.bun_i(vs, q) if (vs and self.kari_kimekata == "型ごと") else zentai)
        return {"P": tuple(per), "定数の数": len(every), "無い": not every, "決め方": self.kari_kimekata,
                "位置": self.kari_ichi}

    # ---- 特徴 → 時間 ----
    def jikan(self, f: tuple, P: Sequence[float]) -> float:
        """区間の時間（秒）。f は tokucho の返り、P は仮の値。決定的（乱数を引かない）。"""
        t = f[F_G]
        for no, n in f[F_KARI5]:
            t += P[no] * n
        if not self.ningen:
            return t
        th = self.th
        g_seg = f[F_G_SEG]
        if g_seg != 0.0:
            gw, gr, go = f[F_GT_WALK], f[F_GT_RUN], f[F_GT_OTHER]
            den = gw + gr + go
            if den > 0.0:
                t += ((th[TH_WALK] * gw + th[TH_RUN] * gr + th[TH_OTHER] * go) / den - 1.0) * g_seg
        t -= f[F_GT_CHIJIMU]
        return (t + th[TH_UWANOSE] * f[F_KIRIKAE]
                + (th[TH_HAKO] * f[F_HAKO_CHIJIMU] + th[TH_OTO] * f[F_HAKO_HOKA])
                + th[TH_NYURYOKU] * (f[F_NYURYOKU] + self.kakunin * f[F_TASHIKAME])
                + th[TH_KANGAERU] * f[F_TURN]
                + (th[TH_A] * f[F_TOI] + th[TH_A0] * f[F_TOI0] + th[TH_B] * f[F_GYO]))


def haba_no_kumi(jk: Jikkosha) -> List[Tuple[str, Jikkosha]]:
    """操作の時間の幅で評価し直すための、実行者モデルの組（名前, 実行者モデル）。

    並び: 中央（基準）／全部を下／全部を上／名前ごとに 1 つだけ下・上（ほかは中央）／仮の値の位置を下・上。
    下と上が同じ値の名前は、飛ばす（評価しても同じなので）。
    """
    out = [("中央", jk.kaeta(ichi="中央")), ("全部を下", jk.kaeta(ichi="下")), ("全部を上", jk.kaeta(ichi="上"))]
    vals = jk._data["値"]
    for name in THETA:
        if vals[name]["下"] == vals[name]["上"]:
            continue
        for pos in ("下", "上"):
            out.append(("%s:%s" % (name, pos), jk.kaeta(ichi={name: pos})))
    for pos in ("下", "上"):
        out.append(("仮の値:%s" % pos, jk.kaeta(ichi="中央", 仮の値={"決め方": jk.kari_kimekata, "位置": pos})))
    return out
