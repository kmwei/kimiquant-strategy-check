# KimiQuant 策略体检

在本地按行检查 QMT、miniQMT、PTrade 和聚宽 Python 策略。支持 Windows 拖放和命令行。无需接入券商账号。

[浏览器直接检查](https://www.kimiquant.cn/tools/strategy-check?utm_source=github&utm_medium=readme&utm_campaign=strategy-check) · [下载 Windows 版](https://github.com/kmwei/kimiquant-strategy-check/releases/latest)

浏览器版使用 Pyodide 在本地运行同一套检查规则。无需登录，点「载入示例」即可看到三条提示。支持粘贴代码或拖入文件，源码不上传。

## 快速开始

解压 Windows 压缩包，运行 `KimiQuant-Strategy-Check.exe`，拖入一个不超过 4 MB 的 `.py` 或 `.txt` 文件。也可把文件拖到程序图标上。首次体验请使用随附的 `demo.py`，它是故意写错的检查样例，不能用于交易。

命令行需要 Python 3.10 及以上，无第三方依赖。

```shell
python checker.py demo.py
python checker.py strategy.py --platform PTrade --json
```

退出码 0 表示没有「检查」级提示，1 表示有「检查」级提示，2 表示参数或读取错误。「核对」级提示需要结合上下文判断。

## 规则和限制

| 类别 | 识别依据 |
| --- | --- |
| 文件 | Python 语法、编码声明和解码失败 |
| 平台 | 典型模块、回调和接口名称，支持手动选择 |
| 委托 | passorder 位置参数数量、常量零数量、quickTrade、回调中缺少明显去重判断 |
| 数据 | 负周期、居中窗口、零条数请求、回调中的系统时钟 |
| 状态 | 回调中的 global 声明和常见交易开关 |

只读取源文件并解析语法树，不导入策略模块、不执行交易代码、不修改文件。自动识别只依据常见特征，跨函数封装、动态参数、接口别名和券商差异可能导致漏报或误报。请结合实际平台的回测和日志验证。

只有主动打开文档时才调用系统浏览器，链接携带固定来源和规则编号，不含文件名、源码或账户信息。命令行仅打印链接。

## 从源码运行

```shell
python -m pip install -r requirements.txt
python desktop.py
python -m unittest discover
```

Windows 打包使用 Python 3.13 和 PyInstaller 6.17.0。

```shell
python -m pip install pyinstaller==6.17.0
python -m PyInstaller --onefile --windowed --collect-all tkinterdnd2 --name KimiQuant-Strategy-Check desktop.py
```

项目源码采用 MIT 许可。运行时依赖沿用各自许可。
