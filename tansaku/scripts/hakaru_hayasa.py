# -*- coding: utf-8 -*-
"""本物のモデルの、計算の速さと大きさの測り（区切り 3。統括の 2026-12-03 22:27 の頼み）。

何のためか: 探索の本数・島の数・1 つの島の時間（探索の前に決めること）を決める材料を、1 本のジョブで取る。
記録の 17-2 の (a)〜(d) を測る。

出す物は、計算の速さと大きさだけ（秒・本数・巡の数・割合・鍵の数・バイト。約束の語彙である「種類」の名前ごとの数は出す）。
**出さない物**: シミュレーションの中の時間の値（平均なども）、作戦の表の中身、鍵や選択肢の名前、エラーの全文。
島の途中の保存と採った表は、書かない（この測りは探索の前の用意で、どの作戦が良いか・何秒かを、決まりを封じる前に、
人も AI も見ない形にするため）。
実行者の値は、作り物の JSON（統括の決め。測りを本番の探索と取り違えないため）。--jk に別の物を渡すと、止まる。

測る物:
 (a) 通しの模擬 1 本の壁の秒（1 プロセス。既定の作戦〔行の無い表〕と、通しを終えられる表〔あれば〕で、それぞれ --n-a 本）:
     最小・中央・最大と、途中で終えた本の数。
 (b) 大きさ: 区間の数、一覧（catalog）の行の数・鍵の数（「*」の有無）・選択肢の数の分布・数の選択肢の数、
     増やす関係の数、問われた鍵の数（2 つの表で --n-toi 本ずつ）、種類ごとの鍵の数、戦闘の数と戦闘ごとの鍵の数の最大。
 (c) 覚えの大きさ（hakaru_oboe.py の測りと同じ）: 葉の数、葉 1 つあたりの測ったバイトと見積もり、出口の状態の長さ。
 (d) 小さな島を、働き手の数ごとに、決まった時間（--shima-byo）か巡の数（--shima-jun）まで回す:
     働き手を立てる秒、巡の数、模擬の本数、1 巡の壁の秒（平均・最大）、働き手が模擬していた時間の割合、
     親のプロセスの時間、頼みの種類（段ごと・確かめ直し・曲線・罰）ごとの壁の秒と回数、問いを集める秒。

使い方（cd しなくてよい）:
  TANSAKU_YAKUSOKU=<約束の置き場> PYTHONIOENCODING=utf-8 python3 -X utf8 -B hakaru_hayasa.py
      --model <モジュール>:<クラス> --model-root <モデルの写しの場所> --out <出力先> [--jikantai <名前>]
      [--workers-list 12,24,47] [--shima-byo 240] [--shima-jun 0] [--n-a 30] [--n-toi 8]
  結果は <出力先>/hayasa_<時刻>_py<版>.json。標準出力は、終わりの 1 行（数だけ）。
"""
import argparse
import importlib.util
import io
import json
import os
import statistics
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
BUHIN = os.path.abspath(os.path.join(HERE, os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, heiretsu, henkou, jikkosha, tansaku, toi, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                                                 # noqa: E402

TSUKURIMONO = os.path.join(BUHIN, "tansaku", "jikkosha_tsukurimono.json")


def _bunpu(xs):
    xs = sorted(xs)
    if not xs:
        return {"数": 0}
    return {"数": len(xs), "最小": xs[0], "中央": statistics.median(xs), "最大": xs[-1]}


# ---- (a) ------------------------------------------------------------------------------------
def hakaru_a(A, model, tables, n):
    out = {}
    for name, rows in tables:
        pol = A.Policy(rows)
        secs, mikan = [], 0
        for run in range(n):
            t0 = time.perf_counter()
            outs = A.run_through(model, pol, 777, run, True)
            secs.append(time.perf_counter() - t0)
            if not A.finished(outs, model.n_sections()):
                mikan += 1
        d = _bunpu(secs)
        d["途中で終えた本数"] = mikan
        out[name] = d
    return out


# ---- (b) ------------------------------------------------------------------------------------
def hakaru_b(A, model, tables, n_toi):
    out = {"区間の数": model.n_sections()}
    try:
        entries, enables = model.catalog()
    except Exception as e:
        entries, enables = [], []
        out["一覧が読めなかった"] = type(e).__name__
    n_opt, n_num, wild_key = [], 0, 0
    for e in entries:
        n_opt.append(len(e.options))
        n_num += sum(1 for o in e.options if type(o) is not str)
        wild_key += "*" in e.key
    out["一覧"] = {"行の数": len(entries), "鍵に＊のある行": wild_key, "選択肢の数": _bunpu(n_opt), "数の選択肢の数": n_num,
                 "増やす関係の数": len(enables)}
    sento_ran = {k: f.index("戦闘") + 1 for k, f in A.KIND_FIELDS.items() if "戦闘" in f}
    for name, rows in tables:
        t = toi.atsumeru(model, Hyo(rows, A), 4242, range(n_toi))
        keys = t.kagi()
        per_kind, per_battle = {}, {}
        for k in keys:
            parts = k.split("/")
            per_kind[parts[0]] = per_kind.get(parts[0], 0) + 1
            pos = sento_ran.get(parts[0])
            if pos is not None and pos < len(parts):
                per_battle[parts[pos]] = per_battle.get(parts[pos], 0) + 1
        hk = henkou.Henkou(t, henkou.GyoSettei(), enables, entries)
        out["問い（%s）" % name] = {
            "走り": n_toi, "問われた鍵の数": len(keys), "一覧を足した鍵の数": len(hk.keys),
            "鍵ごとの選択肢の数": _bunpu([len(t.sentakushi[k]) + len(t.kazu[k]) for k in keys]),
            "鍵ごとの問われた回数": _bunpu([t.kaisu[k] for k in keys]),
            "まれな鍵の数（半分より少ない走りで問われた）": sum(1 for k in keys if t.hashiri[k] * 2 < n_toi),
            "数の選択肢を持つ鍵の数": sum(1 for k in keys if t.kazu[k]),
            "種類ごとの鍵の数": dict(sorted(per_kind.items())),
            "戦闘の数": len(per_battle), "戦闘ごとの鍵の数": _bunpu(list(per_battle.values())),
            "鍵を 1 つずつ回す候補の数（1 巡分の合計）": sum(len(hk.sentaku(k)) for k in hk.keys)}
    return out


# ---- (c) ------------------------------------------------------------------------------------
def hakaru_c(A, model, jk, rows, runs, kouho):
    spec = importlib.util.spec_from_file_location("_hakaru_oboe", os.path.join(HERE, "hakaru_oboe.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class _T:
        THROUGH_ROWS = tuple(rows)
    m = mod.one("指定のモデル", None, runs, kouho, A, _T, model=model, jk=jk)
    m.pop("モデル", None)
    return m


# ---- (d) ------------------------------------------------------------------------------------
class _Hakari:
    """Narabi を包み、頼みの種類ごとの壁の秒と回数を数える（結果の値は見ない）。"""

    def __init__(self, nb):
        self.nb = nb
        self.label = "曲線"
        self.jikan = {}

    def hyoka(self, *args, **kw):
        t0 = time.perf_counter()
        try:
            return self.nb.hyoka(*args, **kw)
        finally:
            d = self.jikan.setdefault(self.label, [0.0, 0])
            d[0] += time.perf_counter() - t0
            d[1] += 1
            self.label = "曲線"

    def __getattr__(self, name):
        return getattr(self.nb, name)


class _ShimaHakaru(tansaku.Shima):
    t_toi = 0.0

    def _toi(self, rows):
        t0 = time.perf_counter()
        try:
            return tansaku.Shima._toi(self, rows)
        finally:
            self.t_toi += time.perf_counter() - t0

    def erabinuki(self, best, cands, seed, machi):
        self._naka = 0
        try:
            return tansaku.Shima.erabinuki(self, best, cands, seed, machi)
        finally:
            self._naka = None

    def _hyoka(self, cands, seed, n, machi):
        if getattr(self, "_naka", None) is not None:
            self.nb.label = "段%d（%d 本）" % (self._naka + 1, n)
            self._naka += 1
        else:
            self.nb.label = "確かめ直し"
        return tansaku.Shima._hyoka(self, cands, seed, n, machi)


def hakaru_d(a, A, model, jk_data, rows, catalog, enables):
    out = []
    for w in [int(x) for x in a.workers_list.split(",") if x.strip()]:
        t0 = time.perf_counter()
        nb0 = heiretsu.Narabi(a.model, jk_data, w, model_root=a.model_root, jikantai=a.jikantai)
        t_junbi = time.perf_counter() - t0
        item = {"働き手の数": w, "働き手を立てる秒": t_junbi}
        try:
            nb = _Hakari(nb0)
            st = tansaku.TansakuSettei()
            nb.label = "罰"
            batsu = tansaku.batsu_wo_kimeru(nb, rows, st["罰の本数"], st["罰の余裕"])
            sh = _ShimaHakaru(nb, model, 101, st, henkou.GyoSettei(), batsu, rows, enables, catalog)
            nb0.kazu_wo_modosu()
            jun_secs = []
            t1 = time.perf_counter()
            made = t1 + a.shima_byo
            while not sh.owatta():
                if time.perf_counter() >= made or (a.shima_jun and len(jun_secs) >= a.shima_jun):
                    break
                tj = time.perf_counter()
                sh.jun(max(60.0, made - time.perf_counter() + 600.0))
                jun_secs.append(time.perf_counter() - tj)
            kabe = time.perf_counter() - t1
            k = nb0.kazu()
            moshi = k["模擬の秒"]
            in_nb = sum(v[0] for lab, v in nb.jikan.items() if lab != "罰")
            item.update({
                "回した秒": kabe, "巡の数": len(jun_secs), "1巡の秒": _bunpu(jun_secs),
                "模擬の本数": sh.jotai["模擬の本数"], "問いの模擬の本数": sh.jotai["問いの模擬の本数"],
                "候補の数": sh.jotai["候補の数"], "段": sh.jotai["段"],
                "模擬した区間の数": sum(k["模擬した区間"]), "省けた区間の数": sum(k["省けた区間"]),
                "働き手が模擬していた秒の合計": moshi,
                "働き手が模擬していた割合（回した秒 × 働き手の数に対して）": moshi / (kabe * max(1, w)) if kabe > 0 else None,
                "働き手を待っていた秒": in_nb, "親のプロセスの秒（回した秒 − 待っていた秒）": kabe - in_nb,
                "問いを集める秒": sh.t_toi,
                "頼みの種類ごと": {lab: {"秒": v[0], "回数": v[1]} for lab, v in sorted(nb.jikan.items())},
                "通しの本数／秒": sh.jotai["模擬の本数"] / kabe if kabe > 0 else None,
                "覚えている結果": k["覚えている結果"], "忘れた回数": k["忘れた回数"],
                "エラーの種類と件数": dict(sh.jotai["エラー"]), "警告の種類と件数": k.get("警告の数", {})})
        except Exception as e:
            item["止まった"] = type(e).__name__
        finally:
            nb0.owaru()
        out.append(item)
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--model-root", default=None)
    p.add_argument("--jk", default=TSUKURIMONO, help="作り物の値の JSON だけを受け付ける")
    p.add_argument("--out", required=True)
    p.add_argument("--jikantai", default=None)
    p.add_argument("--workers-list", default="12,24,47")
    p.add_argument("--shima-byo", type=float, default=240.0, help="働き手の数ごとに、島を回す秒")
    p.add_argument("--shima-jun", type=int, default=0, help="0 でなければ、巡の数の上限")
    p.add_argument("--n-a", type=int, default=30)
    p.add_argument("--n-toi", type=int, default=8)
    p.add_argument("--oboe-runs", type=int, default=10)
    p.add_argument("--oboe-kouho", type=int, default=30)
    p.add_argument("--dake", default="abcd", help="測る物（a・b・c・d の並び）")
    a = p.parse_args(argv)
    t_all = time.perf_counter()
    A = yakusoku.yomu()
    with io.open(a.jk, encoding="utf-8") as f:
        jk_data = json.load(f)
    jk = jikkosha.Jikkosha(jk_data)
    if not jk.tsukurimono:
        sys.stdout.write(json.dumps({"終わり方": "作り物でない値は使わない"}, ensure_ascii=False) + "\n")
        return 4
    model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
    through = model.through_rows()
    tables = [("既定の作戦", [])]
    if through is not None:
        tables.append(("通しを終えられる表", [tuple(r) for r in through]))
    rows0 = tables[-1][1]
    try:
        cat = model.catalog()
        catalog, enables = list(cat[0]), list(cat[1])
    except Exception:
        catalog, enables = [], []
    res = {"何の測りか": "本物のモデルの計算の速さと大きさ（シミュレーションの中の時間の値・名前は出さない）",
           "探索の版": HAN, "python": sys.version.split()[0], "測った時刻": time.strftime("%Y-%m-%d %H:%M:%S"),
           "モデル": yakusoku.moderu_no_na(model), "モデルのコード": yakusoku.moderu_no_hash(model),
           "約束の指紋": yakusoku.shimon()[:16], "作り物の値": True, "計算機のCPUの数": os.cpu_count(),
           "引数": {"workers_list": a.workers_list, "shima_byo": a.shima_byo, "shima_jun": a.shima_jun, "n_a": a.n_a,
                  "n_toi": a.n_toi, "oboe_runs": a.oboe_runs, "oboe_kouho": a.oboe_kouho, "dake": a.dake},
           "通しを終えられる表がある": through is not None}
    owari = "終わり"
    for part, fn in (("a", lambda: hakaru_a(A, model, tables, a.n_a)),
                     ("b", lambda: hakaru_b(A, model, tables, a.n_toi)),
                     ("c", lambda: hakaru_c(A, model, jk, rows0, a.oboe_runs, a.oboe_kouho)),
                     ("d", lambda: hakaru_d(a, A, model, jk_data, rows0, catalog, enables))):
        if part not in a.dake:
            continue
        t0 = time.perf_counter()
        try:
            res[part] = fn()
        except Exception as e:
            res[part] = {"止まった": type(e).__name__}
            owari = "一部が止まった"
        res[part + "の秒"] = time.perf_counter() - t0
    res["合計の秒"] = time.perf_counter() - t_all
    os.makedirs(a.out, exist_ok=True)
    name = "hayasa_%s_py%d%d.json" % (time.strftime("%Y-%m-%d_%H%M%S"), sys.version_info[0], sys.version_info[1])
    with io.open(os.path.join(a.out, name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, sort_keys=True)
    sys.stdout.write(json.dumps({"終わり方": owari, "ファイル": name, "合計の秒": round(res["合計の秒"], 1)},
                                ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
