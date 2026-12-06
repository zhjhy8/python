import os
import re
import time
import random
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from bs4 import BeautifulSoup
import pandas as pd

BASE_URL = "https://world68.com"
COUNTRY_INDEX_URL = "https://world68.com"
DEFAULT_OUTPUT_PATH = r"F:\list.xlsx"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": BASE_URL
}

class World68Scraper:
    def __init__(self, log_func=print):
        self.log = log_func
        self.stop_flag = False

    def get_soup(self, url, retries=3):
        for attempt in range(retries):
            if self.stop_flag:
                return None
            try:
                resp = requests.get(url, headers=HEADERS, timeout=15)
                if resp.status_code == 200:
                    resp.encoding = resp.apparent_encoding or "gbk"
                    return BeautifulSoup(resp.text, "html.parser")
            except Exception as e:
                if attempt == retries - 1:
                    self.log(f"[请求失败] {url} -> {e}")
                time.sleep(0.8)
        return None

    def fetch_countries(self):
        soup = self.get_soup(COUNTRY_INDEX_URL) or self.get_soup(BASE_URL)
        if not soup:
            return []
        raw_list = []
        for node in soup.find_all(string=re.compile(r"^(亚洲|欧洲|北美洲|南美洲|美洲|大洋洲|非洲)[：:]?\s*$")):
            continent = re.sub(r"[：:\s]", "", node)
            box = node.parent
            while box and len(box.find_all("a")) < 3:
                box = box.parent
            if not box:
                continue
            for a in box.find_all("a", href=True):
                name = a.get_text(strip=True)
                href = a["href"].strip()
                if not name or name in ("购物", "首页", "国家分类", "全球名站", "购物名站", "海淘网站", "更多国家"):
                    continue
                if "shop" in href.lower() or "gouwu" in href.lower():
                    continue
                raw_list.append({"洲": continent, "国家": name, "url": urljoin(BASE_URL, href)})

        seen, result = set(), []
        for item in raw_list:
            key = (item["洲"], item["国家"])
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    def fetch_categories(self, country_url):
        soup = self.get_soup(country_url)
        if not soup:
            return []
        cats, seen = [], set()
        for a in soup.find_all("a", href=True):
            href, name = a["href"].strip(), a.get_text(strip=True)
            if "list.asp" in href and "sid=" in href and name and name not in ("更多...", "更多"):
                full_url = urljoin(BASE_URL, href)
                if full_url not in seen:
                    seen.add(full_url)
                    cats.append({"网站分类": name, "url": full_url})
        return cats

    def fetch_sites(self, category_url):
        sites = []
        soup1 = self.get_soup(category_url)
        if not soup1:
            return []
        sites.extend([
            (a.get_text(strip=True), urljoin(category_url, a["href"].strip()))
            for a in soup1.find_all("a", href=True)
            if "show.asp?id=" in a["href"] and a.get_text(strip=True)
        ])
        page_urls = []
        seen_pages = {category_url}
        for a in soup1.find_all("a", href=True):
            href = a["href"].strip()
            txt = a.get_text(strip=True)
            if "list.asp" in href and ("page=" in href.lower() or txt.isdigit()):
                full_p = urljoin(category_url, href)
                if full_p not in seen_pages:
                    seen_pages.add(full_p)
                    page_urls.append(full_p)
        if not page_urls:
            m = re.search(r"页次：\s*\d+\s*/\s*(\d+)", soup1.get_text(" ", strip=True))
            if m:
                total_pages = int(m.group(1))
                sep = "&" if "?" in category_url else "?"
                for p in range(2, total_pages + 1):
                    page_urls.append(f"{category_url}{sep}page={p}")
        for p_url in page_urls:
            if self.stop_flag:
                break
            time.sleep(random.uniform(0.1, 0.25))
            p_soup = self.get_soup(p_url)
            if p_soup:
                sites.extend([
                    (a.get_text(strip=True), urljoin(p_url, a["href"].strip()))
                    for a in p_soup.find_all("a", href=True)
                    if "show.asp?id=" in a["href"] and a.get_text(strip=True)
                ])
        return list(dict.fromkeys(sites))

    def scan_all_categories_concurrent(self, cats, workers, progress_cb=None):
        results = {}
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(self.fetch_sites, cat["url"]): i for i, cat in enumerate(cats)}
            for fut in as_completed(futs):
                if self.stop_flag:
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
                i = futs[fut]
                try:
                    sites = fut.result()
                except Exception:
                    sites = []
                results[i] = sites
                done += 1
                self.log(f"  {cats[i]['网站分类']}：{len(sites)} 个")
                if progress_cb:
                    progress_cb(done, len(cats))
        tasks = []
        for i in sorted(results.keys()):
            cat_name = cats[i]["网站分类"]
            tasks.extend((cat_name, name, url) for name, url in results[i])
        return tasks

    def fetch_real_url(self, show_url):
        if self.stop_flag:
            return ""
        time.sleep(random.uniform(0.05, 0.15))
        soup = self.get_soup(show_url)
        if not soup:
            return ""
        label = soup.find(string=re.compile(r"网站地址"))
        if label and label.parent:
            for box in (label.parent, label.parent.parent):
                if not box:
                    continue
                for a in box.find_all("a", href=True):
                    href = a["href"].strip()
                    if href.startswith("http") and "world68.com" not in href:
                        return href
                m = re.search(r"https?://[^\s<>\"']+", box.get_text(" ", strip=True))
                if m and "world68.com" not in m.group(0):
                    return m.group(0)
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith("http") and "world68.com" not in href:
                return href
        return ""

    @staticmethod
    def export_to_excel(records, out_path):
        folder = os.path.dirname(out_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        df = pd.DataFrame(records, columns=["洲", "国家", "网站分类", "网站名称", "网址"])
        df.to_excel(out_path, index=False, engine="openpyxl")
        return len(df)
