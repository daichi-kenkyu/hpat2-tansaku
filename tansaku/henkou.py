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

from . import ransu, yakusoku

Row = Tuple[str, str, Any, str, int]
_SENTO = "戦闘"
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
                 shurui: Optional[Iterable[str]] = None, kotei: Iterable[str] = ()):
        if gyo_max < 1 or joken_max < 0:
            raise ValueError("行の数の上限が使えない")
        self.gyo_max, self.joken_max = int(gyo_max), int(joken_max)
        self.gyo_tsuika = int(gyo_tsuika)     # 出発点の行の数に、足してよい行の数（上限 ＝ max(gyo_max, 出発点 ＋ これ)）
        self.kizami = tuple(sorted(set(int(x) for x in kizami if int(x) >= 1)))
        self.shurui = None if shurui is None else frozenset(shurui)    # type: Optional[FrozenSet[str]]
        self.kotei = frozenset(kotei)
        # 出発点の表が、すでに上限を超えているときの許し（区切り 4。出発点の行の数と、戦闘ごとの条件つきの行の数）。
        # 上限は「決めた数」と「出発点の数」の大きい方になる（出発点が上限を超えると、どの候補も作れなくなるため）
        self.kijun_gyo = 0
        self.kijun_joken = {}   # type: Dict[str, int]

    def kijun_wo_oku(self, rows: Sequence[Row]) -> None:
        """出発点の表から、許しの数を決める（行の数と、戦闘ごとの条件つきの行の数）。"""
        self.kijun_gyo = len(rows)
        self.kijun_joken = joken_no_kazu(rows)

    def kiroku(self) -> Dict[str, Any]:
        return {"行の数の上限": self.gyo_max, "出発点に足してよい行の数": self.gyo_tsuika,
                "戦闘ごとの条件つきの行の上限": self.joken_max,
                "刻みの数": len(self.kizami), "変えてよい種類": None if self.shurui is None else sorted(self.shurui),
                "固定の鍵の数": len(self.kotei), "出発点の行の数": self.kijun_gyo,
                "出発点の戦闘ごとの条件つきの行の最大": max(self.kijun_joken.values()) if self.kijun_joken else 0,
                "出発点で条件つきの行の上限を超えていた戦闘の数": sum(1 for v in self.kijun_joken.values()
                                                            if v > self.joken_max)}


def _sento_no_na_A(A: Any, key: str) -> Optional[str]:
    parts = key[:-2].split("/") if key.endswith("/*") else key.split("/")
    fields = A.KIND_FIELDS.get(parts[0], ())
    if _SENTO not in fields:
        return None
    pos = fields.index(_SENTO) + 1
    return parts[pos] if pos < len(parts) else "*"


def joken_no_kazu(rows: Sequence[Row]) -> Dict[str, int]:
    """戦闘ごとの、条件つきの行の数（「/*」で戦闘の欄が無い行は「*」に数える）。"""
    A = yakusoku.yomu()
    per = {}   # type: Dict[str, int]
    for key, word, _, _, _ in rows:
        if word == "いつも":
            continue
        b = _sento_no_na_A(A, key)
        if b is not None:
            per[b] = per.get(b, 0) + 1
    return per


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
        self.keys = [k for k in order if self._kaeteyoi(k) and (self.sentakushi.get(k) or self.kazu.get(k))]
        # 問われた鍵（いまの最良で実際に問われた物）。でたらめの変え方は、主にここから選ぶ（区切り 4。本物のモデルでは、
        # 一覧の鍵が問われた鍵の約 8 倍あり、一覧からだけの鍵を変えても、たいてい差がちょうど 0 で、候補がむだになるため）
        asked = set(toi.kagi())
        self.toikeys = [k for k in self.keys if k in asked]
        self.toi_wariai = TOI_WARIAI
        self._enables = list(enables)
        self._sento_ran = {kind: fields.index(_SENTO) + 1 for kind, fields in A.KIND_FIELDS.items() if _SENTO in fields}

    # ---- 小さな道具 ----
    def _kaeteyoi(self, key: str) -> bool:
        if key in self.st.kotei:
            return False
        return self.st.shurui is None or kagi_no_shurui(key) in self.st.shurui

    def kizami(self, hi: int) -> List[int]:
        """数の選択肢の刻み（1 以上、hi 以下。hi そのものを足す）。"""
        out = [x for x in self.st.kizami if x <= hi]
        if hi >= 1 and (not out or out[-1] != hi):
            out.append(hi)
        return out

    def sentaku(self, key: str) -> List[Tuple[str, int]]:
        """その鍵で選べる（選択肢の名前, 数）の並び。数の選択肢は刻みの上の数。"""
        out = [(name, 0) for name in self.sentakushi.get(key, {})]
        for name, lim in sorted(self.kazu.get(key, {}).items()):
            for n in self.kizami(lim[1]):
                out.append((name, n))
        return out

    def _sento_no_na(self, key: str) -> Optional[str]:
        parts = key[:-2].split("/") if key.endswith("/*") else key.split("/")
        pos = self._sento_ran.get(parts[0])
        if pos is None:
            return None
        return parts[pos] if pos < len(parts) else "*"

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
        for name, n in self.sentaku(key):
            out.append(self.oku(rows, key, name, n))
        if any(r[0] == key for r in rows):
            out.append(self.kesu_kagi(rows, key))
        return [c for c in out if self.seigen_ok(c)]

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
            grid = self.kizami(lim)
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
            for name in new_toi.sentakushi[key]:
                if name not in old_names:
                    new.append((key, name, 0))
            old_nums = base.kazu.get(key, {})
            for name, lim in sorted(new_toi.kazu[key].items()):
                if name not in old_nums:
                    grid = self.kizami(lim[1])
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
