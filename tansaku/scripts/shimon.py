# -*- coding: utf-8 -*-
"""決まった評価を回して、結果の指紋を JSON で出す（Python の版・計算機・プロセスをまたいで、同じ結果かを比べるため）。

使い方: PYTHONIOENCODING=utf-8 <python> -X utf8 -B shimon.py [--mijikai] [--kitai]
出す物は、指紋（SHA-256）と、版の名前だけ（時間の値や、作戦の中身は出さない）。値は、どれも作り物。
--kitai を付けると、試験が比べる相手のファイル（tests/shimon_kitai.json）を書く（すでにあれば、書かずに止まる。
取り直すときは、古いファイルの名前を「…bak_<日付>_<内容>」に変えてから）。
計算の中身は、tansaku/kakunin.py にある（試験 tests/test_shimon.py と同じ物を使う）。
"""
import io
import json
import os
import sys

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)

from tansaku import kakunin   # noqa: E402

KITAI = os.path.join(BUHIN, "tansaku", "tests", "shimon_kitai.json")


def main(argv):
    out = dict(kakunin.mae_oki())
    out["python"] = "%d.%d" % sys.version_info[:2]
    fps = kakunin.keisan("--mijikai" in argv)
    out.update(fps)
    sys.stdout.write(json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    if "--kitai" in argv:
        if "--mijikai" in argv:
            sys.stderr.write("--kitai は、--mijikai と一緒に使えない\n")
            return 2
        if os.path.exists(KITAI):
            sys.stderr.write("比べる相手のファイルが、すでにある（書かない）\n")
            return 2
        body = dict(kakunin.mae_oki())
        body.update(kakunin.yakusoku_no_shimon())
        body["取った版"] = out["python"]
        body["指紋"] = fps
        with io.open(KITAI, "w", encoding="utf-8") as f:
            f.write(json.dumps(body, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
