"""Started by the Space's app.py after it downloads this repo. Kept here so fixes only need a Space restart.

On Hugging Face, Gradio owns the web port, so Gradio serves the page and TapAid's routes are added in front of it.
"""
import os
import sys

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TAPAID_DB", "/tmp/tapaid.db")
sys.path.insert(0, SRC)
os.chdir(SRC)

from app.main import app as tapaid  # noqa: E402

try:
    import gradio as gr
except ImportError:
    gr = None

if gr is None:
    import uvicorn
    uvicorn.run(tapaid, host="0.0.0.0", port=int(os.environ.get("PORT", 7860)))
else:
    with gr.Blocks(title="TapAid") as demo:
        gr.Markdown("TapAid is running: [caregiver app](/) · [monitoring board](/monitor) · [eval](/eval)")
    os.environ["GRADIO_SSR_MODE"] = "false"  # Spaces turn on server-side rendering, which would hide TapAid's pages
    try:
        demo.launch(server_name="0.0.0.0", prevent_thread_lock=True, ssr_mode=False)
    except TypeError:  # older Gradio without ssr_mode
        demo.launch(server_name="0.0.0.0", prevent_thread_lock=True)
    apps = {id(a): a for a in (getattr(demo, "server_app", None), getattr(demo, "app", None)) if a is not None}
    for server_app in apps.values():
        server_app.router.routes[0:0] = list(tapaid.router.routes)  # TapAid's pages win over Gradio's
    print("TapAid running inside Gradio", flush=True)
    demo.block_thread()
