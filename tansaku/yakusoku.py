# -*- coding: utf-8 -*-
"""約束（api 0.6.0）と、ゲームのモデルの読み込み。

何のためか: 探索のプログラムは、ゲームのモデルを、約束の口（api/section_model_api.py の run_section・Policy・
Streams・Tally・catalog() など）だけから動かす。その約束のファイルを読み込む所を、ここ 1 か所にする。

守ること:
- 約束のフォルダ（api/ を持つフォルダ）には、何も書かない。Python が __pycache__ を作らないように、読み込む前に
  sys.dont_write_bytecode を真にする。
- 1 つのプロセスで読み込む約束は 1 つだけ（途中で別の場所の約束に替えない）。
- 約束の場所は、(1) 引数、(2) 環境変数 TANSAKU_YAKUSOKU、(3) この PC の下書きの置き場、の順に決める。
"""
import hashlib
import importlib
import os
import sys
from typing import Any, Dict, Optional

ENV = "TANSAKU_YAKUSOKU"
API_HAN = ("0.6.", "0.7.")        # この版の頭で始まる約束だけを受け付ける（形が変わったら、ここで止まる。版 0.7 で 0.7.x〔v0.10 の約束〕を足した）
_root = None                      # type: Optional[str]
_api = None                       # type: Any


def kitei_no_basho() -> str:
    """この PC での、約束の置き場（部品/tansaku/ から見た場所）。2026-12-03 から、確定した版（v0.9。封じた物）。
    1 回目（2026-12-02）は、下書きの版（v0.9_下書き1）だった。"""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, os.pardir, os.pardir, "v0.9", "to_build"))


def yomu(root: Optional[str] = None) -> Any:
    """約束のファイル（api.section_model_api）を読み込んで返す。"""
    global _root, _api
    r = os.path.abspath(root or os.environ.get(ENV) or kitei_no_basho())
    if _api is not None:
        if root is not None and r != _root:
            raise RuntimeError("約束は、1 つのプロセスで 1 つだけ読み込む")
        return _api
    path = os.path.join(r, "api", "section_model_api.py")
    if not os.path.isfile(path):
        raise FileNotFoundError("約束のファイルが無い（場所を、引数か環境変数 %s で渡す）" % ENV)
    sys.dont_write_bytecode = True            # 約束のフォルダに __pycache__ を作らない
    if r not in sys.path:
        sys.path.insert(0, r)
    mod = importlib.import_module("api.section_model_api")
    got = os.path.normcase(os.path.abspath(getattr(mod, "__file__", "")))
    if got != os.path.normcase(path):
        raise RuntimeError("別の場所の api が、先に読み込まれている")
    if not str(mod.API_VERSION).startswith(API_HAN):          # startswith は組を受け付ける
        raise RuntimeError("約束の版が違う（この探索は %s の形に合わせてある）" % "・".join(h + "x" for h in API_HAN))
    _root, _api = r, mod
    return mod


def basho() -> str:
    """読み込んだ約束の場所（プロセスを並べるときに、子に渡す）。"""
    if _root is None:
        yomu()
    return _root   # type: ignore


def file_no_shimon(path: str) -> str:
    """ファイルの指紋（改行を LF にそろえた中身の SHA-256）。改行の形（CRLF・LF）だけが違うファイルは、同じ指紋になる。"""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def shimon() -> str:
    """読み込んだ約束のファイルの指紋（改行をそろえた SHA-256）。結果を、約束の版に縛るのに使う。"""
    return file_no_shimon(os.path.join(basho(), "api", "section_model_api.py"))


def moderu(spec: str, model_root: Optional[str] = None, jikantai: Optional[str] = None) -> Any:
    """「<モジュール>:<クラス>」の形の名前から、ゲームのモデルを作る（引数なしで作る。jikantai を渡すと、時刻帯を渡して作る）。

    model_root を渡すと、その場所を、モジュールを探す場所に足す（約束のフォルダの外にモデルがあるとき）。
    時刻帯は、モデルの time_bands にある名前だけを受け付ける（統括の決め 3-11。どの帯にするかは、統括が本人に聞く）。
    """
    yomu()
    mod_name, sep, cls_name = spec.partition(":")
    if not sep or not mod_name or not cls_name:
        raise ValueError("モデルの名前は <モジュール>:<クラス> の形")
    if model_root is not None:
        mr = os.path.abspath(model_root)
        if mr not in sys.path:
            sys.path.insert(0, mr)
    cls = getattr(importlib.import_module(mod_name), cls_name)
    # 版 0.7: 比べの切り替えが渡すモデルの引数（例: 約束 0.7.0 の move_order）。切り替えが無ければ、前と同じ作り方
    from . import kirikae
    kw = dict(kirikae.kisoku().get("モデルの引数") or {})
    if jikantai is None:
        model = cls(**kw)
    else:
        if jikantai not in tuple(getattr(cls, "time_bands", ())):
            raise ValueError("その時刻帯は、モデルの time_bands に無い")
        model = cls(jikantai, **kw)
    if not isinstance(model, _api.SectionModel):
        raise TypeError("約束の SectionModel でない")
    for k, v in kw.items():
        if getattr(model, k, None) != v:
            raise ValueError("モデルが、切り替えの引数を受け取っていない")
    return model


def moderu_no_hash(model: Any) -> Dict[str, Any]:
    """モデルの指紋（結果に書く。統括の決め 3-10。版 0.6 で、.py だけでなく、すべてのファイルにした ＝ X34 の Z18）。
    モデルのモジュールのファイルがあるフォルダの下の、すべてのファイル（__pycache__・.git・.tmp のフォルダと、.pyc を除く）
    の、名前と SHA-256（改行をそろえた物）を、名前の順に 1 つにまとめる（中身は読まない。ファイルの数と指紋だけ）。"""
    mod = sys.modules.get(type(model).__module__)
    path = getattr(mod, "__file__", None)
    if not path:
        return {"ファイルの数": 0, "指紋": None}
    top = os.path.dirname(os.path.abspath(path))
    files = []
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".git", ".tmp"))
        for fn in sorted(filenames):
            if not fn.endswith(".pyc"):
                files.append(os.path.join(dirpath, fn))
    h = hashlib.sha256()
    for fp in files:
        h.update(os.path.relpath(fp, top).replace(os.sep, "/").encode("utf-8") + b"\0")
        h.update(file_no_shimon(fp).encode("ascii"))
    return {"ファイルの数": len(files), "指紋": h.hexdigest()}


def tsukurimono_ka(spec: str) -> bool:
    """モデルの名前（<モジュール>:<クラス>）が、作り物のモデルか（試験と測りのための物。X34 の Z27: 時間の値を標準出力に
    出す測りの台本は、作り物のモデルでしか動かさない）。"""
    mod = spec.partition(":")[0]
    return mod.startswith("tansaku.tsukurimono.") or mod == "api.example_toy"


def moderu_no_na(model: Any) -> str:
    """モデルの名前と版と、時刻帯（結果に書く。中身は読まない）。"""
    na = "%s:%s@%s" % (type(model).__module__, type(model).__name__, getattr(model, "version", "?"))
    band = getattr(model, "time_band", None)
    return na if band is None else "%s+%s" % (na, band)
