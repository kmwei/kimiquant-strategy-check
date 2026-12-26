"""Offline, read-only checks for Chinese quantitative trading scripts."""
import argparse
import ast
import io
import json
import tokenize
from dataclasses import asdict, dataclass
from pathlib import Path

SITE = "https://www.kimiquant.cn"
PLATFORMS = ("QMT", "miniQMT", "PTrade", "聚宽")
SIGNALS = {
    "passorder": "QMT", "handlebar": "QMT", "ContextInfo": "QMT",
    "XtQuantTrader": "miniQMT", "xtquant": "miniQMT",
    "get_research_path": "PTrade", "get_snapshot": "PTrade",
    "get_individual_transaction": "PTrade", "get_individual_entrust": "PTrade",
    "jqdata": "聚宽", "get_price": "聚宽",
}
ORDERS = {"passorder", "order", "order_target", "order_value", "order_target_value",
          "order_stock", "order_stock_async", "order_shares"}
LIMIT = 4 * 1024 * 1024


@dataclass(frozen=True)
class Finding:
    line: int
    rule: str
    level: str
    title: str
    detail: str
    url: str


def link(path, rule):
    return f"{SITE}/{path}?utm_source=strategy-check&utm_medium=desktop&utm_campaign=doctor&utm_content={rule}"


def read_source(file):
    path = Path(file)
    if path.suffix.lower() not in (".py", ".txt"):
        raise ValueError("请选择 .py 或 .txt 文件")
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("文件超过 4 MB，请单独检查策略文件")
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        return data.decode(encoding), False
    except (SyntaxError, UnicodeError) as exc:
        if b"coding" in b"\n".join(data.splitlines()[:2]) or data.startswith(b"\xef\xbb\xbf"):
            try:
                return data.decode("utf-8-sig"), True
            except UnicodeError:
                pass
            raise ValueError("文件编码与声明不匹配或无法识别，请核对原文件编码") from exc
        try:
            return data.decode("gb18030"), False
        except UnicodeError as error:
            raise ValueError("无法识别文件编码") from error


def name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def number(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = number(node.operand)
        return -value if value is not None else None
    return None


def argument(call, position, *keywords):
    for kw in call.keywords:
        if kw.arg in keywords:
            return kw.value
    if len(call.args) > position and not any(isinstance(x, ast.Starred) for x in call.args):
        return call.args[position]
    return None


def detect(tree):
    evidence = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [node.module or ""] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            names = [module.split(".")[0] for module in modules]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = [node.name]
        elif isinstance(node, ast.Call):
            names = [name(node.func)]
        else:
            continue
        for symbol in names:
            platform = SIGNALS.get(symbol)
            if platform:
                evidence.setdefault(platform, (node.lineno, symbol))
    return evidence


class Inspector(ast.NodeVisitor):
    def __init__(self, platform):
        self.platform = platform
        self.findings = []
        self.callback = ""
        self.guards = []
        self.guide = "notes/ptrade-backtest-guide" if platform == "PTrade" else "notes/qmt-backtest-data-guide"

    def add(self, line, rule, level, title, detail, path):
        self.findings.append(Finding(line, rule, level, title, detail, link(path, rule)))

    def visit_FunctionDef(self, node):
        previous = self.callback, self.guards
        self.callback, self.guards = node.name, []
        self.generic_visit(node)
        self.callback, self.guards = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_If(self, node):
        self.visit(node.test)
        self.guards.append(ast.unparse(node.test).lower())
        for child in node.body + node.orelse:
            self.visit(child)
        self.guards.pop()

    def visit_Call(self, node):
        fn = name(node.func)
        line = node.lineno
        if fn in ORDERS:
            self.order(node, fn)
        if fn in {"shift", "diff", "pct_change"} and (number(argument(node, 0, "periods")) or 0) < 0:
            self.add(line, "FUTURE", "核对", "负周期可能引用未来数据",
                     "负周期会把后续数据移到当前行。确认它只用于训练标签或复盘，未参与当期选股和委托。", self.guide)
        if fn == "rolling" and any(k.arg == "center" and isinstance(k.value, ast.Constant)
                                  and k.value.value is True for k in node.keywords):
            self.add(line, "CENTER", "核对", "居中窗口可能跨越当前时点",
                     "核对窗口右侧数据的可用时间。回测信号通常应采用截至当前时点的窗口。", self.guide)
        if fn in {"now", "today", "time", "localtime"} and self.callback in {"handlebar", "handle_data", "before_trading_start", "initialize", "init"}:
            self.add(line, "CLOCK", "核对", "回测中读取系统时间",
                     "确认该时间是否参与交易判断。若用于交易日期或时段，优先读取平台提供的回测时钟。", self.guide)
        if fn in {"get_market_data_ex", "get_history", "get_price", "get_market_data"}:
            count = argument(node, 0, "count") if fn == "get_history" else next((k.value for k in node.keywords if k.arg == "count"), None)
            if number(count) == 0:
                self.add(line, "DATA", "核对", "行情请求的 count 为 0",
                         "按当前接口版本核对 count 的含义，打印实际返回的行数、时间范围和周期。", self.guide)
        self.generic_visit(node)

    def order(self, node, fn):
        line = node.lineno
        qmt = fn == "passorder"
        route = "problems/qmt-passorder-params" if qmt else "problems/ptrade-order-target-duplicate"
        if self.platform == "miniQMT":
            route = "miniqmt-bridge-qmt"
        elif self.platform == "聚宽":
            route = "problems/jq-to-ptrade"
        elif fn == "order":
            route = "ptrade/order"
        if qmt and not node.keywords and not any(isinstance(a, ast.Starred) for a in node.args):
            if not 8 <= len(node.args) <= 11:
                self.add(line, "ARGS", "检查", "passorder 参数数量异常",
                         f"当前传入 {len(node.args)} 个位置参数。核对券商版本、可选参数和末尾的 ContextInfo。", route)
        position = 6 if qmt else 3 if fn.startswith("order_stock") else 1
        amount = argument(node, position, "volume", "amount", "order_volume", "quantity")
        if fn in {"passorder", "order", "order_shares", "order_stock", "order_stock_async"} and number(amount) == 0:
            self.add(line, "ZERO", "检查", "委托数量或金额为 0",
                     "核对数量单位、整手取整和可用资金。目标仓位接口的 0 可能表示清仓，需单独判断。", route)
        if self.callback in {"handlebar", "handle_data", "tick_data"}:
            conditions = " ".join(self.guards)
            if not any(token in conditions for token in ("position", "pending", "ordered", "submitted", "last_order", "下单", "持仓", "已买")):
                self.add(line, "REPEAT", "核对", "行情回调内可能重复提交委托",
                         "当前调用周围未识别到持仓或在途委托判断。核对同一信号连续触发时的去重逻辑及撤单、成交回报。",
                         "problems/qmt-order-callback" if qmt else route)
        if qmt and number(argument(node, 8, "quickTrade")) in (1, 2):
            self.add(line, "QUICK", "核对", "启用了 quickTrade",
                     "检查立即触发条件、历史 Bar 与实时 Bar 的处理差异，确认运行账户及委托权限。", route)

    def visit_Assign(self, node):
        for target in node.targets:
            if name(target).lower() in {"live", "real_trade", "enable_live", "live_trading", "enable_trade"} and isinstance(node.value, ast.Constant) and node.value.value is True:
                self.add(node.lineno, "LIVE", "核对", "交易开关设为 True",
                         "核对开关的实际用途及账户环境。静态检查无法确认平台是否会发出真实委托。", "problems/qmt-backtest-vs-live")
        self.generic_visit(node)

    def visit_Global(self, node):
        if self.callback in {"handlebar", "tick_data", "handle_data"}:
            self.add(node.lineno, "STATE", "核对", "回调使用模块全局状态",
                     "核对订单去重、持仓和日期状态是否需要跨重启恢复。若已有持久化或启动对账，请检查恢复路径。",
                     "problems/iquant-relative-path-state" if self.platform == "PTrade" else "problems/qmt-state-persistence")


def inspect_file(file, platform="自动"):
    source, mismatch = read_source(file)
    selected, findings = inspect_source(source, platform)
    if mismatch:
        findings.insert(0, Finding(1, "ENCODING", "检查", "文件编码与声明不一致",
                                   "已在内存中按 UTF-8 读取。请核对文件实际编码与前两行声明，原文件未改动。",
                                   link("problems/qmt-python312-xtquant-install", "ENCODING")))
    return selected, findings


def inspect_source(source, platform="自动"):
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return "未识别", [Finding(error.lineno or 1, "SYNTAX", "检查", "Python 语法错误",
                                  error.msg + "。核对目标平台的 Python 版本、缩进和括号。",
                                  link("problems/qmt-python312-xtquant-install", "SYNTAX"))]
    evidence = detect(tree)
    selected = platform if platform != "自动" else next(iter(evidence)) if len(evidence) == 1 else "未识别"
    inspector = Inspector(selected)
    for found, (line, symbol) in evidence.items():
        if (platform != "自动" and found != platform) or (platform == "自动" and len(evidence) > 1):
            inspector.add(line, "PLATFORM", "核对", "平台接口需要核对",
                          f"{symbol} 常见于 {found}。检查是否有兼容层或多平台分支，确认本次运行的接口签名。",
                          "problems/qmt-vs-ptrade")
    if selected == "未识别" and evidence:
        selected = "多平台线索"
    inspector.visit(tree)
    return selected, sorted(inspector.findings, key=lambda item: (item.line, item.rule))


def main():
    parser = argparse.ArgumentParser(description="本地检查量化策略，仅读取源文件")
    parser.add_argument("file", type=Path)
    parser.add_argument("--platform", choices=("自动",) + PLATFORMS, default="自动")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        platform, findings = inspect_file(args.file, args.platform)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps({"platform": platform, "findings": [asdict(row) for row in findings]}, ensure_ascii=False))
    else:
        print(f"平台：{platform} · {len(findings)} 项提示")
        for row in findings:
            print(f"第 {row.line} 行 [{row.level}] {row.title}\n{row.detail}\n{row.url}")
        print("仅检查已覆盖的规则，请结合平台日志和回测结果验证。")
    return int(any(row.level == "检查" for row in findings))


if __name__ == "__main__":
    raise SystemExit(main())
