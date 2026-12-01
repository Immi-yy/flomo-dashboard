/* flomo 笔记分析看板 —— 前端渲染 */

const PALETTE = ["#d95f3b", "#3f6a58", "#c2922f", "#5b7c99", "#a8675e", "#7a6a9b", "#6e8b6b", "#b5764a"];
const INK = "#241f1a";
const MUTED = "#8d8072";
const LINE = "#e9dfcf";
const GRID = "#f0e8db";

const FONT = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif';

const state = { data: null, charts: {} };

/* 页面根节点与 API 前缀：独立网页用 document，嵌入 DSH 插件时由宿主注入 */
const ROOT = (typeof window !== "undefined" && window.__FLOMO_ROOT__) || document;
const API_BASE = (typeof window !== "undefined" && window.__FLOMO_API__) || "";

/* ---------------- utils ---------------- */

const $ = (sel) => ROOT.querySelector(sel);
const $id = (id) => ROOT.querySelector("#" + id);

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmt(n) {
  if (n == null) return "—";
  if (n >= 100000) return (n / 10000).toFixed(1) + "万";
  if (n >= 10000) return (n / 10000).toFixed(1) + "万";
  return n.toLocaleString("zh-CN");
}

function pct(x) {
  return (x * 100).toFixed(x * 100 >= 10 ? 0 : 1) + "%";
}

function monthLabel(m) {
  const [y, mm] = m.split("-");
  return y.slice(2) + "/" + mm;
}

function colorOf(name) {
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

/* ---------------- echarts helpers ---------------- */

function chart(id) {
  const el = $id(id);
  if (!el) return null;
  let c = state.charts[id];
  if (!c) {
    c = echarts.init(el, null, { renderer: "canvas" });
    state.charts[id] = c;
  }
  return c;
}

function baseTooltip(extra = {}) {
  return Object.assign(
    {
      backgroundColor: "rgba(36,31,26,0.94)",
      borderWidth: 0,
      padding: [9, 13],
      textStyle: { color: "#f5ecdd", fontSize: 12, fontFamily: FONT },
      extraCssText: "border-radius:10px;box-shadow:0 10px 30px -12px rgba(0,0,0,.5);",
    },
    extra
  );
}

function axisX(data, opts = {}) {
  return Object.assign(
    {
      type: "category",
      data,
      axisLine: { lineStyle: { color: LINE } },
      axisTick: { show: false },
      axisLabel: { color: MUTED, fontSize: 11, fontFamily: FONT },
    },
    opts
  );
}

function axisY(opts = {}) {
  return Object.assign(
    {
      type: "value",
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: GRID, type: "dashed" } },
      axisLabel: { color: MUTED, fontSize: 11, fontFamily: FONT },
    },
    opts
  );
}

function gradient(from, to, horizontal = false) {
  return new echarts.graphic.LinearGradient(0, 0, horizontal ? 1 : 0, horizontal ? 0 : 1, [
    { offset: 0, color: from },
    { offset: 1, color: to },
  ]);
}

/* ---------------- render ---------------- */

function render(data) {
  state.data = data;
  const m = data.meta;

  // 头部
  const badge = $("#modeBadge");
  badge.textContent = data.mode === "demo" ? "样例数据" : "真实数据";
  badge.classList.toggle("demo", data.mode === "demo");

  $("#rangeText").textContent = `${m.first} — ${m.last} · 共 ${fmt(m.count)} 条`;
  $("#updatedText").textContent = `更新于 ${data.generated_at.slice(5, 16)}`;
  $("#footTime").textContent = data.generated_at;

  // 叙事
  $("#narrative").textContent = data.insights.narrative;

  // KPI
  const kpis = [
    { v: fmt(m.count), label: "条笔记" },
    { v: fmt(m.chars), label: "总字数" },
    { v: fmt(m.active_days), label: "活跃天数" },
    { v: m.avg_chars, label: "平均每条字数" },
    { v: m.tag_count, label: "个标签" },
    { v: m.streak_max, label: "最长连续天数" },
  ];
  $("#kpis").innerHTML = kpis
    .map((k) => `<div class="kpi"><div class="kpi-value">${k.v}</div><div class="kpi-label">${k.label}</div></div>`)
    .join("");

  renderMonthly(data);
  renderHourly(data);
  renderCalendar(data);
  renderWeekday(data);
  renderSources(data);
  renderEmotion(data);
  renderTags(data);
  renderTreemap(data);
  renderTagGrowth(data);
  renderDormant(data);
  renderCloud(data);
  renderKeywordTrend(data);
  renderMonthlyKeywords(data);
  renderTopics(data);
  renderLength(data);
  renderAvgLen(data);
  renderLong(data);
  renderInsights(data);
}

/* ---- 01 节奏 ---- */

function renderMonthly(data) {
  const { months, counts, chars } = data.timeline;
  const avg = counts.map((c, i) => (c ? Math.round((chars[i] / c) * 10) / 10 : 0));
  const c = chart("chartMonthly");
  c.setOption({
    animationDuration: 700,
    grid: { left: 44, right: 46, top: 26, bottom: 30 },
    tooltip: baseTooltip({
      trigger: "axis",
      axisPointer: { type: "shadow", shadowStyle: { color: "rgba(217,95,59,0.06)" } },
      formatter: (p) => {
        const i = p[0].dataIndex;
        return `<b>${months[i]}</b><br/>记录 ${counts[i]} 条<br/>平均 ${avg[i]} 字/条`;
      },
    }),
    xAxis: axisX(months.map(monthLabel), { axisLabel: { color: MUTED, fontSize: 10, interval: 3, fontFamily: FONT } }),
    yAxis: [
      axisY(),
      axisY({
        splitLine: { show: false },
        axisLabel: { color: MUTED, fontSize: 10, fontFamily: FONT },
      }),
    ],
    series: [
      {
        name: "记录数",
        type: "bar",
        data: counts,
        barMaxWidth: 16,
        itemStyle: { color: gradient("#e8835f", "#d95f3b"), borderRadius: [5, 5, 0, 0] },
        emphasis: { itemStyle: { color: "#b8451f" } },
      },
      {
        name: "平均字数",
        type: "line",
        yAxisIndex: 1,
        data: avg,
        smooth: 0.35,
        symbol: "circle",
        symbolSize: 4,
        showSymbol: false,
        lineStyle: { width: 1.6, color: "#3f6a58" },
        itemStyle: { color: "#3f6a58" },
      },
    ],
  });
}

function renderHourly(data) {
  const hourly = data.hourly;
  const peak = data.meta.peak_hour;
  const c = chart("chartHourly");
  c.setOption({
    animationDuration: 700,
    grid: { left: 6, right: 14, top: 22, bottom: 24, containLabel: true },
    tooltip: baseTooltip({
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (p) => `${p[0].axisValue}:00 — ${p[0].axisValue}:59<br/><b>${p[0].value}</b> 条`,
    }),
    xAxis: axisX(
      Array.from({ length: 24 }, (_, i) => i + "时"),
      { axisLabel: { color: MUTED, fontSize: 9, interval: 3, fontFamily: FONT } }
    ),
    yAxis: axisY({ splitNumber: 3 }),
    series: [
      {
        type: "bar",
        data: hourly.map((v, i) => ({
          value: v,
          itemStyle: {
            color: i === peak ? "#d95f3b" : "rgba(217,95,59,0.35)",
            borderRadius: [3, 3, 0, 0],
          },
        })),
        barMaxWidth: 12,
      },
    ],
  });
}

function renderCalendar(data) {
  const cal = data.calendar;
  const el = $id("chartCalendar");
  const years = [];
  for (let y = +cal.start.slice(0, 4); y <= +cal.end.slice(0, 4); y++) years.push(y);

  const cellH = 13;
  const rowH = 7 * cellH + 52;
  el.style.height = Math.max(200, years.length * rowH + 6) + "px";

  const calendars = years.map((y, i) => ({
    top: 30 + i * rowH,
    left: 62,
    right: 26,
    range: [y + "-01-01", y + "-12-31"],
    cellSize: ["auto", cellH],
    orient: "horizontal",
    yearLabel: {
      show: true,
      position: "left",
      margin: 34,
      color: MUTED,
      fontSize: 12,
      fontFamily: FONT,
      formatter: "{start}",
    },
    monthLabel: { nameMap: "ZH", color: MUTED, fontSize: 9.5, fontFamily: FONT, margin: 6 },
    dayLabel: { firstDay: 1, nameMap: "ZH", color: MUTED, fontSize: 9, fontFamily: FONT, margin: 6 },
    splitLine: { show: false },
    itemStyle: { color: "transparent", borderColor: "#f3ebde", borderWidth: 1 },
  }));

  const series = years.map((y, i) => ({
    type: "heatmap",
    coordinateSystem: "calendar",
    calendarIndex: i,
    data: cal.data.filter((d) => d[0].startsWith(y + "-")),
    itemStyle: { borderRadius: 2.5 },
    emphasis: { itemStyle: { borderColor: INK, borderWidth: 1 } },
  }));

  const c = chart("chartCalendar");
  c.resize();
  c.setOption({
    tooltip: baseTooltip({
      formatter: (p) => (p.data ? `<b>${p.data[0]}</b><br/>${p.data[1]} 条笔记` : ""),
    }),
    visualMap: {
      min: 0,
      max: cal.max,
      show: false,
      inRange: { color: ["#f7eee3", "#f2c8b5", "#e79a78", "#d95f3b", "#9c3a1c"] },
    },
    calendar: calendars,
    series,
  }, true);
}

function renderWeekday(data) {
  const labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
  const c = chart("chartWeekday");
  c.setOption({
    grid: { left: 6, right: 16, top: 20, bottom: 26, containLabel: true },
    tooltip: baseTooltip({ formatter: (p) => `${p[0].axisValue}：<b>${p[0].value}</b> 条` }),
    xAxis: axisX(labels),
    yAxis: axisY({ splitNumber: 3 }),
    series: [
      {
        type: "bar",
        data: data.weekday.map((v, i) => ({
          value: v,
          itemStyle: {
            color: i >= 5 ? "#c2922f" : "rgba(63,106,88,0.6)",
            borderRadius: [4, 4, 0, 0],
          },
        })),
        barMaxWidth: 26,
      },
    ],
  });
}

function renderSources(data) {
  const c = chart("chartSource");
  const card = $id("chartSource").closest(".card");
  const title = card.querySelector("h3");
  const hint = card.querySelector(".hint");

  // 导出数据里没有来源信息时，这块展示更有价值的「标签覆盖」
  if (data.sources.length <= 1) {
    const tagged = data.meta.tagged || 0;
    const untagged = Math.max(0, data.meta.count - tagged);
    title.textContent = "标签覆盖";
    hint.textContent = "带标签 vs 未打标签";
    c.setOption(
      {
        tooltip: baseTooltip({ formatter: (p) => `${p.name}：<b>${p.value}</b> 条（${p.percent}%）` }),
        title: {
          text: pct(tagged / Math.max(1, data.meta.count)),
          subtext: "已打标签",
          left: "36%",
          top: "40%",
          textAlign: "center",
          textStyle: { color: INK, fontSize: 20, fontWeight: 600, fontFamily: FONT },
          subtextStyle: { color: MUTED, fontSize: 10.5, fontFamily: FONT },
        },
        legend: {
          orient: "vertical",
          right: 8,
          top: "middle",
          itemWidth: 8,
          itemHeight: 8,
          icon: "circle",
          textStyle: { color: MUTED, fontSize: 11, fontFamily: FONT },
        },
        series: [
          {
            type: "pie",
            radius: ["46%", "70%"],
            center: ["36%", "52%"],
            padAngle: 2,
            itemStyle: { borderRadius: 4, borderColor: "#fffdf8", borderWidth: 2 },
            label: { show: false },
            data: [
              { name: "已打标签", value: tagged, itemStyle: { color: "#d95f3b" } },
              { name: "未打标签", value: untagged, itemStyle: { color: "#e8ddca" } },
            ],
          },
        ],
      },
      true
    );
    return;
  }

  c.setOption(
    {
      tooltip: baseTooltip({ formatter: (p) => `${p.name}：<b>${p.value}</b> 条（${p.percent}%）` }),
      title: {
        text: String(data.meta.count),
        subtext: "条记录",
        left: "36%",
        top: "40%",
        textAlign: "center",
        textStyle: { color: INK, fontSize: 22, fontWeight: 600, fontFamily: FONT },
        subtextStyle: { color: MUTED, fontSize: 10.5, fontFamily: FONT },
      },
      legend: {
        orient: "vertical",
        right: 8,
        top: "middle",
        itemWidth: 8,
        itemHeight: 8,
        icon: "circle",
        textStyle: { color: MUTED, fontSize: 11, fontFamily: FONT },
      },
      series: [
        {
          type: "pie",
          radius: ["46%", "70%"],
          center: ["36%", "52%"],
          avoidLabelOverlap: true,
          padAngle: 2,
          itemStyle: { borderRadius: 4, borderColor: "#fffdf8", borderWidth: 2 },
          label: { show: false },
          emphasis: { scale: true, scaleSize: 4 },
          data: data.sources.map((s, i) => ({
            name: s.name,
            value: s.value,
            itemStyle: { color: PALETTE[i % PALETTE.length] },
          })),
        },
      ],
    },
    true
  );
}

/* ---- 02 标签 ---- */

function renderTags(data) {
  const top = data.tags.top.slice(0, 10).reverse();
  const c = chart("chartTags");
  c.setOption({
    grid: { left: 4, right: 44, top: 12, bottom: 12, containLabel: true },
    tooltip: baseTooltip({
      formatter: (p) => {
        const t = top[p.dataIndex];
        return `<b>#${esc(t.name)}</b><br/>${t.count} 条 · 占 ${pct(t.share)}<br/><span style="opacity:.6">${t.first} → ${t.last}</span>`;
      },
    }),
    xAxis: axisY({ show: false, splitLine: { show: false } }),
    yAxis: {
      type: "category",
      data: top.map((t) => t.name),
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: INK, fontSize: 11.5, fontFamily: FONT, width: 92, overflow: "truncate" },
    },
    series: [
      {
        type: "bar",
        data: top.map((t, i) => ({
          value: t.count,
          itemStyle: {
            color: gradient("#e8a288", "#d95f3b", true),
            borderRadius: 5,
            opacity: 0.55 + (i / top.length) * 0.45,
          },
        })),
        barMaxWidth: 13,
        label: {
          show: true,
          position: "right",
          color: MUTED,
          fontSize: 10.5,
          fontFamily: FONT,
          formatter: (p) => p.value,
        },
      },
    ],
  });
  $("#tagTotalHint").textContent = `${data.tags.total} 个标签 · 其中 ${data.tags.single} 个只用过 1 次`;
}

function renderTreemap(data) {
  const paint = (nodes, depth) =>
    nodes.map((n) => {
      const base = colorOf(n.path.split("/")[0]);
      const node = {
        name: n.name,
        value: n.value,
        itemStyle: { color: depth === 0 ? base : base + "D0" },
        label: { color: "#fffdf8", fontSize: depth === 0 ? 11.5 : 9.5 },
      };
      if (n.children) node.children = paint(n.children, depth + 1);
      return node;
    });

  const c = chart("chartTreemap");
  c.setOption({
    tooltip: baseTooltip({
      formatter: (p) => `<b>${esc(p.name)}</b><br/>${p.value} 条引用`,
    }),
    series: [
      {
        type: "sunburst",
        data: paint(data.tags.tree, 0),
        radius: ["12%", "100%"],
        center: ["50%", "50%"],
        sort: null,
        nodeClick: false,
        emphasis: { focus: "ancestor" },
        itemStyle: { borderColor: "#fffdf8", borderWidth: 2 },
        levels: [
          {},
          {
            r0: "14%",
            r: "50%",
            label: { rotate: 0, color: "#fffdf8", fontSize: 11, fontFamily: FONT, minAngle: 8 },
          },
          {
            r0: "50%",
            r: "96%",
            label: { rotate: "radial", color: "#fffdf8", fontSize: 9, fontFamily: FONT, minAngle: 7 },
            itemStyle: { borderWidth: 1 },
          },
        ],
      },
    ],
  }, true);
}

function renderTagGrowth(data) {
  const { months, series } = data.tags.growth;
  const c = chart("chartTagGrowth");
  c.setOption({
    grid: { left: 40, right: 18, top: 26, bottom: 56 },
    tooltip: baseTooltip({
      trigger: "axis",
      axisPointer: { lineStyle: { color: "rgba(36,31,26,0.15)" } },
    }),
    legend: {
      bottom: 0,
      icon: "roundRect",
      itemWidth: 9,
      itemHeight: 3,
      textStyle: { color: MUTED, fontSize: 10.5, fontFamily: FONT },
    },
    xAxis: axisX(months.map(monthLabel), {
      boundaryGap: false,
      axisLabel: { color: MUTED, fontSize: 10, interval: 3, fontFamily: FONT },
    }),
    yAxis: axisY({ splitNumber: 3 }),
    series: series.map((s, i) => ({
      name: s.name,
      type: "line",
      data: s.data,
      smooth: 0.35,
      showSymbol: false,
      stack: "total",
      lineStyle: { width: 1.2, color: PALETTE[i % PALETTE.length] },
      itemStyle: { color: PALETTE[i % PALETTE.length] },
      areaStyle: { opacity: 0.28, color: PALETTE[i % PALETTE.length] },
      emphasis: { focus: "series" },
    })),
  });
}

function renderDormant(data) {
  const list = data.tags.dormant;
  const el = $("#dormantList");
  if (!list.length) {
    el.innerHTML = `<li style="color:var(--muted)">没有沉睡超过 120 天的标签，标签体系还很活跃。</li>`;
    return;
  }
  el.innerHTML = list
    .map(
      (d) => `<li>
        <span class="dormant-name">#${esc(d.name)}</span>
        <span class="dormant-count">${d.count} 条</span>
        <span class="dormant-days">${d.days} 天未用</span>
      </li>`
    )
    .join("");
}

/* ---- 03 主题 ---- */

function renderCloud(data) {
  const c = chart("chartCloud");
  const words = data.keywords.cloud;
  if (!words.length) return;
  c.setOption({
    tooltip: baseTooltip({ formatter: (p) => `<b>${esc(p.name)}</b><br/>出现在 ${p.value} 条笔记` }),
    series: [
      {
        type: "wordCloud",
        shape: "circle",
        left: "center",
        top: "center",
        width: "96%",
        height: "92%",
        sizeRange: [12, 40],
        rotationRange: [0, 0],
        gridSize: 10,
        drawOutOfBound: false,
        layoutAnimation: true,
        textStyle: {
          fontFamily: FONT,
          fontWeight: 600,
          color: (p) => colorOf(p.name),
        },
        emphasis: { textStyle: { textShadowBlur: 8, textShadowColor: "rgba(217,95,59,0.35)" } },
        data: words,
      },
    ],
  });
}

function renderKeywordTrend(data) {
  const { months, series } = data.keywords.trend;
  const fresh = data.keywords.fresh || [];
  const box = $id("freshWords");
  if (box) {
    box.innerHTML = fresh.length
      ? `<span class="fresh-label">最近 90 天新冒出</span>` +
        fresh.map((w) => `<span class="chip accent">${esc(w.name)} · ${w.count}</span>`).join("")
      : "";
  }
  const c = chart("chartKeywordTrend");
  c.setOption({
    grid: { left: 38, right: 18, top: 34, bottom: 54 },
    tooltip: baseTooltip({
      trigger: "axis",
      axisPointer: { lineStyle: { color: "rgba(36,31,26,0.15)" } },
    }),
    legend: {
      bottom: 0,
      icon: "roundRect",
      itemWidth: 9,
      itemHeight: 3,
      textStyle: { color: MUTED, fontSize: 10.5, fontFamily: FONT },
      data: series.map((s) => s.name),
    },
    xAxis: axisX(months.map(monthLabel), { axisLabel: { color: MUTED, fontSize: 10, interval: 4, fontFamily: FONT } }),
    yAxis: axisY({ splitNumber: 3 }),
    series: series.map((s, i) => ({
      name: s.name,
      type: "line",
      data: s.data,
      smooth: 0.35,
      showSymbol: false,
      lineStyle: { width: 1.8, color: PALETTE[i % PALETTE.length] },
      itemStyle: { color: PALETTE[i % PALETTE.length] },
      emphasis: { focus: "series" },
    })),
  });
}

function renderTopics(data) {
  const el = $("#topicCards");
  if (!data.topics.length) {
    el.innerHTML = `<p style="color:var(--muted);font-size:13px">还没有带标签的笔记，主题会在你开始用 #标签 之后出现。</p>`;
    return;
  }
  el.innerHTML = data.topics
    .map(
      (t) => `<div class="topic">
        <div class="topic-top">
          <span class="topic-name">${esc(t.name)}</span>
          <span class="topic-count">${t.count} 条 · ${pct(t.share)}</span>
        </div>
        <div class="topic-kw">${t.keywords.map((k) => `<span class="chip">${esc(k)}</span>`).join("")}</div>
        <div class="topic-quote">「${esc(t.sample.content)}」</div>
        <span class="chip accent">${t.recent > 0 ? "近 30 天 " + t.recent + " 条" : "最后记录 " + (t.last || "").slice(0, 7)}</span>
      </div>`
    )
    .join("");
}

/* ---- 04 质量 ---- */

function renderLength(data) {
  const c = chart("chartLength");
  c.setOption({
    grid: { left: 10, right: 16, top: 26, bottom: 28, containLabel: true },
    tooltip: baseTooltip({ formatter: (p) => `${p[0].axisValue} 字：<b>${p[0].value}</b> 条` }),
    xAxis: axisX(data.length.labels, { axisLabel: { color: MUTED, fontSize: 10.5, fontFamily: FONT } }),
    yAxis: axisY({ splitNumber: 3 }),
    series: [
      {
        type: "bar",
        data: data.length.counts,
        barMaxWidth: 34,
        itemStyle: { color: gradient("#f0b9a3", "#d95f3b"), borderRadius: [5, 5, 0, 0] },
        label: { show: true, position: "top", color: MUTED, fontSize: 10, fontFamily: FONT },
      },
    ],
  });
  $("#shortHint").textContent = `${pct(data.length.short_ratio)} 是 30 字以内的碎片`;
}

function renderAvgLen(data) {
  const { months, values } = data.length.avg_trend;
  const c = chart("chartAvgLen");
  c.setOption({
    grid: { left: 40, right: 20, top: 28, bottom: 30 },
    tooltip: baseTooltip({ trigger: "axis", formatter: (p) => `${p[0].axisValue}<br/>平均 <b>${p[0].value}</b> 字` }),
    xAxis: axisX(months.map(monthLabel), { boundaryGap: false, axisLabel: { color: MUTED, fontSize: 10, interval: 4, fontFamily: FONT } }),
    yAxis: axisY({ splitNumber: 3 }),
    series: [
      {
        type: "line",
        data: values,
        smooth: 0.4,
        showSymbol: false,
        lineStyle: { width: 2, color: "#3f6a58" },
        areaStyle: { color: gradient("rgba(63,106,88,0.22)", "rgba(63,106,88,0)") },
      },
    ],
  });
}

function renderLong(data) {
  const el = $("#longList");
  if (!data.length.long.length) {
    el.innerHTML = `<p style="color:var(--muted);font-size:13px">还没有超过 120 字的长笔记。</p>`;
    return;
  }
  el.innerHTML = data.length.long
    .map(
      (n) => `<div class="long-row">
        <div class="long-date">${n.date}</div>
        <div>
          <div class="long-text">${esc(n.content)}${n.content.length >= 220 ? "…" : ""}</div>
          <div class="long-tags">${n.tags.map((t) => `<span class="chip">#${esc(t)}</span>`).join("")}</div>
        </div>
        <div class="long-chars">${n.chars} 字</div>
      </div>`
    )
    .join("");
}

/* ---- 05 洞察 ---- */

function renderInsights(data) {
  const cards = data.insights.cards;
  const el = $("#insightCards");
  const wide = cards.length % 3 === 1;
  el.innerHTML = cards
    .map((c, i) => {
      const cls = wide && i === cards.length - 1 ? "insight wide" : "insight";
      return `<div class="${cls}">
        <span class="insight-icon">${esc(c.icon)}</span>
        <h4>${esc(c.title)}</h4>
        <p>${esc(c.text)}</p>
      </div>`;
    })
    .join("");
}


/* ---- 情绪 ---- */

function moodText(idx) {
  return idx >= 25 ? "明显偏正向" : idx >= 5 ? "略偏正向" : idx > -5 ? "比较平稳" : idx > -25 ? "略偏负向" : "偏负向";
}

function renderEmotion(data) {
  const e = data.emotion;
  if (!e) return;
  const c = chart("chartEmotion");
  c.setOption({
    grid: { left: 44, right: 20, top: 30, bottom: 30 },
    tooltip: baseTooltip({
      trigger: "axis",
      formatter: (ps) => {
        const i = ps[0].dataIndex;
        const v = e.index[i];
        if (v == null) return `${e.months[i]}<br/>这个月没有可判断情绪的笔记`;
        return `<b>${e.months[i]}</b><br/>情绪指数 ${v > 0 ? "+" : ""}${v}<br/>正向 ${e.pos[i]} · 负向 ${e.neg[i]} · 中性 ${e.neutral[i]}<br/><span style="opacity:.6">3 月均线 ${e.ma[i] == null ? "—" : e.ma[i]}</span>`;
      },
    }),
    xAxis: axisX(e.months.map(monthLabel), {
      axisLabel: { color: MUTED, fontSize: 10, interval: 3, fontFamily: FONT },
    }),
    yAxis: axisY({
      min: -100,
      max: 100,
      splitNumber: 4,
      axisLabel: {
        color: MUTED,
        fontSize: 10,
        fontFamily: FONT,
        formatter: (v) => (v > 0 ? "+" + v : v),
      },
    }),
    series: [
      {
        name: "情绪指数",
        type: "line",
        data: e.index,
        smooth: 0.4,
        showSymbol: false,
        connectNulls: true,
        lineStyle: { width: 1.2, color: "rgba(217,95,59,0.45)" },
        areaStyle: { color: gradient("rgba(217,95,59,0.12)", "rgba(217,95,59,0)") },
      },
      {
        name: "3 月均线",
        type: "line",
        data: e.ma,
        smooth: 0.4,
        showSymbol: false,
        connectNulls: true,
        lineStyle: { width: 2.4, color: "#3f6a58" },
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          lineStyle: { color: "#cbb49b", type: "dashed", width: 1 },
          data: [{ yAxis: 0 }],
        },
      },
    ],
  });

  const r = e.recent;
  const box = $id("emotionNow");
  if (!r || r.index == null) {
    box.innerHTML = '<p class="emo-sub">情绪词信号还不够多。</p>';
    return;
  }
  const cls = r.index >= 5 ? "pos" : r.index <= -5 ? "neg" : "mid";
  const total = r.pos + r.neg + r.neutral || 1;
  const bar = (label, val, color) =>
    `<div class="emo-bar"><span>${label}</span><span class="emo-track"><i style="width:${Math.round((val / total) * 100)}%;background:${color}"></i></span><b>${val}</b></div>`;
  box.innerHTML = `
    <div class="emo-index ${cls}">${r.index > 0 ? "+" : ""}${r.index}</div>
    <div class="emo-sub">${r.month} · ${moodText(r.index)} · 当月 ${r.volume} 条</div>
    <div class="emo-bars">
      ${bar("正向", r.pos, "#3f6a58")}
      ${bar("负向", r.neg, "#d95f3b")}
      ${bar("中性", r.neutral, "#c8b89f")}
    </div>
    <div class="emo-label">最常出现的负向词</div>
    <div class="emo-words">${e.top_neg
      .slice(0, 6)
      .map((w) => `<span class="chip neg">${esc(w.word)}</span>`)
      .join("")}</div>`;
}

/* ---- 每月关注重点 ---- */

function renderMonthlyKeywords(data) {
  const m = data.monthly_keywords;
  if (!m || !m.months.length) return;
  const c = chart("chartMonthKw");
  c.setOption({
    grid: { left: 78, right: 18, top: 10, bottom: 82 },
    tooltip: baseTooltip({
      formatter: (p) =>
        `<b>${m.months[p.value[0]]}</b><br/>${esc(m.words[p.value[1]])} · ${p.value[2]} 条`,
    }),
    xAxis: {
      type: "category",
      data: m.months.map(monthLabel),
      splitArea: { show: true, areaStyle: { color: ["rgba(0,0,0,0)", "rgba(240,232,219,0.4)"] } },
      axisLine: { lineStyle: { color: LINE } },
      axisTick: { show: false },
      axisLabel: { color: MUTED, fontSize: 9.5, rotate: 40, fontFamily: FONT },
    },
    yAxis: {
      type: "category",
      data: m.words,
      axisLine: { show: false },
      axisTick: { show: false },
      splitArea: { show: false },
      axisLabel: { color: INK, fontSize: 10.5, fontFamily: FONT },
    },
    visualMap: {
      min: 0,
      max: m.max,
      calculable: false,
      orient: "horizontal",
      left: "center",
      bottom: 8,
      itemWidth: 10,
      itemHeight: 80,
      textStyle: { color: MUTED, fontSize: 10, fontFamily: FONT },
      inRange: { color: ["#fbf4ea", "#f3cdbd", "#e28a67", "#d95f3b", "#a8401d"] },
    },
    series: [
      {
        type: "heatmap",
        data: m.data,
        itemStyle: { borderColor: "#fffdf8", borderWidth: 2, borderRadius: 3 },
        emphasis: { itemStyle: { borderColor: INK, borderWidth: 1 } },
      },
    ],
  });

  const box = $id("monthkwRecent");
  box.innerHTML = m.recent
    .map(
      (it) => `<div class="monthkw-col">
        <div class="monthkw-month">${it.month}<span>${it.total} 条</span></div>
        <div class="chips">${it.keywords
          .slice(0, 6)
          .map((k) => `<span class="chip">${esc(k.word)}<b>${k.count}</b></span>`)
          .join("")}</div>
      </div>`
    )
    .join("");
}

/* ---- 随机漫步 ---- */

let walkLastId = null;

function closeWalk() {
  $("#walkModal").hidden = true;
}

async function randomWalk() {
  try {
    const url = API_BASE + "/api/random" + (walkLastId ? "?exclude=" + encodeURIComponent(walkLastId) : "");
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "抽取失败");
    const n = data.note;
    walkLastId = n.id;
    $("#walkDate").textContent = n.created_at.slice(0, 16);
    $("#walkTags").innerHTML = n.tags.map((t) => `<span class="chip">#${esc(t)}</span>`).join("");
    $("#walkContent").textContent = n.content;
    $("#walkChars").textContent =
      `${n.chars} 字` + (n.images ? ` · 含 ${n.images} 张图片` : "") + ` · 共 ${data.total} 条笔记`;
    $("#walkModal").hidden = false;
  } catch (e) {
    console.error(e);
    // 失败时也打开弹窗，避免“点了没反应”
    $("#walkDate").textContent = "随机漫步失败";
    $("#walkTags").innerHTML = "";
    $("#walkContent").textContent =
      "没能连上本地分析服务（" + (e && e.message ? e.message : "未知错误") + "）。\n请稍后再试，或刷新页面。";
    $("#walkChars").textContent = "";
    $("#walkModal").hidden = false;
  }
}

/* ---------------- 交互 ---------------- */

function openModal() {
  $("#modal").hidden = false;
  $("#modalResult").hidden = true;
  $("#progress").hidden = true;
  $("#barFill").style.width = "0%";
}

function closeModal() {
  $("#modal").hidden = true;
}

function setProgress(p, text) {
  $("#progress").hidden = false;
  $("#barFill").style.width = p + "%";
  $("#progressText").textContent = text;
}

function uploadFile(file) {
  if (!file) return;
  const ok = /\.(zip|html?|json)$/i.test(file.name);
  if (!ok) {
    showResult("只支持 .zip、.html、.json 文件", true);
    return;
  }
  if (file.size > 200 * 1024 * 1024) {
    showResult(
      "文件超过 200MB。flomo 导出包通常大部分是图片和录音——可以先解压，只导入其中的 .html 文件即可（图片多时很常见）。",
      true
    );
    return;
  }
  const xhr = new XMLHttpRequest();
  xhr.open("POST", API_BASE + "/api/import");
  xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.onprogress = (e) => {
    if (e.lengthComputable) setProgress(Math.round((e.loaded / e.total) * 100), "上传中…");
  };
  xhr.upload.onload = () => setProgress(100, "解析中…");
  xhr.onload = () => {
    let res = {};
    try {
      res = JSON.parse(xhr.responseText);
    } catch (e) {}
    if (xhr.status === 200 && res.ok) {
      setProgress(100, "完成");
      showResult(`导入成功：新增 ${res.added} 条，更新 ${res.updated} 条，当前共 ${res.count} 条。正在刷新…`);
      setTimeout(refreshPage, 1200);
    } else {
      setProgress(100, "失败");
      showResult(res.error || "导入失败，请确认文件是 flomo 的导出包", true);
    }
  };
  xhr.onerror = () => showResult("网络错误，请确认本地服务仍在运行", true);
  xhr.send(file);
}

function refreshPage() {
  const fn = window.__FLOMO_RELOAD__;
  if (typeof fn === "function") fn();
  else location.reload();
}

function showResult(text, isError = false) {
  const el = $("#modalResult");
  el.hidden = false;
  el.textContent = text;
  el.classList.toggle("error", isError);
}

async function loadDemo() {
  if (state.data && state.data.mode === "real") {
    const ok = confirm("载入样例会清空当前的真实数据（本地 SQLite），确定继续吗？");
    if (!ok) return;
  }
  try {
    const res = await fetch(API_BASE + "/api/demo", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "失败");
    refreshPage();
  } catch (e) {
    showResult("生成样例失败：" + e.message, true);
  }
}

let uiBound = false;

function bindUI() {
  if (uiBound) return;
  uiBound = true;
  $("#importBtn").addEventListener("click", openModal);
  $("#closeModal").addEventListener("click", closeModal);
  $("#modal").addEventListener("click", (e) => {
    if (e.target.id === "modal") closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeModal();
      closeWalk();
    }
  });

  const drop = $("#drop");
  const input = $("#fileInput");
  drop.addEventListener("click", () => input.click());
  input.addEventListener("change", () => uploadFile(input.files[0]));
  ["dragenter", "dragover"].forEach((ev) =>
    drop.addEventListener(ev, (e) => {
      e.preventDefault();
      drop.classList.add("over");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    drop.addEventListener(ev, (e) => {
      e.preventDefault();
      drop.classList.remove("over");
    })
  );
  drop.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    uploadFile(file);
  });

  $("#walkBtn").addEventListener("click", randomWalk);
  $("#walkAgain").addEventListener("click", randomWalk);
  $("#walkClose").addEventListener("click", closeWalk);
  $("#walkModal").addEventListener("click", (e) => {
    if (e.target.id === "walkModal") closeWalk();
  });
  $("#demoBtn").addEventListener("click", loadDemo);
  $("#emptyImport").addEventListener("click", openModal);
  $("#emptyDemo").addEventListener("click", loadDemo);

  // 导航高亮
  const sections = [...ROOT.querySelectorAll("section[id]")];
  const links = [...ROOT.querySelectorAll(".nav a")];
  const highlight = () => {
    const y = window.scrollY + 150;
    let current = sections[0];
    for (const s of sections) if (s.offsetTop <= y) current = s;
    links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#" + current.id));
  };
  window.addEventListener("scroll", highlight, { passive: true });
  highlight();

  let t;
  window.addEventListener("resize", () => {
    clearTimeout(t);
    t = setTimeout(() => Object.values(state.charts).forEach((c) => c.resize()), 160);
  });
}

/* ---------------- boot ---------------- */

async function boot() {
  Object.values(state.charts || {}).forEach((c) => {
    try {
      c.dispose();
    } catch (e) {}
  });
  state.charts = {};
  bindUI();
  try {
    const res = await fetch(API_BASE + "/api/data");
    if (!res.ok) throw new Error("empty");
    const data = await res.json();
    render(data);
    $("#emptyState").hidden = true;
  } catch (e) {
    $("#emptyState").hidden = false;
  }
}

if (typeof window !== "undefined" && window.__FLOMO_DEFER__) {
  window.__FLOMO_BOOT__ = boot;
} else {
  boot();
}
