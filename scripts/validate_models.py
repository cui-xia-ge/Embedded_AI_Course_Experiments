"""Run SCRFD-500M and YuNet against one fixed course sample image."""

from __future__ import annotations

import statistics
import sys
import time
import json
import platform
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from main import (  # noqa: E402
    DetectionSnapshot,
    SCRFDDetector,
    YuNetOpenCVReference,
    YuNetDetector,
)


def summarize(name: str, detector, frame: np.ndarray) -> dict:
    snapshot = DetectionSnapshot(1, time.perf_counter(), frame)
    timings: list[float] = []
    result = None
    for index in range(35):
        result = detector.detect(snapshot)
        if index >= 5:
            timings.append(result.infer_ms)

    assert result is not None
    ordered = sorted(timings)
    p95 = ordered[min(len(ordered) - 1, round((len(ordered) - 1) * 0.95))]
    summary = {
        "name": name,
        "faces": [list(face) for face in result.faces],
        "count": len(result.faces),
        "mean_ms": statistics.mean(timings),
        "median_ms": statistics.median(timings),
        "p95_ms": p95,
        "measured_runs": len(timings),
        "warmup_runs": 5,
    }
    print(
        f"{name}: faces={summary['count']}, "
        f"mean={summary['mean_ms']:.2f}ms, "
        f"median={summary['median_ms']:.2f}ms, p95={summary['p95_ms']:.2f}ms"
    )
    return summary


def main() -> int:
    image_path = (
        PROJECT_ROOT.parent
        / "实验代码"
        / "第四章"
        / "实验四 人脸检测"
        / "MTCNN"
        / "sample.jpg"
    )
    try:
        encoded = np.fromfile(image_path, dtype=np.uint8)
    except OSError as error:
        raise FileNotFoundError(f"无法读取固定测试图片：{image_path}") from error
    frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if frame is None:
        raise FileNotFoundError(f"无法读取固定测试图片：{image_path}")

    print(f"image={image_path}, size={frame.shape[1]}x{frame.shape[0]}")
    param_path = PROJECT_ROOT / "models" / "scrfd_500m.ncnn.param"
    bin_path = PROJECT_ROOT / "models" / "scrfd_500m.ncnn.bin"
    results = [
        summarize("SCRFD-500M ncnn 320x320", SCRFDDetector(param_path, bin_path, (320, 320)), frame),
        summarize("SCRFD-500M ncnn 640x640", SCRFDDetector(param_path, bin_path, (640, 640)), frame),
        summarize("SCRFD-500M ncnn 160x160", SCRFDDetector(param_path, bin_path, (160, 160)), frame),
    ]
    yunet_result = summarize(
        "YuNet ncnn",
        YuNetDetector(
            PROJECT_ROOT / "models" / "yunet_2023mar.ncnn.param",
            PROJECT_ROOT / "models" / "yunet_2023mar.ncnn.bin",
        ),
        frame,
    )
    reference = summarize(
        "YuNet OpenCV reference",
        YuNetOpenCVReference(PROJECT_ROOT / "models" / "face_detection_yunet_2023mar.onnx"),
        frame,
    )
    results.extend((yunet_result, reference))
    if yunet_result["faces"] != reference["faces"]:
        ncnn_faces = np.asarray(yunet_result["faces"], dtype=np.float32)
        reference_faces = np.asarray(reference["faces"], dtype=np.float32)
        if ncnn_faces.shape != reference_faces.shape or not np.allclose(ncnn_faces, reference_faces, atol=0.25):
            raise RuntimeError("YuNet ncnn 与 OpenCV 参考检测结果不一致")

    report_path = PROJECT_ROOT / "results" / "model_smoke_2026-12-20.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(
            {
                "created_at": datetime.now().astimezone().isoformat(),
                "host": platform.platform(),
                "processor": platform.processor(),
                "image": str(image_path),
                "image_size": [frame.shape[1], frame.shape[0]],
                "notes": "Single unlabelled course sample. Smoke validation only, not accuracy or IMX6 performance evidence.",
                "results": results,
                "yunet_ncnn_matches_opencv_reference": True,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
