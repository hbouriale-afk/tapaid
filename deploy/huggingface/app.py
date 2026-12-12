# Hugging Face Space (Gradio SDK, free ZeroGPU hardware): downloads TapAid from GitHub and serves it on port 7860.
import spaces  # must be imported first on ZeroGPU hardware
import io, os, sys, urllib.request, zipfile
import gradio as gr


@spaces.GPU
def _gpu_check():  # ZeroGPU wants one GPU function; TapAid itself does not use the GPU
    return "ok"


REPO_ZIP = "https://codeload.github.com/hbouriale-afk/tapaid/zip/refs/heads/main"
SRC = "/tmp/tapaid-main"
if not os.path.isdir(SRC):
    with urllib.request.urlopen(REPO_ZIP, timeout=120) as r:
        zipfile.ZipFile(io.BytesIO(r.read())).extractall("/tmp")
os.environ.setdefault("TAPAID_DB", "/tmp/tapaid.db")
sys.path.insert(0, SRC)
os.chdir(SRC)

import uvicorn  # noqa: E402
from app.main import app as tapaid  # noqa: E402

with gr.Blocks() as status:
    gr.Markdown("TapAid is running. Open the [caregiver app](/), the [monitoring board](/monitor) or the [eval](/eval).")
tapaid = gr.mount_gradio_app(tapaid, status, path="/gradio")

uvicorn.run(tapaid, host="0.0.0.0", port=7860)
