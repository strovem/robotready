"""Integrity-checked, lazy CPU session for single-file Apache-2.0 ONNX adapters."""
import hashlib
from pathlib import Path
from threading import Lock
from .assets import SHA256


class ApacheOnnxProvider:
    is_mock = False
    path: Path
    model_id: str
    revision: str
    provider_name: str

    def __init__(self):
        self.lock = Lock()
        self.session = None

    def diagnostic(self):
        with self.lock:
            if self.session is not None:
                return None
            if not self.path.is_file():
                return f"missing {self.path.name}"
            try:
                import onnxruntime as ort
                with self.path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256[self.path.name]:
                        return "invalid checkpoint checksum"
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                self.session = ort.InferenceSession(str(self.path), opts, providers=["CPUExecutionProvider"])
            except Exception:
                return "ONNX CPU initialization failed"
            return None

    def is_available(self):
        return self.diagnostic() is None

    def status_info(self):
        return dict(provider_name=self.provider_name, available=self.is_available(), reason=self.diagnostic(),
                    is_mock=False, model_id=self.model_id, model_revision=self.revision, weight_license="Apache-2.0")
