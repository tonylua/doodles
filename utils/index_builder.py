import os
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import requests
from tqdm import tqdm
from .doodle_index import HOME_URL, SITEMAP_URL, parse_sitemap, parse_home_links, parse_doodle_page, load_index

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                         '(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36'}
_local = threading.local()


def _get(url, proxies, retries=3):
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


def _save(index, index_file):
    # 每个进程用自己的临时文件，bunch.js 并行运行时不会互相写坏
    tmp = f"{index_file}.{os.getpid()}.tmp"
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    os.replace(tmp, index_file)


def update_index(index_file, proxy=None, workers=8, full=False):
    """增量更新索引：只抓新增的页面（已有的不会因 lastmod 变化而重新抓取）。返回更新后的索引。

    Ctrl+C 时先保存已抓取的部分，再抛出 KeyboardInterrupt。
    """
    proxies = {"http": proxy, "https": proxy} if proxy else None
    index = load_index(index_file)
    doodles = index.setdefault('doodles', {})

    sitemap = parse_sitemap(_get(SITEMAP_URL, proxies))
    # sitemap 更新滞后，补上首页里的最新 doodle（lastmod 记为空，抓过一次后不再重复抓）
    extra = parse_home_links(_get(HOME_URL, proxies) or '') - sitemap.keys()
    sitemap.update(dict.fromkeys(extra, ''))
    # sitemap 会批量刷新 lastmod 而页面内容没变，所以只按 URL 是否已存在判断；需要刷新时用 full
    todo = [url for url in sitemap if full or url not in doodles]
    print(f"更新索引：共 {len(sitemap)} 个详情页（首页补充 {len(extra)} 个），"
          f"已有 {len(doodles)} 条，需抓取 {len(todo)} 个")

    failed = []
    pool = ThreadPoolExecutor(max_workers=workers)
    pending = {pool.submit(_get, url, proxies): url for url in todo}
    done_count = 0
    try:
        with tqdm(total=len(todo), disable=not todo) as pbar:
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
                        _save(index, index_file)
        pool.shutdown()
        # 只有完整跑完才记录，中断保存的部分索引不算"已同步"，下次运行仍会更新
        index['synced_at'] = time.time()
    except KeyboardInterrupt:
        print("\n中断，保存已抓取的部分...")
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        index['updated_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        _save(index, index_file)

    print(f"索引已保存: {os.path.abspath(index_file)}（共 {len(doodles)} 条，"
          f"本次失败 {len(failed)} 个，下次运行会重试）")
    return index
