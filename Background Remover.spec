# -*- mode: python ; coding: utf-8 -*-
# Build: python -m PyInstaller --noconfirm "Background Remover.spec"
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [("models/BiRefNet", "models/BiRefNet")]
binaries = []
# BiRefNet's remote code (birefnet.py) is imported at runtime by transformers,
# so PyInstaller can't see its imports: pull them in explicitly.
hiddenimports = (
    collect_submodules("timm")
    + collect_submodules("kornia")
    + collect_submodules("einops")
    + ["torchvision.ops", "torchvision.models", "safetensors.torch"]
)
for pkg in ("tkinterdnd2",):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h

a = Analysis(
    ["bg_rem.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "IPython", "jupyter", "notebook", "pytest", "tensorflow", "keras"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Background Remover",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["assets/icon.ico"],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Background Remover",
)
