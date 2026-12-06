import re
import time
import random
import urllib.parse
import requests
from bs4 import BeautifulSoup

M_HOST = "".join(["https://", "m.", "douban", ".com"])
MOVIE_HOST = "".join(["https://", "movie.", "douban", ".com"])

def get_pc_headers(referer=None, cookie=""):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": referer or (MOVIE_HOST + "/tv/"),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if cookie and cookie.strip():
        headers["Cookie"] = cookie.strip()
    return headers

def get_api_headers(referer=None, cookie=""):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": referer or (M_HOST + "/tv/"),
        "Origin": M_HOST,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if cookie and cookie.strip():
        headers["Cookie"] = cookie.strip()
    return headers

def fetch_tv_list(start_page, num_pages, stop_event, status_callback=None, cookie=""):
    subjects = []
    session = requests.Session()
    for offset in range(num_pages):
        if stop_event.is_set():
            break
        curr_page = start_page + offset
        start = curr_page * 20
        if status_callback:
            status_callback(f"正在获取第 {curr_page + 1} 页国产剧集列表...")

        api_url = M_HOST + "/rexxar/api/v2/subject/recent_hot/tv"
        params = {"start": start, "limit": 20, "category": "国产剧", "type": "tv"}
        try:
            resp = session.get(api_url, params=params, headers=get_api_headers(M_HOST + "/tv/", cookie), timeout=12)
            if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
                items = resp.json().get("items", [])
                if not items:
                    break
                for it in items:
                    sub_id = it.get("id")
                    if sub_id:
                        subjects.append({
                            "id": sub_id,
                            "title": it.get("title", ""),
                            "rating": it.get("rating", {}).get("value", ""),
                            "url": f"{MOVIE_HOST}/subject/{sub_id}/",
                        })
        except Exception as e:
            print(f"[调试] 第{curr_page+1}页请求异常: {e}")
        time.sleep(random.uniform(0.5, 1.0))
    return subjects

def extract_play_url(soup, html):
    # 1. 优先从页面播放按钮区域提取并解码 redirect url
    for a_tag in soup.select("ul.bs li a, .gray_ad ul.bs li a, a.playBtn"):
        for attr in ("href", "data-href", "data-url"):
            raw = a_tag.get(attr, "")
            if not raw:
                continue
            if "url=" in raw:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(raw).query)
                decoded = qs.get("url", [""])[0]
                if decoded.startswith("http"):
                    return decoded
            elif raw.startswith("http") and "douban.com" not in raw:
                return raw
    # 2. 正则兜底：从网页源码脚本中匹配常见主流视频平台第一集/正片链接
    m = re.search(r'https?://(?:v\.qq\.com|www\.iqiyi\.com|v\.youku\.com|www\.mgtv\.com|www\.bilibili\.com/bangumi)/[^\s"\'<>]+', html)
    return urllib.parse.unquote(m.group(0)) if m else ""

def parse_single_tv(item, stop_event, cookie=""):
    if stop_event.is_set():
        return None
    sub_id, title = item["id"], item["title"].strip()
    raw_rate = str(item.get("rating", "")).strip()
    time.sleep(random.uniform(0.6, 1.4))

    try:
        resp = requests.get(item["url"], headers=get_pc_headers(MOVIE_HOST + "/tv/", cookie), timeout=12)
        if resp.status_code == 200:
            html = resp.text
            soup = BeautifulSoup(html, "html.parser")
            year_span = soup.select_one("h1 .year")
            year_str = year_span.get_text(strip=True) if year_span else ""
            full_title = f"{title} {year_str}".strip() if year_str and year_str not in title else title

            info_div = soup.find("div", id="info")
            info_text = info_div.get_text("\n") if info_div else html
            ep_match = re.search(r"集数[:：]\s*(\d+)", info_text)
            episodes_str = f"共{ep_match.group(1)}集" if ep_match else "未知"

            rating_num = soup.select_one("strong.rating_num")
            score = rating_num.get_text(strip=True) if rating_num else raw_rate
            rating_str = f"{score}分" if score and score not in ("0", "0.0", "None") else "暂无评分"
            play_url = extract_play_url(soup, html)
            return {"title": full_title, "episodes": episodes_str, "url": play_url, "rating": rating_str}
    except Exception:
        pass

    # 移动端 API 兜底
    try:
        api_detail = f"{M_HOST}/rexxar/api/v2/tv/{sub_id}"
        resp = requests.get(api_detail, headers=get_api_headers(f"{M_HOST}/tv/subject/{sub_id}/", cookie), timeout=12)
        if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
            data = resp.json()
            year = data.get("year", "")
            full_title = f"{title} ({year})" if year and f"({year})" not in title else title
            ep_count = data.get("episodes_count") or ""
            episodes_str = f"共{ep_count}集" if ep_count else "未知"
            score = data.get("rating", {}).get("value") or raw_rate
            rating_str = f"{score}分" if score and str(score) not in ("0", "0.0", "None") else "暂无评分"
            play_url = next((v.get("url") for v in data.get("vendors", []) if str(v.get("url", "")).startswith("http")), "")
            return {"title": full_title, "episodes": episodes_str, "url": play_url, "rating": rating_str}
    except Exception:
        pass
    return None
