"""从 sitemap 抓取所有 doodle 详情页，生成本地索引（不经过 reCAPTCHA 搜索接口）。

用法：
    python build_index.py --proxy=http://127.0.0.1:10808
可随时 Ctrl+C 中断，再次运行会从断点继续；之后再运行只抓新增 / lastmod 变化的页面。
"""
import os
import sys
import json
import time
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import requests
from tqdm import tqdm
from utils.doodle_index import (HOME_URL, SITEMAP_URL, DEFAULT_INDEX_FILE, parse_sitemap,
                                parse_home_links, parse_doodle_page, load_index)

arg_parser = argparse.ArgumentParser()
arg_parser.add_argument('--proxy', type=str, help='proxy address', default=None)
arg_parser.add_argument('--index_file', type=str, help='index json path', default=DEFAULT_INDEX_FILE)
arg_parser.add_argument('--workers', type=int, help='concurrent requests', default=8)
arg_parser.add_argument('--full', type=int, help='refetch every page', default=0)
args = arg_parser.parse_args()

# 中文 Windows 下输出重定向到文件时默认 GBK，无法编码 emoji
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

proxies = {"http": args.proxy, "https": args.proxy} if args.proxy else None
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                         '(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36'}
_local = threading.local()


def get(url, retries=3):
    if not hasattr(_local, 'session'):
        _local.session = requests.Session()
        _local.session.headers.update(HEADERS)
    for attempt in range(retries):
        try:
            r = _local.session.get(url, proxies=proxies, timeout=30)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            r.encoding = 'utf-8'
            return r.text
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def save(index):
    tmp = args.index_file + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    os.replace(tmp, args.index_file)


def main():
    index = load_index(args.index_file)
    doodles = index.setdefault('doodles', {})

    print(f"读取 sitemap: {SITEMAP_URL}")
    sitemap = parse_sitemap(get(SITEMAP_URL))
    # sitemap 更新滞后，补上首页里的最新 doodle（lastmod 记为空，抓过一次后不再重复抓）
    extra = parse_home_links(get(HOME_URL) or '') - sitemap.keys()
    sitemap.update(dict.fromkeys(extra, ''))
    if extra:
        print(f"首页补充 {len(extra)} 个 sitemap 中没有的详情页")
    todo = [url for url, lastmod in sitemap.items()
            if args.full or url not in doodles or doodles[url].get('lastmod') != lastmod]
    print(f"sitemap 共 {len(sitemap)} 个详情页，索引已有 {len(doodles)} 条，本次需抓取 {len(todo)} 个")

    failed = []
    pool = ThreadPoolExecutor(max_workers=args.workers)
    pending = {pool.submit(get, url): url for url in todo}
    done_count = 0
    try:
        with tqdm(total=len(todo)) as pbar:
            while pending:
                # 带超时轮询，保证 Windows 下 Ctrl+C 能及时响应
                done, _ = wait(pending, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    url = pending.pop(future)
                    try:
                        page = future.result()
                        if page is not None:
                            doodles[url] = {**parse_doodle_page(page), 'lastmod': sitemap[url]}
                    except Exception as e:
                        failed.append(url)
                        tqdm.write(f"❌ {url}: {e}")
                    pbar.update(1)
                    done_count += 1
                    if done_count % 200 == 0:
                        save(index)
        pool.shutdown()
    except KeyboardInterrupt:
        print("\n中断，保存已抓取的部分...")
        pool.shutdown(wait=False, cancel_futures=True)
    finally:
        index['updated_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        save(index)

    no_image = sum(1 for d in doodles.values() if not d.get('image'))
    print(f"\n✅ 索引已保存: {os.path.abspath(args.index_file)}")
    print(f"共 {len(doodles)} 条（无图片 {no_image} 条），本次失败 {len(failed)} 个（下次运行会重试）")


if __name__ == '__main__':
    main()
