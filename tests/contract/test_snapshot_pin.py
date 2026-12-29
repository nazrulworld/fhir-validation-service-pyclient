"""The vendored service contract must be byte-identical to the pinned upstream v1.2.0 snapshot."""

import hashlib
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("fvs-openapi-v1.2.0.yaml")
EXPECTED_SHA256 = "02b295033a7e377f8db7ae2df6a031e55a08151590ebcc095be1fc0eddfe3a92"


def test_snapshot_is_pinned() -> None:
    assert hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest() == EXPECTED_SHA256
