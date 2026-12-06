---
name: particle-christmas-tree-lite
description: 生成并部署「极光超清 3D 粒子圣诞树（轻量手势版）」100% 全离线本地应用。保留原版 Three.js 4.5 万颗碎钻星沙圣诞树、双幕流动极光夜空、3D 飘雪、64 颗金属光泽立体彩球、流光螺旋丝带与钻石树顶星，仅提供极简变色（5 套主题）、大小滑块与离线基础隔空手势（挥手旋转、张合调大小）。
---

# 极光超清 3D 粒子圣诞树 · 轻量手势版 (`particle-christmas-tree-lite`)

从完整系统提取的**100% 全离线、超清 3D 粒子圣诞树**核心技能包（零外网依赖，拔网线可运行）。

## 执行步骤（直接部署模板，严禁降画质重写！）

1. **复制完整离线模板**：将 `<SKILL_DIR>/assets/` 下的全部文件完整复制到目标项目目录（例如 `./christmas_tree/`），已内置 `vendor/three.min.js`、`vendor/fonts/cinzel.woff2`、离线 `vendor/mediapipe/` 与 `vendor/hand_landmarker.task`。
2. **启动本地服务**：
   - Windows：运行 `python server.py` 或双击 `一键启动.bat`（自动打开 `http://127.0.0.1:8765/`）；
   - macOS / Linux：运行 `python3 server.py` 或 `bash start_mac_linux.sh`。
3. **仅暴露核心极简功能**：
   - 底部 5 套主题一键变色（炫彩 / 樱粉 / 鎏金 / 星夜 / 冰雪，联动极光与粒子）
   - 底部「大小」滑块 + 滚轮缩放 + 鼠标 360° 拖拽旋转
   - 点击「✋ 开启手势」启用离线摄像头基础手势（左右挥手旋转、拇指食指张合调大小）

> **重要**：直接部署 `assets/` 中的原版 Three.js 超清渲染代码，不要自己重写简版 Canvas/WebGL，以确保 4.5 万颗碎钻星沙、双幕极光与立体金属彩球的超清画质 100% 还原。
