# AutoFigure SAM + Image2 Skill 安装说明

项目包含 Codex Skill、SAM3 本地分割脚本、可编辑 PPT 审计脚本及安装器。

## 包内不包含的内容

- SAM3 Git 仓库；
- Python/Conda 环境；
- 约 3.45 GB 的 `sam3.pt` 权重；
- Hugging Face access token；
- 用户生成的图片、PPT 或分割结果。

这些内容不打包是为了避免许可证、体积、凭据泄露及机器路径失效问题。

## 一、安装 Skill

克隆仓库或解压 ZIP，在包含 `install.ps1` 的目录打开 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

默认使用环境变量 `CODEX_HOME` 指定的目录。未设置时，安装到：

```text
C:\Users\<用户名>\.codex\skills\autofigure-sam-image2
```

如果已经存在旧版，安装器默认停止。确认要更新时使用：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Force
```

`-Force` 会先把旧 Skill 复制到 Codex 主目录下的 `skill-backups`。省略三个 SAM 路径时，安装器会保留已有配置。

也可以指定 Codex 主目录：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -CodexHome "D:\CodexHome"
```

安装完成后，重新启动 Codex 或新建任务，让 Skill 列表重新加载。

## 二、安装本地 SAM3

**本地分割通常需要支持 CUDA 的 NVIDIA GPU，以及启用 CUDA 的 GPU 版 PyTorch。** Meta 官方安装要求为 Python 3.12+、PyTorch 2.7+ 和 CUDA 12.6+。下方安装命令使用官方示例中的 CUDA 12.8 构建，可按显卡驱动调整。纯 CPU 模式可能很慢。 [Meta SAM3 官方安装要求](https://github.com/facebookresearch/sam3#installation)

```powershell
conda create -n autofigure-sam3 python=3.12 -y
conda activate autofigure-sam3
python -m pip install --upgrade pip
python -m pip install torch==2.10.0 torchvision --index-url https://download.pytorch.org/whl/cu128
git clone https://github.com/facebookresearch/sam3.git C:\AI\sam3
Set-Location C:\AI\sam3
python -m pip install -e .
```

在同一个环境执行以下命令。返回 `True` 表示 PyTorch 能使用 CUDA。

```powershell
python -c "import torch; print(torch.cuda.is_available())"
```

官方代码与要求：

- https://github.com/facebookresearch/sam3
- https://huggingface.co/facebook/sam3

## 三、申请并下载 SAM3 权重

先在 Hugging Face 模型页接受条款并等待访问通过，然后执行：

```powershell
conda activate autofigure-sam3
python -m pip install --upgrade huggingface_hub
hf auth login
hf download facebook/sam3 sam3.pt --local-dir C:\AI\models\facebook-sam3
```

不要把 token 写入 `SKILL.md`、安装脚本或 `local_runtime.json`。交互式登录后，Skill 推理时只读取本地 `sam3.pt`，不会调用远程分割 API。

## 四、配置并验证

如果已经准备好本地运行时，可以一次完成安装和配置：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 `
  -Force `
  -SamPython "C:\Users\YOUR_NAME\miniconda3\envs\autofigure-sam3\python.exe" `
  -SamSource "C:\AI\sam3" `
  -SamCheckpoint "C:\AI\models\facebook-sam3\sam3.pt"
```

然后验证：

```powershell
$skillDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex\skills\autofigure-sam-image2'
python "$skillDir\scripts\check_local.py"
python "$skillDir\scripts\segment_figure.py" --output-dir "$env:TEMP\autofigure-sam3-self-test" --self-test
```

若安装时没有传入三个 SAM 路径，请手动编辑：

```text
<CodexHome>\skills\autofigure-sam-image2\references\local_runtime.json
```

更完整的安装和排错信息位于：

```text
autofigure-sam-image2\references\setup.md
```

## 五、使用方式

在 Codex 中直接提到 `$autofigure-sam-image2`，或提出 AutoFigure、SAM3、本地分割、科研流程图、知识图谱、可编辑 PPT 等任务。Skill 会先询问是否同时生成真正可编辑的 PowerPoint。

PPT 中的画布、框架、文字、箭头和连接线必须是原生对象；整图 PNG 或涂抹底图不能冒充可编辑内容。
