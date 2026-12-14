# -*- coding: utf-8 -*-
"""ransu.py の試験: どの版・どの計算機でも同じ値になること、と、数として正しいこと。"""
import math
import unittest

from . import kyotsu  # noqa: F401  （部品の場所を探す）
from tansaku import ransu


class TestKimattaKeisan(unittest.TestCase):
    def test_exp_log_are_close_to_math(self):
        for i in range(-400, 401):
            x = i * 0.173
            self.assertLessEqual(abs(ransu.det_exp(x) - math.exp(x)), 4e-16 * math.exp(x) + 0.0, msg=str(x))
        for i in range(1, 400):
            x = i * 0.137
            self.assertLessEqual(abs(ransu.det_log(x) - math.log(x)), 5e-16 * max(1.0, abs(math.log(x))), msg=str(x))
        for x in (1e-300, 1e-10, 0.5, 1.0, 2.0, 1e10, 1e300):
            self.assertLessEqual(abs(ransu.det_log(x) - math.log(x)), 5e-16 * max(1.0, abs(math.log(x))))
        self.assertEqual(ransu.det_log(1.0), 0.0)
        self.assertEqual(ransu.det_exp(0.0), 1.0)
        self.assertEqual(ransu.det_exp(-1000.0), 0.0)
        self.assertRaises(ValueError, ransu.det_log, 0.0)
        self.assertRaises(OverflowError, ransu.det_exp, 1000.0)

    def test_pow(self):
        self.assertEqual(ransu.det_pow(5.0, 0.0), 1.0)
        self.assertEqual(ransu.det_pow(1.0, 3.3), 1.0)
        self.assertAlmostEqual(ransu.det_pow(2.0, 10.0), 1024.0, delta=1e-9)
        self.assertAlmostEqual(ransu.det_pow(3.0, -0.3), 3.0 ** -0.3, delta=1e-14)

    def test_golden_values_same_on_every_python(self):
        # この値は、Python 3.9 と 3.12 の両方で出した値（どの版・どの計算機でも、この値になること）
        self.assertEqual(ransu.bits64("theta", 1, 2, 3), 15928476978447397473)
        self.assertEqual(ransu.bits64("見る", 20261202, 0), 3164582128035300490)
        self.assertEqual(repr(ransu.ichiyo("u", 7, 11)), "0.026945567203630616")
        self.assertEqual(repr(ransu.seiki("eps", 7, 11, 2, 3)), "-1.1243231443078017")
        self.assertEqual(repr(ransu.bairitsu(0.25, "eps", 7, 11, 2, 3)), "0.7549673421667366")
        self.assertEqual(ransu.tane(12345, "探索", 0), 1558212526689914669)
        self.assertEqual(ransu.tane(12345, "予測", 0), 1398356121542318638)
        self.assertEqual(repr(ransu.det_exp(0.5)), "1.6487212707001282")
        self.assertEqual(repr(ransu.det_exp(-3.25)), "0.03877420783172201")
        self.assertEqual(repr(ransu.det_log(3.0)), "1.0986122886681098")
        self.assertEqual(repr(ransu.det_pow(7.0, -0.3)), "0.5577898253032461")
        self.assertEqual(ransu.narabi(8, "x", 5), [7, 1, 6, 3, 0, 2, 5, 4])


class TestBunpu(unittest.TestCase):
    def test_inv_norm(self):
        def cdf(x):
            return 0.5 * math.erfc(-x / math.sqrt(2.0))
        for p in (1e-12, 1e-6, 0.001, 0.02, 0.024, 0.025, 0.1, 0.3, 0.5, 0.7, 0.9, 0.975, 0.976, 0.999, 1 - 1e-9):
            x = ransu.inv_norm(p)
            # 分位の相対の誤差が 1.5e-9 以下（確率に直すと、その x での密度 × |x| × 1.5e-9）
            pdf = math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)
            self.assertLessEqual(abs(cdf(x) - p), 1.5e-9 * abs(x) * pdf + 1e-15, msg=str(p))
        self.assertEqual(ransu.inv_norm(0.5), 0.0)
        self.assertAlmostEqual(ransu.inv_norm(0.3), -ransu.inv_norm(0.7), delta=1e-12)
        self.assertRaises(ValueError, ransu.inv_norm, 0.0)
        self.assertRaises(ValueError, ransu.inv_norm, 1.0)

    def test_uniform_and_normal_moments(self):
        us = [ransu.ichiyo("t", 3, i) for i in range(20000)]
        self.assertTrue(all(0.0 < u < 1.0 for u in us))
        self.assertAlmostEqual(ransu.heikin(us), 0.5, delta=0.01)
        zs = [ransu.seiki("t", 4, i) for i in range(20000)]
        self.assertAlmostEqual(ransu.heikin(zs), 0.0, delta=0.03)
        self.assertAlmostEqual(ransu.bunsan(zs), 1.0, delta=0.04)
        ms = [ransu.bairitsu(0.3, "t", 5, i) for i in range(20000)]
        self.assertAlmostEqual(ransu.bun_i(sorted(ms), 0.5), 1.0, delta=0.02)   # 中央が 1
        self.assertEqual(ransu.bairitsu(0.0, "t", 1), 1.0)

    def test_names_separate_streams(self):
        self.assertNotEqual(ransu.bits64("a", 1, 2), ransu.bits64("b", 1, 2))
        self.assertNotEqual(ransu.bits64("a", 1, 2), ransu.bits64("a", 2, 1))
        self.assertNotEqual(ransu.bits64("a", 12), ransu.bits64("a", 1, 2))
        self.assertEqual(ransu.bits64("a", 1, 2), ransu.bits64("a", 1, 2))
        seeds = {ransu.tane(99, y, b) for y in ("探索", "最後の選び", "見積もり") for b in range(50)}
        self.assertEqual(len(seeds), 150)

    def test_miman_and_narabi(self):
        xs = [ransu.miman(7, "m", i) for i in range(7000)]
        self.assertEqual(set(xs), set(range(7)))
        for v in range(7):
            self.assertAlmostEqual(xs.count(v) / 7000.0, 1 / 7.0, delta=0.02)
        p = ransu.narabi(50, "n", 1)
        self.assertEqual(sorted(p), list(range(50)))
        self.assertEqual(p, ransu.narabi(50, "n", 1))
        self.assertNotEqual(p, ransu.narabi(50, "n", 2))


class TestWa(unittest.TestCase):
    def test_sum_is_order_free(self):
        xs = [ransu.ichiyo("w", i) * 10 ** (i % 7) for i in range(500)]
        self.assertEqual(ransu.wa(xs), ransu.wa(list(reversed(xs))))
        self.assertEqual(ransu.heikin(xs), ransu.heikin(sorted(xs)))

    def test_quantile(self):
        s = [1.0, 2.0, 3.0, 4.0]
        self.assertEqual(ransu.bun_i(s, 0.0), 1.0)
        self.assertEqual(ransu.bun_i(s, 1.0), 4.0)
        self.assertEqual(ransu.bun_i(s, 0.5), 2.5)
        self.assertEqual(ransu.bun_i([5.0], 0.3), 5.0)
        self.assertRaises(ValueError, ransu.bun_i, [], 0.5)
        self.assertAlmostEqual(ransu.bunsan([1.0, 2.0, 3.0, 4.0]), 5.0 / 3.0, delta=1e-15)


if __name__ == "__main__":
    unittest.main()
