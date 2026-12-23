"""Multi-encoding TXT, pure-stdlib EPUB, and chapter-directory ingestion."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from styleforge.models import Chapter

CANDIDATE_ENCODINGS: tuple[str, ...] = (
    "utf-8-sig",
    "utf-8",
    "gb18030",
    "gbk",
    "big5",
    "utf-16",
)

CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:正文\s*)?"
    r"(?:"
    r"第[零一二三四五六七八九十百千万两〇0-9]{1,9}[章回节卷集部篇]"
    r"|序章|楔子|引子|尾声|番外[^\n]{0,20}"
    r"|(?:Chapter|CHAPTER)\s+\d+"
    r")(?:[\s：:·\-—\.\u3000][^\n]{0,50})?\s*$"
)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.strip() for line in text.split("\n")]
    # Collapse runs of blank lines while keeping paragraph breaks
    cleaned: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if not blank and cleaned:
                cleaned.append("")
                blank = True
        else:
            cleaned.append(line)
            blank = False
    return "\n".join(cleaned).strip()


def read_text_auto_encoding(path: Path) -> tuple[str, str]:
    """Read a text file by trying common Chinese/Unicode encodings strictly."""
    raw = path.read_bytes()
    for enc in CANDIDATE_ENCODINGS:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


class _EpubHtmlExtractor(HTMLParser):
    """Minimal stdlib HTML-to-paragraphs extractor for EPUB XHTML documents."""

    BLOCK_TAGS = {
        "p",
        "div",
        "br",
        "li",
        "blockquote",
        "section",
        "article",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
    }
    HEADING_TAGS = {"h1", "h2", "h3", "title"}
    SKIP_TAGS = {"script", "style", "nav"}

    def __init__(self) -> None:
        super().__init__()
        self.paragraphs: list[str] = []
        self.headings: list[str] = []
        self._buf: list[str] = []
        self._heading_buf: list[str] = []
        self._in_heading = False
        self._skip_depth = 0

    def _flush_buf(self) -> None:
        text = "".join(self._buf).strip()
        if text:
            self.paragraphs.append(html.unescape(text))
        self._buf.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in self.BLOCK_TAGS:
            self._flush_buf()
        if tag in self.HEADING_TAGS:
            self._in_heading = True
            self._heading_buf.clear()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in self.HEADING_TAGS and self._in_heading:
            title = "".join(self._heading_buf).strip()
            if title:
                self.headings.append(html.unescape(title))
            self._in_heading = False
            self._heading_buf.clear()
        if tag in self.BLOCK_TAGS:
            self._flush_buf()

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        cleaned = re.sub(r"[ \t]+", " ", data)
        if self._in_heading:
            self._heading_buf.append(cleaned)
        self._buf.append(cleaned)

    def finalize(self) -> tuple[str, str]:
        self._flush_buf()
        title = self.headings[0] if self.headings else ""
        # Avoid repeating heading as first paragraph if identical
        paras = list(self.paragraphs)
        if title and paras and paras[0].strip() == title.strip():
            paras = paras[1:]
        return title, normalize_text("\n".join(paras))


def _assign_positions_and_eras(chapters: list[Chapter]) -> list[Chapter]:
    total = sum(ch.char_count for ch in chapters) or 1
    running = 0
    for idx, ch in enumerate(chapters, start=1):
        ch.index = idx
        midpoint = running + ch.char_count / 2.0
        ratio = midpoint / total
        ch.position_ratio = round(ratio, 4)
        if ratio < 0.25:
            ch.era = "early"
        elif ratio < 0.70:
            ch.era = "middle"
        else:
            ch.era = "late"
        running += ch.char_count
    return chapters


def split_chapters(raw_text: str, fallback_chunk_chars: int = 3500) -> list[Chapter]:
    """Split raw novel text into chapters using heading regex or fixed-size windows."""
    normalized = normalize_text(raw_text)
    if not normalized:
        return []

    lines = normalized.split("\n")
    heading_indices: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        if len(line) <= 60 and CHAPTER_HEADING_RE.match(line):
            heading_indices.append((i, line.strip()))

    chapters: list[Chapter] = []
    if len(heading_indices) >= 2:
        # Optional preface before first chapter heading
        first_idx = heading_indices[0][0]
        if first_idx > 0:
            preface = "\n".join(lines[:first_idx]).strip()
            if count_cjk(preface) >= 200:
                chapters.append(
                    Chapter(
                        index=0,
                        title="序言",
                        text=preface,
                        char_count=count_cjk(preface),
                    )
                )
        for pos, (line_idx, heading) in enumerate(heading_indices):
            end_idx = (
                heading_indices[pos + 1][0]
                if pos + 1 < len(heading_indices)
                else len(lines)
            )
            body = "\n".join(lines[line_idx + 1 : end_idx]).strip()
            if not body:
                continue
            cjk_len = count_cjk(body)
            if cjk_len < 30:
                continue
            chapters.append(
                Chapter(
                    index=0,
                    title=heading,
                    text=body,
                    char_count=cjk_len,
                )
            )

    if not chapters:
        # Fallback: chunk by paragraphs into uniform reading segments
        paragraphs = [p for p in lines if p.strip()]
        buf: list[str] = []
        buf_chars = 0
        chunk_idx = 1
        for para in paragraphs:
            p_len = count_cjk(para) or len(para)
            if buf and buf_chars + p_len > fallback_chunk_chars:
                body = "\n".join(buf)
                chapters.append(
                    Chapter(
                        index=0,
                        title=f"分节 {chunk_idx}",
                        text=body,
                        char_count=count_cjk(body) or len(body),
                    )
                )
                buf = [para]
                buf_chars = p_len
                chunk_idx += 1
            else:
                buf.append(para)
                buf_chars += p_len
        if buf:
            body = "\n".join(buf)
            chapters.append(
                Chapter(
                    index=0,
                    title=f"分节 {chunk_idx}",
                    text=body,
                    char_count=count_cjk(body) or len(body),
                )
            )

    return _assign_positions_and_eras(chapters)


def parse_epub(path: Path) -> tuple[str, list[Chapter]]:
    """Parse an EPUB archive using Python stdlib only, honoring OPF spine order."""
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        opf_path = ""
        if "META-INF/container.xml" in names:
            container_xml = zf.read("META-INF/container.xml")
            root = ET.fromstring(container_xml)
            for elem in root.iter():
                if elem.tag.endswith("rootfile") and "full-path" in elem.attrib:
                    opf_path = elem.attrib["full-path"]
                    break
        if not opf_path:
            for name in sorted(names):
                if name.lower().endswith(".opf"):
                    opf_path = name
                    break

        book_title = path.stem
        ordered_files: list[str] = []

        if opf_path and opf_path in names:
            opf_dir = str(Path(opf_path).parent)
            opf_root = ET.fromstring(zf.read(opf_path))
            manifest: dict[str, str] = {}
            for elem in opf_root.iter():
                tag = elem.tag.split("}")[-1].lower()
                if tag == "title" and elem.text and elem.text.strip():
                    book_title = elem.text.strip()
                elif tag == "item" and "id" in elem.attrib and "href" in elem.attrib:
                    href = elem.attrib["href"]
                    full = href if opf_dir in ("", ".") else f"{opf_dir}/{href}"
                    manifest[elem.attrib["id"]] = full
                elif tag == "itemref" and "idref" in elem.attrib:
                    target = manifest.get(elem.attrib["idref"])
                    if target and target in names:
                        ordered_files.append(target)

        if not ordered_files:
            ordered_files = sorted(
                n
                for n in names
                if n.lower().endswith((".xhtml", ".html", ".htm"))
                and "nav" not in n.lower()
                and "toc" not in n.lower()
            )

        chapters: list[Chapter] = []
        for member in ordered_files:
            raw_bytes = zf.read(member)
            try:
                content = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                content = raw_bytes.decode("gb18030", errors="replace")
            parser = _EpubHtmlExtractor()
            parser.feed(content)
            title, body = parser.finalize()
            cjk_len = count_cjk(body)
            if cjk_len < 15:
                continue

            # If a single XHTML file packs multiple chapters, split them
            inner_chapters = split_chapters(body)
            if len(inner_chapters) > 1 and CHAPTER_HEADING_RE.match(inner_chapters[0].title):
                chapters.extend(inner_chapters)
            else:
                chapters.append(
                    Chapter(
                        index=0,
                        title=title or f"章节 {len(chapters) + 1}",
                        text=body,
                        char_count=cjk_len,
                    )
                )

    return book_title, _assign_positions_and_eras(chapters)


def _natural_sort_key(path: Path) -> list[int | str]:
    parts = re.split(r"(\d+)", path.name)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def load_novel(path: Path | str) -> tuple[str, list[Chapter], str]:
    """Load a novel from TXT, EPUB, MD, or a directory of chapter files.

    Returns (novel_title, chapters, source_format_info).
    """
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"未找到小说路径: {target}")

    if target.is_dir():
        files = sorted(
            [p for p in target.iterdir() if p.is_file() and p.suffix.lower() in {".txt", ".md"}],
            key=_natural_sort_key,
        )
        chapters: list[Chapter] = []
        for f in files:
            text, _ = read_text_auto_encoding(f)
            clean = normalize_text(text)
            cjk_len = count_cjk(clean)
            if cjk_len < 30:
                continue
            lines = clean.split("\n")
            title = f.stem
            body = clean
            if lines and CHAPTER_HEADING_RE.match(lines[0]):
                title = lines[0]
                body = "\n".join(lines[1:]).strip() or clean
            chapters.append(
                Chapter(
                    index=0,
                    title=title,
                    text=body,
                    char_count=count_cjk(body) or len(body),
                )
            )
        return target.name, _assign_positions_and_eras(chapters), "directory"

    suffix = target.suffix.lower()
    if suffix == ".epub":
        title, chapters = parse_epub(target)
        return title, chapters, "epub"

    raw_text, encoding = read_text_auto_encoding(target)
    chapters = split_chapters(raw_text)
    return target.stem, chapters, f"txt({encoding})"
