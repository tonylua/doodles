"""从 sitemap 和首页抓取所有 doodle 详情页，生成本地索引（不经过 reCAPTCHA 搜索接口）。

用法：
    python build_index.py --proxy=http://127.0.0.1:10808
可随时 Ctrl+C 中断，再次运行会从断点继续；之后再运行只抓新增 / lastmod 变化的页面。
doodles.py --index 会在下载前自动做同样的增量更新，一般不需要单独运行本脚本。
"""
import sys
import argparse
from utils.doodle_index import DEFAULT_INDEX_FILE
from utils.index_builder import update_index

arg_parser = argparse.ArgumentParser()
arg_parser.add_argument('--proxy', type=str, help='proxy address', default=None)
arg_parser.add_argument('--index_file', type=str, help='index json path', default=DEFAULT_INDEX_FILE)
arg_parser.add_argument('--workers', type=int, help='concurrent requests', default=8)
arg_parser.add_argument('--full', type=int, help='refetch every page', default=0)
args = arg_parser.parse_args()

# 中文 Windows 下输出重定向到文件时默认 GBK，无法编码 emoji
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

if __name__ == '__main__':
    try:
        update_index(args.index_file, proxy=args.proxy, workers=args.workers, full=bool(args.full))
    except KeyboardInterrupt:
        sys.exit(130)
