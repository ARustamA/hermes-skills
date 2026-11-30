"""BiRefNet matte backend for the Hermes video-bg-removal pipeline.

Backends (selected automatically):

  comfy  - ComfyUI over HTTP. Needs COMFYUI_URL (default http://192.168.1.140:8188)
           and BIREFNET_WORKFLOW: path to a workflow JSON in ComfyUI API format
           ("Save (API Format)" in the ComfyUI web UI). The workflow must contain a
           LoadImage node and a node that writes the matte to an output image.
  local  - ComfyUI-core imported from BIREFNET_COMFY_ROOT, weights from
           BIREFNET_WEIGHTS (default <root>/models/background_removal/birefnet.safetensors).
           Requires torch and safetensors.
  npy    - a precomputed alpha stack (N,H,W) float32 0..1 at BIREFNET_ALPHA_NPY.
           Used for pipeline dry runs and for testing without a GPU.

Public interface (unchanged from the original skill):
  check_paths() -> list[str]        missing prerequisites
  alpha_from_frames(frames, ...) -> np.ndarray (N,H,W) float32 0..1
"""
import json
import os
import sys
import time
import uuid

DEFAULT_COMFY_ROOT = ""  # set BIREFNET_COMFY_ROOT to a local ComfyUI-core checkout
DEFAULT_COMFY_URL = "http://192.168.1.140:8188"


def comfy_root():
    return os.environ.get("BIREFNET_COMFY_ROOT", DEFAULT_COMFY_ROOT)


def comfy_url():
    return os.environ.get("COMFYUI_URL", DEFAULT_COMFY_URL).rstrip("/")


def weights_path():
    env = os.environ.get("BIREFNET_WEIGHTS")
    if env:
        return env
    return os.path.join(comfy_root(), "models", "background_removal", "birefnet.safetensors")


def config_path():
    env = os.environ.get("BIREFNET_CONFIG")
    if env:
        return env
    return os.path.join(comfy_root(), "comfy", "background_removal", "birefnet.json")


def backend():
    if os.environ.get("BIREFNET_ALPHA_NPY"):
        return "npy"
    if os.environ.get("BIREFNET_WORKFLOW"):
        return "comfy"
    if comfy_root() and os.path.isdir(comfy_root()):
        return "local"
    return "comfy"


def check_paths():
    """Check prerequisites for the selected backend. Returns a list of missing items."""
    missing = []
    b = backend()
    if b == "npy":
        p = os.environ["BIREFNET_ALPHA_NPY"]
        if not os.path.exists(p):
            missing.append("alpha stack not found: %s" % p)
        return missing
    if b == "comfy":
        wf = os.environ.get("BIREFNET_WORKFLOW")
        if not wf or not os.path.exists(wf):
            missing.append("workflow JSON not found (set BIREFNET_WORKFLOW): %s" % (wf or "<unset>"))
        url = comfy_url()
        try:
            import urllib.request
            with urllib.request.urlopen(url + "/system_stats", timeout=8) as r:
                r.read(1)
        except Exception as e:
            missing.append("ComfyUI unreachable at %s (%s)" % (url, e))
        return missing
    if not comfy_root() or not os.path.isdir(comfy_root()):
        missing.append("ComfyUI not found: %s (set BIREFNET_COMFY_ROOT)" % comfy_root())
    for p in (weights_path(), config_path()):
        if not os.path.exists(p):
            missing.append("file not found: %s" % p)
    return missing


_model = None


def get_model(device="cuda"):
    global _model
    if _model is not None:
        return _model
    missing = check_paths()
    if missing:
        raise FileNotFoundError("BiRefNet: missing files:\n  " + "\n  ".join(missing))
    root = comfy_root()
    if root not in sys.path:
        sys.path.insert(0, root)
    import torch
    import comfy.ops
    from comfy.background_removal.birefnet import BiRefNet
    from safetensors.torch import load_file
    with open(config_path(), encoding="utf-8") as f:
        cfg = json.load(f)
    model = BiRefNet(cfg, torch.float32, device, comfy.ops.manual_cast)
    sd = load_file(weights_path())
    missing_keys, unexpected = model.load_state_dict(sd, strict=False)
    missing_keys = [k for k in missing_keys if not k.endswith("num_batches_tracked")]
    if missing_keys:
        print("[birefnet] MISSING KEYS:", len(missing_keys), missing_keys[:8])
    if unexpected:
        print("[birefnet] UNEXPECTED KEYS:", len(unexpected), unexpected[:8])
    model.eval()
    _model = model
    return model


def _alpha_local(frames, device, size, batch):
    import torch
    import torch.nn.functional as F
    model = get_model(device)
    out_masks = []
    with torch.no_grad():
        for i in range(0, len(frames), batch):
            chunk = frames[i:i + batch]
            h, w = chunk[0].shape[0], chunk[0].shape[1]
            x = torch.stack(chunk).permute(0, 3, 1, 2).to(device)
            x = F.interpolate(x, size=(size, size), mode="bicubic", antialias=True)
            x = (torch.clamp(255.0 * x, 0, 255).round() / 255.0)
            out = model(pixel_values=x)
            out = F.interpolate(out, size=(h, w), mode="bicubic", antialias=False)
            out_masks.append(out.sigmoid()[:, 0].float().cpu())
            print("[birefnet] %d/%d" % (min(i + batch, len(frames)), len(frames)), flush=True)
    return torch.cat(out_masks).numpy()


def _http_json(url, payload=None, method="GET", timeout=60):
    import urllib.request
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    return json.loads(body.decode("utf-8")) if body else {}


def _upload_image(url, name, png_bytes):
    import urllib.request
    boundary = "----hermes" + uuid.uuid4().hex
    body = b"".join([
        ("--%s\r\n" % boundary).encode(),
        b'Content-Disposition: form-data; name="image"; filename="' + name.encode() + b'"\r\n',
        b"Content-Type: image/png\r\n\r\n",
        png_bytes,
        ("\r\n--%s\r\n" % boundary).encode(),
        b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n',
        ("\r\n--%s\r\n" % boundary).encode(),
        b'Content-Disposition: form-data; name="type"\r\n\r\ninput\r\n',
        ("\r\n--%s--\r\n" % boundary).encode(),
    ])
    req = urllib.request.Request(url + "/upload/image", data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def _download_image(url, filename, subfolder, folder_type):
    import urllib.parse
    import urllib.request
    q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": folder_type})
    with urllib.request.urlopen(url + "/view?" + q, timeout=120) as r:
        return r.read()


def _alpha_comfy(frames, size, batch):
    import io
    import numpy as np
    from PIL import Image

    url = comfy_url()
    with open(os.environ["BIREFNET_WORKFLOW"], encoding="utf-8") as f:
        template = json.load(f)

    masks = []
    client_id = uuid.uuid4().hex
    for i in range(0, len(frames), batch):
        chunk = frames[i:i + batch]
        prompt = json.loads(json.dumps(template))
        load_ids = [nid for nid, n in prompt.items() if "LoadImage" in str(n.get("class_type", ""))]
        save_ids = [nid for nid, n in prompt.items()
                    if str(n.get("class_type", "")) in ("SaveImage", "PreviewImage")]
        if not load_ids or not save_ids:
            raise RuntimeError("workflow must contain a LoadImage and a SaveImage node")
        load_id, save_id = load_ids[0], save_ids[-1]
        for idx, frame in enumerate(chunk):
            img = Image.fromarray(np.clip(frame, 0, 255).astype("uint8"))
            fname = "hermes_bg_%06d.png" % (i + idx)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            _upload_image(url, fname, buf.getvalue())
            prompt[load_id]["inputs"]["image"] = fname
            prompt[save_id]["inputs"]["filename_prefix"] = "hermes_bg/%06d" % (i + idx)
            resp = _http_json(url + "/prompt", {"prompt": prompt, "client_id": client_id})
            pid = resp["prompt_id"]
            out = None
            for _ in range(600):
                time.sleep(1.0)
                hist = _http_json(url + "/history/" + pid)
                entry = hist.get(pid)
                if entry and entry.get("outputs"):
                    for node_out in entry["outputs"].values():
                        if node_out.get("images"):
                            out = node_out["images"][0]
                            break
                if out:
                    break
            if not out:
                raise RuntimeError("ComfyUI did not return an image for frame %d" % (i + idx))
            png = _download_image(url, out["filename"], out.get("subfolder", ""), out.get("type", "output"))
            with Image.open(io.BytesIO(png)) as im:
                im = im.convert("RGBA")
                alpha = np.asarray(im)[..., 3].astype("float32") / 255.0
                if float(alpha.max()) <= 0.0:
                    gray = np.asarray(im.convert("L")).astype("float32") / 255.0
                    alpha = 1.0 - gray
                masks.append(alpha)
            print("[birefnet] %d/%d" % (i + idx + 1, len(frames)), flush=True)
    return np.stack(masks).astype("float32")


def _alpha_npy(frames):
    import numpy as np
    alpha = np.load(os.environ["BIREFNET_ALPHA_NPY"]).astype("float32")
    if alpha.shape[0] != len(frames):
        raise ValueError("alpha stack has %d frames, video has %d" % (alpha.shape[0], len(frames)))
    return alpha


def alpha_from_frames(frames, device="cuda", size=1024, batch=4):
    """frames: list of float32 arrays (H,W,3) in 0..255 -> masks (N,H,W) float32 0..1."""
    b = backend()
    if b == "npy":
        return _alpha_npy(frames)
    if b == "comfy":
        return _alpha_comfy(frames, size, batch)
    return _alpha_local(frames, device, size, batch)