<div align="center">

<img src="docs/sprites_banner.png" alt="鲸鲸 Big-feiyu Sprites Showcase" width="100%" />

# 🐳 Big-feiyu · 「鲸鲸」DeepSeek 蓝色大肥鱼 AI 桌面宠物

**会偷拖 Windows 原生桌面图标 · 0 占用识别当前应用抓摸鱼 · 狂炫白米饭计 Token · 贱萌斗嘴还能干活的独立桌面小祖宗**

[![Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](https://github.com/WenNinghan/Big-feiyu/releases/latest)
[![Release v1.2.0](https://img.shields.io/github/v/release/WenNinghan/Big-feiyu?color=FF6B9D&label=Download%20APP)](https://github.com/WenNinghan/Big-feiyu/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/GUI-PySide6%2060FPS-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![LLM](https://img.shields.io/badge/LLM-DeepSeek%20%7C%20Anthropic%20%7C%20OpenAI%20%7C%20Ollama-4D6BFE)](https://api.deepseek.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-F5C542.svg)](LICENSE)

<h3>⬇️ <a href="https://github.com/WenNinghan/Big-feiyu/releases/latest">点击下载 Windows 独立桌面 APP（免装 Python · 双击即玩！）</a></h3>

</div>

---

## ✨ 实机效果一览（高清实机 GIF 动图）

<div align="center">
<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/demo_icon_play.gif" alt="原生真图标偷拖跳房子攀岩" width="100%" /><br />
      <b>🏃 偷拖 Steam · 跳房子 · 攀岩登顶</b>
    </td>
    <td align="center" width="33%">
      <img src="docs/demo_wheel_rice.gif" alt="深海星环喂吃白饭晕碳" width="100%" /><br />
      <b>🍚 展开深海星环 · 狂炫白饭晕碳</b>
    </td>
    <td align="center" width="33%">
      <img src="docs/demo_app_uia.gif" alt="0占用识别Chrome标签页抓摸鱼" width="100%" /><br />
      <b>⚡ 0 占用识别浏览器标签页抓摸鱼</b>
    </td>
  </tr>
</table>
</div>

<details>
<summary>🖼️ 查看静态四格高清总览长图</summary>
<br />
<div align="center">
  <img src="docs/demo_scenes.png" alt="鲸鲸桌宠实机四格演示" width="100%" />
</div>
</details>

<details>
<summary>📊 查看 3:4 今日摸鱼 & 吃米日报分享卡片预览</summary>
<br />
<div align="center">
  <img src="docs/daily_report_demo.png" alt="鲸鲸今日摸鱼与吃米日报卡片" width="460" />
</div>
</details>

<details>
<summary>🎨 查看 3:4 深海星环海报封面</summary>
<br />
<div align="center">
  <img src="docs/cover.png" alt="鲸鲸桌宠封面海报" width="460" />
</div>
</details>

---

## 🌟 核心特性

| 模块 | 亮点说明 |
| :--- | :--- |
| **🖥️ 多显示器跨屏攀爬巡逻** | 自动读取 Windows 真实多屏拓扑排布（支持左右屏、上下堆叠屏与混合 DPI）：可**自由拖去任意副屏落脚**，也能顺着屏幕边框**走过去 → 爬墙/跃下 → 跨屏巡逻**，气泡与星环永远贴合所在屏幕！ |
| **🍱 万物皆可投喂大肥鱼** | 直接把**图片 / 代码 / 报错日志 / Markdown / TXT / Word (.docx)** 或选中文字拖到鲸鲸身上松手投喂：触发发光投喂光环 + 炫饭动画，流式总结要点、排错或毒舌锐评！ |
| **🔉 轻柔陪伴音效 & 防刷屏护耳** | **0% GPU 占用**的独立音量引擎（默认轻柔 35% 语音 + 45% 交互音效），支持托盘一键切 `静音/轻柔/适中/响亮`、**12 秒全局语音防刷屏冷却**、**深夜（23:00–07:00）自动柔化护耳**，聊天仅播 0.6s 软萌拟声词绝不打断干活！ |
| **👻 重度工作防挡：穿透 & 躲猫猫** | 一键开启 **Win32 鼠标穿透模式**（点击直达底层 IDE/微信）或 **自动躲猫猫避让**（鼠标靠近时半透明贴边藏起），搭配**静默眼神跟随**与**全屏游戏/观影自动隐身**，专注办公零干扰！ |
| **🏃 真·原生桌面图标互动** | 直接通过 Win32 `SysListView32`（`LVM_SETITEMPOSITION32`）操作你桌面上**真实可见的原生图标**：**偷拖 Steam/微信图标遛弯**、**踩着图标 Duang~ 跳房子**、**把回收站当攀岩墙登顶**、**倚靠图标坐下**，玩完自动放回原位！ |
| **⚡ 0% 轮询识别当前应用** | 采用 Win32 内核事件钩子 `SetWinEventHook` + 进程内 COM `UIAutomationCore.dll`（<40ms 局部扫描）：打开浏览器 / B站 / VS Code 时**自动切应用模式**，实时识别真实标签页并跳上去抓你摸鱼，绝不隔空穿帮戳底层桌面！ |
| **🍚 大肥鱼社区热梗全还原** | 内置 **23 套 512×512 精修透明立绘** + 60FPS 弹簧挤压形变 + 海洋粒子特效。支持**喂吃大白饭（同步统计消耗的 Token）**、**连炫三碗晕碳抱尾巴睡着**、**举空碗讨充值**、**服务器繁忙冒烟**、**✋😐🤚 Absolute Cinema** 等经典名梗！ |
| **😈 贱萌反差人格 & 流式秒回** | 融合 Doro × 塔菲式嘴硬心软灵魂，支持 **OpenAI 与 Anthropic Messages (`/v1/messages`) 双协议** + **一键拉取中转站模型** + **SSE 流式打字机实时出字**（首字 0.4s 起）。支持 DeepSeek / Claude / OpenAI / Gemini / 本地 Ollama！ |
| **👀 按需看屏 & 剪贴板快问** | **隐私安全**：仅在主动点击「👀 偷看屏幕」或提问时截当前窗口发给多模态模型精准锐评/排错（平时 0 截屏）；「📋 问剪贴板」一键翻译、解释报错或毒舌点评复制内容。 |
| **📊 3:4 摸鱼&吃米日报 + 🍅 番茄钟** | 0 占用记录每日搬砖 vs 摸鱼时长、炫白饭数与 Token，一键生成 **1080×1440 小红书/朋友圈战报图**并支持复制到剪贴板；自带悬浮**海洋沙漏番茄钟**伴你专注。 |
| **🔔 轻量化二次元音效 + 全屏隐身** | 内置温柔 Q 弹的纯音效层（摸头叮铃 / 喂白饭 / 跳房子 Duang~，绝无恐怖机械音），支持放入真人录制语音包自动触发；全屏打游戏/看电影时基于 Win32 原生接口**自动隐身防打扰**，退出全屏自动回来吐槽！ |
| **🧭 自适应深海星环菜单** | 单击鲸鲸原地乖巧静止不乱跑，根据她所处屏幕位置智能展开 **360° 深海星环（屏幕中央） / 200° 上半弧（贴近任务栏） / 紧凑卡片（停靠角落）**，零遮挡零错位。 |
| **🖥️ 原生独立 EXE 零黑框** | 内置 C# 编写的轻量原生启动器 `鲸鲸桌宠.exe`（附多尺寸蓝鲸图标与单实例防重复打开保护），彻底告别 PowerShell 闪退黑框。 |

---

## 🚀 快速开始（Windows 10 / 11）

### 方式一：直接下载独立桌面 APP（推荐 · 无需安装 Python！）

前往 [**Releases 最新版本页**](https://github.com/WenNinghan/Big-feiyu/releases/latest) 下载任一版本：

- **✨ 单文件绿色 APP（最省事）**：下载 `Big-feiyu-v1.2.0-Windows-SingleApp.exe` → **直接双击运行**，无需解压、无需环境！
- **⚡ 秒开便携压缩包（推荐常驻）**：下载 `Big-feiyu-v1.2.0-Windows-Portable.zip` → 解压后双击 `鲸鲸桌宠.exe`，每次启动 <1 秒！

> 🛡️ **Windows 首次运行提示说明**：由于个人开源软件未购买商业代码签名证书，Windows SmartScreen 首次可能会弹出「Windows 已保护你的电脑」提示，点击 **「更多信息」→「仍要运行」** 即可（全部源码 100% 公开可查，并附带 `SHA256SUMS.txt` 校验码）。

---

### 方式二：从源码运行（开发者 / 二次开发）

```bash
git clone https://github.com/WenNinghan/Big-feiyu.git
cd Big-feiyu

# 建议使用虚拟环境（可选）
python -m venv .venv
.venv\Scripts\activate

# 安装核心依赖（仅 PySide6 / openai / Pillow，极速安装）
pip install -r requirements.txt

# 启动鲸鲸（或直接双击根目录的 鲸鲸桌宠.exe）
python main.py
```

> 💡 **平滑覆盖更新**：升级新版本时直接双击新版 EXE 会自动平滑接管旧进程；命令行也可运行 `鲸鲸桌宠.exe --restart`（或 `python main.py --restart`）强制无缝重启。
> 如需自己重新打包免 Python 的独立 Windows Release，运行 `python scripts/build_release.py` 即可一键生成单文件 EXE 与便携 ZIP。

---

## 🧠 接入大模型（DeepSeek / 本地 Ollama 等）

鲸鲸开箱即支持离线互动与本地指令解析；填入 API Key 后解锁完整高情商贱萌斗嘴与自由思考大脑：

1. 单击鲸鲸展开星环 → 点击 **`⚙ 话痨/设置`**（或在聊天框右上角点设置图标）
2. 在「模型供应商」中选择：
   - **DeepSeek（推荐）**：填写你的 `DEEPSEEK_API_KEY`（也支持直接读取系统环境变量）
   - **本地 Ollama（零成本免费）**：启动本地 Ollama 后一键选中即可，无需 API Key
   - 也支持 **硅基流动 / 通义千问 / OpenAI / Gemini / 任意 OpenAI 兼容接口**
3. 可自由调节 **活动模式**（自己去玩 / 左下坐着 / 右下坐着 / 专注安静）与 **话痨程度**（0 绝对安静 ~ 3 塔菲附体）。

---

## 🎮 互动与快捷键速查

| 操作 | 效果 |
| :--- | :--- |
| **左键单击鲸鲸** | 原地乖巧停住，展开自适应 **深海星环动作菜单** |
| **左键双击 / `Alt + J`** | 呼出 / 隐藏 **聊天指令 & 偷看内心想法** 面板 |
| **鼠标摸头顶/呆毛** | 触发摸头杀：脸红冒爱心 💕 + 好感度 UP |
| **戳大鲸尾** | 触发河豚炸毛：溅水花回怼 💢 |
| **拖文件/图片/文字到鲸鲸身上** | 触发「🍚 投喂大肥鱼」光环：炫完立刻流式帮你**总结文档 / 排错代码 / 点评图片** |
| **按住拖拽拎起（支持跨副屏！）** | 物理摆动晃脚，可直接拖放到**任意多显示器副屏**任务栏上方 Q 弹着陆 |
| **聊天发口语指令** | 例如：`去2号屏`、`去上面屏幕`、`小声点`、`穿透模式`、`5分钟后提醒我喝水`、`在B站搜大肥鱼`、`截个图`、`闭嘴安静` |

---

## 📂 项目结构

```text
Big-feiyu/
├── main.py                     # 程序主入口（含单实例 IPC 唤起与崩溃日志）
├── 鲸鲸桌宠.exe / 启动鲸鲸.bat   # 无黑框原生 Windows 启动器
├── requirements.txt            # 极简核心依赖
├── src/
│   ├── pet_window.py           # 60FPS 主渲染窗口、物理状态机、分区互动与防重复行为牌堆
│   ├── sprite_manager.py       # 23 套透明立绘管理 + 弹簧挤压形变 + 眨眼/呼吸动画
│   ├── particles.py            # 海洋气泡 / 金色十字星 / 爱心 / 白米饭 / 水花 / Zzz 粒子引擎
│   ├── desktop_scanner.py      # Win32 SysListView32 真实桌面图标扫描、Z-Order 遮挡过滤与真拖动
│   ├── ui_inspector.py         # 进程内 COM UIAutomation 活跃窗口控件识别（<40ms）
│   ├── event_watcher.py        # 0% 轮询占用的 SetWinEventHook 窗口切换内核监听器
│   ├── llm_brain.py            # DeepSeek/OpenAI 兼容大脑、Token 记账与内心独白流
│   ├── command_executor.py     # 安全桌面指令执行器（提醒/搜索/打开应用/媒体/截屏）
│   ├── ui_radial_menu.py       # 自适应 3 形态星环菜单（RING / ARCH / PANEL）
│   ├── ui_chat.py              # 深海蕾丝风格聊天与内心想法面板
│   ├── ui_bubble.py            # 玻璃拟态气泡对话框
│   ├── ui_settings.py          # 大模型、人格、话痨度与停靠设置窗口
│   ├── hotkey_win32.py         # 原生 Win32 全局热键（Alt+J）
│   ├── voice_engine.py         # 语音播放 & 自定义语音包预留接口
│   └── config.py               # 配置与记忆状态管理（本地数据存放在 .gitignore 的 data/）
├── assets/
│   ├── sprites/                # 23 套 512×512 透明 PNG 立绘 + 圆形头像
│   ├── voice_clips/            # 预留自定义真实语音包目录
│   └── jingjing.ico            # 多尺寸 Windows 应用图标
├── launcher/                   # 原生 C# 无黑框启动器源码
├── scripts/                    # 独立 EXE 构建脚本 & 立绘绿幕抠图对齐管线
└── promo/                      # 60FPS 竖屏实机宣传片 & 3:4 封面渲染源码
```

---

## 🗺️ Roadmap

- [x] 23 套精修透明立绘 + 60FPS 物理弹簧动画与海洋粒子
- [x] Windows 原生桌面真实图标拖动 / 跳房子 / 攀岩 / 倚靠 & 玩完归位
- [x] 0% 轮询占用当前应用识别（`SetWinEventHook` + UIA）
- [x] DeepSeek / Ollama 大脑 + 桌面指令执行 + 角落停靠与安静防打扰控制
- [x] 独立无黑框 Windows 启动器 `鲸鲸桌宠.exe`
- [ ] 接入真实萌系定制语音包（`assets/voice_clips/` 原声触发 & 声线克隆）
- [ ] 更多社区二创联动动作与节日限定换装

---

## 💙 致谢与声明

- 角色形象灵感来源于 DeepSeek 社区二创「深海蓝鲸娘（大肥鱼）」设定参考：[deepseek-whale-girl](https://treapgogo.github.io/deepseek-whale-girl/)
- 本项目为非商业开源爱好者二创作品，与 DeepSeek 官方无隶属关系。
- 欢迎 **Star ⭐ / Fork / PR**，也欢迎在 Issues 里提交你想让鲸鲸学会的新整活技能！
