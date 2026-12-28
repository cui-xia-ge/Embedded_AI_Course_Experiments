"""Windows development prototype for the IMX6 face detection application."""

from __future__ import annotations

import sys
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import ncnn
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QFontDatabase, QImage, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
YUNET_PARAM_PATH = ROOT / "models" / "yunet_2023mar.ncnn.param"
YUNET_BIN_PATH = ROOT / "models" / "yunet_2023mar.ncnn.bin"
SCRFD_PARAM_PATH = ROOT / "models" / "scrfd_500m.ncnn.param"
SCRFD_BIN_PATH = ROOT / "models" / "scrfd_500m.ncnn.bin"
CAPTURE_DIR = ROOT / "outputs"
IDENTITY_PATH = ROOT / "config" / "identity.json"
INPUT_SIZE = (640, 640)


@dataclass(frozen=True)
class DetectionSnapshot:
    sequence: int
    captured_at: float
    bgr: np.ndarray


@dataclass(frozen=True)
class DetectionResult:
    sequence: int
    completed_at: float
    faces: tuple[tuple[float, float, float, float, float], ...]
    infer_ms: float


class CameraReader(threading.Thread):
    """Continuously updates a one-frame buffer so preview never queues old frames."""

    def __init__(self, source: int | str):
        super().__init__(name="camera-reader", daemon=True)
        self.source = source
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.latest: DetectionSnapshot | None = None
        self.status = "正在打开图像源"
        self.error: str | None = None
        self.camera: cv2.VideoCapture | None = None
        self.sequence = 0

    def run(self) -> None:
        camera = cv2.VideoCapture(self.source, cv2.CAP_DSHOW if isinstance(self.source, int) else cv2.CAP_ANY)
        self.camera = camera
        if isinstance(self.source, str) and Path(self.source).suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"}:
            try:
                encoded = np.fromfile(self.source, dtype=np.uint8)
                frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
            except OSError as error:
                self.error = f"无法读取图片：{error}"
                self.status = "图片读取失败"
                camera.release()
                return

            if frame is None:
                self.error = "图片格式不受支持或文件已损坏"
                self.status = "图片读取失败"
                camera.release()
                return

            self.sequence = 1
            self.latest = DetectionSnapshot(self.sequence, time.perf_counter(), frame)
            self.status = "图片已加载"
            camera.release()
            return

        if not camera.isOpened():
            self.error = f"无法打开图像源：{self.source}"
            self.status = "图像源打开失败"
            return

        self.status = "正在采集"
        source_fps = camera.get(cv2.CAP_PROP_FPS) if isinstance(self.source, str) else 0
        frame_interval = 1 / min(max(source_fps, 1), 60) if source_fps > 0 else 0
        while not self.stop_event.is_set():
            frame_started_at = time.perf_counter()
            ok, frame = camera.read()
            if not ok or frame is None:
                if isinstance(self.source, int):
                    self.error = "摄像头读取失败，请检查设备连接"
                    self.status = "摄像头读取失败"
                else:
                    self.status = "视频播放结束"
                break

            captured_at = time.perf_counter()
            with self.lock:
                self.sequence += 1
                self.latest = DetectionSnapshot(self.sequence, captured_at, frame)

            remaining = frame_interval - (time.perf_counter() - frame_started_at)
            if remaining > 0:
                self.stop_event.wait(remaining)

        camera.release()

    def snapshot(self) -> DetectionSnapshot | None:
        with self.lock:
            return self.latest

    def stop(self) -> None:
        self.stop_event.set()
        if self.is_alive():
            self.join(timeout=2)
        if self.is_alive() and self.camera is not None:
            self.camera.release()
            self.join(timeout=1)


class YuNetOpenCVReference:
    def __init__(self, model_path: Path):
        if not model_path.is_file():
            raise FileNotFoundError(f"找不到 YuNet 模型文件：{model_path}")

        self.model_path = model_path
        self.score_threshold = 0.50
        self.nms_threshold = 0.45
        self.detector = self._create_detector()

    def _create_detector(self):
        return cv2.FaceDetectorYN_create(
            "onnx",
            np.fromfile(self.model_path, dtype=np.uint8),
            np.empty((0,), dtype=np.uint8),
            INPUT_SIZE,
            self.score_threshold,
            self.nms_threshold,
            500,
        )

    def detect(self, snapshot: DetectionSnapshot) -> DetectionResult:
        started_at = time.perf_counter()
        height, width = snapshot.bgr.shape[:2]
        scale = min(INPUT_SIZE[0] / width, INPUT_SIZE[1] / height)
        resized_width = max(1, round(width * scale))
        resized_height = max(1, round(height * scale))
        resized_frame = cv2.resize(
            snapshot.bgr,
            (resized_width, resized_height),
            interpolation=cv2.INTER_LINEAR,
        )
        padded = np.zeros((INPUT_SIZE[1], INPUT_SIZE[0], 3), dtype=np.uint8)
        padding_x = (INPUT_SIZE[0] - resized_width) // 2
        padding_y = (INPUT_SIZE[1] - resized_height) // 2
        padded[padding_y : padding_y + resized_height, padding_x : padding_x + resized_width] = resized_frame
        self.detector.setInputSize(INPUT_SIZE)

        _, rows = self.detector.detect(padded)

        faces = []
        if rows is not None:
            for row in rows:
                faces.append(
                    (
                        float((row[0] - padding_x) / scale),
                        float((row[1] - padding_y) / scale),
                        float(row[2] / scale),
                        float(row[3] / scale),
                        float(row[-1]),
                    )
                )

        infer_ms = (time.perf_counter() - started_at) * 1000
        return DetectionResult(snapshot.sequence, time.perf_counter(), tuple(faces), infer_ms)


class YuNetDetector:
    INPUT_SIZE = (640, 640)
    STRIDES = (8, 16, 32)
    SCORE_THRESHOLD = 0.50
    NMS_THRESHOLD = 0.45

    def __init__(self, param_path: Path, bin_path: Path):
        if not param_path.is_file():
            raise FileNotFoundError(f"找不到 YuNet 参数文件：{param_path}")
        if not bin_path.is_file():
            raise FileNotFoundError(f"找不到 YuNet 权重文件：{bin_path}")

        self.net = ncnn.Net()
        self.net.opt.num_threads = 2
        if self.net.load_param(str(param_path)) != 0:
            raise RuntimeError(f"ncnn 无法加载 YuNet 参数文件：{param_path}")
        if self.net.load_model(str(bin_path)) != 0:
            raise RuntimeError(f"ncnn 无法加载 YuNet 权重文件：{bin_path}")

    def detect(self, snapshot: DetectionSnapshot) -> DetectionResult:
        started_at = time.perf_counter()
        height, width = snapshot.bgr.shape[:2]
        input_width, input_height = self.INPUT_SIZE
        scale = min(input_width / width, input_height / height)
        resized_width = max(1, round(width * scale))
        resized_height = max(1, round(height * scale))
        resized = cv2.resize(snapshot.bgr, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
        padding_x = (input_width - resized_width) // 2
        padding_y = (input_height - resized_height) // 2
        padded = np.zeros((input_height, input_width, 3), dtype=np.uint8)
        padded[padding_y : padding_y + resized_height, padding_x : padding_x + resized_width] = resized
        padded = np.ascontiguousarray(padded)

        input_mat = ncnn.Mat.from_pixels(
            padded,
            ncnn.Mat.PixelType.PIXEL_BGR,
            input_width,
            input_height,
        )
        extractor = self.net.create_extractor()
        if extractor.input("in0", input_mat) != 0:
            raise RuntimeError("ncnn 无法提交 YuNet 输入图像")

        candidates: list[tuple[float, float, float, float, float]] = []
        for level, stride in enumerate(self.STRIDES):
            cls_status, cls_mat = extractor.extract(f"out{level}")
            obj_status, obj_mat = extractor.extract(f"out{level + 3}")
            box_status, box_mat = extractor.extract(f"out{level + 6}")
            if cls_status != 0 or obj_status != 0 or box_status != 0:
                raise RuntimeError(f"ncnn 无法提取 YuNet 第 {stride} 层输出")

            cls_scores = np.clip(cls_mat.numpy().reshape(-1), 0.0, 1.0)
            obj_scores = np.clip(obj_mat.numpy().reshape(-1), 0.0, 1.0)
            scores = np.sqrt(cls_scores * obj_scores)
            boxes = box_mat.numpy().reshape(-1, 4)
            cols = input_width // stride
            rows = input_height // stride
            for index in np.flatnonzero(scores >= self.SCORE_THRESHOLD):
                row, col = divmod(int(index), cols)
                cx = (col + float(boxes[index, 0])) * stride
                cy = (row + float(boxes[index, 1])) * stride
                box_width = float(np.exp(boxes[index, 2]) * stride)
                box_height = float(np.exp(boxes[index, 3]) * stride)
                left = (cx - box_width / 2 - padding_x) / scale
                top = (cy - box_height / 2 - padding_y) / scale
                candidates.append((left, top, box_width / scale, box_height / scale, float(scores[index])))

        faces = self._nms(candidates)
        infer_ms = (time.perf_counter() - started_at) * 1000
        return DetectionResult(snapshot.sequence, time.perf_counter(), tuple(faces), infer_ms)

    def _nms(self, candidates: list[tuple[float, float, float, float, float]]):
        if not candidates:
            return []
        boxes = [list(face[:4]) for face in candidates]
        scores = [face[4] for face in candidates]
        kept_indices = cv2.dnn.NMSBoxes(
            boxes,
            scores,
            self.SCORE_THRESHOLD,
            self.NMS_THRESHOLD,
            top_k=500,
        )
        if len(kept_indices) == 0:
            return []
        return [candidates[int(index)] for index in np.asarray(kept_indices).reshape(-1)]


class SCRFDDetector:
    """SCRFD-500M inference through ncnn with three-stride box decoding."""

    INPUT_SIZE = (640, 640)
    STRIDES = (8, 16, 32)
    SCORE_THRESHOLD = 0.50
    NMS_THRESHOLD = 0.40

    def __init__(self, param_path: Path, bin_path: Path, input_size: tuple[int, int] = INPUT_SIZE):
        if not param_path.is_file():
            raise FileNotFoundError(f"找不到 SCRFD-500M 参数文件：{param_path}")
        if not bin_path.is_file():
            raise FileNotFoundError(f"找不到 SCRFD-500M 权重文件：{bin_path}")

        self.net = ncnn.Net()
        self.net.opt.num_threads = 2
        if self.net.load_param(str(param_path)) != 0:
            raise RuntimeError(f"ncnn 无法加载 SCRFD 参数文件：{param_path}")
        if self.net.load_model(str(bin_path)) != 0:
            raise RuntimeError(f"ncnn 无法加载 SCRFD 权重文件：{bin_path}")
        self.output_pairs = (("412", "415"), ("474", "477"), ("536", "539"))
        self.input_size = input_size
        available_outputs = set(self.net.output_names())
        expected_outputs = {name for pair in self.output_pairs for name in pair}
        if not expected_outputs.issubset(available_outputs):
            raise RuntimeError(f"SCRFD 模型输出层不匹配：{sorted(available_outputs)}")

    def detect(self, snapshot: DetectionSnapshot) -> DetectionResult:
        started_at = time.perf_counter()
        height, width = snapshot.bgr.shape[:2]
        input_width, input_height = self.input_size
        scale = min(input_width / width, input_height / height)
        resized_width = max(1, int(width * scale))
        resized_height = max(1, int(height * scale))
        resized = cv2.resize(snapshot.bgr, (resized_width, resized_height))
        padded = np.zeros((input_height, input_width, 3), dtype=np.uint8)
        padded[:resized_height, :resized_width] = resized
        padded = np.ascontiguousarray(padded)
        input_mat = ncnn.Mat.from_pixels(
            padded,
            ncnn.Mat.PixelType.PIXEL_BGR2RGB,
            input_width,
            input_height,
        )
        input_mat.substract_mean_normalize([127.5, 127.5, 127.5], [1.0 / 128.0] * 3)
        extractor = self.net.create_extractor()
        if extractor.input("input.1", input_mat) != 0:
            raise RuntimeError("ncnn 无法提交 SCRFD 输入图像")

        candidates: list[tuple[float, float, float, float, float]] = []
        for stride, (score_name, box_name) in zip(self.STRIDES, self.output_pairs):
            score_status, score_mat = extractor.extract(score_name)
            box_status, box_mat = extractor.extract(box_name)
            if score_status != 0 or box_status != 0:
                raise RuntimeError(f"ncnn 无法提取 SCRFD 输出层 {score_name}/{box_name}")

            score_grid = score_mat.numpy().transpose(1, 2, 0).reshape(-1)
            box_grid = box_mat.numpy().transpose(1, 2, 0).reshape(-1, 2, 4)
            scores = score_grid
            distances = box_grid.reshape(-1, 4) * stride
            grid_height = input_height // stride
            grid_width = input_width // stride
            centers = np.stack(np.mgrid[:grid_height, :grid_width][::-1], axis=-1)
            centers = (centers * stride).astype(np.float32).reshape(-1, 2)
            centers = np.repeat(centers, 2, axis=0)
            selected = np.flatnonzero(scores >= self.SCORE_THRESHOLD)
            if selected.size == 0:
                continue

            points = centers[selected]
            boxes = distances[selected]
            x1 = points[:, 0] - boxes[:, 0]
            y1 = points[:, 1] - boxes[:, 1]
            x2 = points[:, 0] + boxes[:, 2]
            y2 = points[:, 1] + boxes[:, 3]
            for index, score in enumerate(scores[selected]):
                left = float(x1[index] / scale)
                top = float(y1[index] / scale)
                right = float(x2[index] / scale)
                bottom = float(y2[index] / scale)
                candidates.append((left, top, right - left, bottom - top, float(score)))

        faces = self._nms(candidates)
        infer_ms = (time.perf_counter() - started_at) * 1000
        return DetectionResult(snapshot.sequence, time.perf_counter(), tuple(faces), infer_ms)

    def _nms(self, candidates: list[tuple[float, float, float, float, float]]):
        if not candidates:
            return []

        boxes = [list(face[:4]) for face in candidates]
        scores = [face[4] for face in candidates]
        kept_indices = cv2.dnn.NMSBoxes(
            boxes,
            scores,
            self.SCORE_THRESHOLD,
            self.NMS_THRESHOLD,
            top_k=100,
        )
        if len(kept_indices) == 0:
            return []
        return [candidates[int(index)] for index in np.asarray(kept_indices).reshape(-1)]


class DetectionWorker(threading.Thread):
    def __init__(self, reader: CameraReader, detector: YuNetDetector | SCRFDDetector):
        super().__init__(name="face-detector", daemon=True)
        self.reader = reader
        self.detector = detector
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.latest: DetectionResult | None = None
        self.paused = False
        self.error: str | None = None
        self.completed_count = 0

    def run(self) -> None:
        processed_sequence = -1
        while not self.stop_event.wait(0.001):
            if self.paused:
                continue

            snapshot = self.reader.snapshot()
            if snapshot is None or snapshot.sequence == processed_sequence:
                continue

            try:
                result = self.detector.detect(snapshot)
            except Exception as error:
                self.error = f"人脸检测失败：{error}"
                return

            processed_sequence = result.sequence
            with self.lock:
                self.latest = result
                self.completed_count += 1

    def result(self) -> DetectionResult | None:
        with self.lock:
            return self.latest

    def stop(self) -> None:
        self.stop_event.set()
        if self.is_alive():
            self.join(timeout=2)


class VideoCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 420)
        self.setStyleSheet("background: #071019; border: 1px solid #243746;")
        self.image: QImage | None = None
        self.faces: tuple[tuple[float, float, float, float, float], ...] = ()
        self.frame_size = (0, 0)

    def set_frame(self, frame: np.ndarray, faces: tuple[tuple[float, float, float, float, float], ...]) -> None:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888)
        self.image = image.copy()
        self.faces = faces
        self.frame_size = (width, height)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.image is None:
            painter = QPainter(self)
            painter.setPen(QColorText.MUTED)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "选择图片、视频或打开摄像头开始检测")
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        source_width, source_height = self.frame_size
        scale = min(self.width() / source_width, self.height() / source_height)
        draw_width = source_width * scale
        draw_height = source_height * scale
        offset_x = (self.width() - draw_width) / 2
        offset_y = (self.height() - draw_height) / 2
        target = QRectF(offset_x, offset_y, draw_width, draw_height)
        painter.drawImage(target, self.image)

        painter.setPen(QPen(QColorText.ACCENT, 2.2))
        painter.setFont(QFontText.LABEL)
        for x, y, width, height, score in self.faces:
            face_rect = QRectF(
                offset_x + x * scale,
                offset_y + y * scale,
                width * scale,
                height * scale,
            )
            painter.drawRect(face_rect)
            painter.drawText(face_rect.topLeft() + QPointF(0, -7), f"人脸 {score:.2f}")


class QColorText:
    from PySide6.QtGui import QColor

    MUTED = QColor("#a9bdcb")
    ACCENT = QColor("#52e0ba")


class QFontText:
    LABEL = QFont("Microsoft YaHei", 10, QFont.Weight.DemiBold)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IMX6 实时人脸检测开发验证端")
        self.resize(1120, 720)
        self.reader: CameraReader | None = None
        self.worker: DetectionWorker | None = None
        self.source_kind = ""
        self.last_render_sequence = -1
        self.last_displayed_result_sequence = -1
        self.completed_at_start = 0
        self.last_count_time = time.perf_counter()
        self.detection_rate = 0.0
        self.preview_rate = 0.0
        self.preview_count = 0
        self.last_preview_rate_time = self.last_count_time
        self.latest_result: DetectionResult | None = None
        self.last_faces: tuple[tuple[float, float, float, float, float], ...] = ()
        self.last_frame: np.ndarray | None = None
        self._build_ui()
        self._build_shortcuts()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_view)
        self.timer.start(33)

    def _build_ui(self) -> None:
        self.setStyleSheet(
            "QMainWindow, QWidget { background: #0c151e; color: #eef6fb; font-family: 'Microsoft YaHei'; }"
            "QPushButton { background: #152431; border: 1px solid #304958; padding: 9px 14px; border-radius: 6px; }"
            "QPushButton:hover { border-color: #52e0ba; background: #1b303c; }"
            "QPushButton:disabled { color: #687985; }"
            "QSpinBox { background: #152431; border: 1px solid #304958; padding: 5px; }"
            "QFrame#panel { background: #111e29; border: 1px solid #223442; border-radius: 9px; }"
        )

        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)

        heading = QHBoxLayout()
        title = QLabel("实时人脸检测")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        self.status_label = QLabel("未启动")
        self.status_label.setStyleSheet("color: #52e0ba; font-size: 14px;")
        heading.addWidget(title)
        heading.addStretch(1)
        heading.addWidget(self.status_label)
        outer.addLayout(heading)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.canvas = VideoCanvas()
        body.addWidget(self.canvas, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(270)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(10)

        self.camera_index = QSpinBox()
        self.camera_index.setRange(0, 12)
        self.camera_index.setValue(0)
        self.model_selector = QComboBox()
        self.model_selector.addItem("SCRFD-500M", "scrfd")
        self.model_selector.addItem("YuNet", "yunet")
        self.model_selector.currentIndexChanged.connect(self._update_model_controls)
        self.scrfd_size_selector = QComboBox()
        self.scrfd_size_selector.addItem("320 × 320（速度）", 320)
        self.scrfd_size_selector.addItem("160 × 160（轻量）", 160)
        self.scrfd_size_selector.addItem("640 × 640（细节）", 640)
        self.scrfd_size_selector.setCurrentIndex(self.scrfd_size_selector.findData(640))
        camera_form = QFormLayout()
        camera_form.addRow("检测模型", self.model_selector)
        camera_form.addRow("SCRFD 输入尺寸", self.scrfd_size_selector)
        camera_form.addRow("摄像头编号", self.camera_index)
        self._update_model_controls()
        panel_layout.addLayout(camera_form)

        self.open_camera_button = QPushButton("打开摄像头")
        self.open_camera_button.clicked.connect(self.open_camera)
        panel_layout.addWidget(self.open_camera_button)

        self.open_image_button = QPushButton("打开图片")
        self.open_image_button.clicked.connect(self.open_image)
        panel_layout.addWidget(self.open_image_button)

        self.open_video_button = QPushButton("打开视频")
        self.open_video_button.clicked.connect(self.open_video)
        panel_layout.addWidget(self.open_video_button)

        self.pause_button = QPushButton("暂停检测")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.toggle_detection)
        panel_layout.addWidget(self.pause_button)

        self.capture_button = QPushButton("保存抓拍")
        self.capture_button.setEnabled(False)
        self.capture_button.clicked.connect(self.capture_frame)
        panel_layout.addWidget(self.capture_button)

        metrics = QFrame()
        metrics.setStyleSheet("background: #0b141d; border: 0; border-radius: 6px;")
        metrics_layout = QVBoxLayout(metrics)
        self.count_label = self._metric_label("当前人数　—")
        self.preview_label = self._metric_label("预览帧率　—")
        self.detect_label = self._metric_label("检测频率　—")
        self.latency_label = self._metric_label("单帧耗时　—")
        for label in (self.count_label, self.preview_label, self.detect_label, self.latency_label):
            metrics_layout.addWidget(label)
        panel_layout.addSpacing(8)
        panel_layout.addWidget(metrics)
        panel_layout.addStretch(1)

        self.identity_label = QLabel("完成人：请在 config/identity.json 中填写姓名和学号")
        identity = self._load_identity()
        if identity:
            names = "、".join(
                f"{person.get('name', '').strip()}（{person.get('student_id', '').strip()}）"
                for person in identity
                if person.get("name", "").strip() and person.get("student_id", "").strip()
            )
            if names:
                self.identity_label.setText(f"完成人：{names}")
        self.identity_label.setWordWrap(True)
        self.identity_label.setStyleSheet("color: #a9bdcb; padding: 8px 2px;")
        panel_layout.addWidget(self.identity_label)

        body.addWidget(panel)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)

    @staticmethod
    def _load_identity() -> list[dict[str, str]]:
        try:
            data = json.loads(IDENTITY_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError):
            return []
        people = data.get("people", []) if isinstance(data, dict) else []
        return [person for person in people if isinstance(person, dict)]

    @staticmethod
    def _metric_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("padding: 4px; color: #d5e2ea;")
        return label

    def _update_model_controls(self) -> None:
        self.scrfd_size_selector.setEnabled(self.model_selector.currentData() == "scrfd")

    def _build_shortcuts(self) -> None:
        actions = (
            ("开始／暂停", "Space", self.toggle_detection),
            ("抓拍", "S", self.capture_frame),
            ("退出", "Ctrl+Q", self.close),
        )
        for name, shortcut, callback in actions:
            action = QAction(name, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            self.addAction(action)

    def _replace_source(self, source: int | str, kind: str) -> None:
        self._stop_source()
        try:
            model_id = self.model_selector.currentData()
            if model_id == "scrfd":
                size = int(self.scrfd_size_selector.currentData())
                detector = SCRFDDetector(SCRFD_PARAM_PATH, SCRFD_BIN_PATH, (size, size))
            else:
                detector = YuNetDetector(YUNET_PARAM_PATH, YUNET_BIN_PATH)
        except Exception as error:
            QMessageBox.critical(self, "模型加载失败", str(error))
            self.status_label.setText("模型不可用")
            return

        reader = CameraReader(source)
        worker = DetectionWorker(reader, detector)
        self.reader = reader
        self.worker = worker
        self.source_kind = kind
        self.latest_result = None
        self.last_faces = ()
        self.last_render_sequence = -1
        self.last_displayed_result_sequence = -1
        self.preview_count = 0
        self.detection_rate = 0.0
        self.completed_at_start = 0
        self.last_count_time = time.perf_counter()
        self.last_preview_rate_time = self.last_count_time
        self.pause_button.setText("暂停检测")
        self.pause_button.setEnabled(True)
        self.capture_button.setEnabled(True)
        self.model_selector.setEnabled(False)
        self.scrfd_size_selector.setEnabled(False)
        self.status_label.setText("正在启动图像源")
        worker.start()
        reader.start()

    def open_camera(self) -> None:
        self._replace_source(self.camera_index.value(), "camera")

    def open_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择测试图片",
            str(ROOT.parent),
            "图像文件 (*.jpg *.jpeg *.png *.bmp)",
        )
        if path:
            self._replace_source(path, "image")

    def open_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择测试视频",
            str(ROOT.parent),
            "视频文件 (*.mp4 *.avi *.mov *.mkv)",
        )
        if path:
            self._replace_source(path, "video")

    def toggle_detection(self) -> None:
        if self.worker is None:
            return
        self.worker.paused = not self.worker.paused
        if self.worker.paused:
            self.last_faces = ()
            if self.last_frame is not None:
                self.canvas.set_frame(self.last_frame, ())
            self.pause_button.setText("恢复检测")
            self.status_label.setText("检测已暂停")
        else:
            self.pause_button.setText("暂停检测")
            self.status_label.setText("正在检测")

    def refresh_view(self) -> None:
        if self.reader is None:
            return

        snapshot = self.reader.snapshot()
        worker = self.worker
        if snapshot is None or worker is None:
            if self.reader.error:
                self.status_label.setText(self.reader.status)
                self.capture_button.setEnabled(False)
                self.pause_button.setEnabled(False)
            return

        self.last_frame = snapshot.bgr
        result = worker.result()
        new_result = result is not None and result.sequence > self.last_displayed_result_sequence
        if new_result:
            self.latest_result = result
            self.last_displayed_result_sequence = result.sequence
            self.last_faces = result.faces

        frame_changed = snapshot.sequence != self.last_render_sequence
        if frame_changed or new_result:
            now = time.perf_counter()
            if frame_changed and self.last_render_sequence >= 0:
                self.preview_count += 1
            if frame_changed:
                self.last_render_sequence = snapshot.sequence
            self.canvas.set_frame(snapshot.bgr, self.last_faces if not worker.paused else ())
            if now - self.last_preview_rate_time >= 1:
                self.preview_rate = self.preview_count / (now - self.last_preview_rate_time)
                self.preview_count = 0
                self.last_preview_rate_time = now

        if worker.error:
            self.status_label.setText("检测线程异常")
            QMessageBox.critical(self, "检测异常", worker.error)
            worker.error = None

        if self.latest_result is not None:
            result_age_ms = (time.perf_counter() - self.latest_result.completed_at) * 1000
            if result_age_ms > 500:
                self.last_faces = ()
            self.count_label.setText(f"当前人数　{len(self.last_faces)}")
            self.latency_label.setText(f"单帧耗时　{self.latest_result.infer_ms:.1f} ms")

        count = worker.completed_count
        now = time.perf_counter()
        elapsed = now - self.last_count_time
        if elapsed >= 1:
            self.detection_rate = (count - self.completed_at_start) / elapsed
            self.completed_at_start = count
            self.last_count_time = now

        self.preview_label.setText(f"预览帧率　{self.preview_rate:.1f} 帧/秒")
        self.detect_label.setText(f"检测频率　{self.detection_rate:.1f} 次/秒")
        self.status_label.setText("检测已暂停" if worker.paused else self.reader.status)

    def capture_frame(self) -> None:
        if self.last_frame is None:
            self.status_label.setText("当前没有可保存的画面")
            return

        image = self.last_frame.copy()
        if self.latest_result is not None:
            age_ms = (time.perf_counter() - self.latest_result.completed_at) * 1000
            if age_ms <= 500:
                for x, y, width, height, score in self.last_faces:
                    cv2.rectangle(
                        image,
                        (round(x), round(y)),
                        (round(x + width), round(y + height)),
                        (186, 224, 82),
                        2,
                    )
                    cv2.putText(
                        image,
                        f"Face {score:.2f}",
                        (round(x), max(20, round(y) - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (186, 224, 82),
                        2,
                        cv2.LINE_AA,
                    )

        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        filename = CAPTURE_DIR / time.strftime("face_%Y%m%d_%H%M%S.jpg")
        success, encoded = cv2.imencode(".jpg", image)
        if not success:
            self.status_label.setText("抓拍保存失败")
            return
        encoded.tofile(filename)
        self.status_label.setText("抓拍已保存到 outputs 文件夹")

    def _stop_source(self) -> None:
        self.model_selector.setEnabled(True)
        self._update_model_controls()
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        if self.reader is not None:
            self.reader.stop()
            self.reader = None

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self._stop_source()
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("IMX6 Face Detection Prototype")
    windows_font = Path("C:/Windows/Fonts/msyh.ttc")
    if windows_font.is_file():
        font_id = QFontDatabase.addApplicationFont(str(windows_font))
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            app.setFont(QFont(families[0], 10))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
