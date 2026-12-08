import json
import os
import urllib.parse
import tkinter as tk
from tkinter import ttk, messagebox

DEFAULT_SOURCES = {
    "在线观看": [
        {"name": "B站站内检索", "status": "站内搜索", "url": "https://bilibili.com{title}"},
        {"name": "YouTube检索", "status": "站内搜索", "url": "https://youtube.com{title}"}
    ],
    "云盘搜索": [
        {"name": "自定义云盘源1", "status": "可配置", "url": "https://example.com{title}"},
        {"name": "自定义云盘源2", "status": "可配置", "url": "https://example.org{title}"}
    ],
    "影视下载": [
        {"name": "IMDb详情主页", "status": "资料", "url": "https://imdb.com{imdb}/"},
        {"name": "自定义扩展源", "status": "可配置", "url": "https://example.net{title}"}
    ]
}


class SourceManager:
    def __init__(self, config_path=None):
        if config_path is None:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            config_path = os.path.join(base_dir, "search_sources.json")
        self.config_path = config_path
        self.sources = self.load_sources()

    def load_sources(self):
        if not os.path.exists(self.config_path):
            self.save_sources(DEFAULT_SOURCES)
            return json.loads(json.dumps(DEFAULT_SOURCES))
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for key in DEFAULT_SOURCES:
                    data.setdefault(key, [])
                return data
        except Exception:
            return json.loads(json.dumps(DEFAULT_SOURCES))

    def save_sources(self, data=None):
        if data is not None:
            self.sources = data
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.sources, f, ensure_ascii=False, indent=2)

    def build_url(self, url_template: str, title: str = "", imdb_id: str = "") -> str:
        encoded_title = urllib.parse.quote(title.strip()) if title else ""
        url = url_template.replace("{title}", encoded_title)
        url = url.replace("{imdb}", imdb_id.strip() if imdb_id else "")
        return url


class SourceConfigDialog(tk.Toplevel):
    def __init__(self, parent, manager: SourceManager, on_save_callback=None):
        super().__init__(parent)
        self.title("云盘与第三方视频搜索源配置")
        self.geometry("760x440")
        self.resizable(False, False)
        self.manager = manager
        self.on_save_callback = on_save_callback
        self._build_ui()
        self._refresh_tree()
        self.transient(parent)
        self.grab_set()

    def _build_ui(self):
        tip = ttk.Label(
            self,
            text="提示：网址模板中请使用 {title} 代表当前选中电影名，{imdb} 代表IMDb编号",
            foreground="#444444"
        )
        tip.pack(fill=tk.X, padx=12, pady=(10, 5))

        columns = ("category", "name", "status", "url")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=11)
        self.tree.heading("category", text="所属分类")
        self.tree.heading("name", text="站点名称")
        self.tree.heading("status", text="状态标记")
        self.tree.heading("url", text="搜索网址模板")
        self.tree.column("category", width=90, anchor=tk.CENTER)
        self.tree.column("name", width=130, anchor=tk.W)
        self.tree.column("status", width=80, anchor=tk.CENTER)
        self.tree.column("url", width=420, anchor=tk.W)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=12, pady=5)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        form = ttk.LabelFrame(self, text="新增 / 编辑搜索源")
        form.pack(fill=tk.X, padx=12, pady=5)

        ttk.Label(form, text="分类:").grid(row=0, column=0, padx=5, pady=8)
        self.cat_var = tk.StringVar(value="云盘搜索")
        ttk.Combobox(
            form, textvariable=self.cat_var,
            values=["在线观看", "云盘搜索", "影视下载"], width=9, state="readonly"
        ).grid(row=0, column=1, padx=3, pady=8)

        ttk.Label(form, text="名称:").grid(row=0, column=2, padx=5, pady=8)
        self.name_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.name_var, width=13).grid(row=0, column=3, padx=3, pady=8)

        ttk.Label(form, text="标记:").grid(row=0, column=4, padx=5, pady=8)
        self.status_var = tk.StringVar(value="有效")
        ttk.Combobox(
            form, textvariable=self.status_var,
            values=["免费", "限VIP免费", "有效", "站内搜索", "备用"], width=8
        ).grid(row=0, column=5, padx=3, pady=8)

        ttk.Label(form, text="网址:").grid(row=0, column=6, padx=5, pady=8)
        self.url_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.url_var, width=30).grid(row=0, column=7, padx=3, pady=8)

        btn_bar = ttk.Frame(self)
        btn_bar.pack(fill=tk.X, padx=12, pady=(4, 10))
        ttk.Button(btn_bar, text="添加源", command=self._add).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_bar, text="保存修改", command=self._update).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_bar, text="删除选中", command=self._delete).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_bar, text="恢复默认配置", command=self._reset).pack(side=tk.RIGHT, padx=4)

    def _refresh_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for cat, items in self.manager.sources.items():
            for idx, src in enumerate(items):
                self.tree.insert(
                    "", tk.END, iid=f"{cat}||{idx}",
                    values=(cat, src["name"], src.get("status", "有效"), src["url"])
                )

    def _on_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        cat, name, status, url = self.tree.item(sel[0], "values")
        self.cat_var.set(cat)
        self.name_var.set(name)
        self.status_var.set(status)
        self.url_var.set(url)

    def _validate(self):
        name = self.name_var.get().strip()
        status = self.status_var.get().strip() or "有效"
        url = self.url_var.get().strip()
        if not name or not url:
            messagebox.showwarning("提示", "站点名称和搜索网址不能为空！", parent=self)
            return None
        if "{title}" not in url and "{imdb}" not in url:
            messagebox.showwarning("提示", "网址模板必须包含 {title} 或 {imdb} 占位符！", parent=self)
            return None
        if not url.startswith(("http://", "https://")):
            messagebox.showwarning("提示", "网址必须以 http:// 或 https:// 开头！", parent=self)
            return None
        return self.cat_var.get(), name, status, url

    def _add(self):
        res = self._validate()
        if not res:
            return
        cat, name, status, url = res
        self.manager.sources.setdefault(cat, []).append({"name": name, "status": status, "url": url})
        self._commit()

    def _update(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在上方列表中选择一行再修改。", parent=self)
            return
        res = self._validate()
        if not res:
            return
        old_cat, old_idx = sel[0].split("||")
        new_cat, name, status, url = res
        del self.manager.sources[old_cat][int(old_idx)]
        self.manager.sources.setdefault(new_cat, []).append({"name": name, "status": status, "url": url})
        self._commit()

    def _delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        cat, idx = sel[0].split("||")
        del self.manager.sources[cat][int(idx)]
        self._commit()

    def _reset(self):
        if messagebox.askyesno("确认", "确定恢复为初始默认配置吗？", parent=self):
            self.manager.save_sources(json.loads(json.dumps(DEFAULT_SOURCES)))
            self._commit()

    def _commit(self):
        self.manager.save_sources()
        self._refresh_tree()
        if self.on_save_callback:
            self.on_save_callback()
