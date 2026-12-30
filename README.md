# 多看图书适配工具链

把小说 TXT 解析为结构化数据，生成多看（Duokan）阅读器适配的 EPUB 2.0 电子书（封面、书籍简介、章节目录、附言），
附带合规校验器和一个局域网上传 / 下载面板。仓库只跟踪源代码，文本、JSON、封面与成品 EPUB 属于生成数据，不入库。

## 组成

| 文件 | 作用 |
|---|---|
| [`book_upload_panel.py`](book_upload_panel.py) | 局域网上传 / 下载面板（HTTP 服务，单文件，仅标准库） |
| [`work/epub_builder.py`](work/epub_builder.py) | 通用多看适配 EPUB 构建器，输入 `book.json` + 封面 JPEG |
| [`work/validate_epub.py`](work/validate_epub.py) | 成品校验器：包结构、目录、标题、段落与字符数、元数据 |
| [`work/prepare2.py`](work/prepare2.py) | 《武神风暴》TXT 解析器（多卷本，保留原书章节号，过滤广告行） |
| [`work/prepare_wowoduzun.py`](work/prepare_wowoduzun.py) | 《唯我独尊》TXT 解析器（无卷页、`（全书完）` 拆分附言） |
| [`docs/duokan-book-format.md`](docs/duokan-book-format.md) | 多看图书约定格式 v1：从源文本到 EPUB 的完整规范 |
| `work/build_epub.py`、`work/validate.py`、`work/validate2.py` | 《武神风暴》初版构建 / 校验脚本（历史参考） |
| `work/probe*.py` | 章节探测与缺章补抓（访问 ixdzs.tw，`probe_gap*.py` 需要 `opencc`） |

业务 Skill 存放在 [`skills/`](skills/) 目录（每个 Skill 一个 `<name>/SKILL.md`）。

## 环境要求

- Python 3（`epub_builder.py`、`validate_epub.py`、`book_upload_panel.py` 只用标准库；开发环境为 Python 3.14）
- Linux：面板用 `fcntl` ioctl 枚举网卡地址，启动时自动打印局域网 URL
- 仅 `work/probe_gap.py`、`work/probe_gap2.py` 依赖第三方包 `opencc`（繁简转换）

## 快速开始

以下流程以《唯我独尊》为例；源 TXT 放在 `uploads/` 下（路径硬编码在 `prepare_wowoduzun.py` 顶部 `SRC`，换书时修改）。

```bash
# 1. TXT → book.json
python3 work/prepare_wowoduzun.py

# 2. book.json + 封面 → EPUB（--stage 为解包暂存目录，会被清空重建）
mkdir -p processed
python3 work/epub_builder.py \
  --book work/wowoduzun/book.json \
  --cover work/wowoduzun/cover.jpg \
  --stage work/wowoduzun/epub_build \
  --out 'processed/唯我独尊（多看适配）<YYMMDD>.epub'

# 3. 校验（退出码 0 且 ERRORS 0 即通过）
python3 work/validate_epub.py \
  --epub 'processed/唯我独尊（多看适配）<YYMMDD>.epub' \
  --book work/wowoduzun/book.json
```

`epub_builder.py` 可选参数：`--uid` 覆写 `dc:identifier`（默认由书名 + 作者经 UUID5 生成），`--date` 覆写出版日期（`YYYY-MM-DD`）。

新生成的多看适配成品文件名统一在 `（多看适配）` 后追加 6 位处理日期 `<YYMMDD>`（如 `261230`）。

构建与校验的格式约定（`book.json` 字段、包结构、XHTML/CSS、NCX、封面、打包规则、全部校验项）见
[`docs/duokan-book-format.md`](docs/duokan-book-format.md)，此处不再重复。

## 上传 / 下载面板

```bash
python3 book_upload_panel.py --host 0.0.0.0 --port 8765 --dir uploads \
  --download-dir . --processed-dir processed
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--host` | `0.0.0.0` | 监听地址 |
| `--port` | `8765` | 监听端口 |
| `--dir` | `uploads` | 上传文件保存目录（不存在时创建） |
| `--download-dir` | 上传目录的上级目录 | 额外可下载文件的根目录（生成的 EPUB、源 TXT 等） |
| `--processed-dir` | `processed` | 处理好的小说目录（多看适配 EPUB），在页面上单独列出（不存在时创建） |

启动后终端会打印局域网访问地址（如 `http://192.168.1.62:8765`）。

**接口**

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | 面板页面：拖拽 / 多选上传、进度条、“已上传”、“处理好的小说”与“可下载文件”列表 |
| `GET` | `/api/files` | JSON：`files`（上传目录）、`library`（可下载目录）、`library_same`、`processed`（处理好的小说目录）、`processed_same` |
| `POST` | `/api/upload` | `multipart/form-data`，字段 `files`（可多个）；返回 `saved` / `rejected` 及原因 |
| `GET` / `HEAD` | `/api/download?source=uploads\|library\|processed&name=<文件名>` | 流式下载，支持单段 `Range`（206 / 416） |
| `GET` | `/health` | `{"ok": true}` |

**约束**

- 单文件上限 300 MB，单次请求上限 1 GB；仅允许书籍相关扩展名：`.txt .epub .mobi .azw .azw3 .pdf .zip .rar .7z .cbz .cbr .doc .docx .md .json .html`
- 上传重名自动追加序号（`书名 (1).txt`）；文件名经路径清洗，下载仅服务白名单扩展名的普通文件，符号链接不得越出目录
- 页面与接口无鉴权，只适合在可信局域网内临时使用
