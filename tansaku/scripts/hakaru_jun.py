# -*- coding: utf-8 -*-
"""測り直しの口（区切り 5 の 2-1。決め 2・9。版 0.6 で X34 の Z08・Z09・Z16 を入れた。版 0.6.1 で止める条件を直した。
版 0.6.2 で点検 X36 の X36-1・3・4・6・7・11 を入れた。版 0.6.3 で監査 X37 の X37C-01・02・07・08 を入れた）: 1 つの NUMA に、
働き手 --workers の島を --shima 本並べて、決まった秒だけ回し、巡の速さを測る。

何のためか: 島の時間の直し方（その 2 の 12 節の式）に使う「問われた鍵を回す巡の、1 巡の秒の真ん中（1 NUMA に、働き手 11 の
島を 4 本並べたとき）」と、問われた鍵の数を、必ず出すため。あわせて、でたらめの候補の割合、ひと回りの秒の見積もり、
4 本を合わせた通しの本数／秒、それに、測り直しで探索を止める確かめ（その 2 の 12-3・12-5）の材料を出す。

数え方（版 0.6。Z09 の (1)）:
- 問われた鍵の数 ＝ 島ごとの出発点で数えた数を、選択肢ごと（島 i の選択肢の位置 ＝ i % 選択肢の数）にまとめて平均し、
  その平均を、選択肢の間で平均した物（「問われた鍵の数（選択肢ごとの平均の平均）」）。--waku-shurui が無ければ、島の平均。
- 1 巡の秒 ＝ 全部の島の、探索の段の巡の秒を合わせた真ん中（変えない）。
止まる確かめ（Z08。その 2 の 12-5・12-3。版 0.6.1・0.6.2 で直した。決めは関数 tomeru_ka の 1 か所）: 次のどれかなら、
「止まった理由」に書いて、終わりの値 3（結果のファイルは書く）。
  (1) 「通しを終えられる表が無い」: 表が無いと書いた子がいる（欄の無い子 ＝ その前に落ちた子は、(4) だけに数える）。
      表が無いと書いた子は、(4) には数えない。
  (2) 「罰のもとのシミュレーションが、全部、途中で終えた」: 罰のもと（通しを終えられる表を、罰の本数の回、模擬した物）で、
      途中で終えた本数 ≥ 罰の本数 の島がある。表があると書き、止まっていない子に数が無いときは「罰のもとの結果が無い」。
  (2') 「罰のもとで途中で終えた回数が、伺う線以上だった」: --ukagau-sen が数のとき、途中で終えた本数 ≥ 線 の島がある
      （nashi なら使わない。(2) は、線の有無に関わらず使う）。
  (3) 「評価のエラーがあった」: 探索の段の評価のエラー、または罰のもとの評価のエラーが、1 件でもあった。
  (4) 「子が止まった」: 子が止まったと書いた／子の終わりの値が 0 でない／子の結果が読めない。
      （罰のもとの模擬が、評価のエラーでない形〔働き手の失敗 NarabiError など〕で落ちたときは、(4) だけになる。）
  (5) 「式に要る数が出ていない」: 12-2・12-3 の式に要る 3 つ（問われた鍵を回す巡の1巡の秒の真ん中／問われた鍵の数
      〔選択肢ごとの平均の平均〕／葉 1 つの大きさの見積もり〔島の真ん中〕）のどれかが null（(1)〜(4) に当たらないときだけ
      足す。当たるときは、数が無いのはその結果なので、重ねない。どちらでも止める）。
- 一部だけ途中で終えた（0 ＜ 途中で終えた本数 ＜ 罰の本数）ときは、(2') に当たらなければ、止めない（終わりの値 0）。
  結果に「罰の本数」「伺う線」「罰のもとで途中で終えた本数（島ごと）」「知らせ」を書き、標準出力の終わりの 1 行にも出す。
  知らせの括弧は、全体を止めないときは「（止めない。結果と論文に書く）」、止めたときは「（記録する）」。
- 罰の単位の最大が、途中で打ち切った区間から出たかの印（真か偽か。時間の値ではない）を、島ごと（「罰の単位の最大が、
  途中で打ち切った区間から出た」）と、まとめ（「罰の単位の最大が、途中で打ち切った区間から出た島の数」）に出す（X36-4）。
- 計算の覚えの葉 1 つの大きさ（見積もりのバイト ÷ 葉の数）を出す（12-3 で、上限を直すかを見る欄）。
入口の確かめ（版 0.6.3。X37C-01）: 探索の決め（--settei）は省けない。中身は辞書で、「罰の本数」（1 以上の整数）と
  「罰の余裕」（0 より大きい有限の数）が、ファイルに字で書かれていること（既定の値で、黙って測らない）。
終わりの値: 0 ＝ 終わり（探索に進んでよい）／
  2 ＝ 引数の読み取りの段の誤り（要る引数が無い〔--ukagau-sen を省いた、など〕、数でない字〔--byo abc、など〕。argparse）／
  3 ＝ 止めた（本人に知らせる）／
  4 ＝ 読み取りの後の確かめの誤り（共通の設定・値のファイル・探索の決め〔省いた・辞書でない・2 つの値が無いか形が違う〕・
      形の決め・伺う線の値の形〔埋める所のまま、を含む〕。子を立てる前に確かめ、結果のファイルは書かない）／
  ほか ＝ 誤り（直して測り直す）。

出す物は、速さと数だけ（秒・本数・巡の数・割合・鍵の数・バイト）。**出さない物**: シミュレーションの中の時間の値、作戦の表、
鍵や選択肢の名前、エラーの全文。島の途中の保存と採った表は、書かない。値のファイルは、作り物の物も、本物の物
（jk_wo_tsukuru.py で作った物）も受け付ける（Z09 の (4)。出す物に、時間の値は無い）。
子のプロセスでも、モデルの字と警告を捨てる（Z16）。

使い方（cd しなくてよい。1 NUMA のジョブの中で。引数は全部、ひな形 hakaru_jun_job.sh.hinagata に字で書く ＝ Z09 の (5)）:
  TANSAKU_YAKUSOKU=<約束の置き場> PYTHONIOENCODING=utf-8 python3 -X utf8 -B hakaru_jun.py \
      --model <モジュール>:<クラス> --model-root <モデルの写し> --out <出力先> --kyotsu <共通の設定> \
      --jk <値のファイル> --settei <探索の決めの JSON> --gyo <作戦の形の決めの JSON> \
      --shima 4 --workers 11 --byo 1800 --waku-shurui 最初のポケモン --shima-jikan 6 --ukagau-sen <数か nashi>
  結果は <出力先>/jun_<時刻>_py<版>.json。標準出力は、終わりの 1 行（速さと数だけ）。
"""
import argparse
import io
import json
import math
import os
import statistics
import subprocess
import sys
import time
import warnings

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
BUHIN = os.path.abspath(os.path.join(HERE, os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import HAN, heiretsu, henkou, iriguchi, jikkosha, kirikae, tansaku, yakusoku   # noqa: E402

TSUKURIMONO = os.path.join(BUHIN, "tansaku", "jikkosha_tsukurimono.json")


def _yomu(path):
    if not path:
        return {}
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _naka(xs):
    return statistics.median(xs) if xs else None


def _heikin(xs):
    return sum(xs) / len(xs) if xs else None


def toi_no_heikin(kos, n_opt):
    """問われた鍵の数（選択肢ごとにまとめて平均してから、選択肢の間で平均。Z09 の (1)）。kos は島ごとの
    {"島": i, "問われた鍵の数": n}。n_opt が None なら、島の平均。返り: （平均, 選択肢ごとの平均の並び）。"""
    vals = [(k["島"], k["問われた鍵の数"]) for k in kos if "問われた鍵の数" in k]
    if not vals:
        return None, []
    if not n_opt:
        return _heikin([v for _, v in vals]), []
    per = {}
    for i, v in vals:
        per.setdefault(i % n_opt, []).append(v)
    means = [_heikin(per[p]) for p in sorted(per)]
    return _heikin(means), means


def ko(a):
    """1 つの島（子のプロセス）。モデルの字と警告を捨てる（Z16）。"""
    suteru = open(os.devnull, "w")
    sys.stdout = sys.stderr = suteru
    warnings.simplefilter("ignore")
    out = {"島": a.ko}
    nb = sh = None
    # 版 0.6.2（X36-1）: モデルの読み・形の決め・一覧・働き手の立ち上げも受け止め、落ちても、表の有無の欄を残す
    try:
        A = yakusoku.yomu()
        jk_data = _yomu(a.jk)
        gd = _yomu(a.gyo)
        # 版 0.7.2（X64-18）: 島の入口と同じに、形の決めを照らし、切り替えを、モデルを作る前に当てる
        henkou.gyo_kensa(gd)
        kk = kirikae.tsukuru(gd)
        kirikae.yakusoku_to_terasu(A, kk)
        kirikae.oku(kk)
        model = yakusoku.moderu(a.model, a.model_root, a.jikantai)
        st = tansaku.TansakuSettei(_yomu(a.settei))
        through = model.through_rows()
        out["通しを終えられる表がある"] = through is not None
        if through is None:
            return out            # 表が無い子は、「子が止まった」には数えない（親が「表が無い」とだけ出す）
        out["罰の本数"] = st["罰の本数"]
        spec = "%s:%d" % (a.waku_shurui, a.ko) if a.waku_shurui else None
        kata = iriguchi._shima_no_katachi(A, model, gd, spec, [], None)
        if kata["waku"]:
            out["選択肢の数"] = kata["waku"]["選択肢の数"]
            out["選択肢の位置"] = kata["waku"]["選んだ位置"]
        cat = model.catalog()
        catalog, enables = list(cat[0]), list(cat[1])
        t0 = time.perf_counter()
        nb = heiretsu.Narabi(a.model, jk_data, a.workers, model_root=a.model_root, jikantai=a.jikantai,
                             hyoka_opts={"max_byte": int(a.max_byte)} if a.max_byte else None)
        out["働き手を立てる秒"] = time.perf_counter() - t0
        try:
            batsu = tansaku.batsu_wo_kimeru(nb, [tuple(r) for r in through], st["罰の本数"], st["罰の余裕"])
        except tansaku.TansakuTomaru:
            out["罰のもとで評価のエラーがあった"] = True     # 罰のもとの評価のエラーも、止める条件 (3) に数える
            raise
        out["罰のもとで途中で終えた本数"] = getattr(batsu, "moto_mikan", None)
        out["罰の単位の最大が、途中で打ち切った区間から出た"] = getattr(batsu, "moto_saidai_uchikiri", None)
        sh = tansaku.Shima(nb, model, 101 + a.ko, st, kata["gyo"], batsu, kata["hajime"], enables, catalog)
        hk = henkou.Henkou(sh._toi(sh.saiyo()), kata["gyo"], enables, catalog)
        out["問われた鍵の数"] = len(hk.toikeys)
        out["一覧を足した鍵の数"] = len(hk.keys)
        secs, dan = [], []
        t1 = time.perf_counter()
        made = t1 + a.byo
        while not sh.owatta() and time.perf_counter() < made:
            d0 = sh.jotai["段"]
            tj = time.perf_counter()
            sh.jun(max(60.0, made - time.perf_counter() + 600.0))
            secs.append(time.perf_counter() - tj)
            dan.append(d0)
        kabe = time.perf_counter() - t1
        tan = [s for s, d in zip(secs, dan) if d == "探索"]
        j = sh.jotai
        n_k, n_d = j["鍵を回した候補の数"], j["でたらめの候補の数"]
        k = nb.kazu()
        ha = k.get("覚えている結果") or 0
        out.update({"回した秒": kabe, "巡の数": len(secs), "探索の段の巡の数": len(tan),
                    "探索の段の1巡の秒": {"真ん中": _naka(tan), "最小": min(tan) if tan else None,
                                       "最大": max(tan) if tan else None},
                    "模擬の本数": j["模擬の本数"], "問いの模擬の本数": j["問いの模擬の本数"],
                    "全部の模擬の本数": sh.zenbu_no_honsu(),
                    "鍵を回した候補の数": n_k, "でたらめの候補の数": n_d,
                    "でたらめの候補の割合": n_d / (n_k + n_d) if n_k + n_d else None,
                    "入れ替えた数": j["入れ替えた数"], "終えたひと回り": j["終えたひと回り"], "段": j["段"],
                    "エラーの種類と件数": dict(j["エラー"]),
                    "覚えている葉の数": ha, "葉 1 つの大きさの見積もり（バイト）": (k.get("覚えの大きさの見積もり", 0) / ha
                                                                     if ha else None),
                    "忘れた回数": k.get("忘れた回数"),
                    "探索の段の巡の秒の並び": tan})
    except Exception as e:
        out["止まった"] = heiretsu._shurui(type(e))
        # 版 0.6.3（X37C-02）: 島を作った後に巡が例外で終わっても、島が数えたエラーの種類と件数を写す
        if sh is not None and "エラーの種類と件数" not in out:
            try:
                out["エラーの種類と件数"] = dict(sh.jotai["エラー"])
            except Exception:
                pass
    finally:
        if nb is not None:        # 働き手を作れなかったときは、片づけを呼ばない
            nb.owaru()
    return out


SHIKI_NO_KAZU = ("問われた鍵を回す巡の1巡の秒の真ん中", "問われた鍵の数（選択肢ごとの平均の平均）",
                 "葉 1 つの大きさの見積もり（バイト。島の真ん中）")


def matome(kos):
    """子の結果の並びから、12-2・12-3 の式に要る数などをまとめる（親と tomeru_ka で同じ物を使う）。"""
    tan = [s for k in kos for s in k.get("探索の段の巡の秒の並び", [])]
    n_opt = next((k["選択肢の数"] for k in kos if "選択肢の数" in k), None)
    toi_heikin, toi_per = toi_no_heikin(kos, n_opt)
    ha = [k["葉 1 つの大きさの見積もり（バイト）"] for k in kos if k.get("葉 1 つの大きさの見積もり（バイト）")]
    return {"探索の段の巡の秒": tan, "選択肢の数": n_opt, "問われた鍵の数（選択肢ごとの平均）": toi_per,
            SHIKI_NO_KAZU[0]: _naka(tan), SHIKI_NO_KAZU[1]: toi_heikin, SHIKI_NO_KAZU[2]: _naka(ha)}


def settei_wo_tashikameru(path):
    """探索の決めのファイルを確かめる（版 0.6.3。X37C-01）。省けない。中身は辞書で、「罰の本数」（1 以上の整数。真偽の値は
    不可）と「罰の余裕」（0 より大きい有限の数）が、ファイルに字で書かれていること（既定の値で、黙って測らない）。
    ほかの項目は TansakuSettei の確かめに任せる。返り: 罰の本数。だめなら ValueError。"""
    if not path:
        raise ValueError("探索の決めのファイル（--settei）が要る")
    d = _yomu(path)
    if not isinstance(d, dict):
        raise ValueError("探索の決めは JSON の物（辞書）")
    for na in ("罰の本数", "罰の余裕"):
        if na not in d:
            raise ValueError("探索の決めに「%s」が書かれていない" % na)
    n, y = d["罰の本数"], d["罰の余裕"]
    if type(n) is not int or n < 1:
        raise ValueError("罰の本数は 1 以上の整数")
    if type(y) not in (int, float) or not math.isfinite(y) or y <= 0:
        raise ValueError("罰の余裕は 0 より大きい有限の数")
    return tansaku.TansakuSettei(d)["罰の本数"]


def sen_wo_yomu(s):
    """伺う線（--ukagau-sen）を読む: 0 以上の整数か、字 nashi（None を返す）。ほかは ValueError。"""
    if s == "nashi":
        return None
    if not s or not all("0" <= c <= "9" for c in s):
        raise ValueError("伺う線は、0 以上の整数か nashi")
    return int(s)


def tomeru_ka(kos, honsu, sen, codes=()):
    """止める・止めないの決め（版 0.6.2。X36-11。その 2 の 12-5）。kos は子の結果の並び、honsu は罰の本数（子に欄が
    無いときに使う）、sen は伺う線（None なら使わない）、codes は子の終わりの値。返り: （止まった理由の並び, 知らせの並び）。"""
    mikan = [k.get("罰のもとで途中で終えた本数") for k in kos]
    honsu_shima = [k.get("罰の本数", honsu) for k in kos]
    nai = any(k.get("通しを終えられる表がある") is False for k in kos)
    ko_tomatta = any("止まった" in k for k in kos) or any(c != 0 for c in codes)
    errs = any(k.get("エラーの種類と件数") for k in kos) or any(k.get("罰のもとで評価のエラーがあった") for k in kos)
    tomaru = []
    if nai:
        tomaru.append("通しを終えられる表が無い")
    if any(m is not None and m >= n for m, n in zip(mikan, honsu_shima)):
        tomaru.append("罰のもとのシミュレーションが、全部、途中で終えた")
    elif any(k.get("通しを終えられる表がある") is True and "止まった" not in k and m is None
             for k, m in zip(kos, mikan)):
        tomaru.append("罰のもとの結果が無い")
    if sen is not None and any(m is not None and m >= sen for m in mikan):
        tomaru.append("罰のもとで途中で終えた回数が、伺う線以上だった")
    if errs:
        tomaru.append("評価のエラーがあった")
    if ko_tomatta:
        tomaru.append("子が止まった")
    mt = matome(kos)
    # (5) は、ほかの理由が無いときだけ足す（表が無い・子が止まったときは、数が無いのは、その結果なので、重ねない）
    if not tomaru and any(mt[na] is None for na in SHIKI_NO_KAZU):
        tomaru.append("式に要る数が出ていない")
    kakko = "（記録する）" if tomaru else "（止めない。結果と論文に書く）"
    shirase = []
    for k, m, n in zip(kos, mikan, honsu_shima):
        if m is not None and 0 < m < n:
            shirase.append("島 %s: 通しを終えられる表が、罰のもとの %d 回のうち %d 回、途中で終えた%s"
                           % (k.get("島"), n, m, kakko))
    return tomaru, shirase


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--model-root", default=None)
    p.add_argument("--jk", default=TSUKURIMONO, help="値のファイル（作り物の物も、jk_wo_tsukuru.py で作った物も）")
    p.add_argument("--out", required=True)
    p.add_argument("--jikantai", default=None)
    p.add_argument("--kyotsu", default=None, help="共通の設定の JSON（時間帯・覚えの上限。Z11）")
    p.add_argument("--max-byte", type=int, default=None)
    p.add_argument("--settei", default=None)
    p.add_argument("--gyo", default=None)
    p.add_argument("--shima", type=int, default=4)
    p.add_argument("--workers", type=int, default=11)
    p.add_argument("--byo", type=float, default=1800.0, help="島を回す秒")
    p.add_argument("--waku-shurui", default=None, help="渡すと、島 i の最初のポケモンを、選択肢 i に固定する")
    p.add_argument("--shima-jikan", type=float, default=6.0, help="ひと回りの数の見積もりに使う、島の時間（時）")
    p.add_argument("--ukagau-sen", required=True,
                   help="伺う線（0 以上の整数か nashi。罰のもとで途中で終えた本数が、線以上の島があれば止める。省けない）")
    p.add_argument("--ko", type=int, default=None, help=argparse.SUPPRESS)
    p.add_argument("--ko-out", default=None, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    try:
        iriguchi._kyotsu_wo_ateru(a)
        jikkosha.Jikkosha(_yomu(a.jk))          # 値の形を確かめる
        # 版 0.6.2（X36-6・X36-3）: 子を立てる前に、探索の決め・形の決め・伺う線も確かめる（だめなら入口の誤り 4）
        honsu = settei_wo_tashikameru(a.settei)
        gd = _yomu(a.gyo)
        # 版 0.7.2（X64-18）: 島の入口と同じ照らし（型・項目・種類の名前・値域）と、切り替えの名前の照らし
        henkou.gyo_settei_kara(gd)
        kirikae.yakusoku_to_terasu(yakusoku.yomu(), kirikae.tsukuru(gd))
        sen = sen_wo_yomu(a.ukagau_sen)
    except Exception as e:
        sys.stdout.write(json.dumps({"終わり方": "入口の誤り", "種類": heiretsu._shurui(type(e))}, ensure_ascii=False) + "\n")
        return 4
    if a.ko is not None:
        try:
            res = ko(a)
        except Exception as e:
            res = {"島": a.ko, "止まった": heiretsu._shurui(type(e))}
        with io.open(a.ko_out, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False)
        return 0
    os.makedirs(a.out, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    t0 = time.perf_counter()
    procs, files = [], []
    for i in range(a.shima):
        fo = os.path.join(a.out, "jun_%s_ko%d.json" % (stamp, i))
        args = [sys.executable, "-X", "utf8", "-B", os.path.abspath(__file__)] + list(argv) + \
            ["--ko", str(i), "--ko-out", fo]
        procs.append(subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        files.append(fo)
    codes = [pr.wait() for pr in procs]
    kabe = time.perf_counter() - t0
    kos = []
    for fo in files:
        try:
            kos.append(_yomu(fo))
        except Exception as e:
            kos.append({"止まった": "結果が読めない:" + heiretsu._shurui(type(e))})
    mt = matome(kos)
    tan, n_opt = mt["探索の段の巡の秒"], mt["選択肢の数"]
    toi_heikin, toi_per = mt[SHIKI_NO_KAZU[1]], mt["問われた鍵の数（選択肢ごとの平均）"]
    n_k = sum(k.get("鍵を回した候補の数", 0) for k in kos)
    n_d = sum(k.get("でたらめの候補の数", 0) for k in kos)
    jun_naka = mt[SHIKI_NO_KAZU[0]]
    hitomawari = None if jun_naka is None or toi_heikin is None else jun_naka * toi_heikin
    sum_moshi = sum(k.get("模擬の本数", 0) for k in kos)
    max_byo = max([k.get("回した秒", 0.0) for k in kos] or [0.0])
    mikan = [k.get("罰のもとで途中で終えた本数") for k in kos]
    uchikiri = [k.get("罰の単位の最大が、途中で打ち切った区間から出た") for k in kos]
    errs = {}
    for k in kos:
        for kind, c in (k.get("エラーの種類と件数") or {}).items():
            errs[kind] = errs.get(kind, 0) + c
    honsu_shima = [k.get("罰の本数", honsu) for k in kos]
    tomaru, shirase = tomeru_ka(kos, honsu, sen, codes)
    res = {"何の測りか": "1 NUMA に島を並べたときの巡の速さと、測り直しの確かめ（シミュレーションの中の時間の値・名前は出さない）",
           "探索の版": HAN, "python": sys.version.split()[0], "測った時刻": time.strftime("%Y-%m-%d %H:%M:%S"),
           "計算機のCPUの数": os.cpu_count(), "作り物の値": bool(_yomu(a.jk).get("作り物")),
           "値のファイルの指紋": yakusoku.file_no_shimon(a.jk),
           "引数": {"shima": a.shima, "workers": a.workers, "byo": a.byo, "waku_shurui": a.waku_shurui,
                  "jikantai": a.jikantai, "settei": a.settei, "gyo": a.gyo, "shima_jikan": a.shima_jikan,
                  "max_byte": a.max_byte, "kyotsu": a.kyotsu, "ukagau_sen": a.ukagau_sen},
           "子の終わりの値": codes, "島ごと": [{k_: v for k_, v in k.items() if k_ != "探索の段の巡の秒の並び"} for k in kos],
           "問われた鍵を回す巡の1巡の秒の真ん中": jun_naka,
           "探索の段の巡の数（合わせて）": len(tan),
           "選択肢の数": n_opt,
           "問われた鍵の数（選択肢ごとの平均の平均）": toi_heikin,
           "問われた鍵の数（選択肢ごとの平均）": toi_per,
           "でたらめの候補の割合": n_d / (n_k + n_d) if n_k + n_d else None,
           "ひと回りの秒の見積もり（問われた鍵の数 × 1 巡の秒の真ん中）": hitomawari,
           "島の時間で回れるひと回りの数の見積もり": None if not hitomawari else a.shima_jikan * 3600.0 / hitomawari,
           "合わせた通しの本数／秒": sum_moshi / max_byo if max_byo > 0 else None,
           "罰の本数": honsu if len(set(honsu_shima)) <= 1 else honsu_shima,
           "伺う線": sen,
           "罰のもとで途中で終えた本数（島ごと）": mikan,
           "罰の単位の最大が、途中で打ち切った区間から出た（島ごと）": uchikiri,
           "罰の単位の最大が、途中で打ち切った区間から出た島の数": sum(1 for u in uchikiri if u),
           "知らせ": shirase,
           "エラーの種類と件数": errs,
           "葉 1 つの大きさの見積もり（バイト。島の真ん中）": mt[SHIKI_NO_KAZU[2]],
           "止まった理由": tomaru,
           "合計の秒": kabe}
    name = "jun_%s_py%d%d.json" % (stamp, sys.version_info[0], sys.version_info[1])
    with io.open(os.path.join(a.out, name), "x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, sort_keys=True)
    yo = {"終わり方": "止めた（探索を始めない）" if tomaru else "終わり", "止まった理由": tomaru, "ファイル": name,
          "罰の本数": res["罰の本数"], "伺う線": sen, "罰のもとで途中で終えた本数（島ごと）": mikan,
          "罰の単位の最大が、途中で打ち切った区間から出た島の数":
              res["罰の単位の最大が、途中で打ち切った区間から出た島の数"], "知らせの数": len(shirase)}
    for na in ("問われた鍵を回す巡の1巡の秒の真ん中", "問われた鍵の数（選択肢ごとの平均の平均）", "選択肢の数",
               "でたらめの候補の割合", "ひと回りの秒の見積もり（問われた鍵の数 × 1 巡の秒の真ん中）",
               "島の時間で回れるひと回りの数の見積もり", "合わせた通しの本数／秒",
               "葉 1 つの大きさの見積もり（バイト。島の真ん中）"):
        v = res[na]
        yo[na] = round(v, 3) if isinstance(v, float) else v
    sys.stdout.write(json.dumps(yo, ensure_ascii=False) + "\n")
    return 3 if tomaru else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
