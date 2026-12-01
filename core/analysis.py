"""把笔记集合计算成看板所需的全部指标。

输入：store.load_memos() 的结果
输出：可直接 JSON 序列化的 dict（前端只负责画图）
"""

from __future__ import annotations

import math
import os
import re
import warnings
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Iterable

warnings.filterwarnings("ignore", category=SyntaxWarning)

import jieba  # noqa: E402
import jieba.posseg as pseg  # noqa: E402

jieba.setLogLevel(60)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

STOPWORDS = set(
    """
    的 了 是 在 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好 自己
    这 那 这个 那个 这些 那些 什么 怎么 为什么 可以 可能 应该 需要 觉得 认为 知道 感觉
    今天 昨天 明天 现在 时候 时间 一直 已经 还是 但是 而且 因为 所以 如果 虽然 然后
    还是 就是 不是 没有 我们 他们 她们 你们 它 这个 这样 那样 这里 那里 这么 那么
    一点 一些 一下 一起 一样 一种 一次 一直 一定 一般 非常 特别 真的 其实 确实 当然
    也许 大概 应该 必须 能够 想要 希望 开始 结束 继续 发现 看到 想到 记下 记录 笔记
    东西 事情 问题 地方 方面 情况 状态 结果 原因 方式 方法 过程 之后 之前 以后 以前
    以及 或者 并且 不过 而是 只是 还有 没有 就是 这个 那个 自己 别人 大家
    时候 一点 有点 比较 更加 越来越 突然 终于 总是 经常 很少 几乎 完全 基本
    文章 内容 部分 世界 生活 工作 今天 每天 这次 那次 一次 两次
    """.split()
)

# 单字或过于宽泛的词不参与词云
EXTRA_STOP = {"这个", "那个", "什么", "怎么", "因为", "所以", "但是", "如果", "就是", "不是",
              "事实", "现象", "结论", "对方", "数字", "东西",
              "https", "http", "www", "com", "html"}

KEEP_FLAGS = ("n", "vn", "eng", "nz", "nr", "ns", "nt", "an")


def _dt(s: str) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return None


def _month_key(d: datetime) -> str:
    return d.strftime("%Y-%m")


def _month_range(start: datetime, end: datetime) -> list[str]:
    months = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return months


def _shift_month(key: str, delta: int) -> str:
    y, m = map(int, key.split("-"))
    m += delta
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def _streaks(dayset: set) -> tuple[int, int, str | None]:
    """dayset 是 datetime.date 的集合。返回（最长连续, 当前连续, 最后一天）。"""
    if not dayset:
        return 0, 0, None
    days = sorted(dayset)
    longest = 1
    run = 1
    for prev, cur in zip(days, days[1:]):
        if (cur - prev).days == 1:
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    current = 0
    cursor = days[-1]
    while cursor in dayset:
        current += 1
        cursor -= timedelta(days=1)
    return longest, current, days[-1].strftime("%Y-%m-%d")


def _split_topics(tags: Iterable[str]) -> list[tuple[str, str]]:
    """把 #产品/增长 拆成 (一级, 二级)，返回可挂载的路径。"""
    out = []
    for tag in tags:
        parts = [p for p in tag.split("/") if p]
        if not parts:
            continue
        if len(parts) == 1:
            out.append((parts[0], ""))
        else:
            for i in range(len(parts) - 1):
                out.append(("/".join(parts[: i + 1]), parts[i + 1]))
    return out


def _scan_notes(memos: list[dict]):
    """一次分词，同时得到「每条笔记的名词集合」和「情绪命中」。"""
    from .lexicon import NEGATIONS, NEGATIVE, POSITIVE

    per_note_words: list[set[str]] = []
    emotion: list[tuple[int, int]] = []
    pos_words: Counter = Counter()
    neg_words: Counter = Counter()

    for memo in memos:
        words: set[str] = set()
        tokens: list[str] = []
        for token, flag in pseg.cut(memo["content"]):
            if flag == "eng":
                token = token.lower()
            tokens.append(token)
            if len(token) < 2 or token in STOPWORDS or token in EXTRA_STOP:
                continue
            if not (flag.startswith("n") or flag in ("vn", "eng", "an")):
                continue
            if token.isdigit() or (CJK_RE.match(token) and len(token) > 6):
                continue
            words.add(token)
        per_note_words.append(words)

        pos = neg = 0
        for i, token in enumerate(tokens):
            if token in POSITIVE:
                if i > 0 and tokens[i - 1] in NEGATIONS:
                    neg += 1
                    neg_words["不" + token] += 1
                else:
                    pos += 1
                    pos_words[token] += 1
            elif token in NEGATIVE:
                if i > 0 and tokens[i - 1] in NEGATIONS:
                    pos += 1
                    pos_words["不" + token] += 1
                else:
                    neg += 1
                    neg_words[token] += 1
        emotion.append((pos, neg))

    return per_note_words, emotion, pos_words, neg_words


def _keywords(memos: list[dict], per_note_words: list[set[str]], doc_freq: Counter, top_n: int = 80) -> dict:
    """按「出现在多少条笔记里」统计关键词，避免长笔记刷屏。"""
    ranked = [w for w, c in doc_freq.most_common(400) if c >= 2][:top_n]

    # 月度趋势
    month_counts: dict[str, Counter] = defaultdict(Counter)
    for memo, words in zip(memos, per_note_words):
        d = _dt(memo["created_at"])
        if not d:
            continue
        mk = _month_key(d)
        for w in words:
            month_counts[mk][w] += 1

    if month_counts:
        keys = sorted(month_counts)
        months = _month_range(
            datetime.strptime(keys[0], "%Y-%m"), datetime.strptime(keys[-1], "%Y-%m")
        )
    else:
        months = []
    trend_words = ranked[:8]
    series = [
        {"name": w, "data": [month_counts[m].get(w, 0) for m in months]}
        for w in trend_words
    ]

    # 新晋关键词：近 90 天出现，前 90 天没有
    anchor = max((_dt(m["created_at"]) for m in memos if _dt(m["created_at"])), default=None)
    fresh = []
    if anchor:
        recent_start = anchor - timedelta(days=90)
        prev_start = anchor - timedelta(days=180)
        recent, prev = Counter(), Counter()
        for memo, words in zip(memos, per_note_words):
            d = _dt(memo["created_at"])
            if not d:
                continue
            if d >= recent_start:
                recent.update(words)
            elif d >= prev_start:
                prev.update(words)
        fresh = [
            {"name": w, "count": c}
            for w, c in recent.most_common(200)
            if c >= 3 and prev.get(w, 0) == 0
        ][:8]

    return {
        "cloud": [{"name": w, "value": doc_freq[w]} for w in ranked[:70]],
        "top": [{"name": w, "count": doc_freq[w]} for w in ranked[:12]],
        "trend": {"months": months, "series": series},
        "fresh": fresh,
    }


def _emotion(memos: list[dict], dates: list[datetime], emotion: list[tuple[int, int]],
             pos_words: Counter, neg_words: Counter, months: list[str]) -> dict:
    scores: list[float | None] = []
    monthly: dict[str, list[float]] = defaultdict(list)
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

    for memo, d, (pos, neg) in zip(memos, dates, emotion):
        hits = pos + neg
        if hits == 0:
            scores.append(None)
            continue
        score = (pos - neg) / hits
        scores.append(score)
        mk = _month_key(d)
        monthly[mk].append(score)
        cls = 0 if score > 0.15 else (1 if score < -0.15 else 2)
        counts[mk][cls] += 1

    # 一个月至少 3 条有情绪信号的笔记才计入曲线，避免单条笔记把趋势拉满
    index = []
    for mk in months:
        vals = monthly.get(mk) or []
        index.append(round(sum(vals) / len(vals) * 100) if len(vals) >= 3 else None)

    ma = []
    for i in range(len(months)):
        window = [v for v in index[max(0, i - 2): i + 1] if v is not None]
        ma.append(round(sum(window) / len(window)) if window else None)

    signal_scores = [s for s in scores if s is not None]
    overall = round(sum(signal_scores) / len(signal_scores) * 100) if signal_scores else 0

    recent = {"month": "", "index": None, "pos": 0, "neg": 0, "neutral": 0, "volume": 0, "signals": 0}
    for i in range(len(months) - 1, -1, -1):
        mk = months[i]
        if index[i] is None:
            continue
        c = counts.get(mk, [0, 0, 0])
        recent = {
            "month": mk,
            "index": index[i],
            "pos": c[0],
            "neg": c[1],
            "neutral": c[2],
            "signals": sum(c),
            "volume": sum(1 for d in dates if _month_key(d) == mk),
            "ma": ma[i],
        }
        break

    return {
        "months": months,
        "index": index,
        "ma": ma,
        "pos": [counts.get(m, [0, 0, 0])[0] for m in months],
        "neg": [counts.get(m, [0, 0, 0])[1] for m in months],
        "neutral": [counts.get(m, [0, 0, 0])[2] for m in months],
        "overall": overall,
        "recent": recent,
        "top_pos": [{"word": w, "count": c} for w, c in pos_words.most_common(8)],
        "top_neg": [{"word": w, "count": c} for w, c in neg_words.most_common(8)],
    }


def _monthly_keywords(memos: list[dict], dates: list[datetime],
                      per_note_words: list[set[str]], doc_freq: Counter,
                      heatmap_months: int = 18, top_words: int = 14) -> dict:
    """每月提取当月「相对突出」的关键词（TF-IDF：当月频次 × 全局稀有度）。"""
    total_notes = len(memos)
    by_month: dict[str, list[set[str]]] = defaultdict(list)
    for d, words in zip(dates, per_note_words):
        by_month[_month_key(d)].append(words)

    items = []
    for mk in sorted(by_month):
        note_words = by_month[mk]
        freq: Counter = Counter()
        for words in note_words:
            freq.update(words)
        scored = []
        for word, count in freq.items():
            if count < 2:
                continue
            idf = math.log((total_notes + 1) / (doc_freq.get(word, 1) + 1)) + 1
            scored.append({"word": word, "count": count, "score": round(math.sqrt(count) * idf, 2)})
        scored.sort(key=lambda x: -x["score"])
        items.append({"month": mk, "total": len(note_words), "keywords": scored[:6]})

    window = items[-heatmap_months:]
    months = [it["month"] for it in window]

    month_freq: dict[str, Counter] = {}
    for mk in months:
        freq: Counter = Counter()
        for words in by_month.get(mk, []):
            freq.update(words)
        month_freq[mk] = freq

    # 只保留在至少 3 个月里都出现过的词，避免一次性的人名/地名占据热力图
    active_months: Counter = Counter()
    for mk in months:
        for word, count in month_freq[mk].items():
            if count >= 2:
                active_months[word] += 1

    scores: dict[str, float] = defaultdict(float)
    for it in window:
        for kw in it["keywords"]:
            scores[kw["word"]] += kw["score"]
    ranked_words = [
        w for w, _ in sorted(scores.items(), key=lambda kv: -kv[1])
        if active_months.get(w, 0) >= 3
    ]
    words = ranked_words[:top_words]

    max_count = 1
    data = []
    for xi, mk in enumerate(months):
        for yi, word in enumerate(words):
            count = month_freq[mk].get(word, 0)
            if count:
                max_count = max(max_count, count)
                data.append([xi, yi, count])

    return {
        "months": months,
        "words": words,
        "data": data,
        "max": max_count,
        "items": items[-12:],
        "recent": items[-3:],
    }


def _tag_tree(tag_counts: Counter, max_families: int = 8, max_children: int = 4) -> list[dict]:
    """按一级标签聚合，最多 10 个family，每个 family 取 4 个二级标签。"""

    def subtree(name: str) -> int:
        prefix = name + "/"
        return sum(c for t, c in tag_counts.items() if t == name or t.startswith(prefix))

    families = Counter()
    for tag, count in tag_counts.items():
        families[tag.split("/")[0]] += count

    roots = []
    for family, _ in families.most_common(max_families):
        children = []
        for tag, count in tag_counts.items():
            parts = tag.split("/")
            if len(parts) >= 2 and parts[0] == family:
                children.append(("/".join(parts[:2]), subtree("/".join(parts[:2]))))
        # 同一二级标签可能被多条路径重复统计，去重
        merged: dict[str, int] = {}
        for path, value in children:
            merged[path] = max(merged.get(path, 0), value)
        top_children = sorted(merged.items(), key=lambda kv: -kv[1])[:max_children]

        node = {"name": family, "path": family, "value": subtree(family)}
        if top_children:
            node["children"] = [
                {"name": path.split("/", 1)[1], "path": path, "value": value}
                for path, value in top_children
            ]
        roots.append(node)

    roots.sort(key=lambda n: -n["value"])
    return roots


def build_analysis(memos: list[dict], mode: str = "real") -> dict:
    memos = [m for m in memos if _dt(m["created_at"])]
    memos.sort(key=lambda m: m["created_at"])
    if not memos:
        raise ValueError("没有可分析的笔记")

    dates = [_dt(m["created_at"]) for m in memos]
    first, last = dates[0], dates[-1]
    anchor = last

    total_chars = sum(m["chars"] for m in memos)
    day_counts = Counter(d.strftime("%Y-%m-%d") for d in dates)
    dayset = {d.date() for d in dates}
    active_days = len(dayset)
    span_days = (last.date() - first.date()).days + 1
    longest_streak, current_streak, _ = _streaks(dayset)

    # 时间序列
    months = _month_range(first, last)
    monthly_count = Counter()
    monthly_chars = Counter()
    hourly = [0] * 24
    weekday = [0] * 7
    sources = Counter()
    for memo, d in zip(memos, dates):
        mk = _month_key(d)
        monthly_count[mk] += 1
        monthly_chars[mk] += memo["chars"]
        hourly[d.hour] += 1
        weekday[d.weekday()] += 1
        sources[memo.get("source") or "flomo"] += 1

    # 年历热力图（最多回看 24 个月）
    cal_start = max(first, last - timedelta(days=1095))
    if cal_start.month >= 10:
        cal_start = datetime(cal_start.year + 1, 1, 1)
    calendar_data = [
        [day, cnt] for day, cnt in sorted(day_counts.items())
        if datetime.strptime(day, "%Y-%m-%d") >= cal_start
    ]

    # 标签
    tag_counts = Counter()
    tag_first: dict[str, datetime] = {}
    tag_last: dict[str, datetime] = {}
    tag_month = defaultdict(Counter)
    for memo, d in zip(memos, dates):
        for tag in set(memo["tags"]):
            tag_counts[tag] += 1
            tag_first.setdefault(tag, d)
            tag_last[tag] = max(tag_last.get(tag, d), d)
        for tag in set(memo["tags"]):
            tag_month[_month_key(d)][tag] += 1

    top_tags = tag_counts.most_common(14)
    top_tag_names = [t for t, _ in top_tags]

    # 标签共现
    cooc = Counter()
    tag_notes = defaultdict(list)
    for memo, d in zip(memos, dates):
        uniq = [t for t in dict.fromkeys(memo["tags"]) if t in top_tag_names]
        for i, a in enumerate(uniq):
            tag_notes[a].append(memo)
            for b in uniq[i + 1:]:
                cooc[tuple(sorted((a, b)))] += 1
    node_names = set(top_tag_names[:10])
    cooc_links = [
        {"source": a, "target": b, "value": v}
        for (a, b), v in cooc.most_common(40)
        if a in node_names and b in node_names
    ][:24]

    growth_tags = [t for t, _ in tag_counts.most_common(6)]
    growth_months = months[-18:]
    growth_series = [
        {"name": t, "data": [tag_month[m].get(t, 0) for m in growth_months]}
        for t in growth_tags
    ]

    family: dict[str, dict] = {}
    for tag, c in tag_counts.items():
        top = tag.split("/")[0]
        fam = family.setdefault(top, {"count": 0, "last": tag_last[tag]})
        fam["count"] += c
        fam["last"] = max(fam["last"], tag_last[tag])

    dormant = [
        {
            "name": name,
            "count": fam["count"],
            "last": fam["last"].strftime("%Y-%m-%d"),
            "days": (anchor - fam["last"]).days,
        }
        for name, fam in family.items()
        if (anchor - fam["last"]).days >= 180 and fam["count"] >= 5
    ]
    dormant.sort(key=lambda x: (-x["count"], -x["days"]))
    single = sum(1 for _, c in tag_counts.items() if c == 1)

    # 关键词 / 情绪 / 月度关注（一次分词，多处复用）
    per_note_words, emo_hits, pos_words, neg_words = _scan_notes(memos)
    doc_freq: Counter = Counter()
    for words in per_note_words:
        doc_freq.update(words)
    kw = _keywords(memos, per_note_words, doc_freq)
    emotion_stats = _emotion(memos, dates, emo_hits, pos_words, neg_words, months)
    monthly_kw = _monthly_keywords(memos, dates, per_note_words, doc_freq)

    # 长度
    buckets = [(0, 20), (21, 50), (51, 100), (101, 200), (201, 400), (401, 10**9)]
    bucket_labels = ["≤20", "21–50", "51–100", "101–200", "201–400", "400+"]
    bucket_counts = [0] * len(buckets)
    for memo in memos:
        n = memo["chars"]
        for i, (lo, hi) in enumerate(buckets):
            if lo <= n <= hi:
                bucket_counts[i] += 1
                break
    avg_trend = []
    for mk in months:
        vals = [m["chars"] for m, d in zip(memos, dates) if _month_key(d) == mk]
        avg_trend.append(round(sum(vals) / len(vals), 1) if vals else 0)
    long_notes = sorted(
        [m for m in memos if m["chars"] >= 120], key=lambda m: -m["chars"]
    )[:8]

    short_ratio = round(sum(1 for m in memos if m["chars"] <= 30) / len(memos), 3)
    chars_sorted = sorted(m["chars"] for m in memos)
    median_chars = chars_sorted[len(chars_sorted) // 2]

    # 主题卡片
    top_level = Counter()
    for tag, c in tag_counts.items():
        top_level[tag.split("/")[0]] += c
    topics = []
    for name, count in top_level.most_common(6):
        related = [
            m for m, d in zip(memos, dates)
            if any(t.split("/")[0] == name for t in m["tags"])
        ]
        if not related:
            continue
        words = Counter()
        for memo in related:
            for token, flag in pseg.cut(memo["content"]):
                if len(token) >= 2 and flag.startswith("n") and token not in STOPWORDS:
                    words[token] += 1
        sample = max(related, key=lambda m: (m["chars"], m["created_at"]))
        topics.append(
            {
                "name": name,
                "count": count,
                "share": round(count / max(1, sum(tag_counts.values())), 3),
                "keywords": [w for w, _ in words.most_common(5)],
                "recent": sum(
                    1 for m, d in zip(memos, dates)
                    if d >= anchor - timedelta(days=30)
                    and any(t.split("/")[0] == name for t in m["tags"])
                ),
                "last": max(m["created_at"] for m in related)[:10],
                "sample": {
                    "date": sample["created_at"][:10],
                    "content": sample["content"][:150],
                },
            }
        )

    # 洞察
    recent_30 = [m for m, d in zip(memos, dates) if d >= anchor - timedelta(days=30)]
    prev_30 = [
        m for m, d in zip(memos, dates)
        if anchor - timedelta(days=60) <= d < anchor - timedelta(days=30)
    ]
    delta_pct = (
        round((len(recent_30) - len(prev_30)) / len(prev_30) * 100) if prev_30 else None
    )

    peak_hour = max(range(24), key=lambda h: hourly[h])
    workday = sum(weekday[:5])
    weekend = sum(weekday[5:])
    night = sum(hourly[21:24]) + sum(hourly[0:1])

    recent_90 = [m for m, d in zip(memos, dates) if d >= anchor - timedelta(days=90)]
    prev_90 = [
        m for m, d in zip(memos, dates)
        if anchor - timedelta(days=180) <= d < anchor - timedelta(days=90)
    ]
    avg_recent = round(sum(m["chars"] for m in recent_90) / max(1, len(recent_90)), 1)
    avg_prev = round(sum(m["chars"] for m in prev_90) / max(1, len(prev_90)), 1) if prev_90 else 0

    cards = []

    def card(icon: str, title: str, text: str):
        cards.append({"icon": icon, "title": title, "text": text})

    if delta_pct is None:
        card("节律", "记录节奏", f"最近 30 天记录了 {len(recent_30)} 条，还没有足够的历史数据做环比。")
    elif delta_pct >= 0:
        card("节律", "记录节奏",
             f"最近 30 天记录了 {len(recent_30)} 条，比前 30 天多 {delta_pct}%。"
             f"你的记录高峰在 {peak_hour}:00 前后，这个时段的想法值得单独回看。")
    else:
        card("节律", "记录节奏",
             f"最近 30 天记录了 {len(recent_30)} 条，比前 30 天少了 {abs(delta_pct)}%。"
             f"不必焦虑，记录质量通常比数量更值得关注——最近的平均长度是 {avg_recent} 字。")

    card("时段", "你的生物钟",
         f"最常记录的时间是 {peak_hour}:00–{peak_hour + 1}:00，占全部的 "
         f"{round(hourly[peak_hour] / len(memos) * 100)}%。"
         f"工作日写了 {workday} 条，周末 {weekend} 条，"
         f"{'工作日的表达欲明显更强。' if workday > weekend * 2 else '工作与生活的记录还算均衡。'}")

    card("连续", "连续性",
         f"历史上最长的连续记录是 {longest_streak} 天，目前已经连续 {current_streak} 天。"
         + ("保持住，连续本身会反过来保护你。" if current_streak >= 3 else "断掉也没关系，明天重新开始即可。"))

    top3_share = round(sum(c for _, c in top_tags[:3]) / max(1, sum(tag_counts.values())) * 100)
    untagged = round(sum(1 for m in memos if not m["tags"]) / len(memos) * 100)
    card("标签", "标签结构",
         f"共 {len(tag_counts)} 个标签，Top 3 占了 {top3_share}% 的标签引用，"
         f"另有 {untagged}% 的笔记还没有打标签。"
         f"{'结构相当集中，主线清晰。' if top3_share >= 45 else '分布比较分散，可能有多个并行的关注点。'}"
         f"另有 {single} 个标签只用过一次，可以理解为一次性的灵感标记。")

    if dormant:
        names = "、".join(f"「{d['name']}」" for d in dormant[:3])
        card("沉睡", "沉睡标签",
             f"{len(dormant)} 个标签族（含子标签）超过 180 天没有使用，历史累计 {sum(d['count'] for d in dormant)} 条，"
             f"比如 {names}。它们未必失效，但值得挑一个重新翻一翻。")

    if avg_prev:
        diff = round((avg_recent - avg_prev) / avg_prev * 100)
        card("长度", "记录深度",
             f"最近 90 天平均每条 {avg_recent} 字，此前是 {avg_prev} 字，"
             f"{'变长了，说明你在把想法写透。' if diff > 5 else ('变短了，更碎片化，适合捕捉灵感但不适合沉淀结论。' if diff < -5 else '基本持平。')}")

    if emotion_stats["recent"].get("index") is not None:
        r = emotion_stats["recent"]
        idx = r["index"]
        mood = ("明显偏正向" if idx >= 25 else "略偏正向" if idx >= 5
                else "比较平稳" if idx > -5 else "略偏负向" if idx > -25 else "偏负向")
        top_neg = "、".join(w["word"] for w in emotion_stats["top_neg"][:3])
        card("情绪", "情绪温度",
             f"{r['month']} 的情绪指数是 {idx:+d}（{mood}），"
             f"当月有情绪信号的笔记 {r['signals']} 条，正向 {r['pos']} / 负向 {r['neg']}。"
             f"长期出现较多的负向词是「{top_neg}」。")

    if kw["fresh"]:
        words = "、".join(f"「{w['name']}」" for w in kw["fresh"][:4])
        card("新词", "新出现的话题",
             f"最近 90 天冒出了新的高频词：{words}。它们可能是你下一阶段真正在思考的东西。")

    # 叙事总结
    if not topics:
        narrative = "你的笔记还没有形成稳定的标签结构，先多打几个 #标签，主题会自己浮现出来。"
    else:
        names = "、".join(f"「{t['name']}」" for t in topics[:3])
        narrative = (
        f"你的 {len(memos)} 条记录集中在 {names} 这几件事上。"
        f"最大的一块是「{topics[0]['name']}」，占全部标签引用的 {round(topics[0]['share'] * 100)}%。"
        f"从时间上看，你的记录高峰在 {peak_hour} 点前后，"
        f"单条长度的中位数是 {median_chars} 字。"
        )
    if kw["fresh"]:
        narrative += f"最近一个月，「{kw['fresh'][0]['name']}」开始频繁出现，这可能是你当前最关心的新变量。"

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": mode,
        "meta": {
            "count": len(memos),
            "chars": total_chars,
            "avg_chars": round(total_chars / len(memos), 1),
            "median_chars": median_chars,
            "active_days": active_days,
            "span_days": span_days,
            "first": first.strftime("%Y-%m-%d"),
            "last": last.strftime("%Y-%m-%d"),
            "tag_count": len(tag_counts),
            "tagged": sum(1 for m in memos if m["tags"]),
            "streak_max": longest_streak,
            "streak_now": current_streak,
            "short_ratio": short_ratio,
            "peak_hour": peak_hour,
            "top_source": sources.most_common(1)[0][0] if sources else "",
        },
        "timeline": {
            "months": months,
            "counts": [monthly_count[m] for m in months],
            "chars": [monthly_chars[m] for m in months],
        },
        "calendar": {
            "start": cal_start.strftime("%Y-%m-%d"),
            "end": last.strftime("%Y-%m-%d"),
            "data": calendar_data,
            "max": max(day_counts.values()) if day_counts else 1,
        },
        "hourly": hourly,
        "weekday": weekday,
        "sources": [{"name": k, "value": v} for k, v in sources.most_common()],
        "tags": {
            "top": [
                {
                    "name": t,
                    "count": c,
                    "share": round(c / len(memos), 3),
                    "first": tag_first[t].strftime("%Y-%m-%d"),
                    "last": tag_last[t].strftime("%Y-%m-%d"),
                }
                for t, c in top_tags
            ],
            "tree": _tag_tree(tag_counts),
            "cooc": {
                "nodes": [{"name": t, "value": c} for t, c in top_tags[:10]],
                "links": cooc_links,
            },
            "growth": {"months": growth_months, "series": growth_series},
            "dormant": dormant[:8],
            "single": single,
            "total": len(tag_counts),
        },
        "keywords": kw,
        "emotion": emotion_stats,
        "monthly_keywords": monthly_kw,
        "length": {
            "labels": bucket_labels,
            "counts": bucket_counts,
            "avg_trend": {"months": months, "values": avg_trend},
            "long": [
                {
                    "date": m["created_at"][:10],
                    "chars": m["chars"],
                    "tags": m["tags"][:3],
                    "content": m["content"][:220],
                }
                for m in long_notes
            ],
            "short_ratio": short_ratio,
        },
        "topics": topics,
        "insights": {"cards": cards, "narrative": narrative},
    }
