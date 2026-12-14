# -*- coding: utf-8 -*-
"""作戦の表を、探索の側で持つ形（約束の Policy を包む）。

何のためか:
- 表を読むプログラムは、約束の Policy だけである（どの行に従うかは、ここでは決めない）。このクラスは、Policy に、
  探索の側で要る 2 つの覚えを足すだけである。
  (1) 鍵ごとの「その鍵に合う行の中身」。区間の結果の使い回しで、「その区間で効く行が同じか」を比べるのに使う。
  (2) 鍵ごとの「行の数」と「メニューを開かないと確かめられない条件の数」。手順書を見る時間と、確かめの手間に使う。
- 行の中身は、（条件の言葉, 条件の引数, 選択肢, 数）の並び。行の鍵の字（まとめて指す行の「/*」の書き方）は入れない
  （Policy が従う行を決めるのに使うのは、この 4 つだけなので、入れなくても同じ動きになる）。
"""
import hashlib
from typing import Any, Dict, Sequence, Tuple

from . import kirikae


class Hyo:
    """作戦の表 1 つ。rows は（鍵, 条件の言葉, 条件の引数, 選択肢, 数）の並び（上から順に見る）。"""
    __slots__ = ("policy", "rows", "_A", "_info", "_menu", "_shimon")

    def __init__(self, rows: Sequence[Tuple[str, str, Any, str, int]], A: Any):
        self._A = A
        self.policy = kirikae.policy(A, rows)   # 行の形の検査は、約束の側がする（版 0.7: 除く選択肢の切り替えがあれば、包む）
        self.rows = self.policy.rows
        self._info = {}                       # type: Dict[str, Tuple[tuple, Tuple[int, ...], Tuple[int, ...]]]
        self._menu = None                     # type: Any
        self._shimon = None                   # type: Any

    def _menu_names(self) -> list:
        """行ごとに、条件を確かめるのにメニューを開く量の名前（開かなくてよい条件は None）。"""
        A = self._A
        out = []
        for _, word, arg, _, _ in self.rows:
            name = A.COND_OBS[word]
            if name is not None and A.OBS_WHERE[name] == "メニュー":
                out.append(name + A.QUAL_SEP + arg if word == "道具を持っている" else name)
            else:
                out.append(None)
        return out

    def info(self, key: str) -> Tuple[tuple, Tuple[int, ...], Tuple[int, ...]]:
        """その鍵に合う行について、（行の中身の並び, 行の番号の並び, メニューで確かめる量の数の累計）を返す。

        累計の j 番目は、「上から j 番目の行までに、メニューを開いて確かめる量が、何種類あるか」。
        """
        hit = self._info.get(key)
        if hit is None:
            idx = self.policy.rows_for(key)
            if not idx:
                hit = ((), (), ())
            else:
                if self._menu is None:
                    self._menu = self._menu_names()
                seen = set()
                cum = []
                for i in idx:
                    name = self._menu[i]
                    if name is not None:
                        seen.add(name)
                    cum.append(len(seen))
                hit = (tuple(self.rows[i][1:] for i in idx), idx, tuple(cum))
            self._info[key] = hit
        return hit

    def n_rows(self, key: str) -> int:
        return len(self.info(key)[1])

    def shimon(self) -> str:
        """表の指紋（中身を出さずに、同じ表かを比べる）。約束の policy_digest と同じ値（文字のファイルの形の SHA-256）。"""
        if self._shimon is None:
            self._shimon = hashlib.sha256(self._A.format_policy(self.rows).encode("utf-8")).hexdigest()[:32]
        return self._shimon

    def shimon_no_kazu(self) -> int:
        """表の指紋から作った整数（使い回しの確かめを、どの表で行うかの選びに使う）。"""
        return int(self.shimon()[:12], 16)
