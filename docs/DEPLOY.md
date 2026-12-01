# 部署与发布

先选清楚你要的是哪一种「上线」：

| 目标 | 做法 | 适合 |
| --- | --- | --- |
| 让别人拿到源码、在自己电脑上跑 | 发到 GitHub | 开源分享、小红书引流 |
| 自己有个网址，手机也能打开 | Docker / VPS + 密码 | 个人长期使用 |
| 纯静态网页（GitHub Pages / Vercel） | 不推荐，需改造 | 只放截图或只读演示 |

核心原因：看板的「导入数据」「随机漫步」依赖本地 Python 服务，纯静态托管跑不了这两个功能。

---

## 1. 发布到 GitHub

### 1.1 发布前检查（很重要）

```bash
cd flomo-dashboard
git init
git add .
git status
```

确认 `git status` 里**没有**这些内容：

- `data/`（你的笔记数据库）
- `*.sqlite`、`dashboard.json`
- 任何包含真实笔记的截图

仓库里只应有代码、`docs/` 里的样例截图、`vendor/` 里的离线依赖。`.gitignore` 已经处理好了，但提交前还是看一眼。

### 1.2 提交并推送

```bash
git commit -m "feat: flomo notes analytics dashboard"
git branch -M main
git remote add origin git@github.com:<你的用户名>/flomo-dashboard.git
git push -u origin main
```

没有仓库时先在 GitHub 网页上 New repository（不要勾选初始化 README），再执行上面的命令。

### 1.3 仓库设置建议

- **Description**：`把 flomo 导出的笔记变成记录节奏、情绪曲线、标签与月度关键词的本地分析看板`
- **Topics**：`flomo` `notes` `dashboard` `pkm` `data-visualization` `python` `echarts` `self-hosted`
- **Website**：留空即可（不是在线 Demo）
- 在 README 顶部放截图（已经放好），GitHub 会自动展示

### 1.4 别人怎么用

```bash
git clone https://github.com/<你的用户名>/flomo-dashboard.git
cd flomo-dashboard
python3 app.py demo      # 先看样例
python3 app.py serve     # 打开 http://127.0.0.1:8770
```

macOS 可以直接双击 `start.command`，Windows 双击 `start.bat`。

---

## 2. Docker 部署

适合有一台 VPS、NAS 或常开的电脑。

```bash
docker compose up -d --build
```

- 服务地址：`http://服务器IP:8770`
- 数据保存在 Docker volume `flomo-data`，重建容器不丢

导入数据（把导出包拷进容器再导入）：

```bash
docker compose cp ~/Downloads/flomo_export.zip flomo-dashboard:/tmp/flomo.zip
docker compose exec flomo-dashboard python3 app.py import /tmp/flomo.zip
```

> 导出包超过 200MB 时，先在电脑上解压，只拷其中的 `.html` 进去。

备份 / 迁移：

```bash
docker compose cp flomo-dashboard:/data/flomo.sqlite ./flomo-backup.sqlite
```

---

## 3. 加 HTTPS 和密码

**不要**把 8770 直接暴露到公网——里面是你几年的日记。最省事的是 Caddy：

```caddyfile
dashboard.example.com {
	basic_auth {
		me $2a$14$替换成下面的哈希
	}
	reverse_proxy 127.0.0.1:8770
}
```

```bash
caddy hash-password --plaintext '你的密码'
```

Caddy 会自动申请证书。Caddy 2.8 之前把 `basic_auth` 写成 `basicauth`。

nginx 版本：

```nginx
server {
    listen 443 ssl;
    server_name dashboard.example.com;

    ssl_certificate     /etc/letsencrypt/live/dashboard.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dashboard.example.com/privkey.pem;

    auth_basic           "flomo";
    auth_basic_user_file /etc/nginx/.htpasswd;   # htpasswd -c 生成

    location / {
        proxy_pass http://127.0.0.1:8770;
        proxy_set_header Host $host;
    }
}
```

更严格的做法：Cloudflare Access、Tailscale、只允许自己的 IP。

---

## 4. 平台部署（Fly.io / Render / Railway）

思路一样：跑这个容器，挂一块持久磁盘。

- 设置环境变量 `FLOMO_DATA_DIR=/data`
- 把磁盘挂到 `/data`
- 注意免费实例会休眠，冷启动后第一次打开会慢几秒

各平台的配置格式不同，这里不展开；只要保证「容器 + 持久卷 + 8770 端口」即可。

---

## 5. 为什么不能直接丢 GitHub Pages

看板是「Python 服务 + 静态前端」：

- `/api/data` 需要 Python 现场算；
- `/api/import` 需要写 SQLite；
- `/api/random` 需要查库。

纯静态托管没有后端，这些都会 404。如果只是想让别人「看一眼长什么样」，可以：

1. 用 `python3 app.py demo` 的数据截图；
2. 或把 `docs/preview*.png` 放进 Pages 当作品集。

真要做纯静态版，需要改成「导出一次 JSON、前端只读」的模式（导入和随机漫步会退化）。这不在当前版本范围内。

---

## 6. 安全清单

- [ ] `data/` 没有被提交到 Git
- [ ] 公网访问有密码 / Access / 内网限制
- [ ] HTTPS 已启用
- [ ] 截图里没有真实笔记内容
- [ ] 定期备份 `flomo.sqlite`
