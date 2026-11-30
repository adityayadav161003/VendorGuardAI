import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Satisfy Hugging Face ZeroGPU runtime check if the Space is on zero-a10g hardware
try:
    import spaces

    @spaces.GPU
    def _hf_gpu_warmup():
        return None
except Exception:
    pass

import uvicorn
from app.main import app  # noqa: E402

if __name__ == "__main__":
    port = int(os.getenv("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)
