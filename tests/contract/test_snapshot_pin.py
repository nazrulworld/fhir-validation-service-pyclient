"""The vendored service contract must be byte-identical to the pinned upstream v1.1.0 snapshot."""

import hashlib
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("fvs-openapi-v1.1.0.yaml")
EXPECTED_SHA256 = "f26fdf4cd278d1596ecea419c6f7b9b6f25017cb7485769398aed1d0771c66df"


def test_snapshot_is_pinned() -> None:
    assert hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest() == EXPECTED_SHA256
