import tempfile
import unittest
from pathlib import Path
from checker import inspect_file, inspect_source


class Checks(unittest.TestCase):
    def test_demo(self):
        platform, rows = inspect_file(Path(__file__).with_name("demo.py"))
        self.assertEqual(platform, "QMT")
        self.assertEqual([(r.line, r.rule) for r in rows], [(4, "FUTURE"), (6, "REPEAT"), (6, "ZERO")])

    def test_platform(self):
        for text, expected in [("from jqdata import *", "聚宽"), ("import xtquant", "miniQMT"),
                               ("get_snapshot('demo')", "PTrade"), ("def handlebar(C): pass", "QMT")]:
            self.assertEqual(inspect_source(text)[0], expected)
        self.assertEqual(inspect_source("passorder(*args)", "PTrade")[1][0].rule, "PLATFORM")

    def test_target_zero(self):
        self.assertEqual(inspect_source("order_target('demo', 0)")[1], [])
        self.assertEqual(inspect_source("order('demo', amount=0)")[1][0].rule, "ZERO")

    def test_rules(self):
        code = """def handle_data(context, data):
    global sent
    if not pending:
        order('demo', 100)
    time.time()
    data.rolling(5, center=True)
    get_history(0)
    passorder(1, 2)
    enable_live = True
"""
        self.assertEqual([x.rule for x in inspect_source(code, "QMT")[1]],
                         ["STATE", "CLOCK", "CENTER", "DATA", "ARGS", "REPEAT", "LIVE"])
        self.assertEqual(inspect_source("def broken(")[1][0].rule, "SYNTAX")

    def test_encoding_and_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "策略.txt"
            for codec in ("gbk", "utf-8"):
                raw = "# coding: gbk\n# 数\norder('demo', 0)".encode(codec)
                path.write_bytes(raw)
                rows = inspect_file(path)[1]
                self.assertEqual(path.read_bytes(), raw)
                self.assertEqual(rows[-1].rule, "ZERO")
                self.assertEqual(rows[0].rule == "ENCODING", codec == "utf-8")


if __name__ == "__main__":
    unittest.main()
