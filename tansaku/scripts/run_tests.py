# -*- coding: utf-8 -*-
"""tansaku の試験を走らせる（unittest。標準の機能だけ）。

使い方（cd しなくてよい。-B を付けると __pycache__ を作らない）:
    PYTHONIOENCODING=utf-8 <python> -X utf8 -B <この台本> [試験の名前の一部]
飛ばした試験があれば、最後に、その数と理由を出す（黙って飛ばさない）。環境変数 TANSAKU_SHIMON_KANARAZU を 1 に
すると、指紋の試験は、飛ばさずに落ちる（別の計算機で、この PC と同じ結果かを、必ず比べたいとき）。
"""
import os
import sys
import unittest

BUHIN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
if BUHIN not in sys.path:
    sys.path.insert(0, BUHIN)


def main(argv):
    pattern = "test_*.py" if not argv else "test_*%s*.py" % argv[0]
    suite = unittest.TestLoader().discover(os.path.join(BUHIN, "tansaku", "tests"), pattern=pattern, top_level_dir=BUHIN)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if result.skipped:
        sys.stdout.write("★ 飛ばした試験: %d 件\n" % len(result.skipped))
        for test, why in result.skipped:
            sys.stdout.write("  - %s: %s\n" % (test.id().split(".")[-1], why))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
