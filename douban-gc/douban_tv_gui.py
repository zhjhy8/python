import os
import webbrowser
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import filedialog, messagebox

from crawler_core import fetch_tv_list, parse_single_tv
from excel_exporter import save_records_to_excel
from ui_layout import build_main_ui

class DoubanTVCrawlerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("豆瓣最近热门国产剧集采集器 (多线程分页版)")
        self.root.geometry("1100x700")
        self.all_records, self.record_order, self.uid_counter = {}, [], 0
        self.seen_ids = set()
        self.next_page = 0
        self.is_running = False
        self.stop_event, self.lock = threading.Event(), threading.Lock()
        self.default_save_path = os.path.join(os.path.expanduser("~"), "Desktop", "豆瓣热门国产剧集.xlsx")
        build_main_ui(self)

    def refresh_treeview(self):
        kw = self.search_var.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        for uid in self.record_order:
            item = self.all_records.get(uid)
            if item:
                vals = (item["title"], item["episodes"], item["url"], item["rating"])
                if not kw or any(kw in str(v).lower() for v in vals):
                    self.tree.insert("", tk.END, iid=str(uid), values=vals)
        self.count_var.set(f"当前显示: {len(self.tree.get_children())} 条 / 总计: {len(self.record_order)} 条")

    def open_selected_url(self):
        sel = self.tree.selection()
        if sel:
            rec = self.all_records.get(int(sel[0]))
            webbrowser.open(rec["url"]) if (rec and rec["url"]) else messagebox.showinfo("提示", "该剧集为待播剧或暂无有效的第一集播放链接。")

    def on_right_click(self, event):
        rid = self.tree.identify_row(event.y)
        if rid:
            if rid not in self.tree.selection():
                self.tree.selection_set(rid)
            self.menu.post(event.x_root, event.y_root)

    def delete_selected_rows(self):
        sel = self.tree.selection()
        if sel:
            with self.lock:
                for iid in sel:
                    uid = int(iid)
                    self.all_records.pop(uid, None)
                    if uid in self.record_order:
                        self.record_order.remove(uid)
            self.refresh_treeview()

    def clear_all_data(self):
        if self.is_running:
            return messagebox.showwarning("提示", "正在抓取中，请先停止再清空。")
        with self.lock:
            self.all_records.clear()
            self.record_order.clear()
            self.seen_ids.clear()
            self.uid_counter = 0
            self.next_page = 0
        self.progress["value"] = 0
        self.refresh_treeview()

    def browse_save_path(self):
        fp = filedialog.asksaveasfilename(title="选择 Excel 保存位置", initialdir=os.path.dirname(self.path_var.get()), initialfile=os.path.basename(self.path_var.get()), defaultextension=".xlsx", filetypes=[("Excel 文件", "*.xlsx")])
        if fp:
            self.path_var.set(fp)

    def start_crawling(self, load_more=False):
        if self.is_running:
            return
        if not load_more:
            self.clear_all_data()
        self.is_running = True
        self.stop_event.clear()
        self.start_btn.config(state=tk.DISABLED)
        self.more_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.progress["value"] = 0
        num_pages = self.pages_var.get()
        threading.Thread(target=self.crawl_workflow, args=(self.next_page, num_pages, self.threads_var.get(), self.cookie_var.get().strip()), daemon=True).start()

    def stop_crawling(self):
        if self.is_running:
            self.stop_event.set()
            self.status_var.set("正在停止...")
            self.stop_btn.config(state=tk.DISABLED)

    def crawl_workflow(self, start_page, num_pages, workers, cookie):
        try:
            subjects = fetch_tv_list(start_page, num_pages, self.stop_event, lambda m: self.root.after(0, self.status_var.set, m), cookie)
            new_items = [it for it in subjects if it["id"] not in self.seen_ids]
            total = len(new_items)
            if total == 0:
                self.root.after(0, lambda: messagebox.showinfo("提示", "没有更多新剧集可加载了。"))
                return
            self.next_page = start_page + num_pages
            self.root.after(0, lambda: self.progress.configure(maximum=total, value=0))
            done = 0
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(parse_single_tv, it, self.stop_event, cookie): it for it in new_items}
                for fut in as_completed(futs):
                    if self.stop_event.is_set():
                        ex.shutdown(wait=False, cancel_futures=True)
                        break
                    it = futs[fut]
                    res = fut.result()
                    done += 1
                    if res:
                        with self.lock:
                            self.seen_ids.add(it["id"])
                            self.uid_counter += 1
                            uid = self.uid_counter
                            self.all_records[uid] = res
                            self.record_order.append(uid)
                        self.root.after(0, self.append_row, uid, res)
                    self.root.after(0, self.update_progress, done, total)
        finally:
            self.is_running = False
            msg = "已手动停止" if self.stop_event.is_set() else f"完成！已加载至第 {self.next_page} 页，共 {len(self.record_order)} 条"
            self.root.after(0, lambda: [self.status_var.set(msg), self.start_btn.config(state=tk.NORMAL), self.more_btn.config(state=tk.NORMAL), self.stop_btn.config(state=tk.DISABLED)])

    def append_row(self, uid, item):
        kw = self.search_var.get().strip().lower()
        vals = (item["title"], item["episodes"], item["url"], item["rating"])
        if not kw or any(kw in str(v).lower() for v in vals):
            self.tree.insert("", tk.END, iid=str(uid), values=vals)
            self.tree.yview_moveto(1.0)
        self.count_var.set(f"当前显示: {len(self.tree.get_children())} 条 / 总计: {len(self.record_order)} 条")

    def update_progress(self, done, total):
        self.progress["value"] = done
        self.status_var.set(f"正在并发抓取详情: {done}/{total}")

    def on_export(self):
        with self.lock:
            order_copy, records_copy = list(self.record_order), dict(self.all_records)
        save_records_to_excel(order_copy, records_copy, self.path_var.get().strip(), self.filter_empty_var.get())

if __name__ == "__main__":
    root = tk.Tk()
    app = DoubanTVCrawlerApp(root)
    root.mainloop()
