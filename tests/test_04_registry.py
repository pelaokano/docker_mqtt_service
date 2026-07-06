"""
test_04_registry.py — Verifica que el registry evita duplicados y gestiona estados.
No requiere MQTT ni Docker.
"""
import os, sys, time
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "machine_b" / "src"))


@pytest.fixture(autouse=True)
def set_db(tmp_dir, monkeypatch):
    monkeypatch.setenv("REGISTRY_DB", str(tmp_dir / "registry.db"))


def test_register_new_file():
    import registry
    result = registry.register_received("scenario_001.raw")
    assert result is True


def test_duplicate_rejected():
    import registry
    registry.register_received("scenario_dup.raw")
    result = registry.register_received("scenario_dup.raw")
    assert result is False


def test_get_pending_returns_received():
    import registry
    registry.register_received("scenario_a.raw")
    registry.register_received("scenario_b.raw")
    pending = registry.get_pending()
    filenames = [p["filename"] for p in pending]
    assert "scenario_a.raw" in filenames
    assert "scenario_b.raw" in filenames


def test_mark_done_removes_from_pending():
    import registry
    registry.register_received("scenario_done.raw")
    registry.mark_processing("scenario_done.raw")
    registry.mark_done("scenario_done.raw", "/output/scenario_done/")
    pending = [p["filename"] for p in registry.get_pending()]
    assert "scenario_done.raw" not in pending


def test_mark_error_removes_from_pending():
    import registry
    registry.register_received("scenario_err.raw")
    registry.mark_error("scenario_err.raw", "solver did not converge")
    pending = [p["filename"] for p in registry.get_pending()]
    assert "scenario_err.raw" not in pending


def test_processed_file_not_reprocessed():
    import registry
    registry.register_received("scenario_once.raw")
    registry.mark_processing("scenario_once.raw")
    registry.mark_done("scenario_once.raw", "/out/")
    # intentar registrar de nuevo
    result = registry.register_received("scenario_once.raw")
    assert result is False
