---
name: duokan-epub-conversion
description: "Convert a novel TXT or prepared book.json into a Duokan-adapted EPUB 2.0 (cover, intro, chapter TOC, afterword) and validate it. Use when asked to 适配多看, 转换成多看格式, 制作 EPUB, or build/regenerate/verify a 《…（多看适配）<YYMMDD>.epub》 in this repository."
---

# Duokan EPUB conversion

Repository root: `/home/shial/Project/duokan_novel` (all paths below are relative to it).

## Read first

- `docs/duokan-book-format.md` — canonical format contract: TXT markers, `book.json` schema, package layout, XHTML/CSS, OPF metadata, NCX, cover, packaging rules, and the full validation matrix.
- `work/epub_builder.py` — generic builder (input `book.json` + cover JPEG).
- `work/validate_epub.py` — the executable definition of "done".
- Reference parsers: `work/prepare_wowoduzun.py` (no volume pages, afterword after `（全书完）`), `work/prepare2.py` (multi-volume, filters ad lines, keeps original chapter numbers).

## Workflow

1. **Locate and inspect the source.** Source TXT normally lives in `uploads/` or the repo root. Confirm it decodes as `gb18030`; inspect head/tail for title, author, `内容简介`, volume markers (`第X卷：卷名`), chapter markers (`第N章 标题`, Arabic or Chinese numerals), and an afterword marker (`（全书完）` or `《书名》附言`).
2. **Write or adapt a preparer** `work/prepare_<book>.py` that outputs `work/<book>/book.json` per the spec. Follow existing scripts' conventions:
   - derive `BASE` from `__file__` (two dirnames up), never from the current working directory;
   - keep original chapter `num` values (duplicates/skips are preserved, never renumbered — the builder's own global `seq` handles file names);
   - keep paragraph text verbatim except stripping leading indentation/full-width spaces and context-markers; never rewrite, condense, or translate prose;
   - keep one non-empty source line = one paragraph; a chapter must have at least one paragraph;
   - put content after `（全书完）` / `《书名》附言` into `afterword` (`title: "附言"`); leave other fields such as `title`/`author`/`intro` derived from the source, not invented.
3. **Prepare the cover.** Render or reuse a `1200×1800` JPEG at `work/<book>/cover.jpg`; `file` must report JPEG and size should stay ≤ 2 MB (validator only warns above that). The cover page is image-only — no overlaid text.
4. **Build:**
   ```bash
   mkdir -p processed
   python3 work/epub_builder.py --book work/<book>/book.json \
     --cover work/<book>/cover.jpg --stage work/<book>/epub_build \
     --out 'processed/<书名>（多看适配）<YYMMDD>.epub'
   ```
   `--stage` is cleared and rebuilt; `--uid` / `--date` optionally override identifier/date. Output goes to `processed/` as `<书名>（多看适配）<YYMMDD>.epub`; `<YYMMDD>` is the 6-digit processing date (year/month/day, e.g. `261230`), and every newly produced deliverable must carry this date suffix. That directory is the upload panel's dedicated 处理好的小说 download list (`--processed-dir`).
5. **Validate** (must exit 0 and print `ERRORS 0`):
   ```bash
   python3 work/validate_epub.py --epub 'processed/<书名>（多看适配）<YYMMDD>.epub' --book work/<book>/book.json
   ```
   Inspect any warnings (`http`/`www.` in book data, oversized cover). Fix the reported data or builder issue — never weaken the validator to make a build pass.
6. **Report** the actual validated numbers: chapter count, paragraph and character totals, manifest/spine/navPoint counts, file size, `ERRORS`/`WARNINGS`.

## Invariants to preserve

- Use `epub_builder.py` for all new books. `work/build_epub.py` is the historical, hard-coded generator for 《武神风暴》 only — do not extend or copy it.
- Builder is stdlib-only and book-agnostic: no hard-coded titles, UIDs, dates, or subjects inside it. Put per-book values in `book.json`.
- Visible text must not contain `http://`, `https://`, or `www.` (validator errors on it).
- Chapter heading defaults to `第N章` and becomes `第N章 标题` only when `title` is non-empty; `heading` overrides both. The validator compares the rendered `<h1>` against the expected heading exactly, so do not add extra `<p>` or `<h1>` text to chapter pages.
- Generated data (`*.txt`, `*.json`, `*.epub`, images) and runtime dirs are ignored by `.gitignore`; commit only source files, and only when the user asks.
- Keep intermediate artifacts under `work/<book>/` (`book.json`, cover, `epub_build/`); the deliverable is `processed/<书名>（多看适配）<YYMMDD>.epub`, always ending with the 6-digit processing-date suffix (e.g. `261230`).

## Troubleshooting

- `empty chapter` / paragraph-count mismatch → parser split clauses wrongly: re-check chapter-marker regex, blank-line collapsing, or ad-line filtering in the preparer; do not edit `book.json` by hand without updating the preparer.
- Heading mismatch → inspect `chapter.heading` in `book.json` vs. the preparer's title cleanup (separator characters, full-width spaces).
- NCX / unlisted-file errors → package listing vs. `OEBPS/` content differs; rebuild with a clean `--stage`.
- If validation cannot pass after fixing data, look for a builder bug and add a targeted fix — do not skip validation.
