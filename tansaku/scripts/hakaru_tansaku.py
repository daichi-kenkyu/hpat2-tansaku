# -*- coding: utf-8 -*-
"""軽い測り（統括の 2026-12-03 の頼み 3。作り物の、大きい方の例で。合わせて 20 分ほど）。

(a) 段階の選び抜き（いまの段の本数と z）で、良い変更を落とす割合と、悪い変更を残す割合。とくに、全滅（まれな大きな損）を
    減らす変更。
    やり方: 元の表（作り物の例の通しを終えられる表）から、1 行を足した候補と、でたらめに 1〜3 か所を変えた候補を作る。
    「本当の差」は、別の乱数の組で多い本数（--n-shin）を模擬して決める（差 ＋ 2 × 標準誤差 ＜ 0 なら良い、差 − 2 × 標準誤差 ＞ 0
    なら悪い、ほかは「見分けられない」）。選び抜きを、独立の乱数の組で --rep 回くり返し、候補ごとに、最初の段で落ちた割合、
    最後の段で入れ替えの候補になれた割合を数える。全滅を減らす変更 ＝ 良い変更のうち、全滅の回数の平均が元の 9 割より下がった物。
(b) 探索の本体の形（混ぜる／鍵だけ／でたらめだけ）を、同じ模擬の本数（--yosan。仕上げなし）で比べる。島を --shima 個ずつ
    回し、採った表を、別の組で --n-hyoka 本評価した罰つきの平均を並べる。
モデルも値も作り物。出すのは数だけ（kekka/tansaku_<日付>_<時刻>_py<版>.json と、標準出力の要約）。
使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B hakaru_tansaku.py [--workers 8] [--model …]
"""
import argparse
import io
import json
import os
import sys
import time

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)
sys.dont_write_bytecode = True

from tansaku import HAN, heiretsu, henkou, hyoka as H, ransu, tansaku, toi, yakusoku   # noqa: E402
from tansaku.hyo import Hyo                                                          # noqa: E402
from tansaku.tests import kyotsu                                                     # noqa: E402


def erabinuki_no_kiroku(nb, best, cands, seed, st, batsu):
    """tansaku.Shima.erabinuki と同じ手続きで、候補ごとに（最初の段で落ちたか, 最後に入れ替えの候補になれたか）を返す。"""
    alive = list(range(len(cands)))
    dan = st["段の本数"]
    first_drop, eligible = set(), set()
    for j, n in enumerate(dan):
        if not alive:
            break
        res, bad = nb.hyoka([best] + [cands[i] for i in alive], seed, range(n))
        base = res[0]
        scored = []
        for pos, i in enumerate(alive):
            r = res[pos + 1]
            if r is None:
                if j == 0:
                    first_drop.add(i)
                continue
            d = H.sa(r, base, batsu)
            se = 0.0 if d["標準誤差"] != d["標準誤差"] else d["標準誤差"]
            if d["すべて0"] or d["差の平均"] - st["落とすz"] * se > 0.0:
                if j == 0:
                    first_drop.add(i)
                continue
            scored.append((d["差の平均"], se, i))
        scored.sort(key=lambda x: (x[0], x[2]))
        if j < len(dan) - 1:
            alive = [i for _, _, i in scored[:st["残す数"][j]]]
        else:
            eligible = {i for d, se, i in scored if d + st["入れるz"] * se < 0.0}
    return first_drop, eligible


def hakaru_a(nb, model, A, st, batsu, a):
    base = list(model.through_rows() or ())
    t = toi.atsumeru(model, Hyo(base, A), kyotsu.SEED, range(8))
    cands = [c[2] for c in kyotsu.kouho(model, base, kyotsu.SEED, range(8), a.n_kouho, "hakaru_a")]
    hk = henkou.Henkou(t, henkou.GyoSettei(), (), model.catalog()[0])
    sai = henkou.Sai("hakaru_a", 1)
    while len(cands) < a.n_kouho + a.n_detarame:
        c = hk.detarame(base, sai, 1 + sai.below(3))
        if c is not None:
            cands.append(c)
    # 本当の差（多い本数、独立の組）
    shin_seed = ransu.tane(777, "本当", 0)
    res, bad = nb.hyoka([base] + cands, shin_seed, range(a.n_shin))
    b0 = res[0]
    w0 = H.matome(b0, batsu)["全滅の回数の平均"]
    kind = {}
    zen = set()
    for i, r in enumerate(res[1:]):
        if r is None:
            kind[i] = "失敗"
            continue
        d = H.sa(r, b0, batsu)
        if d["すべて0"]:
            kind[i] = "同じ"
        elif d["差の平均"] + 2 * d["標準誤差"] < 0:
            kind[i] = "良い"
            if H.matome(r, batsu)["全滅の回数の平均"] < 0.9 * w0:
                zen.add(i)
        elif d["差の平均"] - 2 * d["標準誤差"] > 0:
            kind[i] = "悪い"
        else:
            kind[i] = "見分けられない"
    cnt = {k: sum(1 for v in kind.values() if v == k) for k in ("良い", "悪い", "見分けられない", "同じ", "失敗")}
    drop = {k: 0 for k in ("良い", "悪い", "見分けられない", "全滅を減らす")}
    elig = dict(drop)
    pairs = dict(drop)
    win_bad = win_good = win_none = 0
    for rep in range(a.rep):
        seed = H.kumi_no_tane(1000 + rep, "探索", 1)
        fd, el = erabinuki_no_kiroku(nb, base, cands, seed, st, batsu)
        for i, k in kind.items():
            tags = [k] + (["全滅を減らす"] if i in zen else [])
            for tg in tags:
                if tg in drop:
                    pairs[tg] += 1
                    drop[tg] += i in fd
                    elig[tg] += i in el
        # 最後に選ばれる物（最後の段の差のいちばん小さい物）が本当に悪い割合は、el の中の最良ではなく、el の有無で数える
        if not el:
            win_none += 1
        elif any(kind[i] == "悪い" for i in el):
            win_bad += 1
        else:
            win_good += 1
    return {"候補の数": len(cands), "本当の差の本数": a.n_shin, "くり返し": a.rep, "候補の分け": cnt,
            "全滅を減らす良い候補の数": len(zen), "元の表の全滅の回数の平均": w0,
            "最初の段で落ちた割合": {k: (drop[k] / pairs[k] if pairs[k] else None) for k in drop},
            "入れ替えの候補になれた割合": {k: (elig[k] / pairs[k] if pairs[k] else None) for k in elig},
            "入れ替えの候補に悪い物が入ったくり返し": win_bad, "入れ替えの候補が無かったくり返し": win_none}


def hakaru_b(a, A, model, batsu):
    out = {}
    seed_h = ransu.tane(888, "評価", 0)
    with heiretsu.Narabi(a.model, kyotsu.jk_data(), a.workers) as nb:
        for katachi in ("混ぜる", "鍵だけ", "でたらめだけ"):
            vals, sims, t0 = [], [], time.monotonic()
            rows_list = []
            for s in range(a.shima):
                st = tansaku.TansakuSettei({"形": katachi, "模擬の上限": a.yosan, "仕上げ": False, "巡の上限": 100000})
                cat = model.catalog()
                sh = tansaku.Shima(nb, model, 500 + s, st, henkou.GyoSettei(), batsu, list(model.through_rows() or ()),
                                   cat[1], cat[0])
                sh.mawasu()
                rows_list.append(sh.saiyo())
                sims.append(sh.jotai["模擬の本数"])
            res, bad = nb.hyoka(rows_list, seed_h, range(a.n_hyoka))
            vals = [H.mokuteki(r, batsu) for r in res]
            out[katachi] = {"島ごとの罰つきの平均": vals, "平均": ransu.heikin(vals), "島ごとの模擬の本数": sims,
                            "秒": round(time.monotonic() - t0, 1)}
        res, bad = nb.hyoka([list(model.through_rows() or ())], seed_h, range(a.n_hyoka))
        out["出発点"] = H.mokuteki(res[0], batsu)
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="tansaku.tsukurimono.shukai:ShukaiModel")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--n-kouho", type=int, default=40)
    p.add_argument("--n-detarame", type=int, default=20)
    p.add_argument("--n-shin", type=int, default=4000)
    p.add_argument("--rep", type=int, default=30)
    p.add_argument("--shima", type=int, default=3)
    p.add_argument("--yosan", type=int, default=40000)
    p.add_argument("--n-hyoka", type=int, default=2000)
    p.add_argument("--dake", choices=("a", "b"), default=None)
    a = p.parse_args(argv)
    if not yakusoku.tsukurimono_ka(a.model):
        # この台本は、時間の値を標準出力に出すので、作り物のモデルでしか動かさない（版 0.6。X34 の Z27）
        sys.stdout.write(json.dumps({"終わり方": "作り物のモデルでないので止めた"}, ensure_ascii=False) + "\n")
        return 4
    A = yakusoku.yomu()
    model = yakusoku.moderu(a.model)
    st = tansaku.TansakuSettei()
    res = {"何の測りか": "段階の選び抜きの見落としと、探索の形の比べ", "作り物": True, "python": sys.version.split()[0],
           "探索の版": HAN, "モデル": yakusoku.moderu_no_na(model), "探索の決め": st.kiroku(),
           "測った時刻": time.strftime("%Y-%m-%d %H:%M"), "引数": vars(a)}
    t0 = time.monotonic()
    with heiretsu.Narabi(a.model, kyotsu.jk_data(), a.workers) as nb:
        batsu = tansaku.batsu_wo_kimeru(nb, list(model.through_rows() or ()), st["罰の本数"], st["罰の余裕"])
        res["罰"] = batsu.kiroku()
        if a.dake in (None, "a"):
            res["a"] = hakaru_a(nb, model, A, st, batsu, a)
            res["a"]["秒"] = round(time.monotonic() - t0, 1)
            print(json.dumps(res["a"], ensure_ascii=False))
            sys.stdout.flush()
    if a.dake in (None, "b"):
        res["b"] = hakaru_b(a, A, model, batsu)
        print(json.dumps(res["b"], ensure_ascii=False))
    res["秒"] = round(time.monotonic() - t0, 1)
    name = "tansaku_%s_py%d%d.json" % (time.strftime("%Y-%m-%d_%H%M%S"), sys.version_info[0], sys.version_info[1])
    with io.open(os.path.join(BUHIN, "tansaku", "kekka", name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
