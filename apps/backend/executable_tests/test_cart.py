"""受控执行器示例：购物车金额计算。"""

from __future__ import annotations


def test_cart_total_of_two_items() -> None:
    prices = [19.9, 30.1]
    assert round(sum(prices), 2) == 50.0


def test_empty_cart_total_is_zero() -> None:
    assert sum([]) == 0
