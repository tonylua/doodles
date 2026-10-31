## 1. download doodles

### install

```bash
uv sync
python -m patchright install chromium

# or with pip:
# pip install scrapling patchright curl-cffi msgspec browserforge tqdm requests pillow
# python -m patchright install chromium
```

`patchright install chromium` is only needed for the browser mode. The recommended index mode below uses plain HTTP requests.

### run (recommended: local index)

The search page API requires a reCAPTCHA token and often returns `null` for automated browsers, so the browser mode frequently ends with 0 images. Index mode avoids it: `build_index.py` reads `sitemap.xml`, the home page and the static doodle pages (no reCAPTCHA), and saves the metadata to `doodles_index.json`. `doodles.py --index` then filters that file locally and downloads the images.

#### step 1: build or update the index

```bash
python build_index.py --proxy=http://127.0.0.1:10808
```

- The first run fetches ~6400 pages and takes about 20 minutes. Press Ctrl+C at any time; the next run continues from where it stopped.
- Later runs only fetch new or changed pages and take a few seconds. **Run it again before each download** so the newest doodles are included. The sitemap can lag behind by weeks, so new doodles are picked up from the home page.
- Pages that failed are retried on the next run.

| arg            | type | desc                   | default              |
| -------------- | ---- | ---------------------- | -------------------- |
| `--proxy`      | str  | proxy address          | None                 |
| `--index_file` | str  | index json path        | `doodles_index.json` |
| `--workers`    | int  | concurrent requests    | 8                    |
| `--full`       | int  | refetch every page     | 0                    |

#### step 2: download

```bash
python doodles.py --index=doodles_index.json --query="topic_tags=halloween" --proxy=http://127.0.0.1:10808
```

Images are saved to `./images/<timestamp>_<keyword>/` together with `images_info.json` and `fail_info.json`. The folder has a `_tmp` suffix while downloading, which is removed when the task finishes.

Supported `--query` keys in index mode (combine them with `&`):

| query                         | matches                                                    |
| ----------------------------- | ---------------------------------------------------------- |
| `topic_tags=halloween`        | doodles tagged with the topic; case and punctuation are ignored, so `Mother's Day` and `Football/Soccer` work |
| `topic_tags=halloween,space`  | doodles tagged with any of the listed topics               |
| `title_like=World Cup 2026`   | titles containing the text (case-insensitive)              |
| `form_tags=interactive game`  | doodles of the given form: `still image`, `animated gif`, `interactive game`, `slideshow`, `video` |
| `topic_tags=halloween&form_tags=interactive game` | both conditions must match                     |

`--only_gif=1`, `--limit` and `--page_start` also work in index mode. Results are sorted newest first.

#### step 3: retry failed downloads

If the summary reports failed images, re-download only the missing ones into the same folder:

```bash
python doodles.py --retry="./images/20261031135739917_halloween" --proxy=http://127.0.0.1:10808
```

### run (browser mode)

Without `--index`, `doodles.py` opens the search page in a stealth browser and reads the results from it. This depends on the reCAPTCHA score and often fails.

```
python doodles.py --query="title_like=Mother's Day" --proxy=http://127.0.0.1:10810 --timeout=180000
```

### arguments

| arg                  | type | desc                                                                      | default                | required |
| -------------------- | ---- | ------------------------------------------------------------------------- | ---------------------- | -------- |
| `--query`            | str  | a query string of doodle like `title_like=foo`, `topic_tags=bar` ... etc. | None                   | √        |
| `--proxy`            | str  | proxy address                                                             | None                   | ×        |
| `--dir`              | str  | output dir                                                                | `./images/<timestamp>` | ×        |
| `--timeout`          | int  | timeout in milliseconds                                                   | 90000                  | ×        |
| `--nextpage_timeout` | int  | timeout in milliseconds                                                   | 30000                  | ×        |
| `--open`             | int  | open browser                                                              | 0                      | ×        |
| `--only_gif`         | int  | only gif                                                                  | 0                      | ×        |
| `--limit`            | int  | total limit                                                               | 999                    | ×        |
| `--page_start`       | int  | start page                                                                | None                   | ×        |
| `--info_file`        | str  | info json file(fail_info.json eg.), skip browser                          | None                   | ×        |
| `--dedupe`           | str  | deduplicate images in specified directory by MD5 hash (standalone mode)   | None                   | ×        |
| `--index`            | str  | query a local index built by `build_index.py`, skip browser               | None                   | ×        |
| `--retry`            | str  | re-download missing images in a finished folder using its `images_info.json` | None                | ×        |
| `--download_timeout` | int  | per-request download timeout in seconds                                   | 10                     | ×        |
| `--download_retries` | int  | extra download attempts after the first                                   | 2                      | ×        |

### deduplicate images

Remove duplicate images from a directory based on MD5 hash:

```bash
python doodles.py --dedupe="./images/20260310175703"
```

This will scan all images in the specified directory, calculate MD5 hashes, and delete duplicate files (keeping the first occurrence).

---

## 2. doodles to video

### install

- win: download ffmpeg and set system PATH
- uv sync
- if on windows, install the font file first

### run

#### Single directory mode

```
python .\trans2video.py [images_dir] [output_video_name]
```

#### example

```
python .\trans2video.py .\images\20250511160708\ "LaborDay.mp4"
```

#### Aggregate mode

Combine multiple topic directories into a single video using `--aggregate`:

```
python .\trans2video.py --aggregate="Games" Output.mp4
```

This will collect all images from directories matching the aggregate topic and its subtopics (e.g., "Games", "Board Games", "Video Games") in the `images/` folder, deduplicate them by MD5 hash, and create a single video.

Available aggregates can be found in `topics_aggregated.json`.
