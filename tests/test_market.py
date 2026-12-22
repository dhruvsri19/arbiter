import numpy as np

from footy.market import blend

MODEL, MARKET = np.array([[0.5, 0.3, 0.2]]), np.array([[0.6, 0.25, 0.15]])


def test_ends_of_the_scale_are_the_two_sources():
    assert np.allclose(blend(MODEL, MARKET, 0), MODEL)
    assert np.allclose(blend(MODEL, MARKET, 1), MARKET)


def test_blend_lies_between_them_and_adds_up_to_one():
    mixed = blend(MODEL, MARKET, 0.5)
    assert np.isclose(mixed.sum(), 1) and 0.5 < mixed[0, 0] < 0.6
