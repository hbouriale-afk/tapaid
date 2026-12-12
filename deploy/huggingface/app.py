# Hugging Face Space launcher: downloads the latest TapAid code from GitHub and starts it.
try:
    import spaces  # ZeroGPU hardware: must come first

    @spaces.GPU
    def _gpu_check():
        return "ok"
except Exception:
    pass

import io, runpy, urllib.request, zipfile

with urllib.request.urlopen("https://codeload.github.com/hbouriale-afk/tapaid/zip/refs/heads/main", timeout=120) as r:
    zipfile.ZipFile(io.BytesIO(r.read())).extractall("/tmp")
runpy.run_path("/tmp/tapaid-main/deploy/huggingface/launch.py", run_name="__main__")
