import unittest

from backtest.analyze_sr_flip_fib_depth import _bucket_label, _pearson, _spearman


class SRFlipFibDepthTests(unittest.TestCase):
    def test_fixed_point_zero_five_bucket(self):
        self.assertEqual(_bucket_label(0.10), "0.10-0.15")
        self.assertEqual(_bucket_label(0.14999), "0.10-0.15")

    def test_correlations_are_deterministic(self):
        self.assertAlmostEqual(_pearson([1, 2, 3], [3, 2, 1]), -1.0)
        self.assertAlmostEqual(_spearman([1, 2, 3], [3, 2, 1]), -1.0)
