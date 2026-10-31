import os
import re
import json
import html
from datetime import datetime
from urllib.parse import parse_qsl

HOME_URL = "https://doodles.google/"
SITEMAP_URL = "https://doodles.google/sitemap.xml"
# 固定放在项目根目录，不随运行时的当前目录变化
DEFAULT_INDEX_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "doodles_index.json")

_URL_RE = re.compile(r'<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]+)</lastmod>)?', re.S)
_DATALAYER_RE = re.compile(r"^\s*doodle(Topics|Form|Title|ArtStyle):\s*'(.*)',?\s*$", re.M)
_OG_IMAGE_RE = re.compile(r'<meta property="og:image" content="([^"]*)"')
_DATE_RE = re.compile(r'<p class="date">\s*([^<]+?)\s*</p>')
_HOME_LINK_RE = re.compile(r'href="(/doodle/[^"/]+/)"')


def parse_sitemap(xml):
    """返回 {详情页 URL: lastmod}，只保留 /doodle/ 详情页"""
    return {
        loc.strip(): (lastmod or '').strip()
        for loc, lastmod in _URL_RE.findall(xml)
        if '/doodle/' in loc
    }


def parse_home_links(page_html):
    """首页上的 /doodle/ 详情页链接（sitemap 更新滞后，最新的 doodle 只在首页出现）"""
    return {HOME_URL.rstrip('/') + path for path in _HOME_LINK_RE.findall(page_html)}


def _split(value):
    return [v.strip() for v in value.split(',') if v.strip()]


def parse_doodle_page(page_html):
    """从详情页静态 HTML 中提取元数据；不是 doodle 详情页时 image 为 None"""
    meta = {k: html.unescape(v) for k, v in _DATALAYER_RE.findall(page_html)}

    image = None
    m = _OG_IMAGE_RE.search(page_html)
    if m:
        # 部分老页面的 og:image 是 "https:https://lh3..." 这种重复协议
        image = re.sub(r'^(https?:)+(?=//)', 'https:', html.unescape(m.group(1)))
        if image.startswith('//'):
            image = 'https:' + image

    date = None
    m = _DATE_RE.search(page_html)
    if m:
        try:
            date = datetime.strptime(m.group(1), '%b %d, %Y').strftime('%Y-%m-%d')
        except ValueError:
            date = None

    return {
        'title': meta.get('Title'),
        'date': date,
        'topics': _split(meta.get('Topics', '')),
        'forms': _split(meta.get('Form', '')),
        'art_styles': _split(meta.get('ArtStyle', '')),
        'image': image,
    }


def load_index(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {'doodles': {}}


def _norm(s):
    # 网站把标签里的标点存成空格（Mother's Day -> mother s day，Football/Soccer -> football soccer）
    return ' '.join(re.sub(r'[^0-9a-z]+', ' ', s.lower()).split())


def query_index(index, query, only_gif=False):
    """按 --query（topic_tags / title_like / form_tags）筛选，按日期倒序返回"""
    params = dict(parse_qsl(query or '', keep_blank_values=True))
    topics = {_norm(t) for t in params.get('topic_tags', '').split(',') if t.strip()}
    forms = {_norm(t) for t in params.get('form_tags', '').split(',') if t.strip()}
    title_like = params.get('title_like', '').strip().lower()

    results = []
    for url, d in index.get('doodles', {}).items():
        if not d.get('image') or not d.get('title'):
            continue
        if topics and not topics & {_norm(t) for t in d.get('topics', [])}:
            continue
        if forms and not forms & {_norm(t) for t in d.get('forms', [])}:
            continue
        if title_like and title_like not in d['title'].lower():
            continue
        if only_gif and not d['image'].lower().endswith('.gif'):
            continue
        results.append({**d, 'url': url})

    results.sort(key=lambda d: d.get('date') or '', reverse=True)
    return results
