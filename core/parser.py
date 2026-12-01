"""flomo 导出数据解析器。

flomo 官方导出格式是一个 zip，内含 `biji.html`（以及 `file/` 附件目录）。
每条备忘录在 HTML 里的结构大致是：

    <div class="memo">
      <div class="time">2024-11-17 21:32:10</div>
      <div class="content">
        <p>正文……</p>
        <a class="tag">#产品/增长</a>
      </div>
      <img src="file/xxx.jpg">
    </div>

本模块用标准库 html.parser 构建轻量 DOM，不依赖 bs4/lxml，
并对标签、时间、ID、图片、引用做兼容处理。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from datetime import datetime
from typing import Iterable, Iterator, Optional

# --------------------------------------------------------------------------
# 轻量 DOM
# --------------------------------------------------------------------------

VOID_TAGS = {
    "br", "img", "hr", "input", "meta", "link", "source", "area", "base",
    "col", "embed", "param", "track", "wbr",
}

BLOCK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "blockquote", "pre", "section",
    "article", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "hr",
}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: Optional[dict] = None, parent=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list = []
        self.parent = parent

    # -- helpers ---------------------------------------------------------
    def classes(self) -> set[str]:
        raw = self.attrs.get("class") or ""
        return {c for c in raw.split() if c}

    def get(self, key: str, default: str = "") -> str:
        return self.attrs.get(key, default) or default

    def iter(self) -> Iterator["Node"]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.iter()

    def text(self) -> str:
        return _text_of(self)

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<Node {self.tag} {self.attrs.get('class', '')!r} children={len(self.children)}>"


class _DOMBuilder(__import__("html.parser", fromlist=["HTMLParser"]).HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]
        self._raw = None  # script/style 内容跳过

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)
        if tag in ("script", "style"):
            self._raw = tag

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._raw = None
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self._raw:
            return
        if data.strip():
            self.stack[-1].children.append(data)

    def error(self, message):  # pragma: no cover
        pass


def parse_html(html: str) -> Node:
    builder = _DOMBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def _text_of(node: Node, skip_tags: bool = True) -> str:
    parts: list[str] = []

    def walk(n: Node):
        for child in n.children:
            if isinstance(child, str):
                parts.append(child)
            elif isinstance(child, Node):
                if child.tag in ("script", "style"):
                    continue
                if skip_tags and "tag" in child.classes():
                    continue
                block = child.tag in BLOCK_TAGS
                if block:
                    parts.append("\n")
                walk(child)
                if child.tag == "br":
                    parts.append("\n")
                elif block:
                    parts.append("\n")

    walk(node)
    text = "".join(parts)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _iter_divs(root: Node) -> Iterator[Node]:
    for node in root.iter():
        if node.tag == "div":
            yield node


# --------------------------------------------------------------------------
# 字段抽取
# --------------------------------------------------------------------------

DATE_RE = re.compile(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})")
TIME_RE = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")
TAG_RE = re.compile(r"(?<![&\w])#([^\s#，。！？、；：,.!?;:]+)")
ID_RE = re.compile(r"memo_id=([A-Za-z0-9_-]+)")

DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y/%m/%d",
    "%Y年%m月%d日 %H:%M:%S",
    "%Y年%m月%d日",
)


def parse_datetime(text: str) -> Optional[datetime]:
    if not text:
        return None
    text = text.strip().replace("T", " ").replace("Z", "")
    # 去掉毫秒 / 时区尾巴
    text = re.sub(r"\.\d+", "", text)
    text = re.sub(r"[+-]\d{2}:?\d{2}$", "", text)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    m = DATE_RE.search(text)
    if m:
        y, mo, d = (int(x) for x in m.groups())
        t = TIME_RE.search(text)
        hh, mm, ss = (int(t.group(1)), int(t.group(2)), int(t.group(3) or 0)) if t else (0, 0, 0)
        try:
            return datetime(y, mo, d, hh, mm, ss)
        except ValueError:
            return None
    return None


def clean_tag(tag: str) -> str:
    tag = tag.strip().lstrip("#").strip()
    tag = tag.strip("，。！？、；：,.!?;:）)】]\"'“”‘’")
    return tag


def extract_tags_from_text(text: str) -> list[str]:
    return [clean_tag(t) for t in TAG_RE.findall(text) if clean_tag(t)]


def strip_tags_from_text(text: str) -> str:
    text = TAG_RE.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def count_cjk(text: str) -> int:
    """中文按字计，英文按词计。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’._-]*", text))
    return cjk + latin


def _memo_nodes(root: Node) -> list[Node]:
    exact = [d for d in _iter_divs(root) if "memo" in d.classes()]
    if exact:
        return exact

    # 兼容 class 名变化：同时含有 time 与 content 后代 div，
    # 且内部没有更小的同类容器（避免把整天的包裹层当成一条笔记）
    def is_memo_like(node: Node) -> bool:
        return any("time" in k.classes() for k in node.iter()) and any(
            "content" in k.classes() for k in node.iter()
        )

    fallback: list[Node] = []
    for d in _iter_divs(root):
        if not is_memo_like(d):
            continue
        if any(is_memo_like(k) for k in d.iter() if k.tag == "div"):
            continue
        fallback.append(d)
    return fallback


def _first_child_by_class(node: Node, cls: str) -> Optional[Node]:
    for child in node.iter():
        if cls in child.classes():
            return child
    return None


def _extract_memo(node: Node, index: int) -> Optional[dict]:
    time_node = _first_child_by_class(node, "time")
    content_node = _first_child_by_class(node, "content")
    if content_node is None:
        content_node = node

    created = parse_datetime(time_node.text() if time_node else "")
    if created is None:
        # 有些导出把时间放在 data-time 属性
        created = parse_datetime(node.get("data-time") or node.get("data-created-at"))

    raw_text = _text_of(content_node)
    inline_tags = extract_tags_from_text(raw_text)
    raw_text = strip_tags_from_text(raw_text)
    if not raw_text and created is None:
        return None

    tag_texts = []
    for el in node.iter():
        if el.tag == "a" and "tag" in el.classes():
            tag_texts.append(el.text())
    for el in node.iter():
        for cls in el.classes():
            if cls in ("tag", "tags") and el.tag != "a":
                tag_texts.append(el.text())

    tags: list[str] = []
    for chunk in tag_texts:
        for piece in re.split(r"[\s,，、]+", chunk):
            t = clean_tag(piece)
            if t and "/" in t or (t and not re.fullmatch(r"\d+", t)):
                if t:
                    tags.append(t)
    tags.extend(inline_tags)

    # 去重，保序
    seen = set()
    tags = [t for t in tags if not (t in seen or seen.add(t))]

    # ID：优先 memo_id 链接，其次 data-id，最后内容哈希
    memo_id = node.get("data-id") or node.get("data_id") or node.get("id")
    if not memo_id:
        for a in node.iter():
            href = a.get("href", "")
            m = ID_RE.search(href)
            if m:
                memo_id = m.group(1)
                break
    stamp = created.strftime("%Y-%m-%d %H:%M:%S") if created else ""
    if not memo_id:
        memo_id = "gen_" + hashlib.sha1(f"{stamp}|{raw_text}".encode()).hexdigest()[:14]

    images = sum(1 for el in node.iter() if el.tag == "img")
    refs = sum(1 for el in node.iter() if el.tag == "a" and "reference" in el.classes())

    return {
        "id": str(memo_id),
        "created_at": stamp,
        "content": raw_text,
        "tags": tags,
        "images": images,
        "refs": refs,
        "chars": count_cjk(raw_text),
        "source": node.get("data-source") or "",
    }


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------

def _dedupe_ids(memos: list[dict]) -> list[dict]:
    """同一秒写入相同内容时哈希会撞车，这里补一个稳定后缀。"""
    seen: dict[str, int] = {}
    for memo in memos:
        mid = memo["id"]
        if mid in seen:
            seen[mid] += 1
            memo["id"] = f"{mid}_{seen[mid]}"
        else:
            seen[mid] = 1
    return memos


def parse_html_text(html: str) -> list[dict]:
    root = parse_html(html)
    memos = []
    for i, node in enumerate(_memo_nodes(root)):
        memo = _extract_memo(node, i)
        if memo:
            memos.append(memo)
    memos.sort(key=lambda m: (m["created_at"], m["id"]))
    return _dedupe_ids(memos)


def parse_json_data(data) -> list[dict]:
    items = data if isinstance(data, list) else data.get("memos") or data.get("data") or []
    memos = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        content = item.get("content") or item.get("text") or ""
        content = strip_tags_from_text(content) if "<" in content else strip_tags_from_text(content)
        created = item.get("created_at") or item.get("created") or item.get("time") or ""
        dt = parse_datetime(str(created))
        tags = item.get("tags") or []
        if isinstance(tags, str):
            tags = [clean_tag(t) for t in re.split(r"[\s,，、]+", tags)]
        tags = [clean_tag(t) for t in tags]
        tags = [t for t in tags if t]
        tags += extract_tags_from_text(content)
        seen, uniq = set(), []
        for t in tags:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        memo_id = item.get("id") or item.get("slug") or "gen_" + hashlib.sha1(
            f"{created}|{content}".encode()
        ).hexdigest()[:14]
        memos.append(
            {
                "id": str(memo_id),
                "created_at": dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "",
                "content": content,
                "tags": uniq,
                "images": len(item.get("files") or []) if isinstance(item.get("files"), list) else 0,
                "refs": 0,
                "chars": count_cjk(content),
                "source": item.get("source") or "",
            }
        )
    memos.sort(key=lambda m: (m["created_at"], m["id"]))
    return _dedupe_ids(memos)


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _find_html_in_dir(path: str) -> Optional[str]:
    candidates = []
    for name in os.listdir(path):
        full = os.path.join(path, name)
        if os.path.isfile(full) and name.lower().endswith((".html", ".htm")):
            candidates.append(full)
    if not candidates:
        return None
    # 优先 biji.html，其次体积最大的
    candidates.sort(key=lambda p: (os.path.basename(p).lower() != "biji.html", -os.path.getsize(p)))
    return candidates[0]


def parse_file(path: str) -> dict:
    """解析导出文件，返回 {memos, source_kind, html_dir, warnings}。"""
    path = os.path.abspath(path)
    warnings: list[str] = []
    html_dir = None

    if path.lower().endswith(".zip"):
        # 只读取压缩包里的 HTML，不解压图片/录音（导出包常见 200MB+，附件对分析无用）
        with zipfile.ZipFile(path) as zf:
            names = [
                n for n in zf.namelist()
                if n.lower().endswith((".html", ".htm")) and not n.startswith("__MACOSX")
            ]
            if not names:
                raise ValueError("压缩包中没有找到 HTML 文件（通常是 biji.html 或「xx的笔记.html」）")
            names.sort(key=lambda n: (not n.lower().endswith("biji.html"), -zf.getinfo(n).file_size))
            page = names[0]
            memos = parse_html_text(_decode(zf.read(page)))
    elif path.lower().endswith((".html", ".htm")):
        html_dir = os.path.dirname(path)
        memos = parse_html_text(_decode(open(path, "rb").read()))
    elif path.lower().endswith(".json"):
        memos = parse_json_data(json.load(open(path, "r", encoding="utf-8")))
    else:
        raise ValueError(f"不支持的文件类型：{os.path.splitext(path)[1] or path}")

    if not memos:
        raise ValueError("没有解析到任何笔记，请确认这是 flomo 的导出文件（HTML 或 zip）")

    if not any(m["created_at"] for m in memos):
        warnings.append("部分笔记缺少时间信息，已按导入顺序排序")

    return {
        "memos": memos,
        "source_kind": "zip" if path.lower().endswith(".zip") else os.path.splitext(path)[1].lstrip("."),
        "html_dir": html_dir,
        "warnings": warnings,
    }
