# -*- coding: utf-8 -*-
"""heiretsu.py（プロセスを並べた評価）の試験: 働き手の数を変えても結果が同じこと、壊れた時に黙って続けないこと。
値は、どれも作り物。"""
import json
import os
import subprocess
import sys
import unittest
import warnings

from . import kyotsu
from .kyotsu import A, T
from tansaku import heiretsu, hyoka as H, yakusoku
from tansaku.hyo import Hyo

KEIKOKU = "tansaku.tsukurimono.chiisai:KeikokuModel"
OSOI = "tansaku.tsukurimono.chiisai:OsoiModel"


class TestNarabi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model = yakusoku.moderu(kyotsu.TOY)
        base = [(), T.THROUGH_ROWS, T.VARIANT_ROWS]
        cls.cands = [list(r) for r in base] + [c[2] for c in kyotsu.kouho(model, T.THROUGH_ROWS, kyotsu.SEED, range(3), 9)]
        cls.runs = list(range(3, 16))
        ev = H.Hyoka(model, kyotsu.jk(), tsukaimawashi=False)
        cls.direct = [ev.hyoka(Hyo(r, A), kyotsu.SEED, cls.runs, True) for r in cls.cands]
        cls.want = [r.gyo() for r in cls.direct]

    def _run(self, n):
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), n) as nb:
            res, bad = nb.hyoka(self.cands, kyotsu.SEED, self.runs, True)
            again, _ = nb.hyoka(self.cands, kyotsu.SEED, self.runs, True)
            kazu = nb.kazu()
            self.assertEqual(nb.K, 3)
        self.assertEqual(bad, {})
        self.assertEqual([r.gyo() for r in res], self.want)
        self.assertEqual([r.gyo() for r in again], self.want)
        self.assertEqual([r.runs for r in res], [self.runs] * len(self.cands))
        # 結果に付く印は、直の評価と同じ（＋ 働き手の数）
        for c in range(len(self.cands)):
            meta = dict(res[c].meta)
            self.assertEqual(meta.pop("働き手の数"), n)
            self.assertEqual(meta, self.direct[c].meta)
        self.assertEqual(res[1].meta["表"], Hyo(self.cands[1], A).shimon())
        self.assertIn("仮の値が作れない", res[0].meta)
        self.assertEqual(kazu["警告の数"], {})
        return kazu

    def test_in_process(self):
        k = self._run(0)
        self.assertGreater(sum(k["省けた区間"]), 0)

    def test_one_worker(self):
        self._run(1)

    def test_three_workers(self):
        k = self._run(3)
        self.assertGreater(sum(k["模擬した区間"]), 0)
        self.assertGreater(sum(k["省けた区間"]), sum(k["模擬した区間"]))    # 2 回目は、ぜんぶ使い回し

    def test_more_workers_than_runs(self):
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 4) as nb:
            res, bad = nb.hyoka(self.cands, kyotsu.SEED, self.runs[:2], True)
        self.assertEqual(bad, {})
        self.assertEqual([r.gyo() for r in res], [w[:2] for w in self.want])

    def test_run_order_is_kept_and_duplicates_are_refused(self):
        order = [9, 4, 15, 3, 7]
        pos = {run: i for i, run in enumerate(self.runs)}
        for n in (0, 2):
            with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), n) as nb:
                res, bad = nb.hyoka(self.cands[:3], kyotsu.SEED, order, True)
                self.assertRaises(ValueError, nb.hyoka, self.cands[:3], kyotsu.SEED, [4, 4])
                empty, _ = nb.hyoka(self.cands[:2], kyotsu.SEED, [])
            self.assertEqual(bad, {})
            for c in range(3):
                self.assertEqual(res[c].runs, order)
                self.assertEqual(res[c].gyo(), [self.want[c][pos[run]] for run in order])
            self.assertEqual([r.runs for r in empty], [[], []])
        st = H.Settei(1800.0, 900.0)
        direct = H.Hyoka(yakusoku.moderu(kyotsu.TOY), kyotsu.jk()).hyoka(Hyo(self.cands[2], A), kyotsu.SEED, order, True)
        self.assertTrue(H.sa(res[2], direct, st)["すべて0"])          # 並べた評価と、直の評価を、そのまま比べられる

    def test_bad_table_is_reported_by_kind_only(self):
        cands = [list(T.THROUGH_ROWS), [("どこにも無い種類/あ", "いつも", None, "x", 0)], list(T.VARIANT_ROWS)]
        for n in (0, 2):
            with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), n) as nb:
                res, bad = nb.hyoka(cands, kyotsu.SEED, self.runs[:4])
            self.assertEqual(list(bad), [1])
            self.assertEqual(bad[1], "ContractError:Q01")
            self.assertIsNone(res[1])
            self.assertEqual(res[0].gyo(), [w[:9] + (None,) for w in self.want[1][:4]])

    def test_failure_kind_has_no_text(self):
        self.assertEqual(heiretsu._shippai(SystemExit("作戦の中身の文")), "SystemExit")
        self.assertEqual(heiretsu._shippai(A.ContractError("Q01", "中身")), "ContractError:Q01")
        self.assertEqual(heiretsu._shippai(H.Fuseigo("H02")), "Fuseigo:H02")
        self.assertEqual(heiretsu._shippai(A.ContractError("作戦の中身の文", "x")), "ContractError")

        class Hoka(KeyError):                 # 自分で作った種類は、名前を出さず、標準の基の種類の名前にする
            code = "Q01"
        self.assertEqual(heiretsu._shippai(Hoka()), "KeyError")
        self.assertEqual(heiretsu._shippai(heiretsu.NarabiError("x")), "NarabiError")
        self.assertEqual(heiretsu._shurui(UserWarning), "UserWarning")

    def test_failure_report_does_not_depend_on_worker_count(self):
        """走りによって違う種類で失敗する候補に付く種類は、渡した走りの並びで、いちばん前の失敗の物（働き手の数に依らない）。"""
        spec = "tansaku.tsukurimono.chiisai:IroiroShippaiModel"
        cands = [list(T.THROUGH_ROWS), list(T.VARIANT_ROWS), []]
        seen = set()
        for runs in (list(range(40)), list(reversed(range(40))), [13, 3, 21, 0, 7, 30, 31, 32, 33, 34]):
            got = []
            for n in (0, 1, 2, 3, 5):
                with heiretsu.Narabi(spec, kyotsu.jk_data(), n) as nb:
                    res, bad = nb.hyoka(cands, kyotsu.SEED, runs)
                self.assertEqual(sorted(bad), [c for c in range(3) if res[c] is None])
                got.append(bad)
            self.assertTrue(all(g == got[0] for g in got), msg=str(runs))
            seen.update(got[0].values())
        self.assertGreaterEqual(len(seen), 2)                  # 違う種類の失敗が、本当に出ている
        self.assertTrue(seen <= {"KeyError", "ContractError:O01", "ZeroDivisionError"})

    def test_model_made_names_do_not_leak(self):
        """モデルが自分で作った例外・警告の種類の名前は、外に出ない（標準の基の種類の名前になる）。"""
        for n in (0, 2):
            with heiretsu.Narabi("tansaku.tsukurimono.chiisai:NamaeModel", kyotsu.jk_data(), n,
                                 hyoka_opts={"tsukaimawashi": False}) as nb:
                res, bad = nb.hyoka([list(T.THROUGH_ROWS)], kyotsu.SEED, list(range(4)))
                k = nb.kazu()
            self.assertEqual(bad, {0: "Exception"})
            self.assertEqual(list(k["警告の数"]), ["UserWarning"])
            self.assertGreater(k["警告の数"]["UserWarning"], 0)

    def test_in_process_mode_behaves_like_workers(self):
        """働き手 0（このプロセスの中）でも、準備の失敗・ふつうでない失敗の扱いと、数えの口が、働き手ありと同じ。"""
        self.assertRaises(heiretsu.NarabiError, heiretsu.Narabi, "api.example_toy:NaiModel", kyotsu.jk_data(), 0)
        for n in (0, 1):
            nb = heiretsu.Narabi("tansaku.tsukurimono.chiisai:DeruModel", kyotsu.jk_data(), n)
            try:
                self.assertRaises(heiretsu.NarabiError, nb.hyoka, [list(T.THROUGH_ROWS)], kyotsu.SEED, list(range(6)))
                self.assertRaises(heiretsu.NarabiError, nb.hyoka, [list(T.THROUGH_ROWS)], kyotsu.SEED, [0])
            finally:
                nb.owaru()
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 0) as nb:
            nb.hyoka([list(T.THROUGH_ROWS)], kyotsu.SEED, list(range(4)))
            self.assertGreater(sum(nb.kazu()["模擬した区間"]), 0)
            nb.kazu_wo_modosu()
            self.assertEqual(sum(nb.kazu()["模擬した区間"]), 0)
            self.assertGreater(nb.kazu()["覚えている結果"], 0)
            nb.wasureru()
            self.assertEqual(nb.kazu()["覚えている結果"], 0)

    def test_game_only_mode_and_stats_reset(self):
        with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 2, ningen=False) as nb:
            res, _ = nb.hyoka(self.cands[:2], kyotsu.SEED, self.runs)
            nb.kazu_wo_modosu()
            nb.wasureru()
            self.assertEqual(sum(nb.kazu()["模擬した区間"]), 0)
            self.assertEqual(nb.kazu()["覚えている結果"], 0)
        game = H.Hyoka(yakusoku.moderu(kyotsu.TOY), kyotsu.jk(ningen=False)).hyoka(Hyo(self.cands[0], A), kyotsu.SEED,
                                                                                    self.runs)
        self.assertEqual(res[0].T, game.T)           # ゲーム側の時間 ＋ 仮の値の項（v0.9 の作り物の例は仮置きを 1 つ持つ）
        self.assertTrue(all(res[0].T[i] >= res[0].G[i] for i in range(len(self.runs))))
        self.assertFalse(res[0].meta["人の時間を足した"])

    def test_several_executors_in_workers(self):
        """hyoka_fukusu: 働き手の数を変えても、実行者モデルごとの結果が、直の評価と 1 ビットまで同じ。"""
        jks = [kyotsu.jk(), kyotsu.jk(ichi="上"), kyotsu.jk(ichi={"入力": "下"})]
        model = yakusoku.moderu(kyotsu.TOY)
        want = [[H.Hyoka(model, j, tsukaimawashi=False).hyoka(Hyo(r, A), kyotsu.SEED, self.runs, True).gyo()
                 for j in jks] for r in self.cands[:4]]
        for n in (0, 3):
            with heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), n) as nb:
                res, bad = nb.hyoka_fukusu(self.cands[:4], kyotsu.SEED, self.runs, jks, True)
            self.assertEqual(bad, {})
            self.assertEqual([[r.gyo() for r in per] for per in res], want)
            self.assertEqual(res[0][1].meta["値の位置"]["入力"], "上")
            self.assertEqual(res[0][2].meta["値の位置"]["入力"], "下")

    def test_missing_model_fails_cleanly(self):
        self.assertRaises(heiretsu.NarabiError, heiretsu.Narabi, "api.example_toy:NaiModel", kyotsu.jk_data(), 1)


class TestKowareta(unittest.TestCase):
    """働き手が止まった・返事が合わない・時間切れのときに、前の頼みの結果を、次の頼みの結果として返さないこと。"""

    def setUp(self):
        self.cands = [list(T.THROUGH_ROWS), list(T.VARIANT_ROWS)]

    def test_dead_worker_breaks_the_pool(self):
        nb = heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 3)
        try:
            res, bad = nb.hyoka(self.cands, kyotsu.SEED, list(range(30)))
            self.assertEqual(bad, {})
            nb._procs[1].terminate()
            nb._procs[1].join(30)
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, list(range(30)))
            # その後は、どの頼みも断る（前の頼みの残りを読まない）
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, [0])
            self.assertRaises(heiretsu.NarabiError, nb.kazu)
            self.assertRaises(heiretsu.NarabiError, nb.wasureru)
        finally:
            nb.owaru()

    def test_stale_reply_is_refused(self):
        nb = heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 2)
        try:
            nb.hyoka(self.cands, kyotsu.SEED, list(range(8)))
            # 管に、読まれなかった古い返事が残った形を作る（番号の違う頼みを、働き手に直に送る）
            nb._conns[0].send(("hyoka", 12345, kyotsu.SEED, [], False))
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, list(range(8)))
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, list(range(8)))
        finally:
            nb.owaru()

    def test_timeout_breaks_the_pool(self):
        nb = heiretsu.Narabi(OSOI, kyotsu.jk_data(), 1, hyoka_opts={"tsukaimawashi": False})
        try:
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, list(range(4)), False, 0.3)
            self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, [0])
        finally:
            nb.owaru()

    def test_usable_after_close_is_refused(self):
        nb = heiretsu.Narabi(kyotsu.TOY, kyotsu.jk_data(), 1)
        nb.owaru()
        self.assertRaises(heiretsu.NarabiError, nb.hyoka, self.cands, kyotsu.SEED, [0])


class TestKeikoku(unittest.TestCase):
    """モデルの中の警告を、外に出さずに、種類ごとの件数だけ数えること。"""

    def test_in_process_warnings_are_counted_not_shown(self):
        with warnings.catch_warnings(record=True) as rec:
            warnings.simplefilter("always")
            with heiretsu.Narabi(KEIKOKU, kyotsu.jk_data(), 0, hyoka_opts={"tsukaimawashi": False}) as nb:
                nb.hyoka([list(T.THROUGH_ROWS)], kyotsu.SEED, list(range(4)))
                k = nb.kazu()
        self.assertEqual(len(rec), 0)
        self.assertEqual(k["警告の数"], {"UserWarning": sum(k["模擬した区間"])})

    def _hojo(self, *args):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hojo_keikoku.py")
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        out = subprocess.run([sys.executable, "-X", "utf8", "-B", script] + list(args), env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=600)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stderr, b"")
        lines = out.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1)                         # 手伝いの台本の 1 行のほかに、何も出ていない
        got = json.loads(lines[0])
        self.assertEqual(got["失敗"], 0)
        self.assertGreater(got["模擬した区間"], 0)
        return got

    def test_worker_warnings_do_not_reach_stderr(self):
        got = self._hojo()
        self.assertEqual(got["警告の数"], {"UserWarning": got["模擬した区間"]})

    def test_model_output_does_not_reach_the_job_log(self):
        """模擬の中で標準出力・標準エラーに字を書き、表を返すたびに警告を出すモデルでも、外に何も出ない
        （働き手 2 つでも、このプロセスの中でも）。"""
        for n in ("2", "0"):
            got = self._hojo("tansaku.tsukurimono.chiisai:OshaberiModel", n)
            self.assertGreater(got["警告の数"]["UserWarning"], got["模擬した区間"])   # 表を返すたびの警告（準備の時の分も）


if __name__ == "__main__":
    unittest.main()
