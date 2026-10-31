## 1. 下载 doodles

### 安装

```bash
uv sync
python -m patchright install chromium   # 仅浏览器模式需要
```

### 下载

```bash
python doodles.py --query="topic_tags=halloween" --proxy=http://127.0.0.1:10808
```

- 下载前会自动更新本地索引 `doodles_index.json`。首次构建约 20 分钟，可 Ctrl+C 中断，下次续上；之后只需几秒。
- 图片保存在 `./images/<时间戳>_<关键字>/`。

`--query` 写法：

| 写法 | 含义 |
| --- | --- |
| `topic_tags=halloween` | 按主题，忽略大小写和标点 |
| `topic_tags=halloween,space` | 满足任一主题 |
| `title_like=World Cup 2026` | 标题包含该文字 |
| `form_tags=animated gif` | 按形式：`still image` / `animated gif` / `interactive game` / `slideshow` / `video` |
| `topic_tags=halloween&form_tags=video` | 同时满足 |

### 重新下载失败的图片

```bash
python doodles.py --retry="./images/20261031135739917_halloween" --proxy=http://127.0.0.1:10808
```

### 去重

```bash
python doodles.py --dedupe="./images/20261031135739917_halloween"
```

### 常用参数

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `--query` | 查询条件，见上表 | |
| `--proxy` | 代理地址 | |
| `--update_index` | 下载前是否更新索引 | 1 |
| `--browser` | 改用浏览器打开搜索页（常因 reCAPTCHA 失败） | 0 |
| `--only_gif` | 只下载 gif | 0 |
| `--limit` | 最多下载张数 | 999 |
| `--dir` | 输出目录 | `./images` |
| `--retry` | 对已有目录补下载缺失图片 | |
| `--dedupe` | 按 MD5 删除目录中的重复图片 | |

完整参数见 `python doodles.py -h`。也可以单独运行 `python build_index.py --proxy=...` 提前建好索引。

---

## 2. 生成视频

### 安装

- 下载 ffmpeg 并加入 PATH
- `uv sync`
- Windows 下先安装字体文件 `sounso.ttf`

### 单个目录

```bash
python trans2video.py ./images/20261031135739917_halloween "Halloween.mp4"
```

### 合并多个主题

```bash
python trans2video.py --aggregate="Games" Games.mp4
```

把 `images/` 下属于该主题及其子主题的目录合并成一个视频，自动去重。可用主题见 `topics_aggregated.json`。
