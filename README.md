# 通用自动化工具（Automation Tool）

一个 Windows 桌面自动化工具：把「点击 / 输入 / 找图 / 找字 / 找颜色」等动作编排成任务，
一键运行或按条件触发，适合重复性操作自动化。PySide6 深色主题界面，全程可视化配置，无需写代码。

## 功能特性

- **任务编排**：一个任务由多个步骤组成，支持新建 / 编辑 / 复制 / 删除，SQLite 持久化
- **丰富的步骤类型**：
  - 鼠标：单击 / 连击 / 双击 / 移动 / 拖拽 / 滚轮
  - 键盘：按键（支持 `ctrl+c` 组合键）/ 文本输入
  - 识别：找图点击 / 找文字点击（OCR）/ 找颜色点击
  - 等待：固定等待（可加随机抖动）/ 等待图片出现 / 等待文字出现
  - 条件：若图片存在则执行子步骤
- **步骤前置条件**：图片 / 文字 / 颜色出现时才触发该步骤（触发式自动化）
- **失败处理策略**：每步可配置失败后重试 / 忽略并继续 / 终止任务
- **即时判断模式**：找图 / 找字可只判断一次不阻塞等待
- **运行控制**：运行时按钮状态联动，`F12` 全局热键随时停止（软件不在前台也生效）
- **运行日志**：四色分级（信息 / 警告 / 错误 / 成功），失败带诊断信息
- **深色主题 UI**：靛蓝紫罗兰配色（Night Indigo + Dream Violet），弹窗全汉化

## 运行环境

- Windows 10 / 11
- Python 3.10+（推荐 3.12）

## 安装

```powershell
# 建议用国内镜像
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

依赖：PySide6、pywin32、mss、opencv-python、numpy、Pillow、keyboard、rapidocr_onnxruntime。

## 启动

```powershell
python main.py
```

> 提示：键盘监听 / 输入模拟在部分环境下需要管理员权限，若热键或输入不生效，请以管理员身份运行。

## 快速上手

1. 点「新建任务」，填写任务名
2. 「添加步骤」选择类型（如 找图点击），在弹窗里配置坐标 / 模板 / 阈值 / 超时等
   - 坐标可用「拾取」按钮在屏幕上点选；模板可用框选工具截取
3. 回到主界面选中任务，点「▶ 运行」；右侧查看运行日志
4. 任何时候按 `F12` 全局停止

## 目录结构

```
automation_tool/
├── main.py               # 入口
├── requirements.txt
├── core/                 # 核心层（不含 UI）
│   ├── actions.py        # 步骤类型定义
│   ├── executor.py       # 任务执行引擎
│   ├── database.py       # SQLite 持久化
│   ├── image_matcher.py  # OpenCV 模板匹配
│   ├── ocr_engine.py     # RapidOCR 文字识别
│   ├── window_manager.py # 窗口绑定/管理
│   └── input_simulator.py# 鼠标键盘模拟
├── ui/                   # 界面层
│   ├── main_window.py    # 主窗口
│   ├── task_editor.py    # 任务/步骤编辑器
│   ├── pickers.py        # 坐标拾取/区域框选
│   └── theme.py          # 全局深色主题
└── docs/                 # 技术文档 / 操作手册(md+html) / 迭代文档
```

## 文档

- `docs/操作手册.md` / `docs/操作手册.html`：面向使用者的完整操作说明
- `docs/技术文档.md`：架构、模块职责与扩展指南
- `docs/迭代文档.md`：版本变更记录

## 说明

- `automation.db` 与 `assets/templates/`（框选截图模板）属于本地用户数据，已加入 .gitignore，不随仓库分发
- 本项目仅用于个人合规场景的桌面自动化，请勿用于违反目标软件用户协议或法律法规的用途
