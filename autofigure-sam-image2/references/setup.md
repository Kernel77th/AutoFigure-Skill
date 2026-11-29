# Local SAM3 setup

Read this reference when the local runtime check fails or the skill is installed on another computer.

## Official baseline

As checked on 2026-11-27, Meta's SAM3 repository lists:

- Python 3.12 or newer;
- PyTorch 2.7 or newer;
- a CUDA-capable GPU with CUDA 12.6 or newer.

The current official example installs PyTorch 2.10.0 with CUDA 12.8 wheels. Confirm the current command in the official README before installing on a different driver/CUDA stack:

- `https://github.com/facebookresearch/sam3`
- `https://huggingface.co/facebook/sam3`

CPU execution may be impractically slow for the 848M-parameter model. Windows users may also need a compatible `triton-windows` build if the installed SAM3/PyTorch path imports Triton.

## Windows installation

Create an isolated environment:

```powershell
conda create -n autofigure-sam3 python=3.12 -y
conda activate autofigure-sam3
python -m pip install --upgrade pip
```

Install a PyTorch CUDA build compatible with the installed NVIDIA driver. The official SAM3 README currently gives this example:

```powershell
python -m pip install torch==2.10.0 torchvision --index-url https://download.pytorch.org/whl/cu128
```

Install SAM3 from Meta's official repository:

```powershell
git clone https://github.com/facebookresearch/sam3.git C:\AI\sam3
Set-Location C:\AI\sam3
python -m pip install -e .
```

## Obtain the gated checkpoint

1. Open `https://huggingface.co/facebook/sam3`, sign in, and accept/request access.
2. Create a Hugging Face read token.
3. Authenticate interactively; never write the token into this skill or its JSON files.
4. Download `sam3.pt` after access is granted.

```powershell
python -m pip install --upgrade huggingface_hub
hf auth login
hf download facebook/sam3 sam3.pt --local-dir C:\AI\models\facebook-sam3
```

The expected original SAM3 checkpoint is about 3.45 GB. The package intentionally does not include it.

## Configure the skill

Choose one method.

### Method A: runtime JSON

Edit `references/local_runtime.json`:

```json
{
  "python": "C:\\Users\\YOUR_NAME\\miniconda3\\envs\\autofigure-sam3\\python.exe",
  "sam3_source": "C:\\AI\\sam3",
  "checkpoint": "C:\\AI\\models\\facebook-sam3\\sam3.pt",
  "checkpoint_repo": "facebook/sam3",
  "checkpoint_bytes": null,
  "checkpoint_sha256": "",
  "sam3_git_commit": "",
  "token_persisted": false
}
```

### Method B: environment variables

Environment variables override the JSON values:

```powershell
$env:AUTOFIGURE_SAM3_PYTHON = "C:\Users\YOUR_NAME\miniconda3\envs\autofigure-sam3\python.exe"
$env:AUTOFIGURE_SAM3_SOURCE = "C:\AI\sam3"
$env:AUTOFIGURE_SAM3_CHECKPOINT = "C:\AI\models\facebook-sam3\sam3.pt"
```

Set `AUTOFIGURE_SAM3_CONFIG` if the runtime JSON should live outside the skill folder.

## Verification

From the installed skill directory:

```powershell
python .\scripts\check_local.py
python .\scripts\segment_figure.py --output-dir "$env:TEMP\autofigure-sam3-self-test" --self-test
```

The first command checks the configured Python, checkpoint, CUDA/PyTorch, and SAM3 import. The self-test validates local output packaging without loading the model.

## Common failures

- `No module named sam3`: run `python -m pip install -e .` from the cloned SAM3 directory using the configured Python.
- Hugging Face 401/403: accept the model terms, verify account approval, and rerun `hf auth login`.
- CUDA unavailable: install a matching NVIDIA driver/PyTorch build; CPU mode is possible but may be too slow.
- CUDA out of memory: close other GPU tasks or reduce input dimensions.
- `No module named triton` on Windows: install a `triton-windows` version compatible with the selected PyTorch version.
- Checkpoint hash mismatch: verify that the runtime JSON describes the actual checkpoint, or leave `checkpoint_sha256` empty when using an intentionally different approved checkpoint.
