# Background Remover

An offline background remover for Windows, powered by [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet).
After you download the model once, it runs entirely on your machine. It uses your GPU (CUDA) if you have one and your CPU otherwise.

- Drag & drop images or whole folders
- Transparent PNG output, or a white background
- Batch processing, including subfolders
- Works from the GUI or the command line

---

## 1. Get the model (required)

The model file (~445 MB) is too large to keep in this repository, so you need to download it once.

### Option A: one click (recommended)

Double-click **`download_model.bat`** in the project folder.
It downloads the model and puts it in the right place (`models\BiRefNet\model.safetensors`).

### Option B: manual download

[![Download model](https://img.shields.io/badge/Download-BiRefNet%20model.safetensors%20(445%20MB)-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black)](https://huggingface.co/ZhengPeng7/BiRefNet/resolve/main/model.safetensors)

Then move the downloaded file into:

```
models\BiRefNet\model.safetensors
```

<details>
<summary>Other ways to download</summary>

PowerShell (run from the project folder):

```powershell
Invoke-WebRequest https://huggingface.co/ZhengPeng7/BiRefNet/resolve/main/model.safetensors -OutFile models\BiRefNet\model.safetensors
```

Hugging Face CLI:

```bash
pip install -U huggingface_hub
huggingface-cli download ZhengPeng7/BiRefNet model.safetensors --local-dir models/BiRefNet
```

</details>

When you're done, the folder should look like this:

```
models/
└── BiRefNet/
    ├── birefnet.py
    ├── BiRefNet_config.py
    ├── config.json
    └── model.safetensors   <- the file you downloaded
```

---

## 2. Install dependencies

Requires Python 3.10+.

```bash
pip install torch torchvision transformers pillow timm kornia einops tkinterdnd2
```

> For GPU acceleration, install the CUDA build of PyTorch from [pytorch.org](https://pytorch.org/get-started/locally/).
> `tkinterdnd2` is optional and enables drag & drop.

---

## 3. Usage

### GUI

```bash
python bg_rem.py
```

Add images or folders. Results are saved to a `no_bg` folder next to each image, unless you choose a different output folder.

### Command line

```bash
python bg_rem.py photo.jpg                 # single image
python bg_rem.py ./pictures -r             # folder, including subfolders
python bg_rem.py ./pictures -o ./output    # custom output folder
python bg_rem.py photo.jpg --white         # white background instead of transparent
```

Supported formats: PNG, JPG/JPEG, BMP, WEBP, TIF/TIFF.

---

## 4. Build a standalone .exe (optional)

Make sure the model is downloaded (step 1), then run:

```bash
pip install pyinstaller
build_bg_remover.bat
```

The app is created at `dist\Background Remover\Background Remover.exe`.

---

## Credits

- Model: [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) by ZhengPeng7 ([Hugging Face](https://huggingface.co/ZhengPeng7/BiRefNet))
