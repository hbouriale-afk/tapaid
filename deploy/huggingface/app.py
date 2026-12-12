# Hugging Face Space (Gradio SDK, free): downloads TapAid from the public GitHub repo and serves it on port 7860.
import io, os, sys, urllib.request, zipfile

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

uvicorn.run(tapaid, host="0.0.0.0", port=7860)
