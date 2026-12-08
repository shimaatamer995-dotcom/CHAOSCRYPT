"""Shared fixtures."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.image_processor import make_synthetic  # noqa: E402
from core.key_manager import AESKey, ChaosKey  # noqa: E402


@pytest.fixture
def rgb():
    return make_synthetic("texture", 64, 3, seed=1)


@pytest.fixture
def gray():
    return make_synthetic("shapes", 48, 1, seed=2)


@pytest.fixture
def ckey():
    return ChaosKey.generate()


@pytest.fixture
def akey():
    return AESKey.generate()
