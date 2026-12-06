import os
from tkinter import messagebox
import pandas as pd

def save_records_to_excel(record_order, all_records, save_path, skip_empty_url):
    if not record_order:
        messagebox.showwarning("提示", "当前没有可导出的数据！")
        return
    if not save_path:
        messagebox.showwarning("提示", "请先选择 Excel 保存路径！")
        return

    export_rows = []
    for uid in record_order:
        item = all_records.get(uid)
        if not item:
            continue
        if skip_empty_url and not item["url"].strip():
            continue
        export_rows.append({
            "剧集名称": item["title"],
            "共几集": item["episodes"],
            "第一集播放链接": item["url"],
            "评分": item["rating"],
        })

    if not export_rows:
        messagebox.showinfo("提示", "过滤空网址行后，没有剩余数据可导出。")
        return

    try:
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        pd.DataFrame(export_rows).to_excel(save_path, index=False, engine="openpyxl")
        messagebox.showinfo("导出成功", f"成功导出 {len(export_rows)} 条数据至：\n{save_path}")
    except PermissionError:
        messagebox.showerror("权限错误", "写入失败！请关闭已打开的 Excel 文件后重试。")
    except Exception as e:
        messagebox.showerror("导出失败", f"导出发生异常：\n{e}")
