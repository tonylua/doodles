import os
import re
import json
import math
import random
import time
import hashlib
from datetime import datetime
from pathlib import Path
from tqdm import tqdm
from scrapling import StealthyFetcher
from utils.shared import args, proxies, save_folder, page_size, finalize_folder
from utils.file import sanitize_filename, get_file_ext, download_image
from utils.interceptor import intercept_request, intercept_response, TotalCounter
from utils.doodle_index import DEFAULT_INDEX_FILE, load_index, query_index
from utils.index_builder import update_index

# 如果指定了 --dedupe 参数，只执行去重操作
if args.dedupe:
    def deduplicate_images(folder_path):
        """按 MD5 去重图片文件"""
        if not os.path.exists(folder_path):
            print(f"错误：目录不存在: {folder_path}")
            exit(1)

        print(f"开始检查重复图片: {os.path.abspath(folder_path)}")
        md5_dict = {}
        duplicates = []
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}

        # 遍历目录中的所有图片文件
        for filename in os.listdir(folder_path):
            file_path = os.path.join(folder_path, filename)
            if not os.path.isfile(file_path):
                continue

            # 检查是否是图片文件
            ext = os.path.splitext(filename)[1].lower()
            if ext not in image_extensions:
                continue

            # 计算 MD5
            try:
                with open(file_path, 'rb') as f:
                    file_hash = hashlib.md5(f.read()).hexdigest()

                if file_hash in md5_dict:
                    # 发现重复
                    duplicates.append({
                        'original': md5_dict[file_hash],
                        'duplicate': file_path
                    })
                else:
                    md5_dict[file_hash] = file_path
            except Exception as e:
                print(f"无法读取文件 {filename}: {e}")

        # 删除重复文件
        if duplicates:
            print(f"发现 {len(duplicates)} 个重复图片，正在删除...")
            for dup in duplicates:
                try:
                    os.remove(dup['duplicate'])
                    print(f"  删除: {os.path.basename(dup['duplicate'])} (与 {os.path.basename(dup['original'])} 重复)")
                except Exception as e:
                    print(f"  删除失败 {os.path.basename(dup['duplicate'])}: {e}")
            print(f"\n{'='*60}")
            print(f"✅ 去重完成，删除了 {len(duplicates)} 个重复文件")
            print(f"📁 {os.path.abspath(folder_path)}")
            print(f"{'='*60}")
        else:
            print(f"\n{'='*60}")
            print("✅ 未发现重复图片")
            print(f"📁 {os.path.abspath(folder_path)}")
            print(f"{'='*60}")

    deduplicate_images(args.dedupe)
    exit(0)

if not args.query and not args.retry:
    print("Please provide a query like `topic_tags=foobar`!")
    exit(1)

# 自动检测是否有参数相同的历史目录，有则进入 retry 模式
if args.query and not args.retry:
    base_dir = args.dir or "./images"
    if os.path.exists(base_dir):
        candidates = []
        for entry in os.listdir(base_dir):
            dir_path = os.path.join(base_dir, entry)
            if not os.path.isdir(dir_path) or entry.endswith('_tmp'):
                continue
            info_path = os.path.join(dir_path, 'images_info.json')
            if not os.path.exists(info_path):
                continue
            try:
                with open(info_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict) and '_run_params' in data:
                        params = data['_run_params']
                        if (params.get('query') == args.query and 
                            params.get('only_gif') == args.only_gif):
                            # 从文件夹名提取时间戳（格式：YYYYMMDDHHMMSSmmm_...）
                            timestamp_match = re.match(r'^(\d{17})_', entry)
                            if timestamp_match:
                                candidates.append((timestamp_match.group(1), dir_path))
            except Exception:
                pass
        
        if candidates:
            # 取最新的（时间戳最大的）
            candidates.sort(reverse=True)
            latest_dir = candidates[0][1]
            args.retry = latest_dir
            print(f"🔄 检测到相同参数的历史目录，自动进入补下载模式:")
            print(f"   📁 {os.path.abspath(latest_dir)}")
            print(f"   🔍 query={args.query}, only_gif={args.only_gif}\n")

DOODLES_URL = "https://doodles.google/search/"
IMAGE_SELECTOR = '.doodle-card-img>img' + ('[src$=".gif"]' if args.only_gif else '')

def deduplicate_images(folder_path):
    """按 MD5 去重图片文件"""
    if not os.path.exists(folder_path):
        return

    print(f"\n开始检查重复图片...")
    md5_dict = {}
    duplicates = []
    image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}

    # 遍历目录中的所有图片文件
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if not os.path.isfile(file_path):
            continue

        # 检查是否是图片文件
        ext = os.path.splitext(filename)[1].lower()
        if ext not in image_extensions:
            continue

        # 计算 MD5
        try:
            with open(file_path, 'rb') as f:
                file_hash = hashlib.md5(f.read()).hexdigest()

            if file_hash in md5_dict:
                # 发现重复
                duplicates.append({
                    'original': md5_dict[file_hash],
                    'duplicate': file_path
                })
            else:
                md5_dict[file_hash] = file_path
        except Exception as e:
            print(f"无法读取文件 {filename}: {e}")

    # 删除重复文件
    if duplicates:
        print(f"发现 {len(duplicates)} 个重复图片，正在删除...")
        for dup in duplicates:
            try:
                os.remove(dup['duplicate'])
                print(f"  删除: {os.path.basename(dup['duplicate'])} (与 {os.path.basename(dup['original'])} 重复)")
            except Exception as e:
                print(f"  删除失败 {os.path.basename(dup['duplicate'])}: {e}")
        print(f"去重完成，删除了 {len(duplicates)} 个重复文件")
    else:
        print("未发现重复图片")

# 如果指定了 --retry 参数，只对已完成的文件夹重新下载缺失/不完整的图片
if args.retry:
    folder = args.retry
    if not os.path.isdir(folder):
        print(f"错误：目录不存在: {folder}")
        exit(1)

    info_path = os.path.join(folder, 'images_info.json')
    if not os.path.exists(info_path):
        print(f"错误：找不到 images_info.json: {info_path}")
        exit(1)

    with open(info_path, 'r', encoding='utf-8') as json_file:
        data = json.load(json_file)
        # 兼容新格式（带 _run_params）和旧格式（纯数组）
        if isinstance(data, dict) and 'images' in data:
            images_info = data['images']
        else:
            images_info = data

    print(f"开始重新下载缺失/不完整的图片: {os.path.abspath(folder)}")
    print(f"共 {len(images_info)} 条记录")

    fail_info = []
    downloaded = 0
    skipped = 0

    for image in images_info:
        file_ext = get_file_ext(image['src']) or 'jpg'
        filename = os.path.join(folder, f'{image["name"]}.{file_ext}')

        if os.path.exists(filename) and os.path.getsize(filename) > 0:
            skipped += 1
            continue

        fail = download_image(image['src'], filename)
        if fail:
            fail_info.append(fail)
        else:
            downloaded += 1

    # 重新写入 fail_info.json（覆盖旧的）
    with open(os.path.join(folder, 'fail_info.json'), 'w', encoding='utf-8') as json_file:
        json.dump(fail_info, json_file, ensure_ascii=False, indent=4)

    # 去重
    deduplicate_images(folder)

    # 如果没有失败，且文件夹还带 _tmp 后缀，则确定重命名（去掉 _tmp、URL 解码）
    final_folder = os.path.abspath(folder)
    if not fail_info:
        final_folder = finalize_folder(folder)

    print(f"\n{'='*60}")
    print(f"✅ 重试完成：新下载 {downloaded} 张，已存在跳过 {skipped} 张，失败 {len(fail_info)} 张")
    print(f"📁 {final_folder}")
    print(f"{'='*60}")
    exit(0)

def extract_keyword_from_query(query):
    """从查询字符串中提取 topic_tags 或 title_like 的 value 部分"""
    if not query:
        return None
    
    # 分割查询参数（可能多个参数用&连接）
    parts = query.split('&')
    
    # 优先查找 topic_tags
    for part in parts:
        if part.startswith('topic_tags='):
            return part.split('=', 1)[1]
    
    # 其次查找 title_like
    for part in parts:
        if part.startswith('title_like='):
            return part.split('=', 1)[1]
    
    return None

# 索引在这段时间内更新过就不再联网检查（bunch.js 并行跑多个 topic 时只需更新一次）
INDEX_FRESH_SECONDS = 600

def load_or_update_index(index_file):
    """下载前先增量更新索引；联网失败时退回使用已有索引"""
    exists = os.path.exists(index_file)
    if not args.update_index:
        return load_index(index_file) if exists else None
    if exists:
        index = load_index(index_file)
        if time.time() - index.get('synced_at', 0) < INDEX_FRESH_SECONDS:
            return index
    if not exists:
        print(f"索引不存在，开始首次构建（约 20 分钟，可 Ctrl+C 中断，下次运行会续上）: {index_file}")
    try:
        return update_index(index_file, proxy=args.proxy)
    except Exception as e:
        if not exists:
            raise
        print(f"⚠️ 更新索引失败，使用已有索引: {e}")
        return load_index(index_file)

def run():
    images_info = []
    fail_info = []

    index = None
    if not args.browser and not args.info_file:
        try:
            index = load_or_update_index(DEFAULT_INDEX_FILE)
        except KeyboardInterrupt:
            exit(130)
        if index is None:
            print(f"错误：索引不存在: {DEFAULT_INDEX_FILE}（--update_index=0 时不会自动构建）")
            return

    try:
        with tqdm(total=100) as pbar:
            if args.info_file:
                with open(args.info_file, 'r', encoding='utf-8') as json_file:
                    data = json.load(json_file)
                    # 兼容新格式（带 _run_params）和旧格式（纯数组）
                    if isinstance(data, dict) and 'images' in data:
                        images_info = data['images']
                    else:
                        images_info = data
                pbar.update(25)
            elif index is not None:
                matched = query_index(index, args.query, only_gif=bool(args.only_gif))
                idx_offset = ((args.page_start or 1) - 1) * page_size
                name_counts = {}
                for d in matched[idx_offset:idx_offset + args.limit]:
                    name = sanitize_filename(d['title'])
                    name_counts[name] = name_counts.get(name, 0) + 1
                    if name_counts[name] > 1:
                        name = f"{name} ({name_counts[name]})"
                    images_info.append({
                        'src': d['image'],
                        'name': name
                    })
                print(f"索引中匹配到 {len(matched)} 条，将下载 {len(images_info)} 张")

                pbar.update(25)
                os.makedirs(save_folder, exist_ok=True)
                with open(f"{save_folder}images_info.json", 'w', encoding='utf-8') as json_file:
                    json.dump({
                        '_run_params': {'query': args.query, 'only_gif': args.only_gif, 'limit': args.limit},
                        'images': images_info
                    }, json_file, ensure_ascii=False, indent=4)
            else:
                # Initialize Scrapling fetcher with built-in anti-detection
                fetcher = StealthyFetcher()

                pbar.update(5)

                def page_action(page):
                    """Callback function to interact with the page - all page operations must be here"""
                    # 只在需要翻页改写 URL 时才注册请求拦截。
                    # 注册 catch-all route 会关闭浏览器 HTTP 缓存并改变请求管线，
                    # 无必要时不注册，保持指纹最干净。
                    if args.page_start:
                        page.route("**/*", intercept_request)
                    page.on("response", intercept_response)

                    page.wait_for_timeout(random.randint(1500, 3000))
                    page.wait_for_timeout(1000)

                    # 首先检查并点击 cookie 通知按钮（如果存在）
                    has_images_before_cookie = False
                    try:
                        initial_images = page.query_selector_all(IMAGE_SELECTOR)
                        initial_count = len(initial_images) if initial_images else 0
                        has_images_before_cookie = initial_count > 0
                    except Exception:
                        pass

                    try:
                        cookie_btn = page.query_selector('.glue-cookie-notification-bar__accept')
                        if cookie_btn and cookie_btn.is_visible():
                            cookie_btn.click()
                            page.wait_for_timeout(500)
                            pbar.update(1)
                    except Exception:
                        pass

                    # Try to capture /v1/doodles response
                    try:
                        page.wait_for_response(
                            lambda r: '/v1/doodles' in r.url and r.status == 200,
                            timeout=10000
                        )
                    except Exception:
                        pass

                    # 查找搜索按钮 - 使用特定的class优先，避免误匹配其他按钮
                    search_button = None
                    search_selectors = [
                        'button.search-doodle__box-button_search',
                        '.search-doodle__box-button_search',
                        'button:has-text("Search")',
                        'text=Search',
                        '[data-qa*="search"]',
                        '.search-button',
                        '#search-button',
                    ]

                    for sel in search_selectors:
                        try:
                            elem = page.query_selector(sel)
                            if elem and elem.is_visible():
                                search_button = elem
                                break
                        except Exception:
                            pass

                    # 第一次点击搜索按钮 - 若cookie前已有内容则跳过
                    if search_button and not has_images_before_cookie:
                        search_button.click()
                        search_button = None
                        pbar.update(3)

                        page.wait_for_timeout(5000)

                        # 检查是否有内容加载
                        has_images = False
                        try:
                            images = page.query_selector_all(IMAGE_SELECTOR)
                            has_images = len(images) > 0 if images else False
                        except Exception:
                            pass

                        # 重试一次
                        if not has_images:
                            try:
                                temp_search_btn = None
                                for sel in ['button.search-doodle__box-button_search', '.search-doodle__box-button_search']:
                                    try:
                                        temp_search_btn = page.query_selector(sel)
                                        if temp_search_btn and temp_search_btn.is_visible():
                                            btn_classes = temp_search_btn.get_attribute('class') or ''
                                            if 'search-doodle__box-button_search' in btn_classes:
                                                break
                                            temp_search_btn = None
                                    except Exception:
                                        pass

                                if temp_search_btn and temp_search_btn.is_visible():
                                    temp_search_btn.click()
                                    page.wait_for_timeout(3000)
                            except Exception:
                                pass

                        pbar.update(2)
                    else:
                        pbar.update(5)

                    try:
                        page.wait_for_selector(IMAGE_SELECTOR, timeout=args.timeout)
                        pbar.update(5)
                    except Exception:
                        return

                    # Pagination
                    pages_count = args.page_start or 1
                    images_before = 0
                    while True:
                        page.wait_for_timeout(2000)
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
                        page.wait_for_timeout(1500)

                        show_more_button = page.query_selector('button.search-doodle__results-button')

                        if show_more_button and show_more_button.is_visible():
                            images_now = len(page.query_selector_all(IMAGE_SELECTOR))
                            if args.limit and images_now >= args.limit:
                                break

                            try:
                                show_more_button.click()
                                page.wait_for_timeout(args.nextpage_timeout or 30000)

                                images_after = len(page.query_selector_all(IMAGE_SELECTOR))
                                if images_after > images_before:
                                    images_before = images_after
                                    pages_count += 1
                                else:
                                    break
                            except Exception:
                                break
                        else:
                            break

                # Navigate to search page using Scrapling with page_action
                try:
                    response = fetcher.fetch(
                        url=f"{DOODLES_URL}?{args.query}",
                        headless=not bool(args.open),
                        proxy=proxies['http'] if proxies else None,
                        timeout=args.timeout,
                        page_action=page_action
                    )
                except Exception as e:
                    print(f"Failed to fetch page: {e}")
                    return

                pbar.update(5)

                # Extract images from the response HTML using Scrapling's CSS selector
                images_elements = response.css(IMAGE_SELECTOR)
                desired_total = args.limit if args.limit else len(images_elements)
                images_elements = images_elements[0:desired_total]

                for idx, img in enumerate(images_elements):
                    # Get src attribute from Scrapling element
                    src = img.attrib.get('src', '')
                    if not src:  # Skip images with empty src
                        continue
                    src = re.subn(r'^\/\/', 'http://', src)[0]
                    idx_offset = ((args.page_start or 1) - 1) * page_size
                    alt = img.attrib.get('alt', f'doodle_{str(idx_offset + idx)}')
                    images_info.append({
                        'src': src,
                        'name': sanitize_filename(alt)
                    })

                pbar.update(5)
                os.makedirs(save_folder, exist_ok=True)

                with open(f"{save_folder}images_info.json", 'w', encoding='utf-8') as json_file:
                    json.dump({
                        '_run_params': {'query': args.query, 'only_gif': args.only_gif, 'limit': args.limit},
                        'images': images_info
                    }, json_file, ensure_ascii=False, indent=4)

            # 找出所有已存在的文件（用于断点续传）
            existing_files = set()
            last_existing_file = None
            for image in images_info:
                file_ext = get_file_ext(image['src']) or 'jpg'
                if args.info_file:
                    filename = image["name"]
                else:
                    filename = f'{save_folder}{image["name"]}.{file_ext}'

                if os.path.exists(filename) and os.path.getsize(filename) > 0:
                    existing_files.add(filename)
                    last_existing_file = filename

            for image in images_info:
                file_ext = get_file_ext(image['src']) or 'jpg'
                # 如果使用 --info-file，name 已经是完整路径，不需要再拼接
                if args.info_file:
                    filename = image["name"]
                else:
                    filename = f'{save_folder}{image["name"]}.{file_ext}'

                # 跳过已存在的文件（最后一张除外，因为可能下载不完整）
                if filename in existing_files and filename != last_existing_file:
                    print(f"跳过已存在: {os.path.basename(filename)}")
                    pbar.update(math.floor(75/len(images_info)) if images_info else 0)
                    continue

                fail = download_image(image['src'], filename)
                if fail:
                    fail_info.append(fail)

                # 如果使用 --info-file，每次下载后立即更新文件（移除成功的，保留失败的）
                if args.info_file and 'fail_info' in args.info_file:
                    with open(args.info_file, 'w', encoding='utf-8') as json_file:
                        # 计算剩余未处理的图片（当前失败的 + 还未处理的）
                        remaining = fail_info + images_info[images_info.index(image) + 1:]
                        json.dump(remaining, json_file, ensure_ascii=False, indent=4)

                pbar.update(math.floor(75/len(images_info)) if images_info else 0)

            # 保存最终的 fail_info（如果不是使用 --info-file，或者作为备份）
            with open(f"{save_folder}fail_info.json", 'w', encoding='utf-8') as json_file:
                json.dump(fail_info, json_file, ensure_ascii=False, indent=4)

            pbar.close()

            # 去重图片
            deduplicate_images(save_folder)

            # 重命名文件夹：移除 _tmp 后缀（并 URL 解码）
            abs_save_folder = finalize_folder(save_folder)

            # 输出保存结果的目录位置
            print(f"\n{'='*60}")
            print(f"✅ 任务完成：{len(images_info)} 张图片，{len(fail_info)} 张失败")
            print(f"📁 {abs_save_folder}")
            print(f"{'='*60}")
    except Exception as e:
        print(f"\n" + "="*60)
        print(f"❌ 出错: {e}")
        print(f"="*60)
        raise e

run()