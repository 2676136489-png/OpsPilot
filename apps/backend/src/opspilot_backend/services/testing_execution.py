"""静态代码检测与受控 pytest 执行器。

两条硬边界：
1. 不执行用户上传或模型生成的代码，只运行项目内 ``executable_tests/`` 下
   已审核用例绑定的测试节点。
2. 静态检查使用 Python 标准库 AST，不依赖外部服务；发现危险调用或语法错误
   即判定失败，结果写入与 pytest 相同的执行结果表。
"""

from __future__ import annotations

import ast
import asyncio
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# 后端根目录：apps/backend
BACKEND_ROOT = Path(__file__).resolve().parents[3]
EXECUTABLE_ROOT = BACKEND_ROOT / "executable_tests"
SOURCE_ROOT = BACKEND_ROOT / "src"

PYTEST_TIMEOUT_S = 60.0
MAX_OUTPUT = 8000


@dataclass
class StaticIssue:
    path: str
    line: int
    kind: str
    message: str


@dataclass
class StaticReport:
    files: int
    issues: list[StaticIssue] = field(default_factory=list)

    @property
    def critical(self) -> list[StaticIssue]:
        return [issue for issue in self.issues if issue.kind.startswith("critical")]

    @property
    def passed(self) -> bool:
        return not self.critical and not any(
            issue.kind == "critical.syntax" for issue in self.issues
        )


class StaticAnalyzer:
    """对固定源码目录做语法与危险调用扫描。"""

    def __init__(self, target: Path = SOURCE_ROOT) -> None:
        self.target = target

    def analyze(self) -> StaticReport:
        files = 0
        issues: list[StaticIssue] = []
        if not self.target.is_dir():
            return StaticReport(
                files=0, issues=[StaticIssue("", 0, "critical.missing", "检查目录不存在")]
            )

        for path in sorted(self.target.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            files += 1
            rel = str(path.relative_to(self.target))
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError as exc:
                issues.append(StaticIssue(rel, exc.lineno or 0, "critical.syntax", exc.msg))
                continue
            except OSError as exc:
                issues.append(StaticIssue(rel, 0, "critical.unreadable", str(exc)))
                continue
            issues.extend(self._scan_tree(rel, tree))
        return StaticReport(files=files, issues=issues)

    @staticmethod
    def _scan_tree(rel: str, tree: ast.AST) -> list[StaticIssue]:
        issues: list[StaticIssue] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = _call_name(node.func)
                if name in {"eval", "exec"}:
                    issues.append(
                        StaticIssue(rel, node.lineno, "critical.dangerous_call", f"使用 {name}()")
                    )
                if name in {"os.system", "os.popen"}:
                    issues.append(
                        StaticIssue(rel, node.lineno, "critical.dangerous_call", f"使用 {name}()")
                    )
                if name.startswith("subprocess.") and any(
                    kw.arg == "shell" and getattr(kw.value, "value", False) is True
                    for kw in node.keywords
                ):
                    issues.append(
                        StaticIssue(
                            rel,
                            node.lineno,
                            "critical.dangerous_call",
                            "subprocess 使用 shell=True",
                        )
                    )
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                issues.append(
                    StaticIssue(rel, node.lineno, "warning.bare_except", "使用了裸 except")
                )
        return issues


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


@dataclass
class PytestOutcome:
    status: str
    duration_ms: int
    output: str
    error: str | None = None


class PytestRunner:
    """按测试节点运行 pytest，一次只跑一个用例。"""

    def __init__(self, root: Path = EXECUTABLE_ROOT) -> None:
        self.root = root.resolve()

    def validate_ref(self, ref: str) -> str:
        """只允许 ``executable_tests/xxx.py::test_name``，拒绝路径穿越。"""
        value = ref.strip().replace("\\", "/")
        if not value or ".." in value or value.startswith("/"):
            raise ValueError("测试节点路径不合法")
        if "::" not in value:
            raise ValueError("测试节点必须包含 ::test_name")
        file_part = value.split("::", 1)[0]
        candidate = (BACKEND_ROOT / file_part).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("测试节点必须位于 executable_tests 目录") from exc
        if candidate.suffix != ".py" or not candidate.is_file():
            raise ValueError("测试文件不存在")
        return value

    async def run(self, ref: str) -> PytestOutcome:
        node_id = self.validate_ref(ref)
        started = time.perf_counter()
        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": os.environ.get("TEMP", ""),
            "TMP": os.environ.get("TMP", ""),
            "PYTHONIOENCODING": "utf-8",
        }
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "pytest",
            node_id,
            "-q",
            "-p",
            "no:cacheprovider",
            "--tb=short",
            cwd=str(BACKEND_ROOT),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=PYTEST_TIMEOUT_S)
            timed_out = False
        except TimeoutError:
            proc.kill()
            stdout, stderr = await proc.communicate()
            timed_out = True

        duration_ms = int((time.perf_counter() - started) * 1000)
        raw = (stdout or b"") + (b"\n" + stderr if stderr else b"")
        output = raw.decode("utf-8", errors="replace")[-MAX_OUTPUT:]
        if timed_out:
            return PytestOutcome("error", duration_ms, output, "pytest 执行超时")
        code = proc.returncode
        if code == 0:
            return PytestOutcome("passed", duration_ms, output)
        if code == 1:
            return PytestOutcome("failed", duration_ms, output, "测试断言失败")
        return PytestOutcome("error", duration_ms, output, f"pytest 退出码 {code}")
