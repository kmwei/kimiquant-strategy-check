import sys
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD
from checker import PLATFORMS, inspect_file, link


class Window(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("KimiQuant · 策略体检")
        self.geometry("920x660")
        self.minsize(710, 510)
        self.configure(bg="#f1f5f9")
        self.file = None
        self.rows = []
        self.platform = tk.StringVar(value="自动")
        self.status = tk.StringVar(value="拖入 .py 或 .txt 策略文件，或点击选择文件")
        header = tk.Frame(self, bg="#142d4a", padx=22, pady=16)
        header.pack(fill="x")
        tk.Label(header, text="KimiQuant   策略体检", fg="white", bg="#142d4a",
                 font=("Microsoft YaHei UI", 17, "bold")).pack(side="left")
        tk.Label(header, text="本地静态检查  ·  不执行策略", fg="#b5e0ec", bg="#142d4a").pack(side="right")
        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        ttk.Button(top, text="选择文件", command=self.choose).pack(side="left")
        ttk.Label(top, text="目标平台").pack(side="left", padx=(20, 6))
        selector = ttk.Combobox(top, values=("自动",) + PLATFORMS, textvariable=self.platform,
                                state="readonly", width=11)
        selector.pack(side="left")
        selector.bind("<<ComboboxSelected>>", lambda event: self.scan())
        ttk.Button(top, text="重新检查", command=self.scan).pack(side="left", padx=10)
        ttk.Button(top, text="规则说明", command=lambda: webbrowser.open(link("tools/strategy-check", "guide"))).pack(side="right")
        ttk.Label(body, textvariable=self.status, wraplength=660, padding=(0, 12)).pack(anchor="w")
        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        ttk.Style(self).configure("Treeview", rowheight=30, font=("Microsoft YaHei UI", 10))
        self.table = ttk.Treeview(grid, columns=("line", "level", "title"), show="headings", selectmode="browse")
        for key, label, width in (("line", "行号", 75), ("level", "级别", 75), ("title", "检查结果", 480)):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, stretch=key == "title", anchor="w")
        scroll = ttk.Scrollbar(grid, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.show)
        self.detail = tk.StringVar(value="选择一条提示，查看核对方法。")
        ttk.Label(body, textvariable=self.detail, wraplength=650, padding=(0, 12)).pack(anchor="w")
        self.help = ttk.Button(body, text="打开对应排错文档 ↗", command=self.open_help, state="disabled")
        self.help.pack(side="right")
        ttk.Label(body, text="未发现提示也需结合平台回测和日志验证。").pack(side="left")
        for widget in (self, self.table):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self.drop)
        if len(sys.argv) > 1:
            self.load(sys.argv[1])

    def choose(self):
        file = filedialog.askopenfilename(filetypes=[("策略文件", "*.py *.txt")])
        if file:
            self.load(file)

    def drop(self, event):
        paths = self.tk.splitlist(event.data)
        if len(paths) != 1:
            messagebox.showinfo("提示", "每次请选择一个策略文件。")
        else:
            self.load(paths[0])

    def load(self, file):
        self.file = Path(file)
        self.scan()

    def scan(self):
        if not self.file:
            return
        self.table.delete(*self.table.get_children())
        self.rows = []
        self.help.configure(state="disabled")
        self.detail.set("")
        try:
            platform, self.rows = inspect_file(self.file, self.platform.get())
        except (OSError, ValueError, RecursionError) as exc:
            self.status.set("读取失败 · " + str(exc))
            return
        self.status.set(f"{self.file.name}    ·    {platform}    ·    {len(self.rows)} 项提示")
        for i, row in enumerate(self.rows):
            self.table.insert("", "end", iid=str(i), values=(row.line, row.level, row.title))
        if self.rows:
            self.table.selection_set("0")
        else:
            self.detail.set("当前规则未发现问题。请继续核对回测参数和委托日志。")

    def show(self, event):
        chosen = self.table.selection()
        if chosen:
            row = self.rows[int(chosen[0])]
            self.detail.set(f"第 {row.line} 行 · {row.detail}")
            self.help.configure(state="normal")

    def open_help(self):
        chosen = self.table.selection()
        if chosen:
            webbrowser.open(self.rows[int(chosen[0])].url)


if __name__ == "__main__":
    Window().mainloop()
