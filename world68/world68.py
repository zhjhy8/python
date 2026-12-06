import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
from crawler_core import World68Scraper, DEFAULT_OUTPUT_PATH
from table_view import RealtimeTable

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("World68 世界各国网址大全爬虫（双组合框 + 搜索过滤版）")
        self.root.geometry("940x680")
        self.scraper = World68Scraper(self.log)
        self.countries = []
        self.last_saved_path = DEFAULT_OUTPUT_PATH
        self._init_ui()
        threading.Thread(target=self._load_countries, daemon=True).start()

    def _init_ui(self):
        r1 = ttk.Frame(self.root, padding=(15, 12, 15, 6))
        r1.pack(fill=tk.X)
        ttk.Label(r1, text="选择洲：").pack(side=tk.LEFT, padx=(0, 4))
        self.continent_cb = ttk.Combobox(r1, state="readonly", width=11)
        self.continent_cb.set("加载中...")
        self.continent_cb.pack(side=tk.LEFT, padx=(0, 10))
        self.continent_cb.bind("<<ComboboxSelected>>", self._on_continent_changed)

        ttk.Label(r1, text="选择国家：").pack(side=tk.LEFT, padx=(0, 4))
        self.country_cb = ttk.Combobox(r1, state="readonly", width=18)
        self.country_cb.set("请先等待加载...")
        self.country_cb.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(r1, text="线程：").pack(side=tk.LEFT, padx=(0, 4))
        self.thread_var = tk.StringVar(value="5")
        self.thread_cb = ttk.Combobox(r1, textvariable=self.thread_var, state="readonly", width=4, values=["1", "3", "5", "8", "10"])
        self.thread_cb.pack(side=tk.LEFT, padx=(0, 12))

        self.btn_start = ttk.Button(r1, text="开始抓取", command=self._start, state=tk.DISABLED)
        self.btn_start.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_stop = ttk.Button(r1, text="停止", command=self._stop, state=tk.DISABLED, width=6)
        self.btn_stop.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_clear = ttk.Button(r1, text="清空列表", width=9)
        self.btn_clear.pack(side=tk.LEFT)

        r2 = ttk.Frame(self.root, padding=(15, 5, 15, 5))
        r2.pack(fill=tk.X)
        ttk.Label(r2, text="保存位置：").pack(side=tk.LEFT, padx=(0, 6))
        self.path_var = tk.StringVar(value=DEFAULT_OUTPUT_PATH)
        ttk.Entry(r2, textvariable=self.path_var).pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)

        self.skip_empty_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(r2, text="剔除空网址", variable=self.skip_empty_var).pack(side=tk.LEFT, padx=(0, 8))

        self.btn_browse = ttk.Button(r2, text="浏览...", command=self._browse, width=8)
        self.btn_browse.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_export = ttk.Button(r2, text="导出保存", command=self._export, width=9)
        self.btn_export.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_open = ttk.Button(r2, text="打开文件", command=self._open_file, width=9)
        self.btn_open.pack(side=tk.LEFT)

        pf = ttk.Frame(self.root, padding=(15, 5, 15, 8))
        pf.pack(fill=tk.X)
        self.progress = ttk.Progressbar(pf, mode="determinate", maximum=100)
        self.progress.pack(fill=tk.X, side=tk.LEFT, expand=True, padx=(0, 10))
        self.prog_lbl = ttk.Label(pf, text="0.0% (0/0)", width=24, anchor="e")
        self.prog_lbl.pack(side=tk.RIGHT)

        self.table = RealtimeTable(self.root)
        self.table.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 8))
        self.btn_clear.config(command=self.table.clear)

        lf = ttk.LabelFrame(self.root, text="运行日志", padding=6)
        lf.pack(fill=tk.X, padx=15, pady=(0, 12))
        self.txt = scrolledtext.ScrolledText(lf, wrap=tk.WORD, height=5, state=tk.DISABLED)
        self.txt.pack(fill=tk.X)

    def _on_continent_changed(self, event=None):
        sel_cont = self.continent_cb.get()
        items = (["全部国家（全站）"] + [c["国家"] for c in self.countries]) if sel_cont == "全部大洲" else (
            [f"全部（{sel_cont}）"] + [c["国家"] for c in self.countries if c["洲"] == sel_cont]
        )
        self.country_cb["values"] = items
        self.country_cb.current(1 if len(items) > 1 else 0)

    def _browse(self):
        cur = self.path_var.get().strip() or DEFAULT_OUTPUT_PATH
        init_dir = os.path.dirname(cur) if os.path.exists(os.path.dirname(cur)) else os.path.expanduser("~\\Desktop")
        chosen_dir = filedialog.askdirectory(title="请选择保存 Excel 的文件夹", initialdir=init_dir, mustexist=False)
        if chosen_dir:
            full_path = os.path.normpath(os.path.join(chosen_dir, os.path.basename(cur) or "list.xlsx"))
            self.path_var.set(full_path)
            self.last_saved_path = full_path

    def _export(self):
        records = self.table.get_all_rows()
        if not records:
            messagebox.showwarning("提示", "当前列表为空！")
            return
        removed = 0
        if self.skip_empty_var.get():
            valid = [r for r in records if str(r.get("网址", "")).strip().startswith("http")]
            removed = len(records) - len(valid)
            records = valid
            if not records:
                messagebox.showwarning("提示", "剔除空网址后没有剩余有效数据！")
                return
        out_path = self.path_var.get().strip()
        try:
            count = self.scraper.export_to_excel(records, out_path)
            self.last_saved_path = out_path
            tip = f"（已剔除 {removed} 条空网址）" if removed > 0 else ""
            self.log(f"导出成功！共 {count} 条{tip} -> {out_path}")
            messagebox.showinfo("导出成功", f"已导出 {count} 条记录{tip}至：\n{out_path}")
        except Exception as e:
            messagebox.showerror("保存失败", f"导出出错（请确认文件未被打开）：\n{e}")

    def _open_file(self):
        target = self.last_saved_path if os.path.exists(self.last_saved_path) else self.path_var.get().strip()
        os.startfile(target) if os.path.exists(target) else messagebox.showinfo("提示", f"文件尚未导出：{target}")

    def update_progress(self, cur, total, prefix=""):
        def _set():
            pct = min(100.0, (cur / total) * 100) if total > 0 else 0
            self.progress["value"] = pct
            self.prog_lbl.config(text=f"{prefix}{pct:.1f}% ({cur}/{total})" if total > 0 else "准备中...")
        self.root.after(0, _set)

    def log(self, msg):
        def _write():
            self.txt.config(state=tk.NORMAL)
            self.txt.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {msg}\n")
            self.txt.see(tk.END)
            self.txt.config(state=tk.DISABLED)
        self.root.after(0, _write)

    def _load_countries(self):
        self.log("正在获取各大洲与国家列表...")
        self.countries = self.scraper.fetch_countries()
        if self.countries:
            continents = ["全部大洲"] + list(dict.fromkeys(c["洲"] for c in self.countries))
            def _ready():
                self.continent_cb["values"] = continents
                self.continent_cb.current(1 if len(continents) > 1 else 0)
                self._on_continent_changed()
                self.btn_start.config(state=tk.NORMAL)
            self.root.after(0, _ready)
            self.log(f"加载成功，共 {len(continents) - 1} 个大洲、{len(self.countries)} 个国家。")
        else:
            self.log("加载失败，请检查网络。")

    def _start(self):
        sel_cont, sel_country = self.continent_cb.get(), self.country_cb.get()
        pool_c = self.countries if sel_cont == "全部大洲" else [c for c in self.countries if c["洲"] == sel_cont]
        targets = pool_c if sel_country.startswith("全部") else [c for c in pool_c if c["国家"] == sel_country]
        self.scraper.stop_flag = False
        for w in (self.btn_start, self.continent_cb, self.country_cb, self.thread_cb, self.btn_browse, self.btn_clear, self.btn_export):
            w.config(state=tk.DISABLED)
        self.btn_stop.config(state=tk.NORMAL)
        threading.Thread(target=self._worker, args=(targets, int(self.thread_var.get())), daemon=True).start()

    def _stop(self):
        self.scraper.stop_flag = True
        self.btn_stop.config(state=tk.DISABLED)
        self.log("正在停止...")

    def _worker(self, targets, workers):
        total_fetched, is_all = 0, len(targets) > 1
        for idx, c in enumerate(targets, 1):
            if self.scraper.stop_flag:
                break
            self.log(f"[{idx}/{len(targets)}] 并行扫描【{c['洲']} - {c['国家']}】分类...")
            cats = self.scraper.fetch_categories(c["url"])
            if not cats or self.scraper.stop_flag:
                continue
            prefix = f"第{idx}/{len(targets)}国 " if is_all else ""
            tasks = self.scraper.scan_all_categories_concurrent(cats, workers, lambda d, t: self.update_progress(d, t, f"{prefix}扫描 "))
            if self.scraper.stop_flag:
                break
            self.log(f"【{c['国家']}】共 {len(tasks)} 个网站，开始并发提取网址...")
            done = 0
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(self.scraper.fetch_real_url, t[2]): t for t in tasks}
                for fut in as_completed(futs):
                    if self.scraper.stop_flag:
                        pool.shutdown(wait=False, cancel_futures=True)
                        break
                    cat_name, site_name, _ = futs[fut]
                    real_url = fut.result() if not fut.exception() else ""
                    done += 1
                    total_fetched += 1
                    self.update_progress(done, len(tasks), prefix)
                    self.root.after(0, self.table.add_row, c["洲"], c["国家"], cat_name, site_name, real_url)

        def _finish():
            for w in (self.btn_start, self.btn_browse, self.btn_clear, self.btn_export):
                w.config(state=tk.NORMAL)
            for cb in (self.continent_cb, self.country_cb, self.thread_cb):
                cb.config(state="readonly")
            self.btn_stop.config(state=tk.DISABLED)

        self.root.after(0, _finish)
        self.log("已停止，如需保存请点击“导出保存”。" if self.scraper.stop_flag else "抓取完成！请点击“导出保存”写入 Excel。")
        if not self.scraper.stop_flag:
            self.root.after(0, lambda: messagebox.showinfo("完成", f"共抓取 {total_fetched} 条数据，请点击“导出保存”写入 Excel。"))

root = tk.Tk()
App(root)
root.mainloop()
