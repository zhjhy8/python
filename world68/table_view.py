import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

class RealtimeTable(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="实时数据预览（双击行打开网址 | 右键或按 Delete 删除选中行）", padding=8)
        self.all_data = []  # 保存完整抓取记录（用于搜索过滤还原）

        # 顶部搜索过滤栏
        search_bar = ttk.Frame(self)
        search_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))

        ttk.Label(search_bar, text="关键词筛选：").pack(side=tk.LEFT, padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._apply_filter())
        self.search_entry = ttk.Entry(search_bar, textvariable=self.search_var, width=30)
        self.search_entry.pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(search_bar, text="重置", width=6, command=self._reset_filter).pack(side=tk.LEFT, padx=(0, 12))
        self.count_lbl = ttk.Label(search_bar, text="共 0 条数据", foreground="#555555")
        self.count_lbl.pack(side=tk.RIGHT)

        # 表格主体
        cols = ("idx", "continent", "country", "category", "name", "url")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=11, selectmode="extended")

        headers = {
            "idx": ("序号", 55, "center", False),
            "continent": ("洲", 65, "center", False),
            "country": ("国家", 85, "center", False),
            "category": ("网站分类", 110, "center", False),
            "name": ("网站名称", 170, "w", True),
            "url": ("网址", 310, "w", True),
        }
        for col, (title, width, anchor, stretch) in headers.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor=anchor, stretch=stretch)

        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=1, column=0, sticky="nsew")
        vsb.grid(row=1, column=1, sticky="ns")
        hsb.grid(row=2, column=0, sticky="ew")
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # 右键菜单与事件绑定
        self.menu = tk.Menu(self.tree, tearoff=0)
        self.menu.add_command(label="打开选中网站", command=self.open_selected_url)
        self.menu.add_separator()
        self.menu.add_command(label="删除选中行 (Delete)", command=self.delete_selected)

        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind("<Delete>", lambda e: self.delete_selected())

    def _reset_filter(self):
        self.search_var.set("")

    def _match_kw(self, row_dict, kw):
        if not kw:
            return True
        return any(kw in str(v).lower() for v in row_dict.values())

    def _apply_filter(self):
        kw = self.search_var.get().strip().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        shown = 0
        for idx, row in enumerate(self.all_data):
            if self._match_kw(row, kw):
                shown += 1
                self.tree.insert("", tk.END, iid=str(idx), values=(
                    shown, row["洲"], row["国家"], row["网站分类"], row["网站名称"], row["网址"]
                ))
        self._update_count_label(shown)

    def _update_count_label(self, shown=None):
        total = len(self.all_data)
        if shown is None:
            shown = len(self.tree.get_children())
        if shown == total:
            self.count_lbl.config(text=f"共 {total} 条数据")
        else:
            self.count_lbl.config(text=f"筛选显示 {shown} / 总计 {total} 条")

    def add_row(self, continent, country, category, name, url):
        row = {"洲": continent, "国家": country, "网站分类": category, "网站名称": name, "网址": url}
        idx = len(self.all_data)
        self.all_data.append(row)
        kw = self.search_var.get().strip().lower()
        if self._match_kw(row, kw):
            shown = len(self.tree.get_children()) + 1
            iid = self.tree.insert("", tk.END, iid=str(idx), values=(
                shown, continent, country, category, name, url
            ))
            self.tree.see(iid)
        self._update_count_label()

    def _on_double_click(self, event):
        if self.tree.identify("region", event.x, event.y) == "heading":
            return
        item_id = self.tree.identify_row(event.y) or (self.tree.selection()[0] if self.tree.selection() else "")
        if not item_id:
            return
        vals = self.tree.item(item_id, "values")
        if len(vals) >= 6 and str(vals[5]).strip().startswith("http"):
            webbrowser.open(str(vals[5]).strip())
        else:
            messagebox.showinfo("提示", "该行暂无有效的网址可打开。")

    def _on_right_click(self, event):
        if self.tree.identify("region", event.x, event.y) == "heading":
            return
        item_id = self.tree.identify_row(event.y)
        if item_id:
            self.tree.focus(item_id)
            if item_id not in self.tree.selection():
                self.tree.selection_set(item_id)
            try:
                self.menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.menu.grab_release()

    def open_selected_url(self):
        sel = self.tree.selection()
        if sel:
            vals = self.tree.item(sel[0], "values")
            if len(vals) >= 6 and str(vals[5]).strip().startswith("http"):
                webbrowser.open(str(vals[5]).strip())

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        del_indices = {int(iid) for iid in sel if iid.isdigit()}
        self.all_data = [row for i, row in enumerate(self.all_data) if i not in del_indices]
        self._apply_filter()

    def get_all_rows(self):
        return list(self.all_data)

    def clear(self):
        self.all_data.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._update_count_label(0)
