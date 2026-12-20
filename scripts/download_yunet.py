"""Download and verify the YuNet model published in OpenCV Zoo."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODEL_URL = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
MODEL_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "face_detection_yunet_2023mar.onnx"


def main() -> int:
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    temporary_path: Path | None = None
    try:
        with urlopen(MODEL_URL, timeout=60) as response:
            with tempfile.NamedTemporaryFile(dir=MODEL_PATH.parent, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                while chunk := response.read(1024 * 1024):
                    temporary.write(chunk)
                    digest.update(chunk)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise

    if digest.hexdigest() != MODEL_SHA256:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise RuntimeError("模型 SHA-256 校验失败，已删除未验证文件")

    if temporary_path is None:
        raise RuntimeError("模型下载未生成临时文件")
    temporary_path.replace(MODEL_PATH)
    print(f"模型已验证并保存到 {MODEL_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
