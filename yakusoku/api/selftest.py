# -*- coding: utf-8 -*-
"""自己検査（約束 0.7.0）。

使い方（この区画の直下で）:
    python -m api.selftest <モジュール>:<クラス> [--runs 数] [--seed 数] [--through 作戦の表のファイル]
例: python -m api.selftest api.example_toy:ToyModel

元にする作戦の表は 2 つある。(1) 空の表（いつも当てる）。(2) 通しを終えられる表（--through のファイルがあればそれ、
無ければモデルの through_rows()）。through_rows() が None（と --through も無い）なら (2) は無く、C02 を「当てていない」と
出す（不合格にしない）。through_rows() が空の並びなら、行の無い表を (2) として当てる。各項目は、(1) と（あれば）(2) の
両方を元にして当て、どちらかで外れたら不合格にする。でたらめな作戦の表（元の表の前に、でたらめな行を置いた物）の一部にも、
同じ入力で 2 回・保存して読み戻し・trace の突き合わせ・別のプロセスを当てる。

画面に出るのは、次の形の行だけである（モデルの中の名前・値・例外の文は、画面に出さない）:
    api の版: <版>
    <符号>: <結果>（<説明>）     結果は 合格・不合格・報告・当てていない・時間切れ のどれか。説明は、件数と場所だけ
    不合格: <数>                 「時間切れ」も、この数に入れる
場所は、どちらの表を元にしたか、通しの番号（模擬の run の値。0 から）、区間の番号（1 から。コードの k ＋ 1）。
例外の文などの詳しい記録は、作業の場所（この区画の直下）の .tmp/selftest/ に、走らせるたびに新しいファイルで書く。
終了の値は、不合格（時間切れを含む）が 0 なら 0、あれば 1。

コードの形の検査（R01・W02）が見る範囲: モデルのクラスのモジュールのファイルと、同じフォルダとその下のフォルダの .py
（.tmp・__pycache__・.git・.bak・api・tools・tests・corpus・inbox・export・templates の名前のフォルダは除く）と、
模擬の後に読み込まれていたモジュールのうち、作業の場所の下にある物（api のフォルダの物を除く）。見ない範囲: 作業の場所の
外のモジュール、読み込まれたモジュールのうち、作業の場所からの道に上の括弧の名前のフォルダ（tools・tests・export・
.bak など）を含む物、文字から組み立てて動かすコード、作業の場所の外と .tmp の下への書き込み（ファイルの一覧で見ない）。

項目の一覧は ITEMS。符号の意味は section_model_api.py の CODES。

0.7.0 で足した項目（Q07・Q08）: 技の組の並べ方（move_order）の MOVE_ORDERS のそれぞれの値で、モデルを作り直し
（<クラス>(move_order=<値>)）、元の表ごとに、通しを MOVE_ORDER_RUNS 本まで、形の検査つきで模擬する（Q07）。同じ表・
同じ種・同じ通しの番号で、2 つの値の、通しの最初の「戦闘の手」の問いを比べ、鍵と選択肢の集まりと、技の組でない選択肢の
並びが同じかを見る（Q08。技の組の並びは違ってよい。並びが見込みの順かは、約束からは確かめられない）。

Q09（技の並びを戦闘の中で固めることと、並べ方が結果を変えないこと）: 元の表ごとに、通しを MOVE_ORDER_RUNS 本まで、
(1) 答えの写し: "見込み" のモデルで、作戦の表のとおりに模擬して、問いごとの答え（選択肢の名前と数）を覚え、次に
"一覧" のモデルで、同じ種で、覚えた答えを順に名前で返して模擬する。問いごとに、鍵・選択肢の集まり・技の組でない
選択肢の並びが同じか、答えの名前が選択肢にあるか、問いの数が同じかを見て、最後に、区間ごとの結果（回数・時間・出口の
状態の鍵・届かなかった印など。outcome_digest の、従った行の番号を除いた形）が同じかを見る。
(2) 戦闘の中で並べ直さない: (1) の "見込み" の通しの trace で、戦闘の始まり（battle_wild・battle_trainer）から
終わり（battle_end か全滅の印）までを 1 つの戦闘と見て、同じ戦闘・同じ鍵・同じ技の組（問いに添えた量
「個体の技:<個体>」）の「戦闘の手」の問いどうしで、両方にある技の相対の順が同じかを見る。戦闘の切れ目を決められない
問い（始まりの印の外）と、技の組を読めない問いは比べない（誤って止めない方を取る）。
これらの模擬は、形の検査をしない（形は Q07 が見る）。
"""
import argparse
import ast
import contextlib
import hashlib
import importlib
import io
import json
import os
import random as _random   # 自己検査が、でたらめな作戦の表を作るためだけに使う（モデルは使わない）
import re
import subprocess
import sys
import time
import traceback

from api import section_model_api as A

# (符号, 何を確かめるか)
ITEMS = (
    ("D01", "同じ入力で 2 回模擬して、結果と出口の状態が同じ"),
    ("D02", "別のプロセス（文字列のハッシュの種を変えたもの）でも、結果が同じ"),
    ("D03", "模擬が、入口の状態を書き換えない"),
    ("D04", "新しいモデルで、模擬を呼ぶ順を変えても、通しを 1 本だけ模擬しても、結果が同じ"),
    ("S01", "状態が、素の値の木である"),
    ("S02", "区間の境目で保存して読み戻してつないだ通しが、切らない通しと同じ"),
    ("Q01", "鍵の形（種類・欄の数・字）"),
    ("Q02", "選択肢の形（名前の字・重なり・種類ごとの決まった名前と返す順・数の選択肢の上限）"),
    ("Q03", "既定の選択肢が、選択肢の中にある"),
    ("Q04", "問われた鍵と選択肢が、一覧（catalog）にある（問われた区間を含む）"),
    ("Q05", "この版で問わない種類を問うていない"),
    ("Q06", "問われた鍵と選択肢に、手順書に書く文（key_text・option_text）がある"),
    ("Q07", "技の組の並べ方（move_order）のどの値でもモデルを作れ、形の検査つきの通しの模擬が止まらない"),
    ("Q08", "2 つの並べ方で、通しの最初の「戦闘の手」の問いの、鍵・選択肢の集まり・技の組でない選択肢の並びが同じ"),
    ("Q09", "答えの写しで、2 つの並べ方の問いと結果が同じ。戦闘の中で、技の並びを並べ直さない"),
    ("P01", "後ろの決めの行だけを替えても、その鍵が初めて問われるより前の出来事が変わらない"),
    ("P02", "問われない鍵の行を足しても、結果が変わらない"),
    ("P03", "でたらめな作戦の表（行の数 5・40・200）でも、模擬が例外で止まらない"),
    ("P04", "問いに添えた画面の量の名前と値の形が、語彙のとおり"),
    ("P05", "画面の量（区間の境目の observe と、問いに添えた量）の名前・形・読める時"),
    ("R01", "モデルのコードが、乱数の生成器・時刻・文字列のハッシュなどを使っていない"),
    ("R02", "乱数の引き方（流れの種類と名前、席・用途・番号の形、同じ所を 2 度引かない）"),
    ("R03", "種を変えると結果が変わり、運に依る出来事は、出来事ごとに運で変わる"),
    ("O01", "回数・時間の形（語彙の型、時間の定数の表の id、まとまりの種類）"),
    ("O02", "通った経路の区間の歩数の和が、歩数の型の回数を超えない"),
    ("O03", "全滅・途中で終えた・計算を終えなかった、の数え方と、イベント・文字の時間"),
    ("O04", "trace と結果の回数が合い、trace の欄・まとまりの名前・届かなかった印の形が約束のとおり"),
    ("E03", "区間ごとに、計算を終えなかった模擬の割合が、上限以下"),
    ("W01", "標準出力・標準エラーに書かない"),
    ("W02", "模擬の間に、ファイルを書かない"),
    ("C01", "一覧（catalog）の形"),
    ("C02", "納めた「通しを終えられる作戦の表」で、通しが終わる（その表があるとき）"),
    ("C03", "モデルの形の定数（version・経路の区間・イベント・time_bands・足した型・時間の定数の表）"),
    ("T01", "（報告だけ）通しの模擬 1 本の計算の時間"),
)

RANDOM_TABLE_SIZES = (5, 40, 200)     # でたらめな作戦の表の行の数
RANDOM_DEEP = 3                       # 大きさごとに、2 回の模擬・保存して読み戻し・trace・別のプロセスも当てる表の数
SINGLE_RUNS = 2                       # D04: 新しいモデルで、通しを 1 本だけ模擬して比べる本数
P01_TRIES = 4                         # P01: 1 つの鍵で、違う選びになる行を探す回数の上限
R03_ALTS = 10                         # R03: 1 つの出来事の流れを替えるときの、替える先の種の数
R03_TRIES = 60                        # R03: 1 つの出来事で、結果が変わるかを試す回数の上限
GHOST_ROWS = [("拾う/どこにも無い物", "いつも", None, "拾う", 0), ("鍛える/どこにも無い所", "いつも", None, "レベル", 5)]
TEXT_MAX = 80                         # key_text・option_text の長さの上限
TRACE_NAME_MAX = A.TRACE_NAME_MAX     # trace の names の値の長さの上限（「選択肢」は A.TRACE_OPTION_MAX）
CHILD_TIMEOUT = 600                   # D02 の子のプロセスの時間の上限（秒）
MOVE_ORDER_RUNS = 4                   # Q07・Q08・Q09: 並べ方ごと・元の表ごとに模擬する通しの本数（--runs より多くはしない）
_BATTLE_START = ("battle_wild", "battle_trainer")   # Q09: trace で、戦闘の始まりと見る型
_BATTLE_STOP = ("battle_end", A.TRACE_WIPE)         # Q09: trace で、戦闘の終わりと見る型（全滅の印を含む）

# コードの形の検査（R01・W02）で止める物
R01_MODULES = ("random", "secrets", "time", "datetime", "uuid", "numpy")
R01_CALLS = ("hash", "id")
W02_MODULES = ("shutil", "subprocess", "atexit")
W02_OS = ("remove", "unlink", "rename", "mkdir", "makedirs", "rmdir")
W02_PATH_CALLS = ("write_text", "write_bytes", "touch")
_OPEN_MODE_SECOND = ("io", "codecs", "os", "gzip", "bz2", "lzma")   # X.open(名前, 書き方) の形の物。X.open はこの名前だけ見る
LISTING_SKIP = (".tmp", "__pycache__", ".git")                       # ファイルの一覧（W02）で見ないフォルダ
WALK_SKIP = (".tmp", "__pycache__", ".git", ".bak", "api", "tools", "tests", "corpus", "inbox", "export", "templates")

# 画面の量の読める時（P05）
_ALWAYS_OBS = ("場所", "所持金", "手持ちの数", "手持ちの種類")
_BATTLE_OBS = tuple(n for n, _, w in A.OBS_KEYS if w == "戦闘") + ("相手への行動の回数",)
_OUT_OF_BATTLE = ("道", "トレーナー", "探す", "鍛える", "並び", "店", "道具を使う", "回復", "拾う")
_WIPES_NEEDED = ("戦闘の手", "次に出す", "トレーナー")
_INDIV_OBS = ("個体の種類", "個体のレベル", "個体のHP", "個体の最大HP", "個体の状態異常", "個体の技")
_N_QUAL = dict([("道具の数", 1), ("個体のPP", 2)] + [(n, 1) for n in _INDIV_OBS])
_BATTLE_TYPES = ("battle_wild", "battle_trainer", "turn", "battle_text", "battle_text_auto", "battle_anim", "ball", "battle_end")
_TEXT_TYPES = ("text", "battle_text", "battle_text_auto")


class _SetupError(Exception):
    """モデルを作れない・口が動かない（項目を当てられない）。"""


# =============================================================================================
# 結果の集め方
# =============================================================================================
class _Res:
    def __init__(self):
        self.applied = set()
        self.bad = {}      # 符号 -> 外れの数
        self.where = {}    # 符号 -> 最初の外れの場所
        self.n = {}        # 符号 -> {数えた物: 数}
        self.log = []      # 詳しい記録（画面に出さない）
        self.timeout = set()   # 結果を「時間切れ」にする符号
        self.t01 = None

    def ok(self, code):
        self.applied.add(code)

    def fail(self, code, where="", detail=""):
        self.applied.add(code)
        self.bad[code] = self.bad.get(code, 0) + 1
        if code not in self.where:
            self.where[code] = where
        self.log.append("[%s] %s\n%s" % (code, where, detail))

    def add(self, code, name, k=1):
        d = self.n.setdefault(code, {})
        d[name] = d.get(name, 0) + k

    def get(self, code, name):
        return self.n.get(code, {}).get(name, 0)


def _at(label=None, run=None, k=None):
    parts = []
    if label is not None:
        parts.append("表 %s" % label)
    if run is not None:
        parts.append("通し %d" % run)
    if k is not None:
        parts.append("区間 %d" % (k + 1))
    return "、".join(parts)


def _cannot(res, item, where):
    """突き合わせに使う模擬が例外で止まって、項目を当てられない: まだ外れにしていなければ、外れにする。"""
    if item not in res.bad:
        res.fail(item, where, "突き合わせる模擬が例外で止まったので、当てられない")


def _exc(res, item, where, e, tb, sim=True):
    """例外: 項目 item を不合格にする（item が None なら、しない）。約束の符号の例外なら、その符号も不合格にする。
    そうでない例外は、模擬の中なら P03（模擬が例外で止まった）にする。"""
    if item is not None:
        res.fail(item, where, tb)
    if isinstance(e, A.ContractError) and e.code in A.CODES:
        if e.code != item:
            res.fail(e.code, where, tb)
    elif sim and item != "P03":
        res.fail("P03", where, tb)


# =============================================================================================
# 模擬の手伝い
# =============================================================================================
def _load(spec, **kw):
    """モデルを作る（kw は、作るときの引数。Q07・Q08・Q09 は move_order を渡す）。"""
    mod, _, cls = spec.partition(":")
    return getattr(importlib.import_module(mod), cls)(**kw)


def _bases(model, through, res=None):
    """元にする作戦の表の並び: [("空", [])] と、あれば ("通し", 行)。"""
    bases = [("空", [])]
    try:
        if through:
            with io.open(through, encoding="utf-8") as f:
                rows = A.parse_policy(f.read())
        else:
            got = model.through_rows()
            if got is None:
                return bases
            if not isinstance(got, (list, tuple)):
                raise A.ContractError("C02", "through_rows の返りが、行の並び（list か tuple）でも None でもない")
            rows = [A.check_row(tuple(r)) for r in got]
    except Exception as e:   # 表を読めない: C02 を外れにする
        if res is not None:
            tb = traceback.format_exc()
            res.fail("C02", _at("通し"), tb)
            if isinstance(e, A.ContractError) and e.code in A.CODES and e.code != "C02":
                res.fail(e.code, _at("通し"), tb)
        return bases
    bases.append(("通し", rows))
    return bases


def _through_digests(model, policy, seed, run, **kw):
    return [A.outcome_digest(o) for o in A.run_through(model, policy, seed, run, **kw)]


def _digests(model, policy, seed, runs, order=None, **kw):
    idx = list(range(runs)) if order is None else order
    got = {}
    for i in idx:
        got[i] = _through_digests(model, policy, seed, i, **kw)
    return [got[i] for i in range(runs)]


def _joined(digests):
    return hashlib.sha256("".join("".join(d) for d in digests).encode("ascii")).hexdigest()


def _joined_all(per_base):
    return hashlib.sha256("|".join(_joined(d) for d in per_base).encode("ascii")).hexdigest()


def _first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def _ev_tuple(ev):
    return (ev.type, ev.count, ev.ref, sorted(ev.names.items()), sorted(ev.numbers.items()), sorted(ev.battle.items()))


def _trace_all(out):
    return [_ev_tuple(ev) for ev in (out.trace or ())]


def _trace_until(out, key):
    """trace を、その鍵を初めて問う所の手前まで、比べられる形にする（戦闘の印を含む、すべての欄）。"""
    cut = []
    for ev in out.trace or ():
        if ev.type == A.TRACE_ASK and ev.ref == key:
            break
        cut.append(_ev_tuple(ev))
    return cut


class _Ctx:
    """形の検査つきの模擬で、共に使う物（問われた鍵と選択肢の覚え、初めて問われた場所、問われた区間）。"""

    def __init__(self, model, nsec, spec):
        self.model = model
        self.nsec = nsec
        self.spec = spec
        self.table = model.time_table()
        self.types = tuple(model.count_types())
        self.seen = {}     # 鍵 -> 選択肢の集まり
        self.first = {}    # 鍵 -> 初めて問われた場所
        self.secs = {}     # 鍵 -> 問われた区間の集まり
        self.n_obs = [0, 0]   # P05: 照らした境目の数、問いの数
        self.hand_first = None   # Q08: list を入れておくと、最初の「戦闘の手」の問い（鍵, 選択肢の組）を 1 つだけ入れる
        self.seg_ids, self.ev_ids, self.sec_ev = set(), set(), {}
        for k in range(nsec):
            try:
                self.seg_ids.update(s.id for s in model.segments(k))
                evs = set(e.id for e in model.events(k))
            except Exception:
                evs = set()
            self.sec_ev[k] = evs
            self.ev_ids.update(evs)
        # P05: 「並び」の欄が、戦闘の名前か、「鍛える」の場所の名前かを、一覧（catalog）の鍵から分ける。
        # 一覧を読めないときは None（「並び」の全滅の回数は照らさない。一覧の形は C01・Q04 が見る）。
        self.train_places, self.battle_names = None, set()
        try:
            places = set()
            for e in list(model.catalog()[0]):
                parts = e.key.split(A.KEY_SEP) if type(e.key) is str else []
                if len(parts) < 2 or parts[1] == A.KEY_ANY:
                    continue
                if parts[0] == "鍛える":
                    places.add(parts[1])
                elif parts[0] != "並び" and A.KIND_FIELDS.get(parts[0], ())[:1] == ("戦闘",):
                    self.battle_names.add(parts[1])
            self.train_places = places
        except Exception:
            self.train_places, self.battle_names = None, set()


_PLACE_MARK = "（場所）"


def _order_side(ctx, key):
    """「並び」の鍵の欄が、戦闘の前の物（"戦闘"）か、「鍛える」の前の物（"場所"）か。分けられなければ None。"""
    places = getattr(ctx, "train_places", None)
    if places is None or key is None:
        return None
    f = key.split(A.KEY_SEP, 1)[1] if A.KEY_SEP in key else ""
    if f.endswith(_PLACE_MARK) and f[:-len(_PLACE_MARK)] in places:
        return "場所"
    if f in getattr(ctx, "battle_names", ()):
        return "戦闘"
    return "場所" if f in places else "戦闘"


def _probe_question(kind, obs, ctx, key=None):
    """P05: 問いに添えた量を、名前ごとに読んで、形（P04）と読める時（P05）を照らす。
    「この相手との全滅の回数」は、欄「戦闘」に戦闘の名前がある鍵（トレーナー・戦闘の前の並び・戦闘の手・次に出す）では
    数、欄「戦闘」の無い鍵（「鍛える」の前の並びを含む）では None（「並び」は、鍵 key と一覧で分ける）。"""
    if obs is None:
        if kind != "最初のポケモン":
            raise A.ContractError("P05", "問いに画面の量の関数が無い")
        return
    ctx.n_obs[1] += 1
    o = A._checked_obs(obs)   # 名前と値の形は P04
    for name in _ALWAYS_OBS:
        if o(name) is None:
            raise A.ContractError("P05", "いつも読める量が読めない")
    if o("手持ちの数") and o("先頭のレベル") is None:
        raise A.ContractError("P05", "先頭のレベルが読めない")
    vals = [o(name) for name in _BATTLE_OBS]
    if kind == "戦闘の手":
        if any(v is None for v in vals):
            raise A.ContractError("P05", "戦闘の手で、戦闘の量が読めない")
        me = o("自分の個体")
        if not A._INDIV_RE.fullmatch(me):
            raise A.ContractError("P05", "自分の個体の形")
        for name in _INDIV_OBS:
            if o(name + A.QUAL_SEP + me) is None:
                raise A.ContractError("P05", "場に出ている個体の量が読めない")
    elif kind in _OUT_OF_BATTLE and any(v is not None for v in vals):
        raise A.ContractError("P05", "戦闘の外の問いで、戦闘の量が読める")
    w = o("この相手との全滅の回数")
    if kind in _WIPES_NEEDED and w is None:
        raise A.ContractError("P05", "この相手との全滅の回数が読めない")
    if "戦闘" not in A.KIND_FIELDS[kind] and w is not None:
        raise A.ContractError("P05", "欄「戦闘」の無い鍵で、この相手との全滅の回数が読める")
    if kind == "並び":
        side = _order_side(ctx, key)
        if side == "戦闘" and w is None:
            raise A.ContractError("P05", "戦闘の前の並びで、この相手との全滅の回数が読めない")
        if side == "場所" and w is not None:
            raise A.ContractError("P05", "「鍛える」の前の並びで、この相手との全滅の回数が読める")


def _value_ok(base, v):
    want = A.OBS_TYPE[base]
    return ((want == "int" and type(v) is int and v >= 0) or (want == "str" and type(v) is str)
            or (want == "names" and type(v) is tuple and all(type(x) is str for x in v)))


def _check_observe(model, state, ctx):
    """P05: 区間の境目の observe が、「いつも」「メニュー」の量を、すべて、決まった名前と形で返すか。"""
    ctx.n_obs[0] += 1
    d = model.observe(state)
    if not isinstance(d, dict):
        raise A.ContractError("P05", "observe の返りが dict でない")
    for name, v in d.items():
        if type(name) is not str:
            raise A.ContractError("P05", "量の名前の型")
        base, sep, q = name.partition(A.QUAL_SEP)
        if base not in A.OBS_TYPE or A.OBS_WHERE[base] not in ("いつも", "メニュー"):
            raise A.ContractError("P05", "observe の量の名前")
        parts = q.split(A.QUAL_SEP) if sep else []
        if len(parts) != _N_QUAL.get(base, 0) or not all(parts):
            raise A.ContractError("P05", "observe の量の修飾")
        if base.startswith("個体") and not A._INDIV_RE.fullmatch(parts[0]):
            raise A.ContractError("P05", "observe の個体の名前")
        if v is None:
            if base != "先頭のレベル":
                raise A.ContractError("P05", "observe の値が None")
        elif not _value_ok(base, v):
            raise A.ContractError("P05", "observe の値の形")
    for name in _ALWAYS_OBS + ("先頭のレベル",):
        if name not in d:
            raise A.ContractError("P05", "observe に無い量")
        if d[name] is None and (name != "先頭のレベル" or d["手持ちの数"]):
            raise A.ContractError("P05", "observe の値が None")
    whos = [k.split(A.QUAL_SEP)[1] for k in d if k.startswith("個体の種類" + A.QUAL_SEP)]
    if len(whos) != d["手持ちの数"]:
        raise A.ContractError("P05", "observe の個体の数が、手持ちの数と合わない")
    for who in whos:
        for name in _INDIV_OBS:
            if name + A.QUAL_SEP + who not in d:
                raise A.ContractError("P05", "observe に無い個体の量")
        for mv in d["個体の技" + A.QUAL_SEP + who]:
            if "個体のPP%s%s%s%s" % (A.QUAL_SEP, who, A.QUAL_SEP, mv) not in d:
                raise A.ContractError("P05", "observe に無い技の PP")


class _Seen(A.Asker):
    """問いの口に、問われた鍵と選択肢の覚えと、添えた量の照らし（P05）を足したもの（形の検査は Asker がする）。"""
    __slots__ = ("ctx", "where", "k")

    def __init__(self, policy, ctx, where, k):
        super().__init__(policy, True, None)
        self.ctx = ctx
        self.where = where
        self.k = k

    def __call__(self, key, options, obs=None):
        got = super().__call__(key, options, obs)
        hf = getattr(self.ctx, "hand_first", None)
        if hf is not None and not hf and key.split(A.KEY_SEP, 1)[0] == "戦闘の手":
            hf.append((key, tuple(options)))
        self.ctx.seen.setdefault(key, set()).update(options)
        self.ctx.first.setdefault(key, self.where)
        self.ctx.secs.setdefault(key, set()).add(self.k)
        _probe_question(key.split(A.KEY_SEP, 1)[0], obs, self.ctx, key)
        return got


def _through_checked(ctx, policy, seed, run, label):
    """形の検査をすべて付けて、通しを 1 本模擬する（区間ごとに、入口の状態の書き換えと、状態の形と、境目の observe も
    確かめる）。返り: (区間の結果の並び, 止まったときの (区間, 例外, 詳しい文)、止まらなければ None)。"""
    model = ctx.model
    outs = []
    record = set()
    k = 0
    try:
        state = model.initial_state()
        A.check_state(state)
        _check_observe(model, state, ctx)
        for k in range(ctx.nsec):
            tally = A.Tally(ctx.table, False, ctx.types)
            ask = _Seen(policy, ctx, _at(label, run, k), k)
            before = A.dump_state(state)
            exit_state = model.simulate(k, state, ask, A.Streams(seed, run, k, record), tally)
            if A.dump_state(state) != before:
                raise A.ContractError("D03", "")
            out = tally.finish(exit_state, ask.log)
            outs.append(out)
            if out.exit_state is None:
                break
            A.check_state(out.exit_state)
            _check_observe(model, out.exit_state, ctx)
            state = out.exit_state
    except Exception as e:
        return outs, (k, e, traceback.format_exc())
    return outs, None


def _tried(outs, err):
    """模擬した区間の数（例外で止まった区間を含む）。"""
    return len(outs) if err is None else max(len(outs), err[0] + 1)


def _random_rows(rnd, seen, n_rows):
    keys = sorted(seen)
    names = sorted(set(o for opts in seen.values() for o in opts if type(o) is str))
    rows = []
    for _ in range(n_rows):
        key = rnd.choice(keys)
        opts = sorted(seen[key], key=str)
        o = rnd.choice(opts)
        name, n = (o, 0) if type(o) is str else (o[0], rnd.randint(1, o[1] + 1))
        word = rnd.choice(A.COND_WORDS)
        want = A.COND_ARG[word]
        arg = None if want is None else (rnd.randint(0, 20) if want == "int" else rnd.choice(names))
        if rnd.random() < 0.2 and A.KEY_SEP in key:
            key = key.rsplit(A.KEY_SEP, 1)[0] + A.KEY_SEP + A.KEY_ANY
        rows.append((key, word, arg, name, n))
    return rows


# =============================================================================================
# 運の見張り（R03）: 流れから引いたかを覚え、1 つの出来事の流れだけを、別の種の流れに替える
# =============================================================================================
class _MarkStream:
    __slots__ = ("_ev", "_drawn", "_ident")

    def __init__(self, ev, drawn, ident):
        self._ev, self._drawn, self._ident = ev, drawn, ident

    def u(self, seat, use, i=0):
        self._drawn.add(self._ident)
        return self._ev.u(seat, use, i)

    def below(self, n, seat, use, i=0):
        self._drawn.add(self._ident)
        return self._ev.below(n, seat, use, i)

    def chance(self, num, den, seat, use, i=0):
        self._drawn.add(self._ident)
        return self._ev.chance(num, den, seat, use, i)

    def pick(self, weights, seat, use, i=0):
        self._drawn.add(self._ident)
        return self._ev.pick(weights, seat, use, i)


class _ProbeStreams(A.Streams):
    def __init__(self, seed, run, k, drawn=None, target=None, alt=1):
        super().__init__(seed, run, k)
        self.drawn = drawn
        self.target = target
        self.alt = A.Streams(seed + 7919 * alt, run, k) if target is not None else None

    def event(self, kind, name):
        ev = super().event(kind, name)
        if self.target == (kind, name):
            ev = self.alt.event(kind, name)
        if self.drawn is not None:
            return _MarkStream(ev, self.drawn, (kind, name))
        return ev


def _probe_through(model, policy, seed, run, drawn=None, target=None, alt=1):
    table = model.time_table()
    state = model.initial_state()
    outs = []
    for k in range(model.n_sections()):
        tally = A.Tally(table, False, None)
        ask = A.Asker(policy)
        out = tally.finish(model.simulate(k, state, ask, _ProbeStreams(seed, run, k, drawn, target, alt), tally), ask.log)
        outs.append(out)
        if out.exit_state is None:
            break
        state = out.exit_state
    return outs


def _check_r03_events(model, pol, seed, runs, label, res):
    """運に依る出来事（流れから引いた出来事）ごとに、その流れだけを替えると、結果が変わるか。戦闘があった通しでは、
    戦闘の流れから引いているか。"""
    base, drawn_by = {}, {}
    for i in range(runs):
        drawn = set()
        try:
            outs = _probe_through(model, pol, seed, i, drawn)
        except Exception as e:
            _exc(res, "R03", _at(label, i), e, traceback.format_exc())
            continue
        base[i] = [A.outcome_digest(o) for o in outs]
        drawn_by[i] = drawn
        battles = sum(o.cnt.get("battle_wild", 0) + o.cnt.get("battle_trainer", 0) for o in outs)
        if battles and not any(kind == "戦闘" for kind, _ in drawn):
            res.fail("R03", _at(label, i), "戦闘があるのに、戦闘の流れから引いていない")
    idents = sorted(set().union(*drawn_by.values())) if drawn_by else []
    for ident in idents:
        res.add("R03", "出来事")
        changed = False
        tries = [(i, a) for a in range(1, R03_ALTS + 1) for i in sorted(drawn_by) if ident in drawn_by[i]][:R03_TRIES]
        for i, a in tries:   # 運で変わる見込みが小さい出来事でも、外れにしないよう、種を替えて何度か試す
            try:
                alt = [A.outcome_digest(o) for o in _probe_through(model, pol, seed, i, None, ident, a)]
            except Exception as e:
                _exc(res, "R03", _at(label, i), e, traceback.format_exc())
                changed = True
                break
            if alt != base[i]:
                changed = True
                break
        if not changed:
            res.add("R03", "運で変わらない")
            res.fail("R03", _at(label), "出来事 %r の流れを替えても、どの通しでも結果が変わらない" % (ident,))


# =============================================================================================
# 結果の形の検査（O02・O03・O04）。外れなら理由の短い文（詳しい記録にだけ書く）、合えば None
# =============================================================================================
def _tol(x):
    return 1e-6 + 1e-9 * abs(x)


def _check_o02(out, segs):
    used = dict((m, 0) for m in A.MOVE_MODES)
    for sid, n in out.seg_cnt.items():
        s = segs.get(sid)
        if s is None:
            return "その区間の表に無い経路の区間を通った"
        if s.mode not in used:
            return "経路の区間の歩き方が語彙に無い"
        used[s.mode] += s.steps * n
    for mode, v in used.items():
        if v > out.cnt.get(A.STEP_TYPE_OF_MODE[mode], 0):
            return "歩き方 %s の歩数" % mode
    return None


def _check_o03(out, ev_ids=None):
    w, s = out.n_wipes, out.wipe_streak
    if type(w) is not int or type(s) is not int or not 0 <= s <= w or (w >= 1 and s < 1):
        return "全滅の回数と、続けての全滅の回数"
    if out.aborted:
        if w != A.MAX_WIPES or out.exit_state is not None:
            return "途中で終えた"
    elif w >= A.MAX_WIPES:
        return "全滅の上限"
    if out.unfinished and (out.exit_state is not None or out.aborted):
        return "計算を終えなかった"
    if out.exit_state is None and not (out.aborted or out.unfinished):
        return "途中で終えた印も、計算を終えなかった印も無いのに、出口の状態が無い"
    fc, ft = out.first_wipe_cnt, out.first_wipe_game_time
    if w == 0:
        if fc is not None or ft is not None:
            return "全滅が無いのに、最初の全滅の写しがある"
    else:
        if fc is None or ft is None or len(ft) != A.N_GT:
            return "最初の全滅の写しが無い"
        for t, n in fc.items():
            if n > out.cnt.get(t, 0):
                return "最初の全滅の回数が、全体を超える"
        for g in range(A.N_GT):
            if ft[g] > out.game_time[g] + _tol(out.game_time[g]):
                return "最初の全滅の時間が、全体を超える"
    tot = sum(out.game_time)
    if abs(tot - sum(out.gt_by_type.values())) > _tol(tot):
        return "型ごとの時間の和"
    for g in range(A.N_GT):
        if abs(sum(out.gt_by_label[g]) - out.game_time[g]) > _tol(out.game_time[g]):
            return "根拠ごとの時間の和"
    for t, n in out.unknown_cnt.items():
        if n > out.cnt.get(t, 0):
            return "仮置きの回数"
    if sum(out.event_cnt.values()) != out.cnt.get("event", 0):
        return "イベントの回数"
    if ev_ids is not None and any(e not in ev_ids for e in out.event_cnt):
        return "その区間の表に無いイベントを通った"
    if out.game_time[A.GT_TEXT] > 0 and not any(out.cnt.get(t, 0) for t in _TEXT_TYPES) \
            and not any(n for t, n in out.cnt.items() if t.startswith(A.EXTRA_PREFIX)):
        return "文字の時間があるのに、文字の型の回数が無い"
    blk = {}
    for b in out.blocks:
        for t, n in b[2].items():
            blk[t] = blk.get(t, 0) + n
    if dict((t, n) for t, n in blk.items() if n) != dict((t, n) for t, n in out.cnt.items() if n):
        return "回数の内訳の和"
    return None


def _plain_name(v, cap=TRACE_NAME_MAX):
    return (type(v) is str and 1 <= len(v) <= cap
            and not any(ord(c) < 32 or 127 <= ord(c) <= 159 or c in "  " for c in v))


def _key_ok(key):
    try:
        A.parse_key(key)
        return True
    except A.ContractError:
        return False


def _check_names(out, ctx):
    """O04 の一部: まとまりの名前と、届かなかった印の形（trace の有無に依らない）。"""
    for kind, name, _, _ in out.blocks:
        if kind == "道":
            ok = name in ctx.seg_ids
        elif kind == "戦闘":
            ok = type(name) is str and bool(A._FIELD_RE.fullmatch(name))
        elif kind == "決め":
            ok = type(name) is str and (_key_ok(name) or (name.startswith("店/") and bool(A._FIELD_RE.fullmatch(name[2:]))))
        else:
            ok = name == "" or name in ctx.ev_ids or (type(name) is str and bool(A._ID_RE.fullmatch(name)))
        if not ok:
            return "まとまりの名前の形"
    for key in out.unreached:
        if type(key) is not str or not _key_ok(key):
            return "届かなかった印の形"
    return None


def _check_o04(out, ctx):
    tr = out.trace
    if tr is None:
        return "trace が無い"
    cnt, seg, asks, wipes, returns, last = {}, {}, [], 0, 0, None
    for e in tr:
        if not isinstance(e, A.TraceEvent) or type(e.count) is not int or e.count < 1:
            return "出来事の形"
        if not isinstance(e.names, dict) or not isinstance(e.numbers, dict) or not isinstance(e.battle, dict):
            return "出来事の欄の形"
        if e.type == A.TRACE_ASK:
            asks.append((e.ref, e.names.get("選択肢"), e.numbers.get("数", 0)))
            if set(e.names) != {"選択肢"} or not _plain_name(e.names["選択肢"], A.TRACE_OPTION_MAX) \
                    or set(e.numbers) - {"数"}:
                return "問いの出来事の欄"
            continue
        if e.type in (A.TRACE_SEGMENT, A.TRACE_SEGMENT_PARTIAL):
            if e.ref not in ctx.seg_ids:
                return "経路の区間の印の ref"
            if e.type == A.TRACE_SEGMENT:
                seg[e.ref] = seg.get(e.ref, 0) + 1
            continue
        if e.type == A.TRACE_WIPE:
            wipes += 1
            last = "wipe"
            continue
        if e.type == A.TRACE_WIPE_RETURN:
            returns += 1
            last = "return"
            continue
        # ここからは、モデルが数えた出来事
        cnt[e.type] = cnt.get(e.type, 0) + e.count
        if e.ref not in ("",) and e.ref not in ctx.seg_ids and e.ref not in ctx.ev_ids:
            return "ref の形"
        for key, v in e.names.items():
            if key not in A.TRACE_MODEL_NAME_KEYS:
                return "names の鍵"
            if not _plain_name(v):
                return "names の値"
        for key, v in e.numbers.items():
            if key not in A.TRACE_MODEL_NUMBER_KEYS or type(v) is not int or v < 0:
                return "numbers の鍵か値"
        if e.battle:
            if set(e.battle) != {"主体", "種類"} or e.battle["主体"] not in A.BATTLE_ACTORS \
                    or e.battle["種類"] not in A.BATTLE_MSG_KINDS:
                return "battle の印"
        if e.type in _BATTLE_TYPES:
            if not e.battle:
                return "戦闘の中の型に、battle の印が無い"
            kind, who = e.battle["種類"], e.battle["主体"]
            hp = "自分のHP" in e.numbers and "自分の最大HP" in e.numbers
            if kind == "技を使った" and ("技" not in e.names or who not in ("自分", "相手")):
                return "技を使った出来事に、技の名前か主体が無い"
            if e.type in ("battle_wild", "battle_trainer", "battle_end") and not hp:
                return "戦闘の始まりか終わりに、自分の HP が無い"
            if kind == "体力が変わった" and who == "自分" and not hp:
                return "自分の体力が変わった出来事に、自分の HP が無い"
            if e.type == "battle_trainer" and "人物" not in e.names:
                return "トレーナーとの戦闘の始まりに、人物の名前が無い"
    if cnt != dict((t, n) for t, n in out.cnt.items() if n):
        return "型ごとの回数"
    if seg != dict((s, n) for s, n in out.seg_cnt.items() if n):
        return "経路の区間の回数"
    if wipes != out.n_wipes:
        return "全滅の回数"
    if returns > wipes or (wipes and not (out.aborted or out.unfinished) and last != "return"):
        return "全滅の後に、戻った印が無い"
    if asks != [(d[0], d[1], d[2]) for d in out.decisions]:
        return "問いの並び"
    return _check_names(out, ctx)


# =============================================================================================
# 一覧（catalog）と、手順書の文（C01・Q04・Q06）
# =============================================================================================
_FIELD_RE = re.compile(A.FIELD_PATTERN)
_OPTION_RE = re.compile(A.OPTION_PATTERN)


def _key_hit(key, ekey):
    """鍵 key が、一覧の鍵 ekey に合うか（同じか、ekey の末尾が /* で、そこまでの欄が同じ）。"""
    if key == ekey:
        return True
    tail = A.KEY_SEP + A.KEY_ANY
    if ekey.endswith(tail):
        pre = ekey[:-len(tail)].split(A.KEY_SEP)
        parts = key.split(A.KEY_SEP)
        return len(parts) > len(pre) and parts[:len(pre)] == pre
    return False


def _name_hit(name, ename):
    return name == ename or (ename.endswith("*") and name.startswith(ename[:-1]))


def _opt_hit(o, eo):
    """問われた選択肢 o が、一覧の選択肢 eo に合うか（数の選択肢は、名前が合い、上限が一覧の上限以下）。"""
    if type(o) is tuple:
        return type(eo) is tuple and _name_hit(o[0], eo[0]) and o[1] <= eo[1]
    return type(eo) is str and _name_hit(o, eo)


def _opt_name_hit(name, eo):
    return _name_hit(name, eo if type(eo) is str else eo[0])


def _cat_key_ok(key):
    """一覧の鍵の形（作戦の表の行の鍵と同じ条件に加えて、/* でまとめてよいのは CATALOG_ANY_FIELDS の欄だけ）。"""
    if type(key) is not str:
        return False
    tail = A.KEY_SEP + A.KEY_ANY
    wide = key.endswith(tail)
    parts = (key[:-len(tail)] if wide else key).split(A.KEY_SEP)
    if parts[0] not in A.KIND_FIELDS:
        return False
    fields = A.KIND_FIELDS[parts[0]]
    nf = len(fields)
    if (wide and len(parts) - 1 >= nf) or (not wide and len(parts) - 1 != nf):
        return False
    if wide and any(f not in A.CATALOG_ANY_FIELDS for f in fields[len(parts) - 1:]):
        return False
    return all(_FIELD_RE.fullmatch(p) for p in parts[1:])


def _cat_name_ok(name):
    if type(name) is not str:
        return False
    if name.endswith("*"):
        return name[:-1] in A.CATALOG_ANY_PREFIXES
    return bool(_OPTION_RE.fullmatch(name))


def _cat_option_ok(o):
    if type(o) is str:
        return _cat_name_ok(o)
    return (type(o) is tuple and len(o) == 2 and _cat_name_ok(o[0]) and type(o[1]) is int and 1 <= o[1] <= A.NUM_MAX)


def _check_c01(model, nsec, res):
    """一覧の形を確かめ、一覧の行を返す（読めなければ None）。"""
    try:
        cat = model.catalog()
        if not isinstance(cat, (tuple, list)) or len(cat) != 2:
            res.fail("C01", "", "catalog() の返りが (entries, enables) でない")
            return None
        entries, enables = list(cat[0]), list(cat[1])
    except Exception:
        res.fail("C01", "", traceback.format_exc())
        return None
    res.add("C01", "行", len(entries))
    res.add("C01", "つながり", len(enables))
    good = []
    for j, e in enumerate(entries):
        why = None
        if not isinstance(e, A.CatalogEntry):
            why = "行の型"
        elif not _cat_key_ok(e.key):
            why = "鍵の形"
        elif not isinstance(e.options, (tuple, list)) or not e.options or not all(_cat_option_ok(o) for o in e.options):
            why = "選択肢の形"
        elif len(set(o if type(o) is str else o[0] for o in e.options)) != len(e.options):
            why = "選択肢の名前の重なり"
        elif type(e.section) is not int or not -1 <= e.section < nsec:
            why = "区間の番号"
        if why:
            res.fail("C01", "", "一覧の %d 行目: %s" % (j + 1, why))
        else:
            good.append(e)
    for j, en in enumerate(enables):
        if not isinstance(en, A.Enable) or not all(type(x) is str for x in
                                                    (en.src_key, en.src_option, en.dst_key, en.dst_option)):
            res.fail("C01", "", "つながりの %d 行目: 型" % (j + 1))
            continue
        for key, opt, side in ((en.src_key, en.src_option, "元"), (en.dst_key, en.dst_option, "先")):
            if not _cat_key_ok(key) or not _cat_name_ok(opt):
                res.fail("C01", "", "つながりの %d 行目: %s の形" % (j + 1, side))
            elif not any(_key_hit(key, e.key) and any(_opt_name_hit(opt, eo) for eo in e.options) for e in good):
                res.fail("C01", "", "つながりの %d 行目: %s が一覧に無い" % (j + 1, side))
    res.ok("C01")
    return good


def _check_q04(ctx, entries, res):
    for key in sorted(ctx.seen):
        res.add("Q04", "鍵")
        hits = [e for e in entries if _key_hit(key, e.key)]
        where = ctx.first.get(key, "")
        if not hits:
            res.fail("Q04", where, "鍵が一覧に無い: %r" % key)
            continue
        for k in sorted(ctx.secs.get(key, ())):
            if not any(e.section in (-1, k) for e in hits):
                res.fail("Q04", where, "問われた区間が、一覧の区間と合わない: %r 区間 %d" % (key, k + 1))
        for o in sorted(ctx.seen[key], key=str):
            res.add("Q04", "選択肢")
            if not any(_opt_hit(o, eo) for e in hits for eo in e.options):
                res.fail("Q04", where, "選択肢が一覧に無い: %r %r" % (key, o))
    res.ok("Q04")


def _text_ok(v):
    return type(v) is str and 1 <= len(v) <= TEXT_MAX and "\n" not in v and "\r" not in v


def _check_q06(model, ctx, res):
    for key in sorted(ctx.seen):
        where = ctx.first.get(key, "")
        res.add("Q06", "鍵")
        try:
            ok = _text_ok(model.key_text(key))
        except Exception:
            res.fail("Q06", where, traceback.format_exc())
            ok = True
        if not ok:
            res.fail("Q06", where, "key_text: %r" % key)
        for o in sorted(ctx.seen[key], key=str):
            res.add("Q06", "選択肢")
            if type(o) is str:
                cases = [(o, 0)]
            else:   # 数の選択肢は、下の端・途中・上の端で
                cases = [(o[0], n) for n in sorted({1, (o[1] + 1) // 2, o[1]})]
            for name, n in cases:
                try:
                    ok = _text_ok(model.option_text(key, name, n))
                except Exception:
                    res.fail("Q06", where, traceback.format_exc())
                    ok = True
                if not ok:
                    res.fail("Q06", where, "option_text: %r %r %d" % (key, name, n))
    res.ok("Q06")


# =============================================================================================
# モデルの形の定数（C03）
# =============================================================================================
_VERSION_RE = re.compile(A.VERSION_PATTERN)
_CUE_RE = re.compile(A.CUE_PATTERN)
_BAND_RE = re.compile(A.BAND_NAME_PATTERN)
_OTHER_RE = re.compile(A.OTHER_NAME_PATTERN)
_LINE_SEPS = ("\u2028", "\u2029")   # 行の区切りの字（CUE_PATTERN の外で、目印と合図に使わない）


def _cue_ok(cue):
    """目印・合図の形（CUE_PATTERN に合い、行の区切りの字を含まない）。"""
    return type(cue) is str and bool(_CUE_RE.fullmatch(cue)) and not any(c in cue for c in _LINE_SEPS)


def _seg_why(s):
    if not isinstance(s, A.Segment):
        return "経路の区間の型"
    if type(s.id) is not str or not A._ID_RE.fullmatch(s.id):
        return "経路の区間の id"
    for cue in (s.start_cue, s.end_cue):
        if not _cue_ok(cue):
            return "目印"
    for v in (s.steps, s.steps_low, s.steps_high, s.encounter_steps):
        if type(v) is not int:
            return "歩数の型"
    if s.steps < 0 or not 0 <= s.encounter_steps <= s.steps:
        return "歩数"
    if s.steps_low != -1 and not 0 <= s.steps_low <= s.steps:
        return "歩数の下限"
    if s.steps_high != -1 and s.steps_high < s.steps:
        return "歩数の上限"
    if s.steps_label not in A.STEP_LABELS or s.end_kind not in A.SEG_END_KINDS or s.mode not in A.MOVE_MODES:
        return "経路の区間の語彙"
    return None


def _check_c03(model, nsec, res):
    def bad(why):
        res.fail("C03", "", why)

    try:
        v = model.version
        if type(v) is not str or not _VERSION_RE.fullmatch(v):
            bad("version の形")
        types = tuple(model.count_types())
        extra = tuple(model.extra_count_types)
        if len(set(extra)) != len(extra) or any(
                type(t) is not str or not t.startswith(A.EXTRA_PREFIX) or not _OTHER_RE.fullmatch(t[len(A.EXTRA_PREFIX):])
                or t in A.VOCAB_IDS for t in extra):
            bad("足した型の形")
        bands = tuple(model.time_bands)
        if len(set(bands)) != len(bands) or any(type(b) is not str or not _BAND_RE.fullmatch(b) for b in bands):
            bad("time_bands の形")
        table = model.time_table()
        if not isinstance(table, dict) or any(t not in table for t in types):
            bad("時間の定数の表に、型の行が無い")
        taken = set(types) | set(A.TRACE_ONLY_TYPES)
        for k in range(nsec):
            for s in model.segments(k):
                res.add("C03", "経路の区間")
                why = _seg_why(s)
                if why:
                    bad("区間 %d の経路の区間: %s" % (k + 1, why))
                    continue
                if s.id in taken:
                    bad("区間 %d の経路の区間の id が、ほかの id か型の名前と重なる" % (k + 1))
                taken.add(s.id)
            for e in model.events(k):
                res.add("C03", "イベント")
                if not isinstance(e, A.Event) or type(e.id) is not str or not A._ID_RE.fullmatch(e.id) \
                        or not _cue_ok(e.cue):
                    bad("区間 %d のイベントの形" % (k + 1))
                    continue
                if e.id in taken:
                    bad("区間 %d のイベントの id が、ほかの id か型の名前と重なる" % (k + 1))
                taken.add(e.id)
    except Exception:
        res.fail("C03", "", traceback.format_exc())
    res.ok("C03")


# =============================================================================================
# コードの形の検査（R01・W02 の (ア)）と、ファイルの一覧（W02 の (イ)）
# =============================================================================================
def _under(path, root):
    path, root = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def _scan_files(model, work):
    """調べるファイル（モジュールの説明の「見る範囲」）。"""
    mod = sys.modules.get(type(model).__module__)
    path = getattr(mod, "__file__", None)
    if not path:
        return None
    path = os.path.abspath(path)
    folder = os.path.dirname(path)
    api_dir = os.path.dirname(os.path.abspath(A.__file__))
    files = {path}
    if os.path.normcase(folder) != os.path.normcase(api_dir):
        for d, dirs, names in os.walk(folder):
            dirs[:] = sorted(x for x in dirs if x not in WALK_SKIP)
            files.update(os.path.join(d, n) for n in names if n.endswith(".py"))
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if not f or not f.endswith(".py"):
            continue
        f = os.path.abspath(f)
        if _under(f, work) and not _under(f, api_dir) \
                and not any(p in WALK_SKIP for p in os.path.relpath(os.path.dirname(f), work).split(os.sep)):
            files.add(f)
    return sorted(files)


def _top(name):
    return (name or "").split(".")[0]


def _const_str(node):
    return node.value if isinstance(node, ast.Constant) and type(node.value) is str else None


def _open_writes(call, mode_index):
    """open の呼び出しが、書き込みになりうるか（書き方が定数で w・a・x・+ を含む、または定数でない）。"""
    mode = None
    for kw in call.keywords:
        if kw.arg in ("mode", "flags"):
            mode = kw.value
    if mode is None and len(call.args) > mode_index:
        mode = call.args[mode_index]
    if mode is None:
        return False
    s = _const_str(mode)
    if s is None:
        return True
    return any(c in s for c in "wax+")


def _scan_tree(tree):
    """(R01 の当たり, W02 の当たり) を、行の番号の並びで返す。"""
    r01, w02 = [], []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            for a in node.names:
                if _top(a.name) in R01_MODULES:
                    r01.append(line)
                if _top(a.name) in W02_MODULES:
                    w02.append(line)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                top = _top(node.module)
                if top in R01_MODULES:
                    r01.append(line)
                if top in W02_MODULES:
                    w02.append(line)
                if top == "os":
                    for a in node.names:
                        if a.name == "urandom":
                            r01.append(line)
                        if a.name in W02_OS:
                            w02.append(line)
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "os":
                if node.attr == "urandom":
                    r01.append(line)
                if node.attr in W02_OS:
                    w02.append(line)
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id in R01_CALLS:
                    r01.append(line)
                if f.id == "open" and _open_writes(node, 1):
                    w02.append(line)
                if f.id == "__import__" and node.args:
                    top = _top(_const_str(node.args[0]))
                    if top in R01_MODULES:
                        r01.append(line)
                    if top in W02_MODULES:
                        w02.append(line)
            elif isinstance(f, ast.Attribute):
                if f.attr in W02_PATH_CALLS:
                    w02.append(line)
                # X.open は、X が io・codecs・os・gzip・bz2・lzma の名前のときだけ、ファイルの口として見る
                if f.attr == "open" and isinstance(f.value, ast.Name) and f.value.id in _OPEN_MODE_SECOND:
                    if _open_writes(node, 1):
                        w02.append(line)
                if f.attr == "import_module" and node.args:
                    top = _top(_const_str(node.args[0]))
                    if top in R01_MODULES:
                        r01.append(line)
                    if top in W02_MODULES:
                        w02.append(line)
    return r01, w02


def _check_code(model, res, work):
    try:
        files = _scan_files(model, work)
    except Exception:
        files = None
    if files is None:
        res.fail("R01", "", "モデルのモジュールのファイルが分からない")
        res.fail("W02", "", "モデルのモジュールのファイルが分からない")
        return
    for path in files:
        res.add("R01", "ファイル")
        res.add("W02", "ファイル")
        try:
            with io.open(path, "rb") as f:
                tree = ast.parse(f.read(), filename=path)
        except Exception:
            tb = traceback.format_exc()
            res.fail("R01", "", "読めない: %s\n%s" % (path, tb))
            res.fail("W02", "", "読めない: %s" % path)
            continue
        r01, w02 = _scan_tree(tree)
        for line in r01:
            res.fail("R01", "", "%s:%d" % (path, line))
        for line in w02:
            res.fail("W02", "", "%s:%d" % (path, line))
    res.ok("R01")
    res.ok("W02")


def _listing(root):
    """作業の場所の下のファイルの一覧（名前 → 大きさ）。.tmp・__pycache__・.git の下は除く。"""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in LISTING_SKIP]
        for f in files:
            p = os.path.join(d, f)
            try:
                out[os.path.relpath(p, root)] = os.path.getsize(p)
            except OSError:
                pass
    return out


# =============================================================================================
# 本体
# =============================================================================================
def _check_p01(model, ctx, label, rows, seed, traced, res):
    """P01: 鍵ごとに、その鍵が初めて問われる通しで、その鍵の行だけを足し、実際に違う選びになったときに、
    それより前の出来事（戦闘の印を含む trace の全部の欄）が変わらないか。"""
    first = {}
    for i in sorted(traced):
        for k, o in enumerate(traced[i]):
            for j, d in enumerate(o.decisions):
                first.setdefault(d[0], (i, k, j, d[1], d[2]))
    for key, (i, k, j, opt, n) in sorted(first.items()):
        outs = traced[i]
        cands = []
        for o in sorted(ctx.seen.get(key, ()), key=str):
            if type(o) is str:
                if o != opt:
                    cands.append((o, 0))
            else:
                for m in sorted({1, o[1]}):
                    if (o[0], m) != (opt, n):
                        cands.append((o[0], m))
        if not cands:
            continue
        res.add("P01", "替えた鍵")
        differed = False
        for name, m in cands[:P01_TRIES]:
            row = (key, "いつも", None, name, m)
            try:
                alt = A.run_through(model, A.Policy([row] + list(rows)), seed, i, tracing=True)
            except Exception as e:
                _exc(res, "P01", _at(label, i, k), e, traceback.format_exc())
                differed = True
                break
            same = (len(alt) > k
                    and [A.outcome_digest(x, False) for x in alt[:k]] == [A.outcome_digest(x, False) for x in outs[:k]]
                    and [_trace_all(x) for x in alt[:k]] == [_trace_all(x) for x in outs[:k]]
                    and [d[:3] for d in alt[k].decisions[:j]] == [d[:3] for d in outs[k].decisions[:j]]
                    and _trace_until(alt[k], key) == _trace_until(outs[k], key))
            if not same:
                res.add("P01", "前が変わった")
                res.fail("P01", _at(label, i, k), "鍵 %r" % key)
                differed = True
                break
            dec = alt[k].decisions
            if len(dec) > j and dec[j][0] == key and (dec[j][1], dec[j][2]) != (opt, n):
                differed = True
                break
        if not differed:
            res.add("P01", "替えられなかった")
    res.ok("P01")


def _not_move(o):
    """「戦闘の手」の選択肢が、技の組（「技:」で始まる）でないか。"""
    return not (o if type(o) is str else o[0]).startswith("技:")


def _check_move_orders(ctx, bases, seed, runs, res):
    """Q07・Q08: 技の組の並べ方（move_order）の値ごとにモデルを作り直し、元の表ごとに、通しを形の検査つきで模擬する（Q07）。
    同じ表・同じ種・同じ通しの番号で、通しの最初の「戦闘の手」の問いを、2 つの値で比べる（Q08）。最後に、作った 2 つの
    モデルで Q09 を当てる（_check_q09）。"""
    n = min(runs, MOVE_ORDER_RUNS)
    ctxs = {}
    for order in A.MOVE_ORDERS:
        res.add("Q07", "並べ方")
        try:
            m = _load(ctx.spec, move_order=order)
            if getattr(m, "move_order", None) != order:
                raise A.ContractError("Q07", "作ったモデルの move_order が、渡した値でない")
            ctxs[order] = _Ctx(m, ctx.nsec, ctx.spec)
        except Exception as e:
            _exc(res, "Q07", "", e, traceback.format_exc(), sim=False)
    firsts = {}
    for order in A.MOVE_ORDERS:
        c = ctxs.get(order)
        if c is None:
            continue
        for label, rows in bases:
            try:
                pol = A.Policy(rows)
            except Exception:
                continue   # 元の表を読めないことは、C02 が見る
            for i in range(n):
                res.add("Q07", "通し")
                c.hand_first = []
                outs, err = _through_checked(c, pol, seed, i, label)
                if err:
                    k, e, tb = err
                    _exc(res, "Q07", _at(label, i, k), e, tb)
                    continue
                firsts[(order, label, i)] = c.hand_first[0] if c.hand_first else None
    res.ok("Q07")
    first_order, second_order = A.MOVE_ORDERS[0], A.MOVE_ORDERS[1]
    for label, _rows in bases:
        for i in range(n):
            ka, kb = (first_order, label, i), (second_order, label, i)
            if ka not in firsts or kb not in firsts:
                _cannot(res, "Q08", _at(label, i))
                continue
            fa, fb = firsts[ka], firsts[kb]
            if fa is None and fb is None:
                continue
            res.add("Q08", "問い")
            if fa is None or fb is None:
                res.fail("Q08", _at(label, i), "片方にだけ、戦闘の手の問いがある")
            elif fa[0] != fb[0]:
                res.fail("Q08", _at(label, i), "最初の戦闘の手の問いの鍵が違う: %r %r" % (fa[0], fb[0]))
            elif set(fa[1]) != set(fb[1]):
                res.fail("Q08", _at(label, i), "選択肢の集まりが違う: %r\n%r" % (fa[1], fb[1]))
            elif [o for o in fa[1] if _not_move(o)] != [o for o in fb[1] if _not_move(o)]:
                res.fail("Q08", _at(label, i), "技の組でない選択肢の並びが違う: %r\n%r" % (fa[1], fb[1]))
    res.ok("Q08")
    _check_q09(dict((o, c.model) for o, c in ctxs.items()), bases, seed, n, res)


# ---- Q09: 答えの写しと、戦闘の中で並べ直さないこと ----------------------------------------------------
class _Q09Stop(Exception):
    """Q09 の答えの写しで、問いが合わなくなった（そこで、その区間の模擬を止める）。"""


def _move_set(key, obs):
    """「戦闘の手」の問いに添えた量から、場に出ている個体の技の組（技の名前を字の順にした組）。読めなければ None。"""
    parts = key.split(A.KEY_SEP)
    if len(parts) != 4 or obs is None:
        return None
    try:
        v = obs("個体の技" + A.QUAL_SEP + parts[3])
    except Exception:
        return None
    if type(v) is not tuple or not all(type(x) is str for x in v):
        return None
    return tuple(sorted(v))


class _Q09Rec(A.Asker):
    """Q09: 作戦の表のとおりに答え（Asker と同じ）、問いごとに（鍵, 選択肢の組, 答えの名前, 数, 技の組）を覚える。"""
    __slots__ = ("asked",)

    def __init__(self, policy, tally, asked):
        super().__init__(policy, False, tally)
        self.asked = asked

    def __call__(self, key, options, obs=None):
        name, n = super().__call__(key, options, obs)
        mset = _move_set(key, obs) if key.split(A.KEY_SEP, 1)[0] == "戦闘の手" else None
        self.asked.append((key, tuple(options), name, n, mset))
        return name, n


class _Q09Replay(A.Asker):
    """Q09: 覚えた答えを、順に、名前で返す（作戦の表は読まない）。問いが合わなくなったら、理由を why に入れて止める。"""
    __slots__ = ("want", "j", "why")

    def __init__(self, policy, want):
        super().__init__(policy)
        self.want, self.j, self.why = want, 0, None

    def _stop(self, why):
        self.why = why
        raise _Q09Stop()

    def __call__(self, key, options, obs=None):
        if self.j >= len(self.want):
            self._stop("並べ方 一覧 の方で、問いが多い: %r" % (key,))
        wkey, wopts, name, n, _mset = self.want[self.j]
        self.j += 1
        opts = tuple(options)
        if key != wkey:
            self._stop("問いの鍵が違う: %r %r" % (wkey, key))
        if set(opts) != set(wopts):
            self._stop("選択肢の集まりが違う: %r\n%r\n%r" % (key, wopts, opts))
        if [o for o in opts if _not_move(o)] != [o for o in wopts if _not_move(o)]:
            self._stop("技の組でない選択肢の並びが違う: %r\n%r\n%r" % (key, wopts, opts))
        if not any((o == name and n == 0) if type(o) is str else (o[0] == name and 1 <= n <= o[1]) for o in opts):
            self._stop("答えの名前が選択肢に無い: %r %r" % (key, name))
        self.log.append((key, name, n, -1))
        return name, n


def _q09_battles(out, asked):
    """Q09 の (2): 区間の結果の trace と、覚えた問いを結んで、同じ戦闘・同じ鍵・同じ技の組の「戦闘の手」の問いどうしで、
    両方にある技の相対の順が同じかを見る。返り: (比べた問いの数, 外れの文か None)。trace と問いを結べなくなったら、
    そこから先は比べない（誤って止めない方を取る）。"""
    cur, nb, j, groups, compared = None, 0, 0, {}, 0
    for ev in out.trace or ():
        if ev.type in _BATTLE_START:
            nb += 1
            cur = nb
        elif ev.type in _BATTLE_STOP:
            cur = None
        elif ev.type == A.TRACE_ASK:
            if j >= len(asked) or asked[j][0] != ev.ref:
                return compared, None
            key, opts, _name, _n, mset = asked[j]
            j += 1
            if cur is None or mset is None or key.split(A.KEY_SEP, 1)[0] != "戦闘の手":
                continue
            moves = [o for o in opts if type(o) is str and o.startswith("技:")]
            seen = groups.setdefault((cur, key, mset), [])
            for prev in seen:
                common = set(prev) & set(moves)
                if [o for o in prev if o in common] != [o for o in moves if o in common]:
                    return compared, "戦闘の中で、技の並びが変わった: %r\n%r\n%r" % (key, prev, moves)
            if seen:
                compared += 1
            seen.append(moves)
    return compared, None


def _q09_compare(model_a, model_b, policy, seed, run):
    """Q09 の通し 1 本。model_a は "見込み"、model_b は "一覧" のモデル。
    返り: (外れの並び〔(区間の番号, 文)〕, 写した問いの数, 戦闘の中で比べた問いの数)。"""
    bad = []
    # (1) "見込み" で、作戦の表のとおりに模擬して、答えを覚える（trace つき。戦闘の切れ目を見るため）
    table = model_a.time_table()
    state = model_a.initial_state()
    outs_a, asked = [], []
    for k in range(model_a.n_sections()):
        tally = A.Tally(table, True, None)
        qs = []
        ask = _Q09Rec(policy, tally, qs)
        out = tally.finish(model_a.simulate(k, state, ask, A.Streams(seed, run, k), tally), ask.log)
        outs_a.append(out)
        asked.append(qs)
        if out.exit_state is None:
            break
        state = out.exit_state
    # (1) の続き: "一覧" で、同じ種で、覚えた答えを名前で返して模擬し、区間ごとの結果を比べる
    table = model_b.time_table()
    state = model_b.initial_state()
    for k in range(len(outs_a)):
        tally = A.Tally(table, False, None)
        ask = _Q09Replay(policy, asked[k])
        try:
            exit_state = model_b.simulate(k, state, ask, A.Streams(seed, run, k), tally)
        except _Q09Stop:
            exit_state = None
        if ask.why:
            bad.append((k, ask.why))
            break
        if ask.j != len(asked[k]):
            bad.append((k, "並べ方 一覧 の方で、問いが少ない"))
            break
        out = tally.finish(exit_state, ask.log)
        if A.outcome_digest(out, False) != A.outcome_digest(outs_a[k], False):
            bad.append((k, "答えを写して模擬した結果が違う"))
            break
        if out.exit_state is None:
            break
        state = out.exit_state
    # (2) 戦闘の中で並べ直さない
    compared = 0
    for k, out in enumerate(outs_a):
        c, why = _q09_battles(out, asked[k])
        compared += c
        if why:
            bad.append((k, why))
    return bad, sum(len(q) for q in asked), compared


def _check_q09(models, bases, seed, n, res):
    """Q09: 元の表ごとに、通しを n 本、_q09_compare で見る。2 つの並べ方のモデルが作れていなければ、当てられない（外れ）。"""
    a, b = models.get(A.MOVE_ORDERS[0]), models.get(A.MOVE_ORDERS[1])
    if a is None or b is None:
        _cannot(res, "Q09", "")
        return
    for label, rows in bases:
        try:
            pol = A.Policy(rows)
        except Exception:
            continue   # 元の表を読めないことは、C02 が見る
        for i in range(n):
            try:
                bad, n_asked, compared = _q09_compare(a, b, pol, seed, i)
            except Exception as e:
                _exc(res, "Q09", _at(label, i), e, traceback.format_exc(), sim=False)
                continue
            res.add("Q09", "問い", n_asked)
            res.add("Q09", "戦闘の中", compared)
            for k, why in bad:
                res.fail("Q09", _at(label, i, k), why)
    res.ok("Q09")


def _per_base(model, ctx, label, rows, seed, runs, res, keep):
    """1 つの元の表で、D01・D04・S02・形の検査つきの模擬・R03・O04・P01・P02・C02・T01 を当てる。"""
    nsec = ctx.nsec
    at = _at(label)
    try:
        pol = A.Policy(rows)
    except Exception as e:
        _exc(res, "C02", at, e, traceback.format_exc(), sim=False)
        return None

    def digests(item, seed_, mdl=None, **kw):
        try:
            return _digests(mdl or model, pol, seed_, runs, **kw)
        except Exception as e:
            _exc(res, item, at, e, traceback.format_exc())
            return None

    # D01・S02
    d1 = digests("D01", seed)
    d2 = digests("D01", seed)
    for item, other in (("D01", d2), ("S02", digests("S02", seed, cut=True))):
        res.add(item, "通し", runs)
        if d1 is None or other is None:
            _cannot(res, item, at)
            continue
        i = _first_diff(d1, other)
        if i is None:
            res.ok(item)
        else:
            res.fail(item, _at(label, i), "")
    # D04: 新しいモデルで、逆の順に模擬する。新しいモデルで、通しを 1 本だけ模擬する。
    res.add("D04", "通し", runs)
    try:
        fresh = _load(ctx.spec)
        rev = _digests(fresh, pol, seed, runs, order=list(reversed(range(runs))))
        singles = {}
        for i in sorted({runs - 1, runs // 2})[:SINGLE_RUNS]:
            singles[i] = _through_digests(_load(ctx.spec), pol, seed, i)
            res.add("D04", "1 本だけ")
    except Exception as e:
        _exc(res, "D04", at, e, traceback.format_exc())
        rev = None
    if d1 is None or rev is None:
        _cannot(res, "D04", at)
    else:
        i = _first_diff(d1, rev)
        if i is None:
            i = next((j for j in sorted(singles) if singles[j] != d1[j]), None)
        if i is None:
            res.ok("D04")
        else:
            res.fail("D04", _at(label, i), "")
    # 形の検査つきの模擬（Q01〜Q03・Q05・P04・P05・O01・R02・S01・D03 は、例外の符号で分かる。O02・O03 は結果から）
    for i in range(runs):
        outs, err = _through_checked(ctx, pol, seed, i, label)
        res.add("区間", "回", _tried(outs, err))
        keep.append((label, i, outs))
        if err:
            k, e, tb = err
            _exc(res, None, _at(label, i, k), e, tb)
    for code in ("Q01", "Q02", "Q03", "Q05", "P04", "P05", "O01", "R02", "S01", "D03"):
        res.ok(code)
    # R03: 種を変えると変わる。運に依る出来事は、出来事ごとに運で変わる
    d_alt = digests("R03", seed + 1)
    res.add("R03", "通し", runs)
    if d1 is not None and d_alt is not None:
        if d1 == d_alt:
            res.fail("R03", at, "種を変えても、どの通しも同じ")
        else:
            res.ok("R03")
    else:
        _cannot(res, "R03", at)
    _check_r03_events(model, pol, seed, runs, label, res)
    # O04: trace と結果（trace を付けない模擬と、指紋が同じ）
    traced = {}
    for i in range(runs):
        try:
            outs = A.run_through(model, pol, seed, i, tracing=True)
        except Exception as e:
            _exc(res, "O04", _at(label, i), e, traceback.format_exc())
            continue
        traced[i] = outs
        if d1 is not None and [A.outcome_digest(o) for o in outs] != d1[i]:
            res.fail("O04", _at(label, i), "trace を付けると、指紋が変わる")
        for k, o in enumerate(outs):
            res.add("O04", "区間の結果")
            why = _check_o04(o, ctx)
            if why:
                res.fail("O04", _at(label, i, k), why)
    res.ok("O04")
    # P01: 後ろの決めの行だけを替える
    if not traced:
        res.fail("P01", at, "trace つきの模擬が、どれも例外で止まったので、当てられない")
    else:
        _check_p01(model, ctx, label, rows, seed, traced, res)
    # P02: 問われない鍵の行を足す
    res.add("P02", "通し", runs)
    try:
        d_ghost = _digests(model, A.Policy(list(rows) + GHOST_ROWS), seed, runs)
        i = None if d1 is None else _first_diff(d1, d_ghost)
        if d1 is None:
            _cannot(res, "P02", at)
        elif i is None:
            res.ok("P02")
        else:
            res.fail("P02", _at(label, i), "")
    except Exception as e:
        _exc(res, "P02", at, e, traceback.format_exc())
    # C02: 通しを終えられる表で、通しが終わる
    if label == "通し":
        fin = 0
        for i in range(runs):
            try:
                done = A.finished(A.run_through(model, pol, seed, i), nsec)
            except Exception as e:
                _exc(res, "C02", _at(label, i), e, traceback.format_exc())
                continue
            fin += 1 if done else 0
            if not done:
                res.fail("C02", _at(label, i), "通しを終えない")
        res.add("C02", "終えた", fin)
        res.add("C02", "本数", runs)
        res.ok("C02")
    # T01: 計算の時間
    try:
        t0 = time.perf_counter()
        for i in range(runs):
            A.run_through(model, pol, seed + 2, i)
        res.add("T01", "本", runs)
        res.n.setdefault("T01秒", {"秒": 0.0})["秒"] += time.perf_counter() - t0
    except Exception:
        pass
    return d1


def _deep_random(model, ctx, label, rows_all, r, seed, res):
    """でたらめな表の一部に、2 回の模擬（D01）・保存して読み戻し（S02）・trace の突き合わせ（O04）を当てる。
    返り: その表の通しの指紋の並び（別のプロセスと比べる）。模擬が止まったら None。"""
    at = _at(label, r)
    pol = A.Policy(rows_all)
    try:
        d_a = _through_digests(model, pol, seed, r)
        d_b = _through_digests(model, pol, seed, r)
        d_c = _through_digests(model, pol, seed, r, cut=True)
        tr = A.run_through(model, pol, seed, r, tracing=True)
    except Exception as e:
        _exc(res, "P03", at, e, traceback.format_exc())
        return None
    res.add("D01", "でたらめな表")
    if d_a != d_b:
        res.fail("D01", at, "でたらめな表で、2 回の模擬が違う")
    if d_a != d_c:
        res.fail("S02", at, "でたらめな表で、保存して読み戻すと違う")
    if [A.outcome_digest(o) for o in tr] != d_a:
        res.fail("O04", at, "でたらめな表で、trace を付けると、指紋が変わる")
    for k, o in enumerate(tr):
        res.add("O04", "区間の結果")
        why = _check_o04(o, ctx)
        if why:
            res.fail("O04", _at(label, r, k), why)
    return d_a


def _random_tables(model, ctx, bases, seed, runs, res, keep):
    """P03・E03: でたらめな作戦の表（元の表の前に、でたらめな行を置く）。一部の表は、深く確かめて、別のプロセスに渡す。
    返り: 別のプロセスに渡す (表の文字, 通しの番号, 指紋の並び) の並び（指紋が None の物は、渡さない）。"""
    rnd = _random.Random(seed)
    per_k = {}   # 区間 -> [模擬の数, 計算を終えなかった数]
    deep = []
    for label, rows in bases:
        for size in RANDOM_TABLE_SIZES:
            for r in range(runs):
                res.add("P03", "表")
                try:
                    rows_all = (_random_rows(rnd, ctx.seen, size) if ctx.seen else []) + list(rows)
                    pol = A.Policy(rows_all)
                except Exception as e:
                    _exc(res, "P03", _at(label, r), e, traceback.format_exc())
                    continue
                outs, err = _through_checked(ctx, pol, seed, r, label)
                keep.append((label, r, outs))
                res.add("区間", "回", _tried(outs, err))
                if err:
                    k, e, tb = err
                    res.add("P03", "止まった")
                    _exc(res, None, _at(label, r, k), e, tb)
                    continue
                for k, o in enumerate(outs):
                    c = per_k.setdefault(k, [0, 0])
                    c[0] += 1
                    c[1] += 1 if o.unfinished else 0
                res.add("P03", "途中で終えた", sum(1 for x in outs if x.aborted))
                res.add("P03", "届かなかった印", sum(len(x.unreached) for x in outs))
                res.add("P03", "通しを終えた", 1 if A.finished(outs, ctx.nsec) else 0)
                if r < RANDOM_DEEP:
                    d = _deep_random(model, ctx, label, rows_all, r, seed, res)
                    if d is not None:
                        deep.append((A.format_policy(rows_all), r, d))
    res.ok("P03")
    for k in sorted(per_k):
        total, unf = per_k[k]
        res.add("E03", "計算を終えなかった", unf)
        if unf > A.MAX_UNFINISHED_SHARE * total:
            res.fail("E03", _at(None, None, k), "%d / %d" % (unf, total))
    res.ok("E03")
    return deep


def _check_outcomes(model, ctx, keep, res):
    """O02・O03（と O04 の名前の形）: 形の検査つきの模擬の、区間の結果のすべてに当てる。"""
    segs = {}
    for label, run, outs in keep:
        for k, o in enumerate(outs):
            res.add("O02", "区間の結果")
            res.add("O03", "区間の結果")
            if k not in segs:
                try:
                    segs[k] = dict((s.id, s) for s in model.segments(k))
                except Exception:
                    segs[k] = None
                    res.fail("O02", _at(None, None, k), traceback.format_exc())
            if segs[k] is not None:
                why = _check_o02(o, segs[k])
                if why:
                    res.fail("O02", _at(label, run, k), why)
            why = _check_o03(o, ctx.sec_ev.get(k))
            if why:
                res.fail("O03", _at(label, run, k), why)
            why = _check_names(o, ctx)
            if why:
                res.fail("O04", _at(label, run, k), why)
    res.ok("O02")
    res.ok("O03")


def _child_args(spec, runs, seed, through):
    flags = []
    if sys.flags.utf8_mode:
        flags += ["-X", "utf8"]
    if sys.flags.dont_write_bytecode:
        flags += ["-B"]
    args = [sys.executable] + flags + ["-m", "api.selftest", spec, "--digest", "--runs", str(runs), "--seed", str(seed)]
    if through:
        args += ["--through", through]
    return args


def _all_digest(per_base, deep_digests):
    """元の表の指紋と、深く確かめたでたらめな表の指紋を、1 つにまとめる（親と子で同じ作り方）。"""
    return _joined_all(list(per_base) + [[d] for d in deep_digests])


def run(spec, runs=30, through=None, seed=20260601, child_timeout=CHILD_TIMEOUT):
    """自己検査を当てて、_Res を返す。モデルを作れない・口が動かないときは _SetupError。"""
    res = _Res()
    work = os.getcwd()
    files_before = _listing(work)
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        try:
            model = _load(spec)
            nsec = model.n_sections()
            if type(nsec) is not int or nsec < 1:
                raise ValueError("n_sections")
            ctx = _Ctx(model, nsec, spec)
        except Exception:
            res.log.append(traceback.format_exc())
            raise _SetupError(res)
        _check_c03(model, nsec, res)
        bases = _bases(model, through, res)
        keep = []
        d1s = []
        for label, rows in bases:
            d1s.append(_per_base(model, ctx, label, rows, seed, runs, res, keep))
        deep = _random_tables(model, ctx, bases, seed, runs, res, keep)
        _check_outcomes(model, ctx, keep, res)
        res.add("Q01", "鍵", len(ctx.seen))
        res.add("P05", "境目", ctx.n_obs[0])
        res.add("P05", "問い", ctx.n_obs[1])
        entries = _check_c01(model, nsec, res)
        if entries is None:
            res.fail("Q04", "", "一覧を読めない")
        else:
            _check_q04(ctx, entries, res)
        _check_q06(model, ctx, res)
        _check_move_orders(ctx, bases, seed, runs, res)
        _check_code(model, res, work)
    if out_buf.getvalue() or err_buf.getvalue():
        res.fail("W01", "", "")
    else:
        res.ok("W01")
    # D02: 別のプロセス（文字列のハッシュの種を変える）。深く確かめたでたらめな表も、標準入力で渡す
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = "12345"
    payload = json.dumps([[text, r] for text, r, _ in deep], ensure_ascii=False).encode("utf-8")
    res.add("D02", "でたらめな表", len(deep))
    try:
        p = subprocess.Popen(_child_args(spec, runs, seed, through) + ["--stdin-tables"], env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            so, se = p.communicate(payload, timeout=child_timeout)
            other = so.decode("ascii", "replace").strip()
            child_note = "子のプロセスの終了の値 %s\n標準エラーの頭:\n%s" % (p.returncode, se.decode("utf-8", "replace")[:2000])
        except subprocess.TimeoutExpired:
            p.kill()
            try:   # 子がさらに子を起こす形の Python では、止めた後も管が閉じないことがあるので、待ち切らない
                p.communicate(timeout=10)
            except Exception:
                pass
            other = None
            child_note = "子のプロセスが %d 秒で終わらなかった" % child_timeout
    except Exception:
        other = ""
        child_note = "子のプロセスを動かせなかった\n" + traceback.format_exc()
    if other is None:
        res.applied.add("D02")
        res.timeout.add("D02")
        res.log.append("[D02] 時間切れ\n" + child_note)
    elif any(d is None for d in d1s):
        res.fail("D02", "", "この側の模擬が例外で止まった\n" + child_note)
    elif other != _all_digest(d1s, [d for _, _, d in deep]):
        res.fail("D02", "", "結果が違う、または子のプロセスが結果を出さなかった\n" + child_note)
    else:
        res.ok("D02")
    # W02 の (イ): 作業の場所の下のファイルの一覧が、模擬の前と後で同じ
    files_after = _listing(work)
    changed = sorted(set(files_before.items()) ^ set(files_after.items()))
    res.add("W02", "変わったファイル", len(set(n for n, _ in changed)))
    for name, _ in changed:
        res.fail("W02", "", "作業の場所の下で変わった: %s" % name)
    n_t = res.get("T01", "本")
    if n_t:
        res.t01 = res.n["T01秒"]["秒"] / n_t
    if out_buf.getvalue() or err_buf.getvalue():
        res.log.append("[W01] 標準出力:\n%s\n標準エラー:\n%s" % (out_buf.getvalue()[:4000], err_buf.getvalue()[:4000]))
    return res


def _note(code, res):
    g = lambda name: res.get(code, name)   # noqa: E731
    sims = res.get("区間", "回")
    base = {
        "D01": "通し %d 本、でたらめな表 %d" % (g("通し"), g("でたらめな表")),
        "D02": "でたらめな表 %d" % g("でたらめな表"),
        "D04": "通し %d 本、1 本だけ %d" % (g("通し"), g("1 本だけ")), "S02": "通し %d 本" % g("通し"),
        "R03": "通し %d 本、出来事 %d、運で変わらない %d" % (g("通し"), g("出来事"), g("運で変わらない")),
        "P02": "通し %d 本" % g("通し"),
        "D03": "区間の模擬 %d 回" % sims, "S01": "区間の模擬 %d 回" % sims,
        "Q01": "鍵 %d 種" % g("鍵"),
        "Q02": "区間の模擬 %d 回" % sims, "Q03": "区間の模擬 %d 回" % sims, "Q05": "区間の模擬 %d 回" % sims,
        "P04": "区間の模擬 %d 回" % sims, "O01": "区間の模擬 %d 回" % sims, "R02": "区間の模擬 %d 回" % sims,
        "P05": "境目 %d、問い %d" % (g("境目"), g("問い")),
        "Q04": "鍵 %d 種、選択肢 %d" % (g("鍵"), g("選択肢")),
        "Q06": "鍵 %d 種、選択肢 %d" % (g("鍵"), g("選択肢")),
        "Q07": "並べ方 %d、通し %d 本" % (g("並べ方"), g("通し")),
        "Q08": "比べた問い %d" % g("問い"),
        "Q09": "写した問い %d、戦闘の中で比べた問い %d" % (g("問い"), g("戦闘の中")),
        "P01": "替えた鍵 %d、替えられなかった %d、前が変わった %d" % (g("替えた鍵"), g("替えられなかった"), g("前が変わった")),
        "P03": "表 %d、止まった %d、通しを終えた %d、途中で終えた %d、届かなかった印 %d"
               % (g("表"), g("止まった"), g("通しを終えた"), g("途中で終えた"), g("届かなかった印")),
        "R01": "ファイル %d" % g("ファイル"),
        "O02": "区間の結果 %d" % g("区間の結果"), "O03": "区間の結果 %d" % g("区間の結果"),
        "O04": "区間の結果 %d" % g("区間の結果"),
        "E03": "計算を終えなかった %d" % g("計算を終えなかった"),
        "W02": "ファイル %d、作業の場所の下で変わったファイル %d" % (g("ファイル"), g("変わったファイル")),
        "C01": "一覧の行 %d、つながり %d" % (g("行"), g("つながり")),
        "C02": "通しを終えた %d、本数 %d" % (g("終えた"), g("本数")),
        "C03": "経路の区間 %d、イベント %d" % (g("経路の区間"), g("イベント")),
    }.get(code, "")
    if code in res.bad:
        more = "外れ %d" % res.bad[code]
        if res.where.get(code):
            more += "、最初は %s" % res.where[code]
        base = "%s、%s" % (base, more) if base else more
    return base


def _write_detail(res):
    """詳しい記録を、作業の場所の .tmp/selftest/ に書く（書けなくても、検査の結果は変えない）。"""
    folder = os.environ.get("SELFTEST_DETAIL_DIR") or os.path.join(os.getcwd(), ".tmp", "selftest")
    try:
        os.makedirs(folder, exist_ok=True)
        name = "%s_%d.txt" % (time.strftime("%Y%m%d-%H%M%S"), os.getpid())
        with io.open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write("api の版: %s\n" % A.API_VERSION)
            f.write("\n\n".join(res.log) + "\n")
    except Exception:
        pass


def _digest_main(a):
    """--digest: 別のプロセスの側。元の表と、標準入力で受けたでたらめな表の指紋を、1 行で出す。"""
    model = _load(a.model)
    per_base = [_digests(model, A.Policy(rows), a.seed, a.runs) for _, rows in _bases(model, a.through)]
    deep = []
    if a.stdin_tables:
        for text, r in json.loads(sys.stdin.buffer.read().decode("utf-8")):
            deep.append(_through_digests(model, A.Policy(A.parse_policy(text)), a.seed, r))
    sys.stdout.write(_all_digest(per_base, deep) + "\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="api.selftest")
    ap.add_argument("model")
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--seed", type=int, default=20260601)
    ap.add_argument("--through", default=None)
    ap.add_argument("--digest", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--stdin-tables", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--child-timeout", type=int, default=CHILD_TIMEOUT, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.digest:
        return _digest_main(a)
    print("api の版: %s" % A.API_VERSION)
    try:
        res = run(a.model, a.runs, a.through, a.seed, a.child_timeout)
    except _SetupError as e:
        _write_detail(e.args[0])
        print("モデルを作れないか、モデルの口が動かない（詳しくは .tmp/selftest/）")
        print("不合格: 1")
        return 1
    failed = 0
    for code, _what in ITEMS:
        if code == "T01":
            if res.t01 is None:
                print("T01: 当てていない")
            else:
                print("T01: 報告（模擬1回（通し 1 本）の計算の時間 およその時間 %.4f 秒）" % res.t01)
            continue
        if code not in res.applied:
            note = "通しを終えられる表が無い" if code == "C02" else ""
            print("%s: 当てていない%s" % (code, ("（%s）" % note) if note else ""))
            continue
        if code in res.timeout:
            failed += 1
            print("%s: 時間切れ（子のプロセスが %d 秒で終わらない）" % (code, a.child_timeout))
            continue
        state = "不合格" if code in res.bad else "合格"
        failed += 1 if state == "不合格" else 0
        note = _note(code, res)
        print("%s: %s%s" % (code, state, ("（%s）" % note) if note else ""))
    print("不合格: %d" % failed)
    _write_detail(res)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
