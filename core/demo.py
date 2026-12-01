"""生成一份拟真的 flomo 导出样例，用于在没有真实数据时验证整条链路。

输出结构与 flomo 官方 HTML 导出一致：
    <div class="memo"><div class="time">…</div><div class="content">…</div></div>
"""

from __future__ import annotations

import html as html_lib
import random
from datetime import datetime, timedelta
from typing import Optional

THEMES: dict[str, dict] = {
    "产品/增长": {
        "tags": ["产品/增长", "产品/增长", "数据/实验"],
        "lines": [
            "今天看了新用户 7 日留存，卡在第 2 天，说明第一次价值时刻没有被触发。",
            "把会员页的定价锚点换成三年期，转化率从 1.8% 抬到 2.4%，样本还小，再观察两周。",
            "用户访谈里最扎心的一句：我不是不愿意付费，是不确定它值不值。",
            "A/B 实验跑到第 14 天，实验组 +6.3%，但 p 值 0.11，还不敢下结论。",
            "增长不是漏斗，是循环：留存决定获客成本，口碑决定复购。",
            "把付费墙从第 3 次打开移到第 7 次，退订率降了，但首日转化也降了，典型的短期换长期。",
            "渠道 ROI 拆开看，信息流是负的，反而是老用户推荐带来的 LTV 最高。",
            "把北极星指标从 DAU 换成「每周完成 3 次有效练习」，团队一下子不吵了。",
            "定价实验最大的收获不是数字，是发现用户根本分不清三个档位的区别。",
            "看完竞品财报，他们的增长几乎全来自涨价，不是来自新增。",
        ],
    },
    "产品/体验": {
        "tags": ["产品/体验", "产品/体验", "设计/细节"],
        "lines": [
            "把首页搜索框放大了一档，点击率 +12%，但搜索无结果率也跟着上去了。",
            "长按复制比右上角菜单少两个动作，可只有 11% 的人发现这个手势。",
            "空状态是最好的教学位，可我们把它写成了免责声明。",
            "用户不是不会用，是我们把「下一步」藏得太深。",
            "把所有二级页的返回手势统一之后，客服关于「退不出去」的工单少了一半。",
            "加载超过 800ms 用户就开始怀疑网络，超过 2s 就开始怀疑产品。",
            "按钮文案从「确定」改成「保存这次修改」，误操作率明显下降。",
            "设计评审上争了半小时，最后发现争的是两种不同的用户路径。",
            "好的默认值比任何引导页都有效。",
        ],
    },
    "读书/心理学": {
        "tags": ["读书/心理学", "读书/心理学", "读书/认知"],
        "lines": [
            "《思考，快与慢》：人不是被事实说服的，是被故事说服的。",
            "读《被讨厌的勇气》：课题分离不是冷漠，是不替别人承担情绪。",
            "看到一句很准的话：焦虑的本质，是对未来失去掌控感。",
            "《心流》里说，幸福不是放松，是全神贯注到忘记时间。",
            "心理学里有个词叫「负面偏好」：坏消息的权重是好消息的三倍，难怪我总记得批评。",
            "读完《也许你该找个人聊聊》，最大的感受是：人都在跟自己讲一个不肯改的故事。",
            "《认知觉醒》：焦虑的人往往同时想要太多，又都不肯给时间。",
            "自我决定理论说，动机来自自主、胜任、联结。对照工作，三条都缺。",
        ],
    },
    "读书/商业": {
        "tags": ["读书/商业", "读书/商业", "读书/传记"],
        "lines": [
            "《创新者的窘境》：好公司之所以失败，恰恰因为太听现有客户的话。",
            "《纳瓦尔宝典》：用判断力赚钱，而不是用时间。",
            "《穷查理宝典》重读：反过来想，总是反过来想。",
            "《从 0 到 1》里那句「竞争是失败者的游戏」，今天开会时突然懂了。",
            "商业史读多了会发现，大多数「战略」其实是事后归因。",
            "《定位》：用户记不住第二，只记得第一，除非你重新定义一个品类。",
        ],
    },
    "工作/复盘": {
        "tags": ["工作/复盘", "工作/复盘", "工作/协作"],
        "lines": [
            "周会复盘：这周三个人都在等对方，结果谁也没动。",
            "项目延期两天，根因不是排期，是需求在周三又改了一版。",
            "把「我尽量」从口头禅里删掉，改成明确的「周三下班前给」。",
            "跨部门协作最贵的成本不是沟通，是信息在传递中被重新解释。",
            "季度 OKR 写完之后发现，一半的 KR 其实是任务清单。",
            "复盘要问的不是「谁错了」，是「什么机制让这个错必然发生」。",
            "今天拒掉了一个看起来很美的需求，理由说不清，但直觉告诉我它会稀释主线。",
        ],
    },
    "灵感": {
        "tags": ["灵感", "灵感", "想法"],
        "lines": [
            "如果 flomo 能自动把相似主题的笔记串成一条线，会不会像给思想做心电图？",
            "把「每日回顾」做成播客，通勤时听三个月前的自己在想什么。",
            "想到一个产品：只做一件事——每天问你一个问题，然后把你去年的回答翻出来。",
            "写作卡住的时候，先写「我为什么写不下去」，往往就写下去了。",
            "也许笔记的价值不在记录，而在某天被重新遇见。",
            "如果把每个人的标签云做成一张脸，会不会看出性格？",
            "深夜的想法都显得很重要，第二天再看，八成是错觉。",
        ],
    },
    "生活/跑步": {
        "tags": ["生活/跑步", "生活/身体", "生活/跑步"],
        "lines": [
            "夜跑 5 公里，配速 5 分 40，最后 1 公里脑子特别静。",
            "连续跑步第 21 天，膝盖有点紧，明天改游泳。",
            "晨跑的好处不是健康，是那一天会变得很长。",
            "体重回到 68 公斤，比数字更开心的是睡得着了。",
            "跑到第 3 公里的时候，那个卡了一周的问题突然有了答案。",
        ],
    },
    "学习/英语": {
        "tags": ["学习/英语", "学习/方法", "学习/英语"],
        "lines": [
            "背单词最有效的不是重复，是在句子里重逢。",
            "把词书按场景重排之后，记忆的钩子一下子多了。",
            "看美剧学英语最大的问题，是字幕替你完成了理解。",
            "今天试着用英语复述一段产品文档，卡在「转化」这个词上。",
            "语言不是知识，是肌肉记忆。",
        ],
    },
    "人际/沟通": {
        "tags": ["人际/沟通", "人际/沟通", "生活/关系"],
        "lines": [
            "和 A 聊完才意识到，我一直在给建议，而他要的是被听见。",
            "好的反馈是具体的：你刚才那句总结让我清楚了，比「讲得好」有用十倍。",
            "道歉的时候不要说「但是」。",
            "有些关系不需要维护，只需要不消耗。",
            "今天忍住了没纠正对方的一个事实错误，聊得反而更深。",
        ],
    },
    "情绪/自我": {
        "tags": ["情绪/自我", "情绪/自我", "生活/记录"],
        "lines": [
            "最近有点空转，事情很多，但没有一件是真正想做的。",
            "记录本身就是一种整理，写下来之后，混乱就有了形状。",
            "允许自己有一个下午什么都不做，结果那个下午最有产出。",
            "比较是偷走快乐的贼，尤其是跟三年前的自己比。",
            "今天状态不好，但不影响我继续记录，这大概就是习惯的意义。",
        ],
    },
}

TAILS = [
    "先记下来，过段时间再看。",
    "这条值得展开写一篇。",
    "不确定结论，但先把现象留住。",
    "下次复盘的时候回来看。",
    "提醒自己：别急着下判断。",
]

SOURCES = ["ios", "web", "wechat", "ios", "ios", "web", "android"]


def _pick_sentences(rng: random.Random, theme: dict) -> str:
    n = rng.choices([1, 2, 3, 4], weights=[38, 36, 18, 8])[0]
    lines = rng.sample(theme["lines"], k=min(n, len(theme["lines"])))
    text = "".join(lines)
    if rng.random() < 0.28:
        text += rng.choice(TAILS)
    return text


def generate_memos(count: int = 640, seed: int = 2026, end: Optional[datetime] = None) -> list[dict]:
    rng = random.Random(seed)
    end = end or datetime(2026, 12, 1, 22, 40)
    start = datetime(2024, 6, 1, 9, 0)
    span_days = (end - start).days

    theme_names = list(THEMES)
    memos = []
    for i in range(count):
        # 越接近现在越密集：对均匀分布取 0.65 次幂
        u = rng.random() ** 1.55
        day = start + timedelta(days=int(u * span_days))

        hour = rng.choices(
            range(24),
            weights=[1, 1, 0.4, 0.3, 0.3, 0.6, 1.5, 3, 5, 5, 4, 3.5,
                     2.5, 3, 3.5, 3, 3, 3.5, 4, 4.5, 6, 9, 8, 4],
        )[0]
        minute = rng.randrange(60)
        second = rng.randrange(60)
        created = day.replace(hour=hour, minute=minute, second=second)

        name = rng.choice(theme_names)
        theme = THEMES[name]
        content = _pick_sentences(rng, theme)

        tags = []
        if rng.random() > 0.07:
            picked = rng.sample(theme["tags"], k=rng.choice([1, 1, 1, 2]))
            tags = list(dict.fromkeys(picked))

        memos.append(
            {
                "id": f"demo_{i:05d}",
                "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
                "content": content,
                "tags": tags,
                "source": rng.choice(SOURCES),
                "images": 1 if rng.random() < 0.06 else 0,
                "refs": 1 if rng.random() < 0.03 else 0,
            }
        )

    memos.sort(key=lambda m: m["created_at"])
    return memos


def render_html(memos: list[dict]) -> str:
    blocks = []
    for memo in memos:
        paragraphs = [p for p in memo["content"].split("\n") if p.strip()]
        body = "".join(f"<p>{html_lib.escape(p)}</p>" for p in paragraphs)
        tag_html = "".join(
            f'<a class="tag" href="#">#{html_lib.escape(t)}</a>' for t in memo["tags"]
        )
        img_html = '<img src="file/demo.jpg" />' if memo.get("images") else ""
        ref_html = (
            '<div class="linked"><a class="reference" href="?memo_id=demo_00001">引用</a></div>'
            if memo.get("refs")
            else ""
        )
        blocks.append(
            f'<div class="memo" data-source="{memo.get("source", "")}">'
            f'<div class="time">{memo["created_at"]}</div>'
            f'<div class="content">{body}{tag_html}{img_html}{ref_html}</div>'
            f"</div>"
        )

    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>flomo 笔记导出</title></head><body>"
        "<h1>flomo 笔记</h1>" + "".join(blocks) + "</body></html>"
    )
