import os
import re
import time
import random
import requests
from bs4 import BeautifulSoup
import pandas as pd

def crawl_douban_doulist():
    # 1. 基础配置与请求头（修正为正确的豆列网址）
    base_url = "pip install requests beautifulsoup4 openpyxl/doulist/3936288/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": "https://www.douban.com/"
    }

    movies_data = []

    # 2. 遍历 10 页数据（每页 25 条，start 从 0 到 225）
    for page in range(10):
        start_num = page * 25
        params = {
            "start": start_num,
            "sort": "time",
            "playable": "0",
            "sub_type": ""
        }

        print(f"正在抓取第 {page + 1} 页 (start={start_num})...")

        try:
            response = requests.get(base_url, headers=headers, params=params, timeout=10)
            response.encoding = "utf-8"

            if response.status_code != 200:
                print(f"第 {page + 1} 页请求失败，状态码：{response.status_code}（可能触发了反爬或需要登录）")
                break

            soup = BeautifulSoup(response.text, "html.parser")
            items = soup.find_all("div", class_="doulist-item")

            if not items:
                print(f"第 {page + 1} 页未解析到电影条目，可能页面结构变化或触发验证码。")
                break

            # 3. 提取每部电影的名称、年份和评分
            for item in items:
                # 提取电影名称并去掉外文名
                title_div = item.find("div", class_="title")
                if title_div:
                    raw_title = title_div.get_text(strip=True)
                    # 只保留中文片名，去掉空格后的英文/外文名
                    title = raw_title.split()[0] if raw_title.split() else "未知名称"
                else:
                    title = "未知名称"

                # 提取评分
                rating_span = item.find("span", class_="rating_nums")
                rating = rating_span.get_text(strip=True) if rating_span else "暂无评分"

                # 提取年份
                abstract_div = item.find("div", class_="abstract")
                year = "未知年份"
                if abstract_div:
                    abstract_text = abstract_div.get_text()
                    year_match = re.search(r"年份:\s*(\d{4})", abstract_text)
                    if year_match:
                        year = year_match.group(1)
                    else:
                        fallback_match = re.search(r"(19\d{2}|20\d{2})", abstract_text)
                        if fallback_match:
                            year = fallback_match.group(1)

                movies_data.append({
                    "电影名称": title,
                    "年份": year,
                    "评分": rating
                })

            # 随机休眠 2~4 秒
            time.sleep(random.uniform(2, 4))

        except Exception as e:
            print(f"抓取第 {page + 1} 页时发生异常: {e}")
            break

    # 4. 保存到 F 盘指定 Excel 路径（自带占用保护）
    if movies_data:
        output_path = r"F:\pdf\crawler\movies.xlsx"
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        df = pd.DataFrame(movies_data, columns=["电影名称", "年份", "评分"])

        try:
            df.to_excel(output_path, index=False, engine="openpyxl")
            print(f"\n抓取完成！共获取 {len(movies_data)} 条数据，已保存至：{output_path}")
        except PermissionError:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            backup_path = rf"F:\pdf\crawler\movies_{timestamp}.xlsx"
            df.to_excel(backup_path, index=False, engine="openpyxl")
            print(f"\n原文件正被占用，已自动保存至新文件：{backup_path}")
    else:
        print("\n未获取到任何电影数据，未生成 Excel 文件。")

if __name__ == "__main__":
    crawl_douban_doulist()
