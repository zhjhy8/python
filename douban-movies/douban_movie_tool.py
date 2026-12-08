import csv
import io
import re
import urllib.parse
import webbrowser
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
from bs4 import BeautifulSoup
from source_manager import SourceManager, SourceConfigDialog

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

DOUBAN_HOST = "https://" + ".".join(["movie", "douban", "com"])

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": DOUBAN_HOST + "/",
}

GENRE_MAP = {
    "剧情": "11", "喜剧": "24", "动作": "5", "爱情": "13",
    "科幻": "17", "动画": "25", "悬疑": "10", "惊悚": "19",
    "恐怖": "20", "纪录片": "1", "犯罪": "3", "历史": "4", "战争": "22",
}


class DoubanMovieTool:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("豆瓣电影信息与多源检索工具")
        self.root.geometry("1180x760")
        self.root.minsize(1050, 680)
        self.executor = ThreadPoolExecutor(max_workers=6)
        self.movies_cache = dict()
        self.poster_photo = None
        self.current_movie_id = None
        self.source_mgr = SourceManager()

        self._setup_styles()
        self._build_ui()
        self._refresh_bottom_links()

    def _setup_styles(self):
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Treeview", rowheight=25, font=("Microsoft YaHei", 9))
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 9, "bold"))

    def _build_ui(self):
        top_frame = ttk.LabelFrame(self.root, text="搜索电影", padding=(10, 8))
        top_frame.pack(fill=tk.X, padx=10, pady=(8, 4))

        row1 = ttk.Frame(top_frame)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="电影类型:").pack(side=tk.LEFT, padx=(0, 4))
        self.genre_var = tk.StringVar(value="剧情")
        ttk.Combobox(
            row1, textvariable=self.genre_var,
            values=list(GENRE_MAP.keys()), width=10, state="readonly"
        ).pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(row1, text="获取数量:").pack(side=tk.LEFT, padx=(0, 4))
        self.limit_var = tk.StringVar(value="50")
        ttk.Entry(row1, textvariable=self.limit_var, width=8).pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(row1, text="影片评分 >").pack(side=tk.LEFT, padx=(0, 4))
        self.min_score_var = tk.StringVar(value="8.5")
        ttk.Entry(row1, textvariable=self.min_score_var, width=8).pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(row1, text="评价人数 >").pack(side=tk.LEFT, padx=(0, 4))
        self.min_votes_var = tk.StringVar(value="100000")
        ttk.Entry(row1, textvariable=self.min_votes_var, width=10).pack(side=tk.LEFT, padx=(0, 20))

        ttk.Button(row1, text="从排行榜搜索", command=self.search_by_rank).pack(side=tk.LEFT, padx=5)
        ttk.Button(row1, text="豆瓣 TOP250 (前50)", command=self.search_top250).pack(side=tk.LEFT, padx=5)

        row2 = ttk.Frame(top_frame)
        row2.pack(fill=tk.X, pady=(6, 2))
        ttk.Label(row2, text="影片名称:").pack(side=tk.LEFT, padx=(0, 4))
        self.keyword_var = tk.StringVar(value="我不是药神")
        kw_entry = ttk.Entry(row2, textvariable=self.keyword_var, width=28)
        kw_entry.pack(side=tk.LEFT, padx=(0, 12))
        kw_entry.bind("<Return>", lambda e: self.search_by_keyword())
        ttk.Button(row2, text="从关键字搜索", command=self.search_by_keyword).pack(side=tk.LEFT, padx=4)
        ttk.Button(row2, text="导出 CSV / Excel", command=self.export_results).pack(side=tk.LEFT, padx=4)
        ttk.Button(row2, text="搜索源配置", command=self.open_source_config).pack(side=tk.LEFT, padx=4)

        self.status_var = tk.StringVar(value="就绪：请选择排行榜条件或输入关键词（单击查看详情，双击打开链接）")
        ttk.Label(row2, textvariable=self.status_var, foreground="#0066CC").pack(side=tk.RIGHT, padx=10)

        mid_frame = ttk.Frame(self.root)
        mid_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)
        left_panel = ttk.Frame(mid_frame)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.movie_tree = ttk.Treeview(
            left_panel, columns=("title", "score", "rank", "votes"), show="headings", selectmode="browse"
        )
        self.movie_tree.heading("title", text="影片名字")
        self.movie_tree.heading("score", text="影片评分")
        self.movie_tree.heading("rank", text="同类排名 / 年份")
        self.movie_tree.heading("votes", text="评价人数 / 副标题")
        self.movie_tree.column("title", width=220, anchor=tk.W)
        self.movie_tree.column("score", width=80, anchor=tk.CENTER)
        self.movie_tree.column("rank", width=110, anchor=tk.CENTER)
        self.movie_tree.column("votes", width=160, anchor=tk.CENTER)

        movie_scroll = ttk.Scrollbar(left_panel, orient=tk.VERTICAL, command=self.movie_tree.yview)
        self.movie_tree.configure(yscrollcommand=movie_scroll.set)
        self.movie_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        movie_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.movie_tree.bind("<<TreeviewSelect>>", self.on_movie_select)
        self.movie_tree.bind("<Double-1>", self.on_movie_double_click)

        right_panel = ttk.LabelFrame(mid_frame, text="影片详情", width=430, padding=8)
        right_panel.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        right_panel.pack_propagate(False)

        detail_top = ttk.Frame(right_panel)
        detail_top.pack(fill=tk.X)
        self.poster_label = ttk.Label(detail_top, text="暂无海报", width=18, anchor=tk.CENTER, relief=tk.GROOVE)
        self.poster_label.pack(side=tk.LEFT, padx=(0, 10), ipady=55)

        meta_frame = ttk.Frame(detail_top)
        meta_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.detail_title_var = tk.StringVar(value="未选择影片")
        ttk.Label(
            meta_frame, textvariable=self.detail_title_var,
            font=("Microsoft YaHei", 12, "bold"), foreground="#B22222", wraplength=240
        ).pack(anchor=tk.W, pady=(0, 4))

        self.detail_score_var = tk.StringVar(value="豆瓣评分: -")
        ttk.Label(
            meta_frame, textvariable=self.detail_score_var,
            foreground="#1E90FF", font=("Microsoft YaHei", 10, "bold")
        ).pack(anchor=tk.W, pady=2)

        self.detail_date_var = tk.StringVar(value="上映日期: -")
        ttk.Label(meta_frame, textvariable=self.detail_date_var, foreground="#2E8B57").pack(anchor=tk.W, pady=2)

        self.detail_genre_var = tk.StringVar(value="类型: -")
        ttk.Label(meta_frame, textvariable=self.detail_genre_var, wraplength=240).pack(anchor=tk.W, pady=2)

        self.detail_imdb_var = tk.StringVar(value="IMDb 编号: -")
        ttk.Label(
            meta_frame, textvariable=self.detail_imdb_var,
            foreground="#D2691E", font=("Microsoft YaHei", 9, "bold")
        ).pack(anchor=tk.W, pady=4)

        ttk.Label(right_panel, text="演职员与简介:", font=("Microsoft YaHei", 9, "bold")).pack(anchor=tk.W, pady=(8, 2))
        self.detail_text = tk.Text(
            right_panel, height=10, wrap=tk.WORD, font=("Microsoft YaHei", 9), bg="#F9F9F9", relief=tk.FLAT
        )
        self.detail_text.pack(fill=tk.BOTH, expand=True)
        self.detail_text.config(state=tk.DISABLED)

        bot_frame = ttk.Frame(self.root)
        bot_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=(4, 10))
        self.online_tree = self._create_link_panel(bot_frame, "在线观看（豆瓣官方 + 自定义源）", ("来源名称", "状态/方式", "播放地址"))
        self.search_tree = self._create_link_panel(bot_frame, "云盘搜索（自定义网盘源）", ("来源名称", "是否有效", "搜索地址"))
        self.info_tree = self._create_link_panel(bot_frame, "影视下载 / 资料扩展", ("来源名称", "类型/状态", "直达地址"))

    def _create_link_panel(self, parent, title, headers):
        lf = ttk.LabelFrame(parent, text=title, padding=4)
        lf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=3)
        tree = ttk.Treeview(lf, columns=("c1", "c2", "c3"), show="headings", height=7)
        for idx, h in enumerate(headers, start=1):
            tree.heading(f"c{idx}", text=h)
        tree.column("c1", width=95, anchor=tk.W)
        tree.column("c2", width=75, anchor=tk.CENTER)
        tree.column("c3", width=180, anchor=tk.W)
        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.bind("<Double-1>", self.on_link_double_click)
        return tree
    def open_source_config(self):
        SourceConfigDialog(self.root, self.source_mgr, on_save_callback=self._refresh_bottom_links)

    def _refresh_bottom_links(self):
        movie = self.movies_cache.get(self.current_movie_id) if self.current_movie_id else None
        title = movie["title"] if movie else ""
        imdb_id = movie.get("imdb", "") if movie else ""
        official_links = movie.get("official_play", list()) if movie else list()

        for item in self.online_tree.get_children():
            self.online_tree.delete(item)
        for p_name, p_type, p_url in official_links:
            self.online_tree.insert("", tk.END, values=(p_name, p_type, p_url))
        for src in self.source_mgr.sources.get("在线观看", list()):
            url = self.source_mgr.build_url(src["url"], title, imdb_id) if title else src["url"]
            self.online_tree.insert("", tk.END, values=(src["name"], src.get("status", "免费"), url))

        for item in self.search_tree.get_children():
            self.search_tree.delete(item)
        for src in self.source_mgr.sources.get("云盘搜索", list()):
            url = self.source_mgr.build_url(src["url"], title, imdb_id) if title else src["url"]
            self.search_tree.insert("", tk.END, values=(src["name"], src.get("status", "有效"), url))

        for item in self.info_tree.get_children():
            self.info_tree.delete(item)
        if movie:
            self.info_tree.insert("", tk.END, values=("豆瓣电影主页", "官方", movie["url"]))
        for src in self.source_mgr.sources.get("影视下载", list()):
            if "{imdb}" in src["url"] and title and not imdb_id:
                continue
            url = self.source_mgr.build_url(src["url"], title, imdb_id) if title else src["url"]
            self.info_tree.insert("", tk.END, values=(src["name"], src.get("status", "有效"), url))

    def _clear_movie_list(self):
        for item in self.movie_tree.get_children():
            self.movie_tree.delete(item)
        self.movies_cache.clear()
        self.current_movie_id = None

    def _populate_movie_list(self, movies):
        self._clear_movie_list()
        for m in movies:
            mid = m["id"]
            self.movies_cache[mid] = m
            self.movie_tree.insert("", tk.END, iid=mid, values=(m["title"], m["score"], m["rank"], m["votes"]))
        self.status_var.set(f"检索完成：共加载 {len(movies)} 部影片")
        if movies:
            first_id = movies[0]["id"]
            self.movie_tree.selection_set(first_id)
            self.movie_tree.focus(first_id)

    def search_by_rank(self):
        genre_name = self.genre_var.get()
        type_id = GENRE_MAP.get(genre_name, "11")
        try:
            limit = max(1, min(200, int(self.limit_var.get().strip())))
            min_score = float(self.min_score_var.get().strip())
            min_votes = int(self.min_votes_var.get().strip())
        except ValueError:
            messagebox.showwarning("参数错误", "请确保获取数量、评分和评价人数均为有效数字！")
            return
        self.status_var.set(f"正在抓取【{genre_name}】排行榜数据...")
        self.executor.submit(self._fetch_rank_worker, type_id, limit, min_score, min_votes)

    def _fetch_rank_worker(self, type_id, limit, min_score, min_votes):
        results = list()
        start = 0
        page_size = 20
        try:
            while len(results) < limit and start < 400:
                api_url = (
                    f"{DOUBAN_HOST}/j/chart/top_list?"
                    f"type={type_id}&interval_id=100%3A90&action=&start={start}&limit={page_size}"
                )
                resp = requests.get(api_url, headers=HEADERS, timeout=10)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}")
                data = resp.json()
                if not data:
                    break
                for item in data:
                    score = float(item.get("score") or 0)
                    votes = int(item.get("vote_count") or 0)
                    if score >= min_score and votes >= min_votes:
                        results.append({
                            "id": str(item.get("id")),
                            "title": item.get("title", ""),
                            "score": str(score),
                            "rank": str(item.get("rank", "-")),
                            "votes": str(votes),
                            "date": item.get("release_date", "-"),
                            "genres": " / ".join(item.get("types", list())),
                            "cover": item.get("cover_url", ""),
                            "url": item.get("url") or f"{DOUBAN_HOST}/subject/{item.get('id')}/",
                            "detail_loaded": False,
                        })
                        if len(results) >= limit:
                            break
                start += page_size
            self.root.after(0, lambda: self._populate_movie_list(results))
        except Exception as e:
            self.root.after(0, lambda err=str(e): self._on_fetch_error(err))

    def search_top250(self):
        self.status_var.set("正在抓取豆瓣 TOP250 前 50 名...")
        self.executor.submit(self._fetch_top250_worker)

    def _fetch_top250_worker(self):
        results = list()
        try:
            for start in (0, 25):
                url = f"{DOUBAN_HOST}/top250?start={start}"
                resp = requests.get(url, headers=HEADERS, timeout=10)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}")
                soup = BeautifulSoup(resp.text, "html.parser")
                for item in soup.select("ol.grid_view li"):
                    link_tag = item.select_one("div.hd a")
                    if not link_tag:
                        continue
                    href = link_tag.get("href", "")
                    m_id = re.search(r"/subject/(\d+)/", href)
                    if not m_id:
                        continue
                    title = link_tag.select_one("span.title").get_text(strip=True)
                    score_tag = item.select_one("span.rating_num")
                    score = score_tag.get_text(strip=True) if score_tag else "-"
                    rank_tag = item.select_one("div.pic em")
                    rank = f"TOP {rank_tag.get_text(strip=True)}" if rank_tag else "-"
                    votes_match = re.search(r"(\d+)人评价", item.get_text())
                    votes = votes_match.group(1) if votes_match else "-"
                    img_tag = item.select_one("div.pic img")
                    results.append({
                        "id": m_id.group(1),
                        "title": title,
                        "score": score,
                        "rank": rank,
                        "votes": votes,
                        "date": "-",
                        "genres": "-",
                        "cover": img_tag.get("src", "") if img_tag else "",
                        "url": href,
                        "detail_loaded": False,
                    })
            self.root.after(0, lambda: self._populate_movie_list(results))
        except Exception as e:
            self.root.after(0, lambda err=str(e): self._on_fetch_error(err))

    def search_by_keyword(self):
        kw = self.keyword_var.get().strip()
        if not kw:
            messagebox.showinfo("提示", "请输入要搜索的电影名称！")
            return
        self.status_var.set(f"正在搜索关键词：{kw} ...")
        self.executor.submit(self._fetch_keyword_worker, kw)

    def _fetch_keyword_worker(self, kw):
        results = list()
        try:
            url = f"{DOUBAN_HOST}/j/subject_suggest?q={urllib.parse.quote(kw)}"
            resp = requests.get(url, headers=HEADERS, timeout=10)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            data = resp.json()
            for item in data:
                if item.get("type") != "movie":
                    continue
                mid = str(item.get("id", ""))
                if not mid:
                    continue
                results.append({
                    "id": mid,
                    "title": item.get("title", ""),
                    "score": "-",
                    "rank": item.get("year", "-"),
                    "votes": item.get("sub_title", "-"),
                    "date": item.get("year", "-"),
                    "genres": "-",
                    "cover": item.get("img", ""),
                    "url": item.get("url") or f"{DOUBAN_HOST}/subject/{mid}/",
                    "detail_loaded": False,
                })
            self.root.after(0, lambda: self._populate_movie_list(results))
        except Exception as e:
            self.root.after(0, lambda err=str(e): self._on_fetch_error(err))


    def _on_fetch_error(self, err_msg):
        self.status_var.set(f"抓取失败：{err_msg}")
        messagebox.showerror("请求异常", f"获取豆瓣数据失败：\n{err_msg}")

    def on_movie_select(self, _event):
        sel = self.movie_tree.selection()
        if not sel:
            return
        mid = sel[0]
        self.current_movie_id = mid
        movie = self.movies_cache.get(mid)
        if not movie:
            return

        self.detail_title_var.set(movie["title"])
        self.detail_score_var.set(f"豆瓣评分: {movie['score']}")
        self.detail_date_var.set(f"上映日期: {movie.get('date', '-')}")
        self.detail_genre_var.set(f"类型: {movie.get('genres', '-')}")
        self.detail_imdb_var.set(f"IMDb 编号: {movie.get('imdb', '加载中...')}")
        self._refresh_bottom_links()

        if movie.get("detail_loaded"):
            self._render_detail_panel(movie)
        else:
            self._set_detail_text("正在加载影片详情与海报...")
            self.executor.submit(self._fetch_detail_worker, mid)

    def _fetch_detail_worker(self, mid):
        movie = self.movies_cache.get(mid)
        if not movie:
            return
        try:
            resp = requests.get(movie["url"], headers=HEADERS, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                score_tag = soup.select_one("strong.rating_num")
                if score_tag and score_tag.get_text(strip=True):
                    movie["score"] = score_tag.get_text(strip=True)

                info_div = soup.select_one("#info")
                info_text = info_div.get_text("\n", strip=True) if info_div else ""
                imdb_match = re.search(r"IMDb:\s*(tt\d+)", info_text)
                movie["imdb"] = imdb_match.group(1) if imdb_match else ""

                genres = [g.get_text(strip=True) for g in soup.select("#info span[property='v:genre']")]
                if genres:
                    movie["genres"] = " / ".join(genres)

                dates = [d.get_text(strip=True) for d in soup.select("#info span[property='v:initialReleaseDate']")]
                if dates:
                    movie["date"] = dates[0]

                summary_tag = soup.select_one("span[property='v:summary']")
                summary = summary_tag.get_text("\n", strip=True) if summary_tag else "暂无简介"
                movie["full_info"] = f"{info_text}\n\n【剧情简介】\n{summary}"

                official_play = list()
                for a in soup.select("ul.bs li a.playBtn"):
                    p_name = a.get_text(strip=True)
                    p_href = a.get("href", "")
                    parent_li = a.find_parent("li")
                    fee_tag = parent_li.select_one("span.buylink-price") if parent_li else None
                    p_type = fee_tag.get_text(strip=True) if fee_tag else "正版源"
                    if p_href:
                        official_play.append((p_name, p_type, p_href))
                movie["official_play"] = official_play

                img_tag = soup.select_one("#mainpic img")
                if img_tag and img_tag.get("src"):
                    movie["cover"] = img_tag["src"]

                if HAS_PIL and movie.get("cover"):
                    try:
                        img_resp = requests.get(movie["cover"], headers=HEADERS, timeout=8)
                        if img_resp.status_code == 200:
                            movie["poster_bytes"] = img_resp.content
                    except Exception:
                        pass

                movie["detail_loaded"] = True
                self.root.after(0, lambda: self._on_detail_ready(mid))
        except Exception as e:
            self.root.after(0, lambda err=str(e): self._set_detail_text(f"详情加载失败：{err}"))

    def _on_detail_ready(self, mid):
        movie = self.movies_cache.get(mid)
        if not movie:
            return
        if self.movie_tree.exists(mid):
            vals = list(self.movie_tree.item(mid, "values"))
            vals[1] = movie["score"]
            self.movie_tree.item(mid, values=vals)
        if self.current_movie_id == mid:
            self._render_detail_panel(movie)
            self._refresh_bottom_links()

    def _render_detail_panel(self, movie):
        self.detail_title_var.set(movie["title"])
        self.detail_score_var.set(f"豆瓣评分: {movie['score']}")
        self.detail_date_var.set(f"上映日期: {movie.get('date', '-')}")
        self.detail_genre_var.set(f"类型: {movie.get('genres', '-')}")
        self.detail_imdb_var.set(f"IMDb 编号: {movie.get('imdb') or '未收录'}")
        self._set_detail_text(movie.get("full_info", "暂无详细信息"))

        if HAS_PIL and movie.get("poster_bytes"):
            try:
                pil_img = Image.open(io.BytesIO(movie["poster_bytes"]))
                pil_img.thumbnail((135, 195))
                self.poster_photo = ImageTk.PhotoImage(pil_img)
                self.poster_label.configure(image=self.poster_photo, text="")
                return
            except Exception:
                pass
        self.poster_label.configure(image="", text="暂无海报")

    def _set_detail_text(self, content: str):
        self.detail_text.config(state=tk.NORMAL)
        self.detail_text.delete("1.0", tk.END)
        self.detail_text.insert(tk.END, content)
        self.detail_text.config(state=tk.DISABLED)

    def on_movie_double_click(self, _event):
        sel = self.movie_tree.selection()
        if not sel:
            return
        movie = self.movies_cache.get(sel[0])
        if movie and movie.get("url"):
            webbrowser.open(movie["url"])

    def on_link_double_click(self, event):
        tree = event.widget
        sel = tree.selection()
        if not sel:
            return
        values = tree.item(sel[0], "values")
        if len(values) >= 3 and str(values[2]).startswith(("http://", "https://")):
            webbrowser.open(values[2])

    def export_results(self):
        if not self.movies_cache:
            messagebox.showinfo("提示", "当前列表没有可导出的数据！")
            return
        file_path = filedialog.asksaveasfilename(
            title="导出电影检索结果",
            defaultextension=".csv",
            filetypes=[("CSV 文件 (*.csv)", "*.csv"), ("Excel 文件 (*.xlsx)", "*.xlsx")]
        )
        if not file_path:
            return

        rows = list()
        for mid in self.movie_tree.get_children():
            m = self.movies_cache[mid]
            rows.append([
                m.get("title", ""), m.get("score", ""), m.get("rank", ""),
                m.get("votes", ""), m.get("date", ""), m.get("genres", ""),
                m.get("imdb", ""), m.get("url", "")
            ])
        headers = ["影片名字", "豆瓣评分", "排名/年份", "评价人数/副标题", "上映日期", "类型", "IMDb编号", "豆瓣链接"]

        try:
            if file_path.lower().endswith(".xlsx"):
                try:
                    import openpyxl
                except ImportError:
                    messagebox.showwarning("缺少依赖", "导出 Excel 需要安装 openpyxl，请先改存为 CSV。")
                    return
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "豆瓣电影结果"
                ws.append(headers)
                for r in rows:
                    ws.append(r)
                wb.save(file_path)
            else:
                with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
                    writer.writerows(rows)
            messagebox.showinfo("导出成功", f"已成功导出 {len(rows)} 条记录至：\n{file_path}")
        except Exception as e:
            messagebox.showerror("导出失败", f"保存文件时出错：\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = DoubanMovieTool(root)
    root.mainloop()
