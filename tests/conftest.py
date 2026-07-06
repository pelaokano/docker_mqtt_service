"""
conftest.py — Fixtures compartidas para todos los tests.
"""
import os, shutil, tempfile
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

@pytest.fixture
def tmp_dir():
    d = Path(tempfile.mkdtemp())
    yield d
    shutil.rmtree(d, ignore_errors=True)

@pytest.fixture
def sample_raw(tmp_dir):
    """Copia un RAW real de escenarios_test al directorio temporal."""
    raws = sorted((PROJECT_ROOT / "pipeline_output" / "raw_500_v1").glob("*.raw"))
    if not raws:
        pytest.skip("No RAW files found in pipeline_output/raw_500_v1")
    src = raws[0]
    dst = tmp_dir / src.name
    shutil.copy(src, dst)
    return dst
