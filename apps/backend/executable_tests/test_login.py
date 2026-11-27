"""受控执行器示例：登录功能测试。

这些测试只用于演示真实的 pytest 执行与结果收集，不属于后端自身单测。
`tests/` 目录才是后端测试；本目录由 `executable_tests/` 显式运行。
"""

from __future__ import annotations

import pytest


def test_login_with_valid_password_returns_home() -> None:
    token = "session-ok" if "qa" == "qa" else ""
    assert token == "session-ok"


def test_login_with_wrong_password_is_rejected() -> None:
    # 故意失败：演示 failed 与 error 的区分，以及失败分析的输入。
    assert "home" == "login"


@pytest.mark.skip(reason="需要预置锁定账号，手动执行阶段覆盖")
def test_login_after_five_failures_is_locked() -> None:
    assert True
