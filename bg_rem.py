from __future__ import annotations

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from PIL import Image, ImageOps

APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
LOCAL_MODEL_DIR = APP_DIR / "models" / "BiRefNet"
HF_MODEL_ID = "ZhengPeng7/BiRefNet"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
OUTPUT_SUBDIR = "no_bg"
MODEL_SIZE = 1024


# ----------------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------------
class BgRemover:
    def __init__(self):
        import torch
        from torchvision import transforms
        from transformers import AutoModelForImageSegmentation

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        source = str(LOCAL_MODEL_DIR) if (LOCAL_MODEL_DIR / "config.json").exists() else HF_MODEL_ID
        try:
            model = AutoModelForImageSegmentation.from_pretrained(
                source, trust_remote_code=True, local_files_only=True
            )
        except Exception as e:
            raise RuntimeError(
                f"Could not load BiRefNet offline from '{source}'.\n"
                f"Put the model files in {LOCAL_MODEL_DIR} or make sure it is in the "
                f"Hugging Face cache.\n\n{e}"
            ) from e
        self.model = model.to(self.device).float().eval()
        self.tfm = transforms.Compose([
            transforms.Resize((MODEL_SIZE, MODEL_SIZE)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])
        self.to_pil = transforms.ToPILImage()

    def remove(self, src: Path, dst: Path, white_bg: bool = False) -> Path:
        img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        x = self.tfm(img).unsqueeze(0).to(self.device)
        with self.torch.inference_mode():
            mask = self.model(x)[-1].sigmoid().cpu()[0].squeeze()
        mask = self.to_pil(mask).resize(img.size, Image.LANCZOS)

        dst.parent.mkdir(parents=True, exist_ok=True)
        if white_bg:
            out = Image.new("RGB", img.size, (255, 255, 255))
            out.paste(img, mask=mask)
        else:
            out = img.copy()
            out.putalpha(mask)
        out.save(dst, "PNG")
        return dst


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def is_image(p: Path) -> bool:
    return p.is_file() and p.suffix.lower() in IMAGE_EXTS


def collect_images(folder: Path, recursive: bool) -> list[Path]:
    it = folder.rglob("*") if recursive else folder.iterdir()
    files = [p for p in it if is_image(p) and OUTPUT_SUBDIR not in p.relative_to(folder).parts[:-1]]
    return sorted(files, key=lambda p: str(p).lower())


def output_path_for(src: Path, out_dir: Path | None, base: Path | None = None) -> Path:
    """out_dir None -> <src dir>/no_bg/<name>.png ; else mirror sub-path under out_dir."""
    if out_dir is None:
        return src.parent / OUTPUT_SUBDIR / (src.stem + ".png")
    if base is not None:
        try:
            rel = src.parent.relative_to(base)
            return out_dir / rel / (src.stem + ".png")
        except ValueError:
            pass
    return out_dir / (src.stem + ".png")


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------
def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        root = TkinterDnD.Tk()
        dnd_ok = True
    except Exception:
        root = tk.Tk()
        dnd_ok = False

    root.title("Background Remover")
    root.geometry("820x600")
    root.minsize(640, 460)

    jobs: "queue.Queue[tuple[str, Path, Path, bool]]" = queue.Queue()   # (item_id, src, dst, white)
    ui_events: "queue.Queue[tuple]" = queue.Queue()
    cancelled: set[str] = set()
    state = {"remover": None, "total": 0, "done": 0, "errors": 0, "last_out": None}

    # ---------------- widgets ----------------
    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")

    drop = tk.Label(
        top,
        text=("Drag & drop images or folders here" if dnd_ok
              else "Drag & drop unavailable (pip install tkinterdnd2)"),
        relief="groove", bd=2, height=5, bg="#f4f6fa", fg="#444", font=("Segoe UI", 11),
    )
    drop.pack(fill="x")

    btns = ttk.Frame(top)
    btns.pack(fill="x", pady=(8, 0))
    recursive_var = tk.BooleanVar(value=False)
    white_var = tk.BooleanVar(value=False)

    opts = ttk.Frame(top)
    opts.pack(fill="x", pady=(8, 0))
    ttk.Label(opts, text="Output folder:").pack(side="left")
    out_var = tk.StringVar(value="")
    out_entry = ttk.Entry(opts, textvariable=out_var)
    out_entry.pack(side="left", fill="x", expand=True, padx=5)
    ttk.Button(opts, text="Browse...", command=lambda: _pick_out()).pack(side="left")
    ttk.Button(opts, text="Default", command=lambda: out_var.set("")).pack(side="left", padx=(4, 0))
    ttk.Label(top, text=f"Leave output empty to save into a '{OUTPUT_SUBDIR}' folder next to each image.",
              foreground="#777").pack(anchor="w")

    mid = ttk.Frame(root, padding=(10, 0))
    mid.pack(fill="both", expand=True)
    tree = ttk.Treeview(mid, columns=("status", "file"), show="headings", selectmode="extended")
    tree.heading("status", text="Status")
    tree.heading("file", text="File")
    tree.column("status", width=110, stretch=False)
    tree.column("file", width=600)
    sb = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tree.tag_configure("done", foreground="#1a7f37")
    tree.tag_configure("error", foreground="#c62828")
    tree.tag_configure("working", foreground="#1565c0")
    tree.tag_configure("cancelled", foreground="#999")

    bottom = ttk.Frame(root, padding=10)
    bottom.pack(fill="x")
    progress = ttk.Progressbar(bottom, mode="determinate")
    progress.pack(fill="x")
    status_var = tk.StringVar(value="Loading model...")
    ttk.Label(bottom, textvariable=status_var).pack(anchor="w", pady=(4, 0))

    actions = ttk.Frame(bottom)
    actions.pack(fill="x", pady=(6, 0))

    # ---------------- logic ----------------
    def _pick_out():
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            out_var.set(d)

    def current_out_dir() -> Path | None:
        s = out_var.get().strip()
        return Path(s) if s else None

    def enqueue(src: Path, base: Path | None = None):
        dst = output_path_for(src, current_out_dir(), base)
        iid = tree.insert("", "end", values=("Queued", str(src)))
        jobs.put((iid, src, dst, white_var.get()))
        state["total"] += 1
        refresh_progress()

    def add_paths(paths: list[Path]):
        added = 0
        for p in paths:
            if p.is_dir():
                imgs = collect_images(p, recursive_var.get())
                for f in imgs:
                    enqueue(f, base=p)
                added += len(imgs)
            elif is_image(p):
                enqueue(p)
                added += 1
        if added == 0:
            status_var.set("No supported images found in what was added.")

    def add_files():
        files = filedialog.askopenfilenames(
            title="Select images",
            filetypes=[("Images", " ".join(f"*{e}" for e in sorted(IMAGE_EXTS))), ("All files", "*.*")],
        )
        add_paths([Path(f) for f in files])

    def add_folder():
        d = filedialog.askdirectory(title="Select folder of images")
        if d:
            add_paths([Path(d)])

    def on_drop(event):
        add_paths([Path(p) for p in root.tk.splitlist(event.data)])

    def cancel_pending():
        for iid in tree.get_children():
            if tree.set(iid, "status") == "Queued":
                cancelled.add(iid)
                tree.item(iid, values=("Cancelled", tree.set(iid, "file")), tags=("cancelled",))
                state["total"] -= 1
        refresh_progress()

    def clear_finished():
        for iid in tree.get_children():
            if tree.set(iid, "status") in ("Done", "Error", "Cancelled"):
                tree.delete(iid)

    def open_output():
        target = current_out_dir() or (state["last_out"].parent if state["last_out"] else None)
        if target and Path(target).exists():
            os.startfile(target)
        else:
            messagebox.showinfo("Output", "Nothing has been saved yet.")

    def on_double_click(_):
        sel = tree.selection()
        if sel:
            p = Path(tree.set(sel[0], "file"))
            if p.exists():
                subprocess.Popen(["explorer", "/select,", str(p)])

    def refresh_progress():
        progress["maximum"] = max(state["total"], 1)
        progress["value"] = state["done"] + state["errors"]

    ttk.Button(btns, text="Add Images...", command=add_files).pack(side="left")
    ttk.Button(btns, text="Select Folder...", command=add_folder).pack(side="left", padx=5)
    ttk.Checkbutton(btns, text="Include subfolders", variable=recursive_var).pack(side="left", padx=5)
    ttk.Checkbutton(btns, text="White background (instead of transparent)", variable=white_var).pack(side="left", padx=5)

    ttk.Button(actions, text="Cancel pending", command=cancel_pending).pack(side="left")
    ttk.Button(actions, text="Clear finished", command=clear_finished).pack(side="left", padx=5)
    ttk.Button(actions, text="Open output folder", command=open_output).pack(side="right")

    tree.bind("<Double-1>", on_double_click)
    if dnd_ok:
        for w in (drop, tree):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", on_drop)

    # ---------------- worker ----------------
    def worker():
        try:
            t = time.time()
            state["remover"] = BgRemover()
            ui_events.put(("ready", state["remover"].device, time.time() - t))
        except Exception as e:
            ui_events.put(("fatal", str(e)))
            return
        while True:
            iid, src, dst, white = jobs.get()
            if iid in cancelled:
                continue
            ui_events.put(("start", iid, src))
            try:
                t = time.time()
                out = state["remover"].remove(src, dst, white)
                ui_events.put(("done", iid, out, time.time() - t))
            except Exception as e:
                traceback.print_exc()
                ui_events.put(("error", iid, f"{type(e).__name__}: {e}"))

    def pump():
        try:
            while True:
                ev = ui_events.get_nowait()
                kind = ev[0]
                if kind == "ready":
                    pass
                    # status_var.set(f"Model ready on {ev[1].upper()} ({ev[2]:.1f}s).")
                elif kind == "fatal":
                    status_var.set("Model failed to load.")
                    messagebox.showerror("Model error", ev[1])
                elif kind == "start":
                    iid = ev[1]
                    if tree.exists(iid):
                        tree.item(iid, values=("Working...", tree.set(iid, "file")), tags=("working",))
                        tree.see(iid)
                    status_var.set(f"Processing {ev[2].name}  ({state['done'] + state['errors'] + 1}/{state['total']})")
                elif kind == "done":
                    iid, out, secs = ev[1], ev[2], ev[3]
                    state["done"] += 1
                    state["last_out"] = out
                    if tree.exists(iid):
                        tree.item(iid, values=("Done", tree.set(iid, "file")), tags=("done",))
                    status_var.set(f"Saved {out}  ({secs:.1f}s)")
                elif kind == "error":
                    iid = ev[1]
                    state["errors"] += 1
                    if tree.exists(iid):
                        tree.item(iid, values=("Error", tree.set(iid, "file")), tags=("error",))
                    status_var.set(f"Error: {ev[2]}")
                refresh_progress()
                if kind in ("done", "error") and state["done"] + state["errors"] >= state["total"] > 0:
                    status_var.set(f"Queue finished: {state['done']} done, {state['errors']} error(s).")
        except queue.Empty:
            pass
        root.after(100, pump)

    threading.Thread(target=worker, daemon=True).start()
    pump()
    root.mainloop()


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def run_cli(argv: list[str]):
    import argparse

    ap = argparse.ArgumentParser(description="Offline background remover (BiRefNet)")
    ap.add_argument("inputs", nargs="+", help="image files and/or folders")
    ap.add_argument("-o", "--output", help=f"output folder (default: '{OUTPUT_SUBDIR}' next to each image)")
    ap.add_argument("-r", "--recursive", action="store_true", help="include subfolders")
    ap.add_argument("--white", action="store_true", help="white background instead of transparent")
    args = ap.parse_args(argv)

    out_dir = Path(args.output) if args.output else None
    work: list[tuple[Path, Path]] = []
    for s in args.inputs:
        p = Path(s)
        if p.is_dir():
            work += [(f, output_path_for(f, out_dir, p)) for f in collect_images(p, args.recursive)]
        elif is_image(p):
            work.append((p, output_path_for(p, out_dir)))
        else:
            print(f"skip: {p}")
    if not work:
        print("No images found.")
        return 1

    print("Loading model...")
    rm = BgRemover()
    print(f"Device: {rm.device}")
    errors = 0
    for i, (src, dst) in enumerate(work, 1):
        try:
            t = time.time()
            rm.remove(src, dst, args.white)
            print(f"[{i}/{len(work)}] {src.name} -> {dst}  ({time.time() - t:.1f}s)")
        except Exception as e:
            errors += 1
            print(f"[{i}/{len(work)}] ERROR {src}: {e}")
    print(f"Finished: {len(work) - errors} ok, {errors} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(run_cli(sys.argv[1:]))
    run_gui()
