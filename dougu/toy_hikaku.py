# -*- coding: utf-8 -*-
"""この PC で、作り物のモデル（約束の例）を使い、封じた版 0.6.3 と、版 0.7（前と同じ形の決めを渡す）が、同じ探索をするかを照らす。

使い方: python -X utf8 -B toy_hikaku.py <封じた tansaku の親> <新しい tansaku の親> <約束の親> <出力の置き場> <前の形の決め>
"""
import json
import os
import subprocess
import sys


def main(argv):
    mae, atarashii, yak, out, gyo = argv
    env = dict(os.environ, TANSAKU_YAKUSOKU=yak, PYTHONIOENCODING="utf-8")
    st = os.path.join(out, "st.json")
    with open(st, "w", encoding="utf-8") as f:
        json.dump({"段の本数": [8, 32], "残す数": [6], "確かめの本数": 32, "でたらめの数": 6, "巡の上限": 30,
                   "仕上げの巡の上限": 2, "曲線の本数": 32, "罰の本数": 32}, f, ensure_ascii=False)
    res = {}
    for na, oya in (("mae", mae), ("atarashii", atarashii)):
        for seed in (3, 4):
            o = os.path.join(out, "%s_%d" % (na, seed))
            rc = subprocess.call([sys.executable, "-X", "utf8", "-B", os.path.join(oya, "tansaku", "scripts", "shima.py"),
                                  "--model", "api.example_toy:ToyModel", "--seed", str(seed), "--out", o,
                                  "--settei", st, "--gyo", gyo, "--workers", "2", "--hours", "1"], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(os.path.join(o, "kekka.json"), encoding="utf-8") as f:
                k = json.load(f)
            res[(na, seed)] = (rc, k.get("採った表の指紋"), k.get("巡"), k.get("模擬の本数"), k.get("入れ替えた数"),
                               k.get("終わり方"), k.get("探索の版"))
    chigau = 0
    for seed in (3, 4):
        a, b = res[("mae", seed)], res[("atarashii", seed)]
        onaji = a[:6] == b[:6] and a[5] == "終わり"     # 同じ巡（巡の上限）まで回り切って、表・巡・本数・入れ替え・終わり方が同じ
        chigau += 0 if onaji else 1
        print("種", seed, "同じ" if onaji else "違う", a[0], b[0], a[5], a[6], b[6], "巡", a[2], b[2])
    # 版 0.7.2（X64-17）: 違いがあれば、終わりの値を 1 にする（前は、違っても 0 だった）
    return 0 if chigau == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
