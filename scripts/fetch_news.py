#!/usr/bin/env python3
"""
DailyRead 自动抓取脚本
每天从 China Daily 双语新闻 与 BBC 英语新闻抓取最新文章，
清洗正文后写入 data/articles.json，供平板 PWA 阅读与划词翻译。
"""

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT_DIR / "data" / "articles.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
}

MAX_ARTICLES_TOTAL = 18
CHINA_DAILY_LIST_URL = "https://language.chinadaily.com.cn/news_bilingual/"
BBC_RSS_FEEDS = [
    ("BBC Education", "https://feeds.bbci.co.uk/news/education/rss.xml"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("BBC Science & Environment", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
]

def make_id(prefix: str, url: str) -> str:
    digest = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{digest}"


def is_chinese(text: str) -> bool:
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return zh_chars >= max(4, len(text) * 0.15)


def is_english(text: str) -> bool:
    en_words = re.findall(r"[A-Za-z]{2,}", text)
    return len(en_words) >= 6 and not is_chinese(text)


def estimate_read_time(paragraphs: List[Dict[str, str]]) -> str:
    words = sum(len(p["en"].split()) for p in paragraphs)
    mins = max(2, round(words / 140))
    return f"{mins} 分钟"


def optional_llm_translate_paragraphs(paragraphs: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    可选：如果用户在 GitHub Secrets 中配置了 LLM_API_KEY（支持 OpenAI 兼容格式，
    如 DeepSeek / Gemini OpenAI 兼容接口 / 通义千问等），自动为纯英文段落补全中文参考译文。
    """
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return paragraphs

    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "deepseek-chat").strip()

    en_list = [p["en"] for p in paragraphs]
    prompt = (
        "请将以下英文新闻段落逐段翻译为自然地道的中文。"
        "严格返回 JSON 数组格式（例如 [\"第一段译文\", \"第二段译文\"]），"
        "数组长度必须与输入段落数量完全一致，不要输出任何额外说明：\n\n"
        + json.dumps(en_list, ensure_ascii=False)
    )

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            },
            timeout=45,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"].strip()
        # Strip optional markdown code fences
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.S)
        zh_list = json.loads(content)
        if isinstance(zh_list, list) and len(zh_list) == len(paragraphs):
            for idx, zh in enumerate(zh_list):
                if not paragraphs[idx].get("zh"):
                    paragraphs[idx]["zh"] = str(zh).strip()
    except Exception as exc:
        print(f"[WARN] Optional LLM translation skipped: {exc}")

    return paragraphs


def fetch_china_daily_bilingual(limit: int = 3) -> List[Dict]:
    """抓取 China Daily 双语新闻栏目最新文章"""
    articles: List[Dict] = []
    try:
        res = requests.get(CHINA_DAILY_LIST_URL, headers=HEADERS, timeout=20)
        res.raise_for_status()
        res.encoding = res.apparent_encoding or "utf-8"
        soup = BeautifulSoup(res.text, "html.parser")

        links = []
        seen = set()
        for a in soup.select("a[href]"):
            href = a.get("href", "").strip()
            if not href:
                continue
            full_url = urljoin(CHINA_DAILY_LIST_URL, href)
            if "language.chinadaily.com.cn/a/" in full_url and full_url.endswith(".html"):
                if full_url not in seen:
                    seen.add(full_url)
                    links.append(full_url)
            if len(links) >= limit * 2:
                break

        for url in links:
            if len(articles) >= limit:
                break
            article = parse_china_daily_article(url)
            if article:
                articles.append(article)
            time.sleep(1.0)
    except Exception as exc:
        print(f"[WARN] Failed to fetch China Daily list: {exc}")

    return articles


def parse_china_daily_article(url: str) -> Optional[Dict]:
    try:
        res = requests.get(url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        res.encoding = res.apparent_encoding or "utf-8"
        soup = BeautifulSoup(res.text, "html.parser")

        title_el = soup.select_one("h1, .main_title, .mian_txt h1")
        raw_title = title_el.get_text(" ", strip=True) if title_el else ""
        if not raw_title:
            return None

        content_box = soup.select_one("#Content, .mian_txt, .article, .content")
        if not content_box:
            return None

        raw_paras = [
            re.sub(r"\s+", " ", p.get_text(" ", strip=True))
            for p in content_box.find_all("p")
        ]
        raw_paras = [p for p in raw_paras if len(p) >= 15]

        # Pair alternating English / Chinese paragraphs
        paired: List[Dict[str, str]] = []
        i = 0
        while i < len(raw_paras):
            cur = raw_paras[i]
            if is_english(cur):
                zh = ""
                if i + 1 < len(raw_paras) and is_chinese(raw_paras[i + 1]):
                    zh = raw_paras[i + 1]
                    i += 2
                else:
                    i += 1
                paired.append({"en": cur, "zh": zh})
            elif is_chinese(cur) and i + 1 < len(raw_paras) and is_english(raw_paras[i + 1]):
                paired.append({"en": raw_paras[i + 1], "zh": cur})
                i += 2
            else:
                i += 1

        if len(paired) < 2:
            return None

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return {
            "id": make_id("cd", url),
            "source": "China Daily",
            "category": "双语新闻 · 自动同步",
            "level": "B1-B2",
            "date": today,
            "readTime": estimate_read_time(paired),
            "title": raw_title if is_english(raw_title) else paired[0]["en"][:88].rstrip(" ,.;") + "…",
            "titleZh": raw_title if is_chinese(raw_title) else "",
            "summary": (paired[0]["zh"] or paired[0]["en"])[:90],
            "url": url,
            "paragraphs": paired[:10],
        }
    except Exception as exc:
        print(f"[WARN] Failed to parse China Daily article {url}: {exc}")
        return None


def fetch_bbc_articles(limit: int = 3) -> List[Dict]:
    """从 BBC 官方 RSS 抓取最新英语精读文章"""
    articles: List[Dict] = []
    seen_urls = set()

    for label, feed_url in BBC_RSS_FEEDS:
        if len(articles) >= limit:
            break
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries:
                if len(articles) >= limit:
                    break
                url = entry.get("link", "").strip()
                if not url or url in seen_urls or "/videos/" in url or "/av/" in url:
                    continue
                seen_urls.add(url)

                parsed = parse_bbc_article(url, entry.get("title", ""), label)
                if parsed:
                    parsed["paragraphs"] = optional_llm_translate_paragraphs(parsed["paragraphs"])
                    articles.append(parsed)
                    break
                time.sleep(0.8)
        except Exception as exc:
            print(f"[WARN] Failed to fetch BBC RSS {feed_url}: {exc}")

    return articles


def parse_bbc_article(url: str, fallback_title: str, label: str) -> Optional[Dict]:
    try:
        res = requests.get(url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")

        title_el = soup.select_one("h1")
        title = title_el.get_text(" ", strip=True) if title_el else fallback_title
        if not title:
            return None

        # BBC News article text blocks
        paras = []
        selectors = [
            'article [data-component="text-block"] p',
            "article p",
            "main p",
        ]
        for sel in selectors:
            nodes = soup.select(sel)
            if len(nodes) >= 3:
                for node in nodes:
                    txt = re.sub(r"\s+", " ", node.get_text(" ", strip=True))
                    if is_english(txt) and len(txt) >= 45:
                        paras.append({"en": txt, "zh": ""})
                break

        if len(paras) < 3:
            return None

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return {
            "id": make_id("bbc", url),
            "source": "BBC Learning English",
            "category": f"{label} · 自动同步",
            "level": "B1-B2",
            "date": today,
            "readTime": estimate_read_time(paras[:8]),
            "title": title,
            "titleZh": "",
            "summary": paras[0]["en"][:95],
            "url": url,
            "paragraphs": paras[:8],
        }
    except Exception as exc:
        print(f"[WARN] Failed to parse BBC article {url}: {exc}")
        return None


def load_existing() -> List[Dict]:
    if not DATA_FILE.exists():
        return []
    try:
        payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("articles"), list):
            return payload["articles"]
        if isinstance(payload, list):
            return payload
    except Exception:
        pass
    return []


def main() -> None:
    existing = load_existing()
    fresh_cd = fetch_china_daily_bilingual(limit=3)
    fresh_bbc = fetch_bbc_articles(limit=len(BBC_RSS_FEEDS))

    print(f"[INFO] Fetched {len(fresh_cd)} China Daily + {len(fresh_bbc)} BBC articles.")

    # Merge newest first, deduplicate by id
    merged: List[Dict] = []
    seen_ids = set()
    for item in fresh_cd + fresh_bbc + existing:
        item_id = item.get("id")
        if item_id and item_id not in seen_ids:
            seen_ids.add(item_id)
            merged.append(item)

    merged = merged[:MAX_ARTICLES_TOTAL]
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "articles": merged,
    }
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[INFO] Saved {len(merged)} articles to {DATA_FILE}")


if __name__ == "__main__":
    main()
