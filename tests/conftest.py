import pytest

from capture.config import load_capture_config
from capture.merge import Merge
from capture.store import CaptureStore
from core.db import connect
from core.embeddings import HashingEmbedder


@pytest.fixture
def capture_config():
    return load_capture_config()


@pytest.fixture
def store():
    return CaptureStore(connect(":memory:"))


@pytest.fixture
def merge(store, capture_config):
    return Merge(store, HashingEmbedder(), capture_config.merge)
