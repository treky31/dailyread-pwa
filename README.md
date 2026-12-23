# DailyRead · 个人平板英语精读与翻译 PWA

专为安卓 / 鸿蒙学习平板打造的个人英语精读网页应用（PWA），支持 **GitHub Actions 每天早上 7:00 自动抓取**《China Daily 双语新闻》与《BBC》英语新闻、长按划词/划句翻译、盲译对比练习以及本地生词本。

## 目录结构

```text
dailyread-pwa/
├── index.html                          # 平板端 PWA 主页面（含划词翻译、盲译练习、生词本）
├── manifest.json                       # PWA 清单（支持平板添加到主屏幕全屏运行）
├── sw.js                               # Service Worker（在线优先更新，离线可继续阅读）
├── icons/icon.svg                      # 桌面图标
├── data/articles.json                  # 每日自动更新的文章数据源
├── scripts/
│   ├── fetch_news.py                   # 定时抓取 China Daily 双语与 BBC RSS 的 Python 脚本
│   └── requirements.txt                # Python 依赖
└── .github/workflows/daily_update.yml  # GitHub Actions 每日定时任务
```

## 零成本部署步骤（约 5 分钟）

### 第 1 步：上传到 GitHub 仓库
1. 登录 [GitHub](https://github.com/)，点击右上角 **+** -> **New repository**，新建一个仓库（例如命名为 `dailyread-pwa`，建议选 **Public** 以免费使用 GitHub Pages）。
2. 将本压缩包解压后的所有文件（注意包含 `.github` 隐藏文件夹）上传到该仓库根目录。

### 第 2 步：开启免费网站托管（GitHub Pages）
1. 进入仓库的 **Settings** -> 左侧 **Pages**。
2. 在 **Build and deployment** -> **Source** 选择 **Deploy from a branch**，分支选 `main`，目录选 `/ (root)`，点击 **Save**。
3. 等待 1 分钟，页面上方会显示你的专属访问网址（例如 `https://你的用户名.github.io/dailyread-pwa/`）。
   - 如果在国内访问 GitHub Pages 较慢，也可以将同一个 GitHub 仓库免费导入 **Cloudflare Pages** 或 **Vercel**，访问速度更快。

### 第 3 步：开启每日自动抓取新闻
1. 进入仓库的 **Actions** 标签页，如果看到启用提示，点击 **I understand my workflows, go ahead and enable them**。
2. 点击左侧的 **Daily English News Update** -> 点击右侧 **Run workflow** 手动测试一次。
3. 以后每天北京时间 **早上 7:00**，GitHub 会自动运行 `scripts/fetch_news.py` 抓取最新文章并更新 `data/articles.json`，你的平板打开就是当天新内容。

### 第 4 步：安装到你的学习平板桌面
1. 在学习平板上用 **Chrome、Edge 或系统自带浏览器** 打开你的专属网址。
2. 点击浏览器右上角菜单 -> 选择 **「安装应用」** 或 **「添加到主屏幕」**。
3. 桌面会出现 **DailyRead** 图标，点击即可全屏独立运行，体验与原生 APP 一致。

## 进阶：接入 AI 大模型实现“长难句深度解析”（可选）

默认已经内置了 **离线精读词典** 和 **MyMemory 免费在线翻译**，无需任何配置即可使用。

如果你想获得更地道的长难句翻译与语法拆解，可以按以下方式配置你自己的大模型 API（如 DeepSeek、通义千问、Kimi 或 Gemini 的 OpenAI 兼容接口）：
- **在平板端划词时使用**：打开网页左下角 **「翻译引擎设置」**，选择 **「自定义 AI 大模型（OpenAI 兼容）」**，填入 `Base URL`、`Model` 和 `API Key`（仅保存在你平板本地浏览器中，不会上传到任何服务器）。
- **在每日抓取时自动给 BBC 文章配中文译文**：在 GitHub 仓库的 **Settings -> Secrets and variables -> Actions** 中，添加 `LLM_API_KEY`（以及可选的 `LLM_BASE_URL`、`LLM_MODEL`），定时脚本就会自动把纯英文的 BBC 文章逐段翻译好写入 `articles.json`。
