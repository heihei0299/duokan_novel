# 多看图书约定格式（v1）

本约定把两本已完成的示例（`武神风暴`、`唯我独尊`）抽象为一份可遵循、可复现的图文规范：
输入文本 → 中间数据 `book.json` → 多看（Duokan）适配 EPUB 2.0 → 自动校验。

- 可执行的权威实现：[`work/epub_builder.py`](../work/epub_builder.py)（构建）、[`work/validate_epub.py`](../work/validate_epub.py)（校验）
- 参考解析器：[`work/prepare2.py`](../work/prepare2.py)（多卷本）、[`work/prepare_wowoduzun.py`](../work/prepare_wowoduzun.py)（无卷本）
- 两本示例的成品均通过 `validate_epub.py`，结果 `ERRORS 0 / WARNINGS 0`

## 1. 流水线

```
源 TXT（GB18030）
  └─ prepare*.py ──▶ work/<书名>/book.json
                        │
        cover.jpg ──────┤
                        ▼
              work/epub_builder.py
                        │
                        ▼
         processed/<书名>（多看适配）<YYMMDD>.epub
                        │
                        ▼
              work/validate_epub.py
```

| 阶段 | 输入 | 输出 | 要求 |
|---|---|---|---|
| 解析 | 原始 TXT | `book.json` | 正文段落除第 2 节的清洗外不改写，标题与编号忠实原文 |
| 构建 | `book.json` + 封面 JPEG | 成品 EPUB 与暂存目录 | 只使用标准库；暂存目录每次清空重建 |
| 校验 | 成品 EPUB + `book.json` | 报告 + 退出码 | 0 个 error 才算通过 |

成品命名固定为 `<书名>（多看适配）<YYMMDD>.epub`，其中 `<YYMMDD>` 为 6 位处理日期（年/月/日，如 `261230`）；本书系示例的输出位于 `processed/`。

## 2. 源文本（TXT）约定

TXT 是自由文本，不是权威格式；权威数据是 `book.json`。解析器可按以下标记抽取：

- **编码**：整文件 `gb18030` 解码，无 BOM 也能处理。
- **书名**：首部出现 `《书名》` 独占一行（如无则人工指定）。
- **作者**：首部出现 `作者：XXX` / `作者: XXX`（如无则人工指定）。
- **内容简介**：`内容简介` 标题行之后、第一个卷/章标题之前的所有非空行，每行一段；行首全角空格与空白去掉。
- **卷标题**：`第<卷号>卷：<卷名>`，卷号可为中文数字或阿拉伯数字；解析为 `title="第<卷号>卷"`、`name=<卷名>`。
- **章标题**：`第<章号>章<分隔符><标题>`，章号可为中文数字或阿拉伯数字（`零〇一二两三四五六七八九十百千万亿0-9`），允许 `第 12 章`、`第十二章、标题` 等写法。解析为整数 `num` 与纯标题 `title`。
- **正文**：章标题行之后、下一个卷/章/附言标题之前的所有非空行，一行一个段落；行首全角空格去掉。
- **附言**：以下两种来源任选其一，统一生成 `title="附言"`：
  1. `《书名》附言` 独占一行，之后到文件末尾；
  2. 末章段落中出现 `（全书完）` 标记，标记行归末章，之后的段落归附言。
- **丢弃行**（仅营销残留）：以 `====` 开头的行，或含 `更多精校小说`、`zxcs.me` 的行。

## 3. 中间数据约定 `book.json`

UTF-8 编码的单个 JSON 对象。

### 3.1 顶层字段

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `title` | string | 是 | 书名，同时用于标题页、OPF、NCX、`书名` 命名 |
| `author` | string | 是 | 作者，写入 `dc:creator` 与简介页 |
| `intro` | string[] | 是 | 内容简介，一段一条；合并写入 `dc:description`，逐段渲染在简介页 |
| `volumes` | object[] | 是 | 卷数组；至少 1 卷，见 3.2 |
| `afterword` | object | 否 | `{"title": string, "paras": string[]}`；存在时生成单独附言页 |
| `subjects` | string[] | 否 | `dc:subject` 标签；缺省 `["玄幻","东方玄幻","热血"]`（顺序保留） |
| `date` | string | 否 | `YYYY-MM-DD`，写入 `dc:date opf:event="publication"` |

### 3.2 卷与章节

```
volume   = {"title": string, "name": string, "chapters": chapter[]}
chapter  = {"num": int, "title": string, "heading": string, "paras": string[]}
```

| 字段 | 必需 | 说明 |
|---|---|---|
| `volume.title` | 是（可空串） | `""` 表示**无卷页**：该卷章节直接进入导航第一级 |
| `volume.name` | 否 | 卷页第二行标题 |
| `chapter.num` | 是 | 原文编号；不要求从 1 连续（示例《武神风暴》即含重号/跳号） |
| `chapter.title` | 否 | 纯标题；空串表示“第 N 章” |
| `chapter.heading` | 否 | 显示标题；缺省由构建器生成 `第<num>章` +（有标题时）` <标题>` |
| `chapter.paras` | 是 | 段落数组，逐段成 `<p>`；至少 1 段，否则校验报 `empty chapter` |

约束：

- `volumes` 的书写顺序即阅读/导航顺序；`chapters` 亦同。
- 章节的 `num` 不做唯一化或重排；构建器额外注入的 `seq`（从 1 起的全局序号）仅用于文件名与 id，不回写 JSON。
- 简介、正文、附言文本不得含 `http`/`www.` 形式的外链文本，否则校验报错（见 §10）。

### 3.3 最小示例

```json
{
  "title": "示例书名",
  "author": "示例作者",
  "intro": ["第一段简介。", "第二段简介。"],
  "subjects": ["玄幻", "热血"],
  "date": "2024-01-01",
  "volumes": [
    {
      "title": "第一卷",
      "name": "初入江湖",
      "chapters": [
        {"num": 1, "title": "开端", "heading": "第1章 开端",
         "paras": ["正文第一段。", "正文第二段。"]}
      ]
    },
    {
      "title": "",
      "name": "",
      "chapters": [
        {"num": 2, "title": "", "heading": "第2章", "paras": ["正文。"]}
      ]
    }
  ],
  "afterword": {"title": "附言", "paras": ["完本感言。"]}
}
```

## 4. EPUB 包结构

### 4.1 目录树

```
mimetype                        (STORED, 固定内容 application/epub+zip)
META-INF/container.xml          (根文件指向 OEBPS/content.opf)
OEBPS/content.opf               (package 2.0, unique-identifier="BookId")
OEBPS/toc.ncx                   (NCX 2005-1)
OEBPS/Styles/style.css
OEBPS/Images/cover.jpg
OEBPS/Text/cover.xhtml          id=cover       body.cover
OEBPS/Text/info.xhtml           id=info        body.info
OEBPS/Text/vol<seq>.xhtml       id=vol<seq>    body.volume    (仅 title 非空的卷)
OEBPS/Text/ch<seq>.xhtml        id=ch<seq>     body.chapter   (seq 至少 4 位补零，如 ch0001)
OEBPS/Text/afterword.xhtml      id=afterword   body.afterword (存在附言时)
```

### 4.2 id 与文件命名

| 对象 | manifest id | 文件（相对 `OEBPS/`） | media-type |
|---|---|---|---|
| NCX | `ncx` | `toc.ncx` | `application/x-dtbncx+xml` |
| 样式 | `css` | `Styles/style.css` | `text/css` |
| 封面图 | `cover-image` | `Images/cover.jpg` | `image/jpeg` |
| 封面页 | `cover` | `Text/cover.xhtml` | `application/xhtml+xml` |
| 简介页 | `info` | `Text/info.xhtml` | `application/xhtml+xml` |
| 卷 `n` | `vol<n>` | `Text/vol<n>.xhtml` | `application/xhtml+xml` |
| 章 `s` | `ch%04d` | `Text/ch%04d.xhtml` | `application/xhtml+xml` |
| 附言 | `afterword` | `Text/afterword.xhtml` | `application/xhtml+xml` |

`<seq>` 是构建时按 `volumes → chapters` 顺序赋的全局序号，从 1 起，不受章节 `num` 影响。

### 4.3 manifest / spine / guide

- **manifest** 顺序：`ncx`、`css`、`cover-image`、`cover`、`info`，随后逐卷（卷页在前、该卷章节在后），最后 `afterword`。
- **spine** 顺序：`cover`、`info`，随后同上的卷页与章节，最后附言（若有）；`toc="ncx"`。
- **guide**：`type="cover"` → `Text/cover.xhtml`；`type="text"` → 首个章节页（无章节时指向 `Text/info.xhtml`）。
- manifest 必须覆盖 `OEBPS/` 下除 `content.opf` 外的全部文件，不得有遗漏或未引用文件。

## 5. XHTML 与 CSS 约定

### 5.1 页面骨架

所有 XHTML 使用同一模板（UTF-8、XHTML 1.1 DOCTYPE、`xml:lang="zh-CN"`、`<meta http-equiv="Content-Type">`、相对链接 `../Styles/style.css`）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN"
  "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-CN" lang="zh-CN">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<title>…</title>
<link rel="stylesheet" type="text/css" href="../Styles/style.css" />
</head>
<body class="…">…</body>
</html>
```

文本统一清洗后转义：删除控制字符，`\r`/`\n` 折叠为空格，`& < >` 转义（属性值另转义引号）。禁止 `<script>`；禁止出现 U+FFFD 替换符。

### 5.2 页面类型

| 页面 | `body class` | 内容结构 |
|---|---|---|
| 封面 | `cover` | `div.cover > img[src="../Images/cover.jpg"]`，`alt="《书名》封面"` |
| 简介 | `info` | `h1.book-title`（书名）、`p.book-author`（`作者 著`）、`h2.section-title`（内容简介）、`div.intro > p*`（`intro` 逐段）、`p.book-meta`（卷本 `全 N 卷 · 约 X 万字`，无卷页时 `全 N 章 · 约 X 万字`，X=`round(正文字符数/10000)`，不含标题与简介） |
| 卷首页 | `volume` | `h1.volume-title`（卷标题）、`p.volume-name`（卷名，非空时）、`div.volume-rule` |
| 章节页 | `chapter` | `h1.chapter-title`（`heading`）、`p*`（`paras` 逐段）；以 `PS/P/ps/p` 加中英文冒号开头的段落加 `class="note"` |
| 附言页 | `afterword` | `h1.chapter-title`（`afterword.title`）、`p*`（`afterword.paras` 逐段） |

- 章节页至少 1 段（空章校验报错）；附言页段数与 `book.json` 一致即可。
- `<title>`：章节/附言用其标题，封面为 `<书名> · 封面`，简介为书名。

### 5.3 样式表

`OEBPS/Styles/style.css` 随构建器内嵌输出，页面只依赖以下类与元素：

- `body`：正文默认衬线字体栈（Noto Serif CJK SC / Source Han Serif SC / Songti SC / SimSun）、`line-height:1.8`、两端对齐；`p` 首行缩进 `2em`
- `body.chapter, body.afterword`：左右 `5%` 边距；`h1.chapter-title` 居中、下边框 `#d8d0c0`、`page-break-after:avoid`
- `body.info`：左右 `7%`；`.book-title`、`.book-author`、`.section-title`（左侧金色竖线）、`.book-meta`
- `body.volume`：居中，`h1.volume-title` 大字距，`.volume-rule` 金色短横线
- `body.cover`：无页边距，图片宽度 `100%`
- `p.note`：`0.88em`、灰色 `#777`

## 6. OPF 元数据

`package version="2.0" unique-identifier="BookId"`，`metadata` 声明 `dc` 与 `opf` 命名空间：

| 元素 | 取值 |
|---|---|
| `dc:title` | `book.title` |
| `dc:creator` | `opf:role="aut"`，`opf:file-as=book.author`，文本 `book.author` |
| `dc:language` | `zh-CN` |
| `dc:identifier`（`id="BookId"`） | `--uid` 指定；否则 `urn:uuid:` + `uuid5(NAMESPACE_URL, "dsh:duokan:<title>:<author>")`（同书同作者可稳定复现） |
| `dc:date` | 可选；`--date` 优先，其次 `book.date`；`opf:event="publication"` |
| `dc:description` | `intro` 各段以换行拼接 |
| `dc:subject` | `subjects` 逐条，各生成一个元素 |
| `meta name="cover"` | `content="cover-image"` |
| `meta name="generator"` | `DSH Duokan EPUB Builder` |

## 7. NCX 导航

- 根元素：`ncx version="2005-1" xml:lang="zh-CN"`，head 内 `dtb:uid` 必须等于 OPF 的 `dc:identifier`，`dtb:depth` 取实际层级（1 或 2），`dtb:totalPageCount` / `dtb:maxPageNumber` 固定 `0`。
- `docTitle` = 书名，`docAuthor` = 作者。
- `navMap` 第一个 `navPoint` 固定为 **书籍简介**（标签 `书籍简介`，`src="Text/info.xhtml"`，id `np-info`）。
- 之后按阅读顺序生成：
  - 有标题的卷：卷 `navPoint`（`np-vol<n>`，标签为 `卷标题`，卷名非空时追加 `' ' + 卷名`，指向卷页），其子 `navPoint` 为本章节（`np-ch%04d`，标签 `chapter.heading`，指向章节页）；
  - 无标题的卷：其章节以同级 `navPoint` 直接挂在 `navMap` 下。
- 附言若存在，末尾追加 `navPoint`（`np-afterword`，标签 `afterword.title`）。
- `playOrder` 按文档顺序从 1 连续递增；`navPoint` 总数 = `1 + 章节数 + 有标题卷数 + (有附言 ? 1 : 0)`。
- 所有 `content src` 必须指向包内存在的 XHTML 文件。

## 8. 封面

- 单张 JPEG（SOI `FF D8` 开头），放在 `OEBPS/Images/cover.jpg`。
- 参考示例统一为 **1200×1800** 像素，建议体积 < 2 MB（超过 2 MB 校验仅告警）。
- 封面页 `cover.xhtml` 仅包含该图与替代文本，不叠加文字；书名、作者、简介只出现在简介页。

## 9. 打包

- ZIP 首条目必须为 `mimetype`，内容精确为 `application/epub+zip`（无换行），压缩方式 `STORED`。
- 其余条目（`META-INF/container.xml`、`OEBPS/**`）使用 `DEFLATE`（压缩级别 9），按路径排序写入。
- `mimetype` 不得在暂存目录重复出现。ZIP 条目的修改时间取构建时刻，因此同输入可复现**内容与结构**，不保证字节级完全一致。

## 10. 合规校验（可执行定义）

```bash
python3 work/validate_epub.py --epub 'processed/书名（多看适配）<YYMMDD>.epub' --book work/<书名>/book.json
```

退出码 0 且 `ERRORS 0` 为通过；warning 不阻断。校验项：

1. `mimetype` 首位、STORED、内容正确；`container.xml` 非空。
2. manifest id 不重复、对应文件存在；spine 引用全在 manifest 且不重复；`OEBPS/` 下除 `content.opf` 外无未登记文件。
3. OPF `dc:title` / `dc:creator` 与 `book.json` 一致；NCX `dtb:uid` 与 OPF identifier 一致；`playOrder` 连续；navPoint 目标存在；navPoint 数量与公式一致。
4. 每章文件存在且为 XHTML，`body class="chapter"`，首个 `h1` 文本等于 `chapter.heading`，至少 1 个 `<p>`，无 `<script>`。
5. 章节段落数与字符数与 `book.json` 完全一致；附言段落数、字符数、标题一致。
6. XHTML 文件总数 = `2（封面+简介） + 章节数 + 有标题卷数 + (有附言 ? 1 : 0)`。
7. 所有 XHTML 无 `<script>`、无 U+FFFD、可解析；可见文本不含 `http(s)://` 或 `www.`。
8. `cover.jpg` 为 JPEG；guide 引用文件存在。
9. 告警项：封面超过 2,000,000 字节；`book.json` 的简介/正文/附言中含 `http` 或 `www.`。

## 11. 复现步骤

```bash
# 1) 生成中间数据（每本书用自己的解析器；也可手写 book.json）
python3 work/prepare_wowoduzun.py          # → work/wowoduzun/book.json
# 或多卷本：python3 work/prepare2.py        # → work/book.json

# 2) 准备 1200×1800 JPEG 封面
#    保存为 work/<书名>/cover.jpg

# 3) 构建
mkdir -p processed
python3 work/epub_builder.py \
  --book work/wowoduzun/book.json \
  --cover work/wowoduzun/cover.jpg \
  --stage work/wowoduzun/epub_build \
  --out 'processed/唯我独尊（多看适配）<YYMMDD>.epub'

# 4) 校验
python3 work/validate_epub.py \
  --epub 'processed/唯我独尊（多看适配）<YYMMDD>.epub' \
  --book work/wowoduzun/book.json
```

### 两本示例对照

| 项目 | 武神风暴 | 唯我独尊 |
|---|---|---|
| 解析器 | `work/prepare2.py` | `work/prepare_wowoduzun.py` |
| 卷 | 5 卷（均有卷页，`dtb:depth=2`） | 1 卷且 `title=""`（无卷页，`dtb:depth=1`） |
| 章节 | 2654 章（编号含重复与跳号，按原书保留） | 956 章（编号 1–956 连续） |
| 段落 / 字符 | 164,001 / 7,581,570 | 54,409 / 2,888,489 |
| 附言 | 6 段 | 7 段（`（全书完）` 之后） |
| manifest / spine / navPoint | 2665 / 2662 / 2661 | 962 / 959 / 958 |
| 成品大小 | 13,664,729 B | 4,925,647 B |
| 校验结果 | ERRORS 0 / WARNINGS 0 | ERRORS 0 / WARNINGS 0 |

> 注：《武神风暴》初版由 `work/build_epub.py` 构建（日期、主题、UUID 为固定值），其包结构与通用构建器输出等价；新书统一使用 `wowoduzun` 一行所示的通用流程。
