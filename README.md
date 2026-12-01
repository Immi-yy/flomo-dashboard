# flomo 笔记分析看板

把 flomo 导出的一两千条笔记，变成一面能读的镜子：记录节奏、情绪曲线、标签体系、内容主题、写作质量，以及一段自动生成的「最近在想什么」。

![看板预览](docs/preview.png)

- **数据只在本地**：解析、分析、存储都在这台电脑上，不上传任何服务器
- **零第三方依赖**：Python 标准库 + 内置 jieba 分词 + 离线 ECharts，不需要 `pip install`
- **导一次就能用**：flomo 官方导出 → 拖进页面；重复导入自动去重
- **不只看图**：每个模块都带一句能读的结论，而不是让你自己解释图表

---

## 快速开始

macOS 用户可以直接双击 **`start.command`**（Windows 双击 `start.bat`），会自动生成样例数据并打开浏览器。

手动运行：

```bash
# 1) 先看看样例长什么样（可选，640 条虚构笔记）
python3 app.py demo

# 2) 启动
python3 app.py serve
```

打开 <http://127.0.0.1:8770>。

> 需要 Python 3.10+。端口被占用时：`python3 app.py serve --port 8800`

## 导入你自己的数据

1. 打开 flomo（客户端或网页版）→ **设置 → 账号详情** → 拉到页面底部点「导出」
2. 得到一个 zip，在看板右上角点「**导入数据**」拖进去
3. 导入完成后页面自动刷新；首次导入真实数据时样例会被清空

**导出包超过 200MB？**（图片、录音较多时常见）先解压，把里面那个 `.html`（通常叫 `biji.html` 或「xx的笔记.html」）拖进来即可——看板只分析文字，附件本来就不会导入。

也可以走命令行：

```bash
python3 app.py import ~/Downloads/flomo_export.zip
python3 app.py import ~/Downloads/flomo_export.zip --replace   # 清空后重导
```

flomo 没有提供完整的读取 API（官方 API 只能写入），所以刷新数据的方式就是：**重新导出 → 再导入**。看板按笔记 ID 去重，不会重复。

### 支持的文件

| 格式 | 说明 |
| --- | --- |
| `.zip` | flomo 官方导出包（内含 HTML 与 file/ 附件目录） |
| `.html` | 解压后的导出页面（推荐给大文件） |
| `.json` | 自定义数据：`[{content, tags, created_at, source}]` |

## 看板里有什么

| 模块 | 内容 |
| --- | --- |
| 概览 | 条数、总字数、活跃天数、平均长度、最长连续记录 + 自动叙事 |
| 记录节奏 | 月度趋势、年历热力图、24 小时、工作日 vs 周末、来源 |
| 情绪曲线 | 月度情绪指数与 3 月均线、最近一月正/负/中性分布、高频负向词 |
| 标签体系 | 常用标签、层级环形图、近 18 个月热度、沉睡标签 |
| 内容主题 | 词云、关键词趋势、Top 6 主线、每月关注重点（18 个月热力图） |
| 笔记质量 | 长度分布、平均长度变化、最长笔记 Top 8 |
| 自动洞察 | 节律、生物钟、连续性、标签结构、情绪温度、新话题 |
| 随机漫步 | 右下角按钮，随机抽一条旧笔记原文 |

### 更多截图

![情绪曲线](docs/preview-emotion.png)
![每月关注重点](docs/preview-monthly.png)
![随机漫步](docs/preview-walk.png)

## 这些结论是怎么算的

**情绪**：本地情绪词典 + jieba 分词，命中正/负向词（带「不／没」否定翻转），单条得分落在 −1~+1；月度取均值 ×100，当月少于 3 条情绪信号不计入，避免一条日记把整月拉满。它是启发式的，适合看趋势，不是精确诊断。

**每月关键词**：对每个月单独做 TF-IDF，`√(当月出现笔记数) × log(全局稀有度)`，平方根压高频词、IDF 抬当月才冒出来的词，所以浮上来的是「定价」「英语」「记忆」这类当月主题词，而不是「目标」「内心」。

**标签层级**：按一级标签聚合，最多 8 个 family、每个 4 个子标签，避免几百个标签把环形图切碎。

## 部署与分享

- **发布到 GitHub**（让朋友 clone 下来自己跑）：见 [docs/DEPLOY.md](docs/DEPLOY.md#1-发布到-github)
- **部署成自己的网站**（Docker + Caddy 密码保护）：见 [docs/DEPLOY.md](docs/DEPLOY.md#2-docker-部署)

> ⚠️ 这是个人日记级数据。**不要**把 `data/` 提交到仓库，也不要把没加密码的服务直接暴露到公网。

## 隐私

- 所有数据都在 `data/flomo.sqlite`，项目没有任何外部请求；
- `data/` 已写进 `.gitignore`，`git status` 里不会出现你的笔记；
- 想彻底清除：删掉 `data/flomo.sqlite` 和 `data/dashboard.json` 即可。

## 常见问题

**导入后提示「没有解析到任何笔记」**
确认文件来自 flomo 的「导出」按钮；有些第三方工具生成的 markdown / 纯文本不支持。

**图片和语音去哪了？**
看板只统计「这条笔记带了几张图」，不复制附件。图片多的时候导出包会很大，按上面的方法只导入 HTML。

**换电脑 / 备份**
拷走 `data/flomo.sqlite` 即可，笔记和标签都在里面。

**可以定时自动更新吗？**
可以，但没有官方读取 API：定期重新导出，再执行 `python3 app.py import <文件>`（cron / 快捷指令都行）。

## 目录结构

```
flomo-dashboard/
├── app.py               # 本地服务 + 命令行（demo / import / serve / build）
├── core/
│   ├── parser.py        # 导出解析（zip / html / json）
│   ├── store.py         # SQLite
│   ├── analysis.py      # 指标与洞察
│   ├── lexicon.py       # 情绪词典
│   └── demo.py          # 样例数据
├── web/                 # 前端（ECharts 离线）
├── vendor/jieba/        # 离线中文分词
├── docs/                # 截图与部署文档
├── start.command        # macOS / Linux 双击启动
├── start.bat            # Windows 双击启动
├── Dockerfile
└── LICENSE
```

## English

[flomo](https://flomoapp.com) is a Chinese note-taking app. This dashboard turns its HTML export into a local analytics view: writing rhythm, emotion trend, tag structure, monthly focus keywords, note quality, and random walk through old notes.

```bash
python3 app.py demo     # 640 fictional notes
python3 app.py serve    # http://127.0.0.1:8770
```

No third-party Python packages. Data stays in local SQLite.

## 第三方开源声明

本项目为了实现零依赖离线运行，内置了以下开源组件：

- [jieba](https://github.com/fxsjy/jieba)（MIT License）— 中文分词（`vendor/jieba/`）
- [Apache ECharts](https://echarts.apache.org/)（Apache License 2.0）— 数据可视化图表库（`web/vendor/echarts.min.js`）
- [echarts-wordcloud](https://github.com/ecomfe/echarts-wordcloud)（MIT License）— 词云扩展（`web/vendor/echarts-wordcloud.min.js`）

## License

MIT
