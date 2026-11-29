# AutoFigure SAM + Image2

> 本项目是基于 AutoFigure-Edit 论文和项目工作流制作的非官方 Codex Skill 适配。原始方法和项目由 Zhen Lin 等作者及 ResearAI 团队发布。 [上游项目 ResearAI/AutoFigure-Edit](https://github.com/ResearAI/AutoFigure-Edit) · [原论文（Lin et al., ACL 2026）](https://aclanthology.org/2026.acl-demo.6/)

一个 Codex Skill，用于制作科研流程图和知识图谱。可以使用 Codex 内置 Image2 生成图稿或图标，也可以从现有图片开始。SAM3 在本机运行，导出掩膜、透明图标和分层 SVG。

选择同时生成 PowerPoint 时，画布、边框、标签和连线会使用 PowerPoint 原生对象，透明图标以独立图片插入。Skill 附带 PPT 可编辑性、字体和图标清晰度的检查脚本。分层 SVG 的图标可单独移动，图稿里的文字和线条需另行重建才能逐项编辑。

## 安装

**本地运行 SAM3 通常需要支持 CUDA 的 NVIDIA GPU 和 GPU 版 PyTorch。** CPU 模式可能很慢。 [Meta SAM3 官方安装要求](https://github.com/facebookresearch/sam3#installation)

克隆仓库或在 GitHub 下载 ZIP，进入包含安装脚本的目录，在 Windows PowerShell 运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

首次安装后，按 [安装说明](INSTALL.md) 配置本地 SAM3。权重从 [Meta 官方模型页面](https://huggingface.co/facebook/sam3) 申请访问并下载。完成配置后，在 Codex 中使用 `$autofigure-sam-image2`。
