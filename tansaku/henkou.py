# -*- coding: utf-8 -*-
"""変え方: 作戦の表（行の並び）から、少し違う表（候補）を作る。

何のためか: 探索は、いまの最良の表を少し変えた表を大量に作り、評価して、良くなる物を探す。その「少し変える」所を、
ここ 1 か所にする（依頼文 1 回目 2-3 の (c)、1 回目の記録 9-1）。

材料（モデルの中身は読まない）:
- 集めた問い（toi.Toi）: いまの最良の表で通しを模擬して、問われた鍵・出た選択肢・数の選択肢の上限・境目で見た画面の量。
- 約束の一覧 catalog() の「増やす関係」（Enable）: 「続けて試す」変え方を、どの変更の後に試すかに使う。
- 約束の種類の表（KIND_FIELDS）と、条件の言葉の一覧（CONDITIONS）。
鍵や選択肢の名前は、このファイルに書き込まない（問われた並びと一覧から作る）。

変え方の種類:
  (ア) 置く        … 問われた鍵に「いつも」の行を置く（その鍵の「いつも」の行を替える。数の選択肢は刻みの上の数）
  (イ) 条件つきで置く … 条件の言葉と引数（境目で見た画面の量から）を付けた行を、その鍵の行の先頭に足す
  (ウ) 消す        … 行を 1 つ消す（既定か、下の行に戻る）
  (エ) 入れ替える  … 同じ鍵に合う 2 つの行の順を入れ替える
  (オ) 数を変える  … 数の行の数を、刻みの上で 1 つ上か下へ
  (カ) まとめて置く … 種類と欄の頭が同じ鍵を、「/*」の行 1 つで（表の末尾に足す。前の行が優先のまま）
  (キ) 続けて試す  … 変えた後の模擬で、新しく現れた鍵か選択肢を使う行を、同じ候補に足す（2 段の提案）
どの変え方も、（表, 集めた問い, 一覧, 種と番号）だけで決まる（ransu の、種と名前から決まる数）。だから、同じ種なら同じ候補の
並びになり、働き手の数にも、途中からの再開にも依らない。
行の数の上限（設計の案 6-1）は、ここで守る（上限を超える候補は作らない）。固定の鍵（島の分け方で決めた行）は変えない。
"""
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from . import kirikae, ransu, yakusoku

Row = Tuple[str, str, Any, str, int]
_SENTO = "戦闘"
_SENTO_NO_TSUGI = "相手"       # 条件つきの行を「戦闘と相手」で数えるときの、次の欄の名前（約束の KIND_FIELDS の欄の名前）
# 最初の探索で封じた形の決め（gyo_honban_an_2026-12-03.json）。版 0.7 の形が効いたかを数える時の、比べの物差し
MAE_NO_KATACHI = {"gyo_max": 80, "gyo_tsuika": 40, "joken_max": 3}
# 数の選択肢の刻みの既定（小さい数は細かく、大きい数は粗く。封じる数の 1 つ。上限を超える数は使わず、上限そのものは足す）
KIZAMI_KITEI = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20, 25, 30, 35, 40, 50, 60, 70, 80, 100, 120, 150, 200,
                250, 300, 400, 500, 700, 1000, 1500, 2000, 3000, 5000, 7000, 9999)
# でたらめの変え方で、問われた鍵から選ぶ見込み（残りは、一覧の鍵すべてから選ぶ）。仮の値
TOI_WARIAI = 0.8
# 引数が数の条件の言葉に、境目の量が無いときに使う数（相手への行動の回数など）
_KAISU = (2, 3, 4)


class GyoSettei:
    """作戦の形の上限と、変え方の決め（封じる物の一部）。

    gyo_max        … 表の行の数の上限（全体）
    joken_max      … 1 つの戦闘につき、条件つきの行の数の上限（設計の案 6-1 の案は 3）
    kizami         … 数の選択肢の刻み
    shurui         … 変えてよい種類（None ならすべて。比べる相手 B1 は、寄り道に当たる種類だけ）
    kotei          … 変えない鍵（島の分け方で固定した鍵）
    """

    def __init__(self, gyo_max: int = 80, joken_max: int = 3, kizami: Sequence[int] = KIZAMI_KITEI,
                 gyo_tsuika: int = 0,
                 shurui: Optional[Iterable[str]] = None, kotei: Iterable[str] = (),
                 joken_tani: str = "戦闘", kizami_shurui: Optional[Dict[str, Any]] = None,
                 mawasu_haba: Optional[Dict[str, int]] = None, hajime_te: Optional[Dict[str, Any]] = None,
                 kagi_no_tsuzuki: Optional[Dict[str, Any]] = None):
        """版 0.7（下書き）で足した物（どれも、既定なら版 0.6.3 と同じ動き）:
        joken_tani    … 条件つきの行を数える単位（細目 19）。「戦闘」＝ 前の形（鍵の欄「戦闘」の名前ごと）／
                        「戦闘と相手」＝ 欄「戦闘」の次が「相手」の種類では、（戦闘, 相手）ごとに数える
        kizami_shurui … 種類ごとの数の刻み（細目 20）。値は「1ずつ」か、数の並び。無い種類は kizami のまま
        mawasu_haba   … 種類ごとの、鍵を回す時の数の候補の幅。値 w なら、候補 ＝ 前の刻み（kizami）の上の数 ∪
                        いまの数 ± w の数（1 ずつ）。無い種類は、刻みの上の数を全部
        hajime_te     … 「初めの何手かを別の技（か入れ替え）、その後は基本の技」の候補を、鍵を回す巡でも作る（細目 17）。
                        {"k": [1, 2]} の形（k ＝ 別の手にする、相手 1 体あたりの初めの手の数）。None なら作らない
        """
        if gyo_max < 1 or joken_max < 0:
            raise ValueError("行の数の上限が使えない")
        if joken_tani not in ("戦闘", "戦闘と相手"):
            raise ValueError("条件つきの行を数える単位は 戦闘 か 戦闘と相手")
        self.joken_tani = joken_tani
        self.kizami_shurui = {}   # type: Dict[str, Tuple[int, ...]]   種類 → 刻み（「1ずつ」は空の組で表す）
        for kind, v in (kizami_shurui or {}).items():
            if v == "1ずつ":
                self.kizami_shurui[kind] = ()
            else:
                self.kizami_shurui[kind] = tuple(sorted(set(int(x) for x in v if int(x) >= 1)))
        self.mawasu_haba = {k: int(v) for k, v in (mawasu_haba or {}).items()}
        if any(v < 0 for v in self.mawasu_haba.values()):
            raise ValueError("回す時の幅は 0 以上")
        self.hajime_te = None if not hajime_te else {"k": sorted(set(int(x) for x in hajime_te.get("k", [1])))}
        if self.hajime_te and (not self.hajime_te["k"] or self.hajime_te["k"][0] < 1):
            raise ValueError("初めの手の数は 1 以上")
        # 下書き 4: 鍵を回す巡の続き（{"種類": [...], "先の種類": [...], "数": n}。「種類」の鍵を回した候補に、変えた後に
        # 新しく現れた「先の種類」の鍵の選択肢を使う行を足した候補を、1 巡あたり n 個まで作る。None なら作らない）。
        # 版 0.7.2（決め 16・17）: 「先の種類」を足した（必ず書く）。どちらも「限らない」と書けば、種類を限らない（内では None）
        self.kagi_no_tsuzuki = None
        if kagi_no_tsuzuki:
            _tsuzuki_kensa(kagi_no_tsuzuki)
            self.kagi_no_tsuzuki = {
                "種類": _kagiri(kagi_no_tsuzuki["種類"]), "先の種類": _kagiri(kagi_no_tsuzuki["先の種類"]),
                "数": kagi_no_tsuzuki["数"]}
        self.gyo_max, self.joken_max = int(gyo_max), int(joken_max)
        self.gyo_tsuika = int(gyo_tsuika)     # 出発点の行の数に、足してよい行の数（上限 ＝ max(gyo_max, 出発点 ＋ これ)）
        self.kizami = tuple(sorted(set(int(x) for x in kizami if int(x) >= 1)))
        self.shurui = None if shurui is None else frozenset(shurui)    # type: Optional[FrozenSet[str]]
        self.kotei = frozenset(kotei)
        # 出発点の表が、すでに上限を超えているときの許し（区切り 4。出発点の行の数と、戦闘ごとの条件つきの行の数）。
        # 上限は「決めた数」と「出発点の数」の大きい方になる（出発点が上限を超えると、どの候補も作れなくなるため）
        self.kijun_gyo = 0
        self.kijun_joken = {}   # type: Dict[str, int]
        self.kijun_joken_mae = {}   # type: Dict[str, int]

    def kijun_wo_oku(self, rows: Sequence[Row]) -> None:
        """出発点の表から、許しの数を決める（行の数と、戦闘ごとの条件つきの行の数）。"""
        self.kijun_gyo = len(rows)
        self.kijun_joken = joken_no_kazu(rows, self.joken_tani)
        # 版 0.7.2（X64-20）: 「19 で入れ替えた」を前の単位（戦闘）で数える時の、出発点の許し（単位をそろえる）
        self.kijun_joken_mae = joken_no_kazu(rows, "戦闘")

    def kiroku(self) -> Dict[str, Any]:
        out = {"行の数の上限": self.gyo_max, "出発点に足してよい行の数": self.gyo_tsuika,
               "戦闘ごとの条件つきの行の上限": self.joken_max,
               "刻みの数": len(self.kizami), "変えてよい種類": None if self.shurui is None else sorted(self.shurui),
               "固定の鍵の数": len(self.kotei), "出発点の行の数": self.kijun_gyo,
               "出発点の戦闘ごとの条件つきの行の最大": max(self.kijun_joken.values()) if self.kijun_joken else 0,
               "出発点で条件つきの行の上限を超えていた戦闘の数": sum(1 for v in self.kijun_joken.values()
                                                           if v > self.joken_max)}
        # 版 0.7 で足した決め（既定のままなら書かない。版 0.6.3 と同じ記録にするため）
        if self.joken_tani != "戦闘":
            out["条件つきの行を数える単位"] = self.joken_tani
        if self.kizami_shurui:
            out["種類ごとの刻み"] = {k: ("1ずつ" if not v else list(v)) for k, v in sorted(self.kizami_shurui.items())}
        if self.mawasu_haba:
            out["鍵を回す時の数の幅"] = dict(sorted(self.mawasu_haba.items()))
        if self.hajime_te:
            out["初めの手"] = dict(self.hajime_te)
        if self.kagi_no_tsuzuki:
            out["鍵を回す巡の続き"] = {k: (KAGIRANAI if v is None else v) for k, v in self.kagi_no_tsuzuki.items()}
        if self.kizami != tuple(KIZAMI_KITEI):     # 版 0.7.2（X64-08）: 既定と違う刻みは、数だけでなく中身も記録して照らす
            out["刻み"] = list(self.kizami)
        return out


KAGIRANAI = "限らない"
GYO_KOUMOKU = ("gyo_max", "gyo_tsuika", "joken_max", "kizami", "joken_tani", "kizami_shurui", "mawasu_haba", "hajime_te",
               "kagi_no_tsuzuki", "切り替え", "未定を許す", "説明")


def _seisu(x: Any, lo: int, na: str) -> int:
    if type(x) is not int or x < lo:
        raise ValueError("形の決めの %s は %d 以上の整数" % (na, lo))
    return x


def _shurui_no_na(xs: Any, na: str, kagiranai_ok: bool) -> None:
    """種類の名前の並び（約束の KINDS の名前だけ。空でない。重なり無し）か、「限らない」。"""
    if kagiranai_ok and xs == KAGIRANAI:
        return
    if type(xs) is not list or not xs or any(type(x) is not str for x in xs) or len(set(xs)) != len(xs):
        raise ValueError("形の決めの %s は、種類の名前の並び（空でない）" % na)
    kinds = set(yakusoku.yomu().KIND_NAMES)
    if set(xs) - kinds:
        raise ValueError("形の決めの %s に、約束に無い種類の名前" % na)


def _tsuzuki_kensa(tz: Any) -> None:
    if type(tz) is not dict or set(tz) != {"種類", "先の種類", "数"}:
        raise ValueError("鍵を回す巡の続きは {種類, 先の種類, 数} の 3 つ")
    _shurui_no_na(tz["種類"], "続きの種類", True)
    _shurui_no_na(tz["先の種類"], "続きの先の種類", True)
    _seisu(tz["数"], 1, "続きの数")


def _kagiri(x: Any) -> Optional[List[str]]:
    return None if x == KAGIRANAI else sorted(x)


def gyo_kensa(gd: Any) -> None:
    """作戦の形の決めの JSON の、型・知っている項目・種類の名前・値域を照らす（版 0.7.2。X64-06。どの入口でも、モデルを
    作る前に呼ぶ）。合わなければ ValueError。null・[]・字の真偽・小数・字の種類の並びなどは、どれも止める。"""
    if type(gd) is not dict:
        raise ValueError("作戦の形の決めは JSON の物（{}）")
    if set(gd) - set(GYO_KOUMOKU):
        raise ValueError("作戦の形の決めに無い項目")
    if "gyo_max" in gd:
        _seisu(gd["gyo_max"], 1, "gyo_max")
    if "gyo_tsuika" in gd:
        _seisu(gd["gyo_tsuika"], 0, "gyo_tsuika")
    if "joken_max" in gd:
        _seisu(gd["joken_max"], 0, "joken_max")
    if "kizami" in gd:
        if type(gd["kizami"]) is not list or not gd["kizami"]:
            raise ValueError("形の決めの kizami は、数の並び（空でない）")
        for x in gd["kizami"]:
            _seisu(x, 1, "kizami")
    if "joken_tani" in gd and gd["joken_tani"] not in ("戦闘", "戦闘と相手"):
        raise ValueError("条件つきの行を数える単位は 戦闘 か 戦闘と相手")
    if "kizami_shurui" in gd:
        ks = gd["kizami_shurui"]
        if type(ks) is not dict or not ks:
            raise ValueError("形の決めの kizami_shurui は、種類 → 刻みの物（空でない）")
        _shurui_no_na(list(ks), "kizami_shurui", False)
        for v in ks.values():
            if v == "1ずつ":
                continue
            if type(v) is not list or not v:
                raise ValueError("種類ごとの刻みは「1ずつ」か、数の並び")
            for x in v:
                _seisu(x, 1, "種類ごとの刻み")
    if "mawasu_haba" in gd:
        mh = gd["mawasu_haba"]
        if type(mh) is not dict or not mh:
            raise ValueError("形の決めの mawasu_haba は、種類 → 幅の物（空でない）")
        _shurui_no_na(list(mh), "mawasu_haba", False)
        for v in mh.values():
            _seisu(v, 0, "回す時の幅")
    if "hajime_te" in gd:
        ht = gd["hajime_te"]
        if type(ht) is not dict or set(ht) != {"k"} or type(ht["k"]) is not list or not ht["k"]:
            raise ValueError("形の決めの hajime_te は {\"k\": [数, ...]}")
        for x in ht["k"]:
            _seisu(x, 1, "初めの手の数")
    if "kagi_no_tsuzuki" in gd:
        _tsuzuki_kensa(gd["kagi_no_tsuzuki"])
    if "切り替え" in gd:
        if type(gd["切り替え"]) is not list or any(type(x) is not str for x in gd["切り替え"]):
            raise ValueError("形の決めの 切り替え は、名前の並び")
    if "未定を許す" in gd and type(gd["未定を許す"]) is not bool:
        raise ValueError("形の決めの 未定を許す は、JSON の真偽（true / false）だけ")
    if "説明" in gd and type(gd["説明"]) is not str and not (type(gd["説明"]) is list
                                                          and all(type(x) is str for x in gd["説明"])):
        raise ValueError("形の決めの 説明 は、字か字の並び")


def gyo_settei_kara(gd: Optional[Dict[str, Any]], shurui: Optional[Iterable[str]] = None,
                    kotei: Iterable[str] = ()) -> GyoSettei:
    """作戦の形の決めの JSON（--gyo）から GyoSettei を作る（入口が使う。版 0.7 で 1 か所にした）。
    gd が None ＝ 形の決めを渡さなかった（既定）。渡した物は、gyo_kensa で型と値域を照らす（版 0.7.2）。"""
    if gd is not None:
        gyo_kensa(gd)
    gd = gd or {}
    return GyoSettei(gyo_max=gd.get("gyo_max", 80), joken_max=gd.get("joken_max", 3), gyo_tsuika=gd.get("gyo_tsuika", 0),
                     kizami=gd.get("kizami", KIZAMI_KITEI), shurui=shurui, kotei=kotei,
                     joken_tani=gd.get("joken_tani", "戦闘"), kizami_shurui=gd.get("kizami_shurui"),
                     mawasu_haba=gd.get("mawasu_haba"), hajime_te=gd.get("hajime_te"),
                     kagi_no_tsuzuki=gd.get("kagi_no_tsuzuki"))


def _sento_no_na_A(A: Any, key: str, tani: str = "戦闘") -> Optional[str]:
    parts = key[:-2].split("/") if key.endswith("/*") else key.split("/")
    fields = A.KIND_FIELDS.get(parts[0], ())
    if _SENTO not in fields:
        return None
    pos = fields.index(_SENTO) + 1
    b = parts[pos] if pos < len(parts) else "*"
    if tani == "戦闘と相手" and _SENTO_NO_TSUGI in fields and fields.index(_SENTO_NO_TSUGI) == pos:
        b = b + "/" + (parts[pos + 1] if pos + 1 < len(parts) else "*")
    return b


def joken_no_kazu(rows: Sequence[Row], tani: str = "戦闘") -> Dict[str, int]:
    """戦闘ごとの、条件つきの行の数（「/*」で戦闘の欄が無い行は「*」に数える）。tani が「戦闘と相手」なら、
    欄「戦闘」の次が「相手」の種類は、（戦闘, 相手）ごとに数える（版 0.7）。"""
    A = yakusoku.yomu()
    per = {}   # type: Dict[str, int]
    for key, word, _, _, _ in rows:
        if word == "いつも":
            continue
        b = _sento_no_na_A(A, key, tani)
        if b is not None:
            per[b] = per.get(b, 0) + 1
    return per


def atarashii_katachi_no_kazu(rows: Sequence[Row], st: GyoSettei) -> Dict[str, Any]:
    """表が、版 0.7 で足した形（19・20・17）を使っているかの数（中身は出さない。行の数と、真偽だけ）。"""
    nm = kirikae.namae()["約束の名前"]
    w1, w2, kind_te = nm["相手への最初の行動"], nm["相手への行動が回目以降"], nm["戦闘の手の種類"]
    mae = joken_no_kazu(rows, "戦闘")
    return {"行の数": len(rows),
            "前の上限を超えた行の数": max(0, len(rows) - max(MAE_NO_KATACHI["gyo_max"],
                                                           st.kijun_gyo + MAE_NO_KATACHI["gyo_tsuika"])),
            "前の単位で数えた、戦闘ごとの条件つきの行の最大": max(mae.values()) if mae else 0,
            "前の単位で、条件つきの行が前の上限を超えた戦闘の数": sum(1 for v in mae.values()
                                                              if v > MAE_NO_KATACHI["joken_max"]),
            "初めの手の形の行の数": sum(1 for r in rows if kagi_no_shurui(r[0]) == kind_te and r[1] in (w1, w2)),
            "前の刻みに無い数の行の数": sum(1 for r in rows if r[4] > 0 and kagi_no_shurui(r[0]) in st.kizami_shurui
                                            and r[4] not in KIZAMI_KITEI)}


class Sai:
    """種と名前から決まる、でたらめな数の出どころ（呼ぶ順に番号が進む。同じ種と名前なら、同じ並び）。"""

    def __init__(self, tag: str, *nums: int):
        self.tag, self.nums, self.i = tag, nums, 0

    def u(self) -> float:
        self.i += 1
        return ransu.ichiyo(self.tag, *(self.nums + (self.i,)))

    def below(self, n: int) -> int:
        self.i += 1
        return ransu.miman(n, self.tag, *(self.nums + (self.i,)))

    def choice(self, seq: Sequence[Any]) -> Any:
        return seq[self.below(len(seq))]


def kagi_no_shurui(key: str) -> str:
    return key.split("/", 1)[0]


class Henkou:
    """変え方の道具。1 つの「集めた問い」（いまの最良の表で模擬した物）に対して作る。"""

    def __init__(self, toi: Any, settei: GyoSettei, enables: Sequence[Any] = (), catalog: Sequence[Any] = ()):
        self.A = A = yakusoku.yomu()
        self.toi = toi
        self.st = settei
        # 問われた鍵と選択肢に、一覧（catalog）の鍵と選択肢を足す（まれにしか問われない鍵も、試せるように）。
        # 一覧の行のうち、鍵に「*」が無く、選択肢の名前に「*」が無い物だけを足す（「*」の物は、問われた名前でしか作れない）
        self.sentakushi = {k: dict(v) for k, v in toi.sentakushi.items()}   # type: Dict[str, Dict[str, None]]
        self.kazu = {k: {n: list(l) for n, l in v.items()} for k, v in toi.kazu.items()}
        order = list(toi.kagi())
        for e in catalog:
            key = e.key
            if "*" in key:
                continue
            try:
                A.parse_key(key)
            except Exception:
                continue
            names = self.sentakushi.setdefault(key, {})
            nums = self.kazu.setdefault(key, {})
            for o in e.options:
                if type(o) is str:
                    if "*" not in o:
                        names.setdefault(o, None)
                elif type(o) is tuple and len(o) == 2 and type(o[1]) is int and o[1] >= 1:
                    nums.setdefault(o[0], [o[1], o[1]])
            if key not in order:
                order.append(key)
        if kirikae.kisoku().get("除く選択肢"):     # 版 0.7: 比べの切り替えで除く選択肢は、候補に使わない
            for key in list(self.sentakushi):
                kind = kagi_no_shurui(key)
                self.sentakushi[key] = {n: None for n in self.sentakushi[key] if not kirikae.nozoku(kind, n)}
        self.keys =[k for k in order if self._kaeteyoi(k) and (self.sentakushi.get(k) or self.kazu.get(k))]
        # 問われた鍵（いまの最良で実際に問われた物）。でたらめの変え方は、主にここから選ぶ（区切り 4。本物のモデルでは、
        # 一覧の鍵が問われた鍵の約 8 倍あり、一覧からだけの鍵を変えても、たいてい差がちょうど 0 で、候補がむだになるため）
        asked = set(toi.kagi())
        self.toikeys = [k for k in self.keys if k in asked]
        self.toi_wariai = TOI_WARIAI
        self._enables = list(enables)
        self._sento_ran = {kind: fields.index(_SENTO) + 1 for kind, fields in A.KIND_FIELDS.items() if _SENTO in fields}
        # 版 0.7: 相手の欄の位置（条件つきの行を「戦闘と相手」で数えるとき）と、初めの手の候補の名前
        self._aite_ran = {kind: fields.index(_SENTO_NO_TSUGI) + 1 for kind, fields in A.KIND_FIELDS.items()
                          if _SENTO in fields and _SENTO_NO_TSUGI in fields
                          and fields.index(_SENTO_NO_TSUGI) == fields.index(_SENTO) + 1}
        self._te = None    # type: Optional[Dict[str, Any]]
        if settei.hajime_te:
            nm = kirikae.namae()["約束の名前"]
            for w in (nm["相手への最初の行動"], nm["相手への行動が回目以降"]):
                if w not in A.COND_WORDS:
                    raise ValueError("初めの手の条件の言葉が、約束に無い")
            if nm["戦闘の手の種類"] not in A.KIND_FIELDS:
                raise ValueError("戦闘の手の種類の名前が、約束に無い")
            self._te = dict(nm)
        # 鍵を回す巡で作った、版 0.7 の候補（17 ＝ 初めの手、20 ＝ 前の刻みに無い数）。効いたかを数えるため（結果には効かない）
        self.kouho_17 = []   # type: List[List[Row]]
        self.kouho_20 = []   # type: List[List[Row]]
        self.kouho_tz = []   # type: List[List[Row]]   下書き 4: 鍵を回す巡の続きの候補（tansaku.py が足す）

    # ---- 小さな道具 ----
    def _kaeteyoi(self, key: str) -> bool:
        if key in self.st.kotei:
            return False
        return self.st.shurui is None or kagi_no_shurui(key) in self.st.shurui

    def kizami(self, hi: int, key: Optional[str] = None) -> List[int]:
        """数の選択肢の刻み（1 以上、hi 以下。hi そのものを足す）。版 0.7: 鍵の種類に、種類ごとの刻みがあれば、それを使う。"""
        k = None if key is None else self.st.kizami_shurui.get(kagi_no_shurui(key))
        if k is None:
            base = self.st.kizami
        elif not k:                       # 「1ずつ」
            return list(range(1, hi + 1))
        else:
            base = k
        out = [x for x in base if x <= hi]
        if hi >= 1 and (not out or out[-1] != hi):
            out.append(hi)
        return out

    def _mae_no_kizami(self, hi: int) -> List[int]:
        out = [x for x in self.st.kizami if x <= hi]
        if hi >= 1 and (not out or out[-1] != hi):
            out.append(hi)
        return out

    def sentaku(self, key: str, rows: Optional[Sequence[Row]] = None) -> List[Tuple[str, int]]:
        """その鍵で選べる（選択肢の名前, 数）の並び。数の選択肢は刻みの上の数。

        版 0.7: rows を渡し（鍵を回す巡）、その種類に「鍵を回す時の数の幅」w があれば、数の候補は、前の刻み（kizami）の
        上の数と、いまの数（その鍵の「いつも」の行の数）± w の数（1 ずつ）だけにする（数の候補が増えすぎないため）。"""
        out = [(name, 0) for name in self.sentakushi.get(key, {})]
        w = None if rows is None else self.st.mawasu_haba.get(kagi_no_shurui(key))
        for name, lim in sorted(self.kazu.get(key, {}).items()):
            hi = lim[1]
            if w is None:
                nums = self.kizami(hi, key)
            else:
                ima = [r[4] for r in rows if r[0] == key and r[1] == "いつも" and r[3] == name and r[4] > 0]
                s = set(self._mae_no_kizami(hi))
                for c in ima:
                    s.update(x for x in range(c - w, c + w + 1) if 1 <= x <= hi)
                nums = sorted(s)
            for n in nums:
                out.append((name, n))
        return out

    def _sento_no_na(self, key: str) -> Optional[str]:
        parts = key[:-2].split("/") if key.endswith("/*") else key.split("/")
        pos = self._sento_ran.get(parts[0])
        if pos is None:
            return None
        b = parts[pos] if pos < len(parts) else "*"
        if self.st.joken_tani == "戦闘と相手" and parts[0] in self._aite_ran:
            p2 = self._aite_ran[parts[0]]
            b = b + "/" + (parts[p2] if p2 < len(parts) else "*")
        return b

    def seigen_ok(self, rows: Sequence[Row]) -> bool:
        """行の数の上限（全体と、戦闘ごとの条件つきの行）を守っているか。"""
        st = self.st
        if len(rows) > max(st.gyo_max, st.kijun_gyo + st.gyo_tsuika):
            return False
        per = {}   # type: Dict[str, int]
        for key, word, _, _, _ in rows:
            if word == "いつも":
                continue
            b = self._sento_no_na(key)
            if b is None:
                continue
            per[b] = per.get(b, 0) + 1
            if per[b] > st.joken_max and per[b] > st.kijun_joken.get(b, 0):
                return False
        return True

    def _kotei_no_gyo(self, row: Row) -> bool:
        return row[0] in self.st.kotei

    # ---- (ア) 置く ----
    def oku(self, rows: Sequence[Row], key: str, name: str, n: int) -> List[Row]:
        """その鍵の「いつも」の行（鍵がちょうど同じ物）を消し、（鍵, いつも, 選択肢, 数）を表の末尾に足す。"""
        out = [r for r in rows if not (r[0] == key and r[1] == "いつも")]
        out.append((key, "いつも", None, name, n))
        return out

    def kesu_kagi(self, rows: Sequence[Row], key: str) -> List[Row]:
        """その鍵の、鍵がちょうど同じ行を、全部消す（既定に戻す）。"""
        return [r for r in rows if r[0] != key]

    def kagi_no_kouho(self, rows: Sequence[Row], key: str) -> List[List[Row]]:
        """1 つの鍵について、選べる物を全部試す候補（仕上げと、鍵を 1 つずつ回す形）。既定に戻す候補も入れる。"""
        out = []
        mae = set()     # 前の刻みに無い数の候補（20 の効きを数えるため）
        for name, n in self.sentaku(key, rows):
            c = self.oku(rows, key, name, n)
            out.append(c)
            if n > 0 and n not in self._mae_no_kizami(self._jogen(key, name) or n):
                mae.add(id(c))
        if any(r[0] == key for r in rows):
            out.append(self.kesu_kagi(rows, key))
        out = [c for c in out if self.seigen_ok(c)]
        self.kouho_20 = [c for c in out if id(c) in mae]
        te = self.hajime_te_no_kouho(rows, key)
        self.kouho_17 = te
        return out + te

    # ---- 版 0.7: 初めの何手かを別の手にして、その後は基本の手（細目 17） ----
    def _kihon_no_te(self, rows: Sequence[Row], key: str, names: List[str]) -> Optional[str]:
        """その鍵の、いまの基本の手（鍵がちょうど同じ「いつも」の行の選択肢。無ければ、約束の既定を、集めた選択肢の
        並びに当てた物。決められなければ None）。"""
        for r in rows:
            if r[0] == key and r[1] == "いつも":
                return r[3]
        try:
            return self.A.default_of(kagi_no_shurui(key), names)
        except Exception:
            return None

    def hajime_te_no_kouho(self, rows: Sequence[Row], key: str) -> List[List[Row]]:
        """「戦闘の手」の鍵について、初めの k 手を別の手（前置きが決めた物 ＝ 技か入れ替え）にし、その後は基本の手、の候補。

        k ＝ 1: 条件「相手への最初の行動」の行（→ 別の手）を、その鍵の行の先頭に 1 つ足す（後は、いまの行か既定）。
        k ≧ 2: 「相手への行動が回目以降 k＋1」→ 基本の手、「いつも」→ 別の手、の 2 行を、その鍵の行の先頭に足す。
        基本の手が決められない鍵では、k ≧ 2 を作らない。上限（行の数・条件つきの行）を超える候補は作らない。"""
        te = self._te
        if not te or self.st.hajime_te is None or kagi_no_shurui(key) != te["戦闘の手の種類"] or not self._kaeteyoi(key):
            return []
        names = list(self.sentakushi.get(key, {}))
        alts = [n for n in names if any(n.startswith(p) for p in te["初めの手の選択肢の前置き"])]
        base = self._kihon_no_te(rows, key, names)
        pol = self.A.Policy(rows)
        idx = pol.rows_for(key)
        pos = idx[0] if idx else len(rows)
        out = []
        for k in self.st.hajime_te["k"]:
            for alt in alts:
                if alt == base:
                    continue
                if k == 1:
                    c = list(rows[:pos]) + [(key, te["相手への最初の行動"], None, alt, 0)] + list(rows[pos:])
                else:
                    if base is None:
                        continue
                    c = list(rows[:pos]) + [(key, te["相手への行動が回目以降"], k + 1, base, 0),
                                            (key, "いつも", None, alt, 0)] + list(rows[pos:])
                if self.seigen_ok(c):
                    out.append(c)
        return out

    # ---- (イ) 条件つきで置く ----
    def _joken_no_kouho(self, key: str) -> List[Tuple[str, Any]]:
        A = self.A
        kind = kagi_no_shurui(key)
        sento = self._sento_no_na(key) not in (None, "*") and kind in self._sento_ran
        out = []   # type: List[Tuple[str, Any]]
        for word, arg_kind, obs in A.CONDITIONS:
            if word == "いつも":
                continue
            where = A.OBS_WHERE.get(obs) if obs is not None else None
            if where == "戦闘" or obs == "相手への行動の回数":
                if kind != "戦闘の手":
                    continue
            if obs == "この相手との全滅の回数" and not sento:
                continue
            if arg_kind is None:
                out.append((word, None))
            elif arg_kind == "int":
                if obs == "先頭のレベル":
                    vals = sorted(set(v + 1 for v in self.toi.mieta_atai("先頭のレベル")))
                elif obs == "所持金":
                    vals = sorted(set(self.toi.mieta_atai("所持金")))
                else:
                    vals = list(_KAISU)
                for v in vals:
                    out.append((word, v))
            else:
                if obs == "手持ちの種類":
                    names = self.toi.mieta_atai("手持ちの種類")
                elif word == "道具を持っている":
                    names = self.toi.mieta_atai("道具")
                else:
                    names = []          # 相手が使った技は、境目の量に出ないので、材料が無い（使わない）
                for s in names:
                    out.append((word, s))
        return out

    def joken_tsuki(self, rows: Sequence[Row], key: str, word: str, arg: Any, name: str, n: int) -> List[Row]:
        """条件つきの行を、その鍵に合う行の先頭（無ければ表の末尾）に足す。"""
        A = self.A
        pol = A.Policy(rows)
        idx = pol.rows_for(key)
        pos = idx[0] if idx else len(rows)
        out = list(rows)
        out.insert(pos, (key, word, arg, name, n))
        return out

    # ---- でたらめに 1〜3 か所 ----
    def detarame(self, rows: Sequence[Row], sai: Sai, n_ops: int) -> Optional[List[Row]]:
        """表を n_ops か所変えた候補（上限を超えたら None）。"""
        out = list(rows)
        for _ in range(n_ops):
            nxt = self._hitotsu(out, sai)
            if nxt is None:
                return None
            out = nxt
        return out if self.seigen_ok(out) else None

    def _kagi_wo_erabu(self, sai: Sai) -> str:
        """でたらめの変え方の鍵: 見込み toi_wariai で問われた鍵から、残りは一覧の鍵すべてから。"""
        if self.toikeys and self.toikeys != self.keys and sai.u() < self.toi_wariai:
            return sai.choice(self.toikeys)
        return sai.choice(self.keys)

    def _hitotsu(self, rows: List[Row], sai: Sai) -> Optional[List[Row]]:
        x = sai.u()
        keys = self.keys
        if not keys:
            return None
        kaeru = [i for i, r in enumerate(rows) if not self._kotei_no_gyo(r) and self._kaeteyoi_gyo(r)]
        if x < 0.45 or not kaeru:                                    # (ア)
            key = self._kagi_wo_erabu(sai)
            ch = self.sentaku(key)
            if not ch:
                return None
            name, n = sai.choice(ch)
            return self.oku(rows, key, name, n)
        if x < 0.62:                                                 # (イ)
            key = self._kagi_wo_erabu(sai)
            conds = self._joken_no_kouho(key)
            ch = self.sentaku(key)
            if not conds or not ch:
                return None
            word, arg = sai.choice(conds)
            name, n = sai.choice(ch)
            return self.joken_tsuki(rows, key, word, arg, name, n)
        if x < 0.74:                                                 # (ウ)
            i = sai.choice(kaeru)
            return rows[:i] + rows[i + 1:]
        if x < 0.80:                                                 # (エ)
            i = sai.choice(kaeru)
            pol = self.A.Policy(rows)
            same = [j for j in kaeru if j != i and self._onaji_kagi_ni_au(pol, rows, i, j)]
            if not same:
                return None
            j = sai.choice(same)
            out = list(rows)
            out[i], out[j] = out[j], out[i]
            return out
        if x < 0.90:                                                 # (オ)
            nums = [i for i in kaeru if rows[i][4] > 0]
            if not nums:
                return None
            i = sai.choice(nums)
            key, word, arg, name, n = rows[i]
            lim = self._jogen(key, name)
            if lim is None:
                return None
            grid = self.kizami(lim, key)
            pos = min(range(len(grid)), key=lambda g: (abs(grid[g] - n), g))
            pos = max(0, min(len(grid) - 1, pos + (1 if sai.u() < 0.5 else -1)))
            out = list(rows)
            out[i] = (key, word, arg, name, grid[pos])
            return out
        return self.matomete(rows, sai)                              # (カ)

    def _kaeteyoi_gyo(self, row: Row) -> bool:
        key = row[0]
        return self.st.shurui is None or kagi_no_shurui(key) in self.st.shurui

    def _onaji_kagi_ni_au(self, pol: Any, rows: Sequence[Row], i: int, j: int) -> bool:
        """行 i と行 j が、どれかの問われた鍵に、両方とも合うか。"""
        for key in self.keys:
            idx = pol.rows_for(key)
            if i in idx and j in idx:
                return True
        return False

    def _jogen(self, key: str, name: str) -> Optional[int]:
        """数の選択肢の上限（行の鍵が /* なら、合う問われた鍵の中の最大）。"""
        if key.endswith("/*"):
            pre = key[:-1]
            lims = [lim[1] for k, d in self.kazu.items() if k.startswith(pre) for nm, lim in d.items() if nm == name]
            return max(lims) if lims else None
        lim = self.kazu.get(key, {}).get(name)
        return None if lim is None else lim[1]

    # ---- (カ) まとめて置く ----
    def matomete(self, rows: Sequence[Row], sai: Sai) -> Optional[List[Row]]:
        A = self.A
        groups = {}    # type: Dict[str, List[str]]   「/*」の行の鍵 → その下の問われた鍵
        for key in self.keys:
            parts = key.split("/")
            n_f = len(A.KIND_FIELDS[parts[0]])
            for m in range(0, n_f):
                groups.setdefault("/".join(parts[:m + 1]) + "/*", []).append(key)
        cand = sorted(k for k, v in groups.items() if len(v) >= 2)
        if not cand:
            return None
        wide = sai.choice(cand)
        names = {}   # type: Dict[str, None]
        for key in groups[wide]:
            for name in self.sentakushi.get(key, {}):
                names.setdefault(name, None)
        if not names:
            return None
        name = sai.choice(sorted(names))
        out = [r for r in rows if not (r[0] == wide and r[1] == "いつも")]
        if sai.u() < 0.5:     # 下の鍵の「いつも」の行も消して、まとめた行を効かせる
            under = set(groups[wide])
            out = [r for r in out if not (r[0] in under and r[1] == "いつも" and not self._kotei_no_gyo(r))]
        out.append((wide, "いつも", None, name, 0))
        return out

    # ---- (キ) 続けて試す ----
    def tsuzukeru_ka(self, before: Sequence[Row], after: Sequence[Row]) -> bool:
        """変えた行が、一覧の「増やす関係」の元に当たるか（続けて試す変え方を作るかの選び）。"""
        diff = set(after) - set(before)
        if not diff:
            return False
        for key, _, _, name, _ in diff:
            for e in self._enables:
                if _au(e.src_key, key) and (e.src_option == name or (e.src_option.endswith("*")
                                                                      and name.startswith(e.src_option[:-1]))):
                    return True
        return False

    def tsuzuke(self, after: Sequence[Row], new_toi: Any, sai: Sai, n_max: int = 2) -> List[List[Row]]:
        """変えた後の模擬で、新しく現れた（鍵, 選択肢）を使う行を 1 つ足した候補を、n_max 個まで返す。"""
        base = self
        new = []   # type: List[Tuple[str, str, int]]
        for key in new_toi.kagi():
            if not self._kaeteyoi(key):
                continue
            old_names = base.sentakushi.get(key, {})
            kind = kagi_no_shurui(key)
            for name in new_toi.sentakushi[key]:
                # 版 0.7.2（X64-02）: 比べの切り替えで除く選択肢は、「新しく現れた」に入れない（切り替えが無ければ、いつも偽）
                if name not in old_names and not kirikae.nozoku(kind, name):
                    new.append((key, name, 0))
            old_nums = base.kazu.get(key, {})
            for name, lim in sorted(new_toi.kazu[key].items()):
                if name not in old_nums:
                    grid = self.kizami(lim[1], key)
                    new.append((key, name, grid[len(grid) // 2]))
        out = []
        if not new:
            return out
        order = ransu.narabi(len(new), sai.tag, *(sai.nums + (sai.i + 1,)))
        sai.i += 1
        for p in order[:n_max]:
            key, name, n = new[p]
            c = self.oku(after, key, name, n)
            if self.seigen_ok(c):
                out.append(c)
        return out

    # ---- 版 0.7.2: 鍵を回す巡の続き（決め 15〜17。X64-01・02・10・11） ----
    def mae_ni_oku(self, rows: Sequence[Row], key: str, name: str, n: int) -> List[Row]:
        """その鍵の「いつも」の行（鍵がちょうど同じ物）を消し、（鍵, いつも, 選択肢, 数）を、その鍵に先に当たる行
        （例「技を覚える/*」の行）より前に入れる（当たる行が無ければ、表の末尾）。約束の Policy は、表の順で最初に当たる行を
        取るので、末尾に置くと、先の「/*」の行に隠れて使われない（X64-01）。"""
        out = [r for r in rows if not (r[0] == key and r[1] == "いつも")]
        idx = self.A.Policy(out).rows_for(key)
        pos = idx[0] if idx else len(out)
        out.insert(pos, (key, "いつも", None, name, n))
        return out

    def kagi_tsuzuke(self, after: Sequence[Row], kaeta_key: str, new_toi: Any, sai: Sai,
                     saki: Optional[FrozenSet[str]]) -> List[List[Row]]:
        """鍵 kaeta_key を変えた候補 after の、続きの候補の並び（でたらめな順。上限を超える物と同じ表は除く。数では切らない。
        枠の割り当ては tansaku.py が、変えた候補をまたいで順に 1 つずつ行う ＝ 決め 16）。

        足すのは、変えた後の模擬（new_toi）で、いまの最良の問いと一覧に無かった（鍵, 選択肢）のうち:
        - 鍵の種類が saki（先の種類。None ＝ 限らない）に入る物（決め 17 の (1): 本番の案は「技を覚える」だけ）
        - 既定と同じ選択肢でない物（既定の行を足しても、表は変わらない。例「覚えない」）
        - 比べの切り替えで除く選択肢でない物（X64-02）
        - 変えた鍵そのものでない物（最初の変更の行を上書きしない。X64-01）
        行は mae_ni_oku で、先に当たる行より前に入れる。"""
        A = self.A
        new = []   # type: List[Tuple[str, str, int]]
        for key in new_toi.kagi():
            kind = kagi_no_shurui(key)
            if key == kaeta_key or not self._kaeteyoi(key) or (saki is not None and kind not in saki):
                continue
            old_names = self.sentakushi.get(key, {})
            names_all = list(new_toi.sentakushi[key])
            try:
                kitei = A.default_of(kind, names_all) if names_all else None
            except Exception:
                kitei = None
            for name in names_all:
                if name in old_names or name == kitei or kirikae.nozoku(kind, name):
                    continue
                new.append((key, name, 0))
            old_nums = self.kazu.get(key, {})
            for name, lim in sorted(new_toi.kazu[key].items()):
                if name not in old_nums:
                    grid = self.kizami(lim[1], key)
                    new.append((key, name, grid[len(grid) // 2]))
        out = []   # type: List[List[Row]]
        if not new:
            return out
        order = ransu.narabi(len(new), sai.tag, *(sai.nums + (sai.i + 1,)))
        sai.i += 1
        seen = set()
        for p in order:
            key, name, n = new[p]
            c = self.mae_ni_oku(after, key, name, n)
            t = tuple(tuple(r) for r in c)
            if t in seen or not self.seigen_ok(c):
                continue
            seen.add(t)
            out.append(c)
        return out


def junban_ni_wariateru(narabi: Sequence[Sequence[Any]], n: int, master: int, jun: int) -> List[Any]:
    """続きの枠（n 個）を、新しい物を出した変えた候補（narabi の 1 つずつ ＝ その候補の続きの並び）に、1 つずつ順に
    割り当てる（版 0.7.2。決め 16。X64-10: 1 つの候補が使い切らない）。候補の順は、種と巡から決まる（ransu。でたらめの
    候補と別の名前）。どの候補にも残りが無くなるか、n 個になったら終わる。"""
    out = []   # type: List[Any]
    if not narabi or n < 1:
        return out
    jun_no = ransu.narabi(len(narabi), "鍵の続きの順", master, jun)
    pos = [0] * len(narabi)
    while len(out) < n and any(pos[p] < len(narabi[p]) for p in jun_no):
        for p in jun_no:
            if len(out) >= n:
                break
            if pos[p] < len(narabi[p]):
                out.append(narabi[p][pos[p]])
                pos[p] += 1
    return out


def _au(pat: str, key: str) -> bool:
    """一覧の鍵（末尾に /* を書いてよい）が、行の鍵に合うか。"""
    if pat.endswith("/*"):
        return key.startswith(pat[:-1]) or key == pat
    return pat == key


def detarame_na_hajime(toi: Any, settei: GyoSettei, sai: Sai, n_gyo: int) -> List[Row]:
    """でたらめな出発点（比べる相手 B4）: 問われた鍵から n_gyo 個を選び、それぞれに、でたらめな選択肢の「いつも」の行。"""
    h = Henkou(toi, settei)
    keys = list(h.keys)
    rows = []   # type: List[Row]
    if not keys:
        return rows
    order = ransu.narabi(len(keys), sai.tag, *(sai.nums + (0,)))
    for p in order[:n_gyo]:
        ch = h.sentaku(keys[p])
        if ch:
            name, n = sai.choice(ch)
            rows.append((keys[p], "いつも", None, name, n))
    return rows if h.seigen_ok(rows) else rows[:settei.gyo_max]
