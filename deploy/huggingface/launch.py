"""Started by the Space's app.py after it downloads this repo. Kept here so fixes only need a Space restart."""
import os
import sys

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TAPAID_DB", "/tmp/tapaid.db")
sys.path.insert(0, SRC)
os.chdir(SRC)

import uvicorn  # noqa: E402
from app.main import app as tapaid  # noqa: E402

try:  # ZeroGPU hardware expects a Gradio app and one GPU function; TapAid does not need the GPU
    import gradio as gr
    with gr.Blocks() as status:
        gr.Markdown("TapAid is running: [caregiver app](/) · [monitoring board](/monitor) · [eval](/eval)")
    tapaid = gr.mount_gradio_app(tapaid, status, path="/gradio")
except Exception as exc:  # never let the status page stop the app
    print("Gradio status page skipped:", exc)

print("TapAid starting on port 7860")
uvicorn.run(tapaid, host="0.0.0.0", port=7860)
