"""v1.23.4 python_repl 代码执行工具（LLD §6.18）。

覆盖：合法执行（math/字符串/列表）、单表达式 print 兜底、白名单外 import
拒绝、危险调用拒绝（open/eval）、危险名拒绝（os/socket）、超时、无输出
提示、运行错误透传、输出截断、注册同步、意图命中/不误伤。全部离线
（子进程只执行本地白名单代码）。
"""

import agent.tools as tools
from agent.tools import (
    TOOL_CATALOG,
    TOOL_REGISTRY,
    _static_check,
    python_repl,
)


class TestLegalExecution:
    def test_math(self):
        out = python_repl.invoke({"code": "import math\nprint(math.factorial(10))"})
        assert "3628800" in out and "【代码执行结果】" in out

    def test_string_and_list(self):
        out = python_repl.invoke({
            "code": "s = '企业知识库'\nprint(s[::-1])\nprint([x**2 for x in range(5)])"})
        assert "库识知业企" in out and "[0, 1, 4, 9, 16]" in out

    def test_statistics_stdlib(self):
        out = python_repl.invoke({
            "code": "import statistics\nprint(statistics.mean([2, 4, 6, 8]))"})
        assert "5" in out

    def test_expression_auto_print(self):
        """无 print 的单表达式 → 自动补 print（REPL 兜底）。"""
        out = python_repl.invoke({"code": "2**100"})
        assert "1267650600228229401496703205376" in out

    def test_multiline_statements_no_auto_print(self):
        out = python_repl.invoke({"code": "x = 1\ny = 2"})
        assert "没有输出" in out


class TestStaticGate:
    def test_banned_import(self):
        assert "不允许导入" in python_repl.invoke({"code": "import os"})
        assert "不允许导入" in python_repl.invoke({"code": "import socket"})
        assert "不允许" in python_repl.invoke({"code": "from urllib.parse import quote"})

    def test_banned_calls(self):
        assert "open()" in python_repl.invoke({"code": 'open("x.txt")'})
        assert "eval()" in python_repl.invoke({"code": "eval('1+1')"})
        assert "exec()" in python_repl.invoke({"code": "exec('x=1')"})

    def test_banned_names(self):
        assert "安全限制" in _static_check("import json\nprint(os.sep)")
        # 白名单模块的未知子属性（math.os 不存在）由运行时 AttributeError 兜底，
        # AST 层无法判定；逃逸面 = 白名单模块内恰好存在的危险属性，实测不存在
        assert _static_check("import math\nprint(math.os)") is None
        out = python_repl.invoke({"code": "import math\nprint(math.os)"})
        assert "AttributeError" in out or "出错" in out

    def test_syntax_error_reported(self):
        out = python_repl.invoke({"code": "def f(:\n  pass"})
        assert "语法错误" in out


class TestRuntime:
    def test_runtime_error_tail(self):
        out = python_repl.invoke({"code": "print(1/0)"})
        assert "ZeroDivisionError" in out and "exit 1" in out

    def test_timeout(self):
        out = python_repl.invoke({"code": "while True:\n    x = 1"})
        assert "超时" in out

    def test_empty_code(self):
        assert "请提供" in python_repl.invoke({"code": "  "})

    def test_output_truncated(self):
        out = python_repl.invoke({"code": "print('A' * 999999)"})
        assert "已截断" in out and len(out) < 5000


class TestRegistryAndIntent:
    def test_registered(self):
        assert "python_repl" in TOOL_REGISTRY
        assert "python_repl" in {t["id"] for t in TOOL_CATALOG}

    def test_intent_hits(self):
        from agent.tools import _TOOL_PATTERNS
        for q in ("帮我写一段python代码算阶乘", "用 python 算一下素数",
                  "运行代码看看结果", "编写一个函数实现斐波那契",
                  "算一下 2 的100次方", "写代码实现字符串反转"):
            assert _TOOL_PATTERNS["python_repl"].search(q), q

    def test_intent_no_false_positive(self):
        from agent.tools import _TOOL_PATTERNS
        assert not _TOOL_PATTERNS["python_repl"].search("知识库切分策略是什么")
        assert not _TOOL_PATTERNS["python_repl"].search("公司年假有几天")
