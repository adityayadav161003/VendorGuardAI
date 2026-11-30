import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402

# Mount a lightweight Gradio app at /gradio with a @spaces.GPU function when
# running on Hugging Face ZeroGPU so the runtime startup check passes while
# `/` continues serving the VendorGuard AI React SPA.
if os.getenv("SPACE_ID"):
    import gradio as gr
    import spaces

    @spaces.GPU
    def _hf_gpu_ping() -> str:
        return "VendorGuard AI ZeroGPU worker ready."

    with gr.Blocks(title="VendorGuard AI") as _hf_demo:
        gr.Markdown("## VendorGuard AI — Main Dashboard is served at `/`")
        _btn = gr.Button("Check Worker")
        _out = gr.Textbox(label="Status")
        _btn.click(fn=_hf_gpu_ping, outputs=_out)

    app = gr.mount_gradio_app(app, _hf_demo, path="/gradio")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)
