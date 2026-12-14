# -*- coding: utf-8 -*-
"""固定した指紋の一覧と、実際に使うファイルを照らす（版 0.7.2。点検 X64-04。7-6・9-4 の照らしの共通の入口）。

何のためか: ジョブが使うプログラムと形の決めの JSON が、止めた時（固定した一覧）の物と同じかを、走る前と後に確かめる。
その場で取った写しの元と先を比べるだけでは、投げた後に元が変わると、両方が同じ変わった中身でも通ってしまう（X64C-2）。
だから、基準は、いつも固定した一覧のファイル（止めた時に書いた物）にする。

使い方:
  python3 -B kotei_terasu.py --ichiran <固定した一覧> --ki <木の根> [--mae tansaku/ ...] [--hoka <一覧2>]
    --ichiran … 「<sha256> *<木の根からの道>」の行の一覧（sha256sum の形）
    --mae     … 照らす道の頭（例 tansaku/）。渡した時は、その頭の行だけを照らし、木の中のその頭の下の、一覧に無い
                ファイルも、違いとして数える（__pycache__ は数えない。無いことを別に数える）
    --hoka    … 木の外のファイルの一覧（「<sha256> *<絶対の道>」）。どれも同じでなければ、違い
終わりの値: 0 ＝ 全部同じ・一覧の外のファイル 0・__pycache__ 0／1 ＝ 違いがある／2 ＝ 入口の誤り（一覧が読めない など）。
標準出力は数と道だけ（中身は出さない）。どの段で失敗しても 0 を返さない（途中の管の失敗を見落とさない ＝ X64C-3）。
"""
import argparse
import hashlib
import os
import sys


def _yomu(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line:
                continue
            h, p = line.split(" ", 1)
            p = p[1:] if p.startswith("*") else p.lstrip(" ")
            if len(h) != 64 or p in out:
                raise ValueError("一覧の行の形が違う")
            out[p] = h
    if not out:
        raise ValueError("一覧が空")
    return out


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ichiran", required=True)
    p.add_argument("--ki", required=True)
    p.add_argument("--mae", nargs="*", default=None)
    p.add_argument("--hoka", default=None)
    try:
        a = p.parse_args(argv)
        want = _yomu(a.ichiran)
        hoka = _yomu(a.hoka) if a.hoka else {}
    except Exception as e:
        print("入口の誤り", type(e).__name__)
        return 2
    mae = tuple(a.mae) if a.mae else None
    sel = {k: v for k, v in want.items() if mae is None or k.startswith(mae)}
    if not sel:
        print("入口の誤り 照らす行が 0")
        return 2
    same, diff, miss = 0, [], []
    for rel, h in sorted(sel.items()):
        full = os.path.join(a.ki, *rel.split("/"))
        if not os.path.isfile(full):
            miss.append(rel)
        elif _sha(full) != h:
            diff.append(rel)
        else:
            same += 1
    extra, pyc = [], 0
    roots = [os.path.join(a.ki, *m.rstrip("/").split("/")) for m in (mae or [""])]
    for r in roots:
        for d, dirs, fs in os.walk(r):
            if "__pycache__" in dirs:
                pyc += 1
                dirs.remove("__pycache__")
            for fn in fs:
                rel = os.path.relpath(os.path.join(d, fn), a.ki).replace(os.sep, "/")
                if rel not in sel:
                    extra.append(rel)
    hsame, hbad = 0, []
    for path, h in sorted(hoka.items()):
        if os.path.isfile(path) and _sha(path) == h:
            hsame += 1
        else:
            hbad.append(path)
    print("照らした %d 同じ %d 違う %d 無い %d 一覧の外 %d __pycache__ %d 木の外 %d/%d"
          % (len(sel), same, len(diff), len(miss), len(extra), pyc, hsame, len(hoka)))
    for x in diff:
        print(" 違う", x)
    for x in miss:
        print(" 無い", x)
    for x in extra:
        print(" 一覧の外", x)
    for x in hbad:
        print(" 木の外が違う", x)
    return 0 if not (diff or miss or extra or pyc or hbad) else 1


if __name__ == "__main__":
    sys.exit(main())
