# -*- coding: utf-8 -*-
"""1 つの計算機の中で、プロセスを並べて評価する（標準の multiprocessing だけ。計算ノードには mpi4py・joblib が無い）。

何のためか: 通しの模擬は、1 本ずつが独立なので、コアの数だけ並べれば、その分だけ速くなる。

形:
- 働き手（プロセス）を n 個立てたままにする。働き手は、それぞれ、モデルと、評価器（hyoka.Hyoka）と、区間の結果の
  覚えを持つ。作戦の表は、1 回の頼み（巡）ごとに 1 回だけ渡す。
- 配るのは「候補」ではなく「（候補, 走り）の組」である。組を、走りの番号の順に並べて、働き手の数に等しく切る。
  だから、走りの数が働き手の数より少ない段でも、コアが空かない。走りの並びが同じなら、同じ走りは、次の頼みでも
  ほぼ同じ働き手に行くので、覚えた区間の結果が効く。
- 結果は、だれが計算しても同じ（走りごとの値は、種・走りの番号・作戦だけで決まる）。働き手の数を変えても、
  集めた結果は 1 ビットも変わらない（試験で確かめる）。
- 頼みには通し番号を付け、返事の番号と合わなければ止まる。送る・受け取るの途中で何かが起きたら、その Narabi は
  「壊れた」になり、働き手を全部止めて、以後の頼みを断る（前の頼みの返事を、次の頼みの結果として読まないため）。
  壊れたら、作り直す（探索の側は、Narabi の例外を拾って続けず、途中の保存から出直す）。
- モデルを動かす間は、標準出力・標準エラーに何も出さない（捨てる先に向ける。モデルの中の字が、ジョブの記録に出ない
  ように）。警告は、種類ごとの件数だけを数える。失敗は、種類（例外の種類の名前と、約束の符号）だけを返す（文や、作戦の
  中身は返さない）。モデルが自分で作った例外・警告のクラスの名前は出さず、標準の基のクラスの名前に直す。
- 失敗した候補に付ける種類は、渡した走りの並びで、いちばん前の失敗した走りの物（働き手の数で変わらない）。
- 立て方は、どの計算機でも spawn にそろえる（Windows と同じ形。fork に依らない）。
- n が 0 のときは、プロセスを立てずに、このプロセスの中で評価する（同じ口・同じ扱い。試験と、小さな測り用）。
"""
import multiprocessing
import os
import re
import sys
import time
import warnings
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import hyoka as _hyoka
from . import jikkosha as _jk
from . import yakusoku
from .hyo import Hyo

_FUGO = re.compile(r"[A-Z][0-9]{2}")


class NarabiError(RuntimeError):
    """並べた働き手が使えなくなった（止まった・返事が合わない・時間切れ・準備の失敗）。持つのは、種類の名前だけ。"""


def han_no_chigai(meta: Any, han: str) -> str:
    """働き手の準備の応答（meta）の探索の版を、親の版 han と照らす（版 0.7.2。X64-16）。合えば空の字、欠けか違いなら理由。"""
    if not isinstance(meta, dict) or type(meta.get("探索の版")) is not str:
        return "働き手が、探索の版を返さない"
    if meta["探索の版"] != han:
        return "働き手の探索の版が、親と違う"
    return ""


def _shurui(cls: Any) -> str:
    """クラスの種類の名前。モデルが自分で作ったクラスの名前は出さず（どんな字も入りうるので）、標準の基のクラスの名前に直す。"""
    for c in getattr(cls, "__mro__", ()):
        if getattr(c, "__module__", None) == "builtins":
            return c.__name__
    return "Exception"


def _shippai(e: BaseException) -> str:
    """失敗の種類（例外の種類の名前と、約束か使い回しの符号）。文は入れない。"""
    try:
        yakusoku_no_shippai = yakusoku.yomu().ContractError   # type: Any
    except Exception:                 # 約束そのものが読めなかった時（準備の失敗）
        yakusoku_no_shippai = ()
    if yakusoku_no_shippai and isinstance(e, yakusoku_no_shippai):
        na = "ContractError"
    elif isinstance(e, _hyoka.Fuseigo):
        na = "Fuseigo"
    elif isinstance(e, NarabiError):
        return "NarabiError"
    else:
        return _shurui(type(e))
    code = getattr(e, "code", None)
    return "%s:%s" % (na, code) if isinstance(code, str) and _FUGO.fullmatch(code) else na


class _Shizuka:
    """このプロセスの中でモデルを動かす間、標準出力・標準エラーを捨て、警告を、出さずに、種類ごとに数える。"""

    def __init__(self, keikoku: Dict[str, int]):
        self._k = keikoku

    def __enter__(self) -> "_Shizuka":
        self._f = open(os.devnull, "w")
        self._moto = (sys.stdout, sys.stderr)
        sys.stdout = sys.stderr = self._f
        self._cw = warnings.catch_warnings(record=True)
        self._rec = self._cw.__enter__()
        warnings.simplefilter("always")
        return self

    def __exit__(self, *exc: Any) -> bool:
        self._cw.__exit__(*exc)
        sys.stdout, sys.stderr = self._moto
        self._f.close()
        for w in self._rec:
            name = _shurui(w.category)
            self._k[name] = self._k.get(name, 0) + 1
        return False


def _junbi(init: Mapping[str, Any]) -> Tuple[Any, _hyoka.Hyoka]:
    sys.dont_write_bytecode = True
    for p in init.get("path", ()):
        if p not in sys.path:
            sys.path.insert(0, p)
    A = yakusoku.yomu(init["yakusoku"])
    model = yakusoku.moderu(init["model"], init.get("model_root"), init.get("jikantai"))
    jk = _jk.Jikkosha(init["jk"], init.get("ningen", True), init.get("ichi"))
    return A, _hyoka.Hyoka(model, jk, **dict(init.get("hyoka", {})))


_JKS = {}   # type: Dict[str, Any]   実行者モデルの組の覚え（働き手の中。同じ組を作り直さない）


def _jks(ev: _hyoka.Hyoka, specs: Optional[Sequence[Mapping[str, Any]]]) -> List[Any]:
    if specs is None:
        return [ev.jk]
    import json
    key = json.dumps(list(specs), ensure_ascii=False, sort_keys=True)
    got = _JKS.get(key)
    if got is None:
        if len(_JKS) > 64:
            _JKS.clear()
        got = _JKS[key] = [_jk.Jikkosha.kara_spec(s) for s in specs]
    return got


def _hitotsu(A: Any, ev: _hyoka.Hyoka, hyos: Dict[int, Any], seed: int, tasks: Sequence[Tuple[int, Sequence[int]]],
             kuwashiku: bool, specs: Optional[Sequence[Mapping[str, Any]]] = None
             ) -> Tuple[List[Tuple[int, str, List[List[tuple]]]], List[Tuple[int, Optional[int], str]]]:
    """受け持った（候補, 走りの並び）を評価する。返り: （うまくいった候補の結果〔実行者モデルごとの行の並び〕,
    失敗した候補の（番号, 走り, 種類））。"""
    out, bad = [], []
    jks = _jks(ev, specs)
    for c, runs in tasks:
        h = hyos.get(c)
        if not isinstance(h, Hyo):
            bad.append((c, None, h if isinstance(h, str) else "KeyError"))     # 表が作れなかった（走りに依らない）
            continue
        try:
            out.append((c, h.shimon(), [r.gyo() for r in ev.hyoka_fukusu(h, seed, runs, jks, kuwashiku)]))
        except Exception as e0:      # どんな失敗でも、種類だけを返して、次の候補へ進む
            # どの走りで失敗したかを決める（報告が、働き手の数で変わらないように）: 1 本ずつやり直して、最初に失敗した走り
            at, kind = None, _shippai(e0)   # type: Optional[int], str
            for run in runs:
                try:
                    ev.hyoka_fukusu(h, seed, [run], jks, kuwashiku)
                except Exception as e:
                    at, kind = run, _shippai(e)
                    break
            bad.append((c, at, kind))
    metas = None    # type: Any
    if specs is not None:
        try:
            metas = [ev.jk_no_shirushi(j) for j in jks]
        except Exception:
            metas = None
    return out, bad, metas


def _hyo_wo_tsukuru(A: Any, rows_list: Mapping[int, Sequence[tuple]]) -> Dict[int, Any]:
    hyos = {}   # type: Dict[int, Any]
    for c, rows in rows_list.items():
        try:
            hyos[c] = Hyo(rows, A)
        except Exception as e:
            hyos[c] = _shippai(e)
    return hyos


def _hataraku(conn: Any, init: Mapping[str, Any]) -> None:
    """働き手の本体（子のプロセスで動く）。"""
    keikoku = {}   # type: Dict[str, int]

    def kazoeru(message: Any, category: Any, filename: Any, lineno: Any, file: Any = None, line: Any = None) -> None:
        name = _shurui(category)
        keikoku[name] = keikoku.get(name, 0) + 1

    try:
        suteru = open(os.devnull, "w")
        sys.stdout = suteru
        sys.stderr = suteru
        warnings.simplefilter("always")       # 同じ所の警告も、毎回数える
        warnings.showwarning = kazoeru
        A, ev = _junbi(init)
        conn.send(("ok", ev.K, ev.jk_no_shirushi()))
    except BaseException as e:
        try:
            conn.send(("ng", _shippai(e)))
        except Exception:
            pass
        return
    hyos = {}   # type: Dict[int, Any]
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        what = msg[0]
        if what == "owari":
            return
        if what == "hyo":
            hyos = _hyo_wo_tsukuru(A, msg[1])
        elif what == "hyoka":
            out, bad, metas = _hitotsu(A, ev, hyos, msg[2], msg[3], msg[4], msg[5])
            conn.send(("kekka", msg[1], out, bad, metas))
        elif what == "kazu":
            k = ev.kazu()
            k["警告の数"] = dict(keikoku)
            conn.send(("kazu", msg[1], k))
        elif what == "modosu":
            ev.kazu_wo_modosu()
        elif what == "wasureru":
            ev.wasureru()


class Narabi:
    """並べた働き手。n が 0 なら、プロセスを立てずに、このプロセスの中で評価する（同じ口で使える）。

    model      … 「<モジュール>:<クラス>」
    jk_data    … 実行者モデルの JSON の中身（dict）
    ichi       … 値の位置（jikkosha.Jikkosha の ichi）
    hyoka_opts … hyoka.Hyoka に渡す決め（tsukaimawashi・max_byte・max_ha・tashikame・kensa）
    jikantai   … モデルの時刻帯（モデルを作るときに渡す。None なら渡さない）
    machi_junbi … 働き手の準備（約束とモデルの読み込み）を待つ秒の上限
    """

    def __init__(self, model: str, jk_data: Mapping[str, Any], n: int, ningen: bool = True,
                 hyoka_opts: Optional[Mapping[str, Any]] = None, model_root: Optional[str] = None,
                 machi_junbi: float = 600.0, ichi: Any = None, jikantai: Optional[str] = None):
        buhin = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._init = {"yakusoku": yakusoku.basho(), "model": model, "model_root": model_root, "jk": dict(jk_data),
                      "ningen": ningen, "ichi": ichi, "hyoka": dict(hyoka_opts or {}), "jikantai": jikantai,
                      "path": [buhin]}
        self.n = int(n)
        self._procs = []    # type: List[Any]
        self._conns = []    # type: List[Any]
        self._local = None  # type: Any
        self._ban = 0
        self._kowareta = False
        self._keikoku = {}  # type: Dict[str, int]   このプロセスの中で評価したときの、警告の種類ごとの件数
        _jk.Jikkosha(jk_data, ningen, ichi)      # 値の形を、働き手を立てる前に確かめる
        if self.n <= 0:
            try:
                with _Shizuka(self._keikoku):
                    self._A, self._local = _junbi(self._init)
                    self.K = self._local.K
                    self.meta = self._local.jk_no_shirushi()     # モデルの時間の定数の表を読む（モデルの口を呼ぶ）
            except KeyboardInterrupt:
                raise
            except BaseException as e:
                self._kowareta = True
                raise NarabiError("準備に失敗した: %s" % _shippai(e))
            self.meta["働き手の数"] = 0
            return
        ctx = multiprocessing.get_context("spawn")
        for _ in range(self.n):
            parent, child = ctx.Pipe()
            p = ctx.Process(target=_hataraku, args=(child, self._init), daemon=True)
            p.start()
            child.close()
            self._procs.append(p)
            self._conns.append(parent)
        self.K = -1
        self.meta = {}      # type: Dict[str, Any]
        made = time.monotonic() + machi_junbi
        first = None        # type: Any
        for conn in self._conns:
            msg = self._uketoru(conn, made)
            if msg[0] != "ok":
                self._kowasu()
                raise NarabiError("準備に失敗した: %s" % msg[1])
            if first is None:
                first = (msg[1], msg[2])
            elif (msg[1], msg[2]) != first:
                self._kowasu()
                raise NarabiError("働き手の間で、モデルか実行者モデルの印が違う")
        # 版 0.7: 働き手が、親と同じ版の探索のプログラムを読み込んだかを照らす（約束の置き場に、別の版の tansaku/ が
        # あると、働き手の sys.path でそちらが先に見つかりうる。2026-12-10 に、不老の試験で見つけた）
        from . import HAN as _HAN
        # 版 0.7.2（X64-16）: 版の字が無い応答も止める（欠けと違いの両方）
        why = han_no_chigai(first[1], _HAN)
        if why:
            self._kowasu()
            raise NarabiError(why)
        self.K = first[0]
        self.meta = dict(first[1])
        self.meta["働き手の数"] = self.n

    # ---- 送る・受け取る（何かが起きたら、壊れたにする） ----
    def _kowasu(self) -> None:
        self._kowareta = True
        for p in self._procs:
            try:
                if p.is_alive():
                    p.terminate()
            except Exception:
                pass
        for conn in self._conns:
            try:
                conn.close()
            except Exception:
                pass

    def _okuru(self, conn: Any, msg: tuple) -> None:
        try:
            conn.send(msg)
        except Exception as e:
            self._kowasu()
            raise NarabiError("送れなかった: %s" % _shurui(type(e)))

    def _uketoru(self, conn: Any, made: Optional[float]) -> tuple:
        """返事を 1 つ受け取る。made は、待つ限りの時刻（time.monotonic の値。None なら、限りなく待つ）。"""
        try:
            if made is not None and not conn.poll(max(0.0, made - time.monotonic())):
                raise TimeoutError()
            return conn.recv()
        except Exception as e:
            self._kowasu()
            raise NarabiError("受け取れなかった: %s" % _shurui(type(e)))

    def _tsukaeru(self) -> None:
        if self._kowareta:
            raise NarabiError("この Narabi は壊れている（作り直す）")

    # ---- 評価 ----
    def hyoka(self, rows_list: Sequence[Sequence[tuple]], seed: int, runs: Sequence[int], kuwashiku: bool = False,
              machi: Optional[float] = None) -> Tuple[List[Optional[_hyoka.Kekka]], Dict[int, str]]:
        """候補の表の並び rows_list を、同じ乱数の組（seed, runs）で評価する（結果は、渡した走りの順）。

        machi は、待つ秒の上限（超えたら NarabiError。None なら、限りなく待つ。ジョブでは、残りの時間から決めて渡す）。
        返り: （候補ごとの結果の並び〔失敗した候補は None〕, 失敗した候補の番号 → 失敗の種類）。
        失敗の種類に Fuseigo があれば、モデルが約束を破っている（探索を止める）。
        """
        res, bad = self._hyoka(rows_list, seed, runs, kuwashiku, machi, None)
        return [None if r is None else r[0] for r in res], bad

    def hyoka_fukusu(self, rows_list: Sequence[Sequence[tuple]], seed: int, runs: Sequence[int],
                     jks: Sequence[_jk.Jikkosha], kuwashiku: bool = False, machi: Optional[float] = None
                     ) -> Tuple[List[Optional[List[_hyoka.Kekka]]], Dict[int, str]]:
        """hyoka と同じだが、候補ごとに、実行者モデルの並び jks のそれぞれで評価した結果の並びを返す
        （区間の模擬は、候補と走りごとに 1 回だけ。操作の時間の幅で評価し直すため）。"""
        if not jks:
            raise ValueError("実行者モデルが 0 個")
        return self._hyoka(rows_list, seed, runs, kuwashiku, machi, [j.spec() for j in jks])

    def _hyoka(self, rows_list: Sequence[Sequence[tuple]], seed: int, runs: Sequence[int], kuwashiku: bool,
               machi: Optional[float], specs: Optional[List[Dict[str, Any]]]
               ) -> Tuple[List[Optional[List[_hyoka.Kekka]]], Dict[int, str]]:
        self._tsukaeru()
        runs = list(runs)
        if len(set(runs)) != len(runs):
            raise ValueError("走りの番号が重なっている")
        C, R = len(rows_list), len(runs)
        J = 1 if specs is None else len(specs)
        res = [[_hyoka.Kekka(seed, self.K, dict(self.meta), kuwashiku) for _ in range(J)]
               for _ in range(C)]   # type: List[Optional[List[_hyoka.Kekka]]]
        bad = {}    # type: Dict[int, str]
        if C == 0 or R == 0:
            return res, bad
        if self._local is not None:
            try:
                with _Shizuka(self._keikoku):
                    hyos = _hyo_wo_tsukuru(self._A, dict(enumerate(rows_list)))
                    parts = [_hitotsu(self._A, self._local, hyos, seed, [(c, runs) for c in range(C)], kuwashiku,
                                      specs)]
            except KeyboardInterrupt:
                raise
            except BaseException as e:           # 働き手なら、プロセスごと止まる失敗（SystemExit など）
                self._kowareta = True
                raise NarabiError("評価が止まった: %s" % _shippai(e))
        else:
            W = self.n
            total = R * C
            per = [dict() for _ in range(W)]    # type: List[Dict[int, List[int]]]
            for ri in range(R):
                for c in range(C):
                    per[(ri * C + c) * W // total].setdefault(c, []).append(runs[ri])
            used = [w for w in range(W) if per[w]]
            self._ban += 1
            ban = self._ban
            made = None if machi is None else time.monotonic() + machi
            for w in used:
                self._okuru(self._conns[w], ("hyo", {c: rows_list[c] for c in per[w]}))
                self._okuru(self._conns[w], ("hyoka", ban, seed, sorted(per[w].items()), kuwashiku, specs))
            parts = []
            for w in used:
                msg = self._uketoru(self._conns[w], made)
                if msg[0] != "kekka" or msg[1] != ban:
                    self._kowasu()
                    raise NarabiError("返事の番号が合わない")
                parts.append((msg[2], msg[3], msg[4]))
        ichi = {run: i for i, run in enumerate(runs)}
        mae = {}    # type: Dict[int, Tuple[int, str]]   失敗した候補 →（いちばん前の失敗した走りの位置, その種類）
        metas = None   # type: Any
        for out, ng, mt in parts:
            if mt is not None and metas is None:
                metas = mt
            for c, run, kind in ng:
                pos = -1 if run is None else ichi[run]
                if c not in mae or pos < mae[c][0]:
                    mae[c] = (pos, kind)
            for c, shimon, per_jk in out:
                for j, rows in enumerate(per_jk):
                    r = res[c][j]             # type: ignore
                    r.meta["表"] = shimon
                    for row in rows:
                        r.tasu(row)
        for c in range(C):
            if c in mae:
                bad[c] = mae[c][1]
                res[c] = None
            else:
                for j, r in enumerate(res[c]):     # type: ignore
                    r.narabekae(runs)
                    if specs is not None and metas is not None:
                        hyo_fp = r.meta["表"]
                        r.meta = dict(metas[j])
                        r.meta["表"] = hyo_fp
                        r.meta["働き手の数"] = self.n
        return res, bad

    def kazu(self, machi: Optional[float] = 600.0) -> Dict[str, Any]:
        """働き手ぜんぶの、模擬した区間の数・省けた区間の数・模擬の秒などの合計と、警告の種類ごとの件数。"""
        self._tsukaeru()
        if self._local is not None:
            k = self._local.kazu()
            k["警告の数"] = dict(self._keikoku)
            return k
        self._ban += 1
        ban = self._ban
        made = None if machi is None else time.monotonic() + machi
        for conn in self._conns:
            self._okuru(conn, ("kazu", ban))
        tot = None   # type: Any
        for conn in self._conns:
            msg = self._uketoru(conn, made)
            if msg[0] != "kazu" or msg[1] != ban:
                self._kowasu()
                raise NarabiError("返事の番号が合わない")
            k = msg[2]
            if tot is None:
                tot = k
                continue
            for name, v in k.items():
                if isinstance(v, list):
                    tot[name] = [a + b for a, b in zip(tot[name], v)]
                elif isinstance(v, dict):
                    for kind, m in v.items():
                        tot[name][kind] = tot[name].get(kind, 0) + m
                else:
                    tot[name] += v
        return tot

    def _zenin(self, what: str) -> None:
        self._tsukaeru()
        if self._local is not None:
            if what == "modosu":
                self._local.kazu_wo_modosu()
            else:
                self._local.wasureru()
            return
        for conn in self._conns:
            self._okuru(conn, (what,))

    def kazu_wo_modosu(self) -> None:
        self._zenin("modosu")

    def wasureru(self) -> None:
        self._zenin("wasureru")

    def owaru(self) -> None:
        if not self._kowareta:
            for conn in self._conns:
                try:
                    conn.send(("owari",))
                except Exception:
                    pass
        for p in self._procs:
            p.join(10)
            if p.is_alive():
                p.terminate()
        for conn in self._conns:
            try:
                conn.close()
            except Exception:
                pass
        self._procs, self._conns = [], []
        self._kowareta = True

    def __enter__(self) -> "Narabi":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.owaru()
