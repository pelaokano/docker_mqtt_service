"""
test_05_processor.py — Verifica que el processor llama al agente y genera outputs.
Requiere el stack de físicas completo (modelo/, pipeline_hvdc1/, bundle_hvdc1_v1/).
"""
import os, sys, shutil
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
for p in [str(PROJECT_ROOT), str(PROJECT_ROOT/"modelo"),
          str(PROJECT_ROOT/"bundle_hvdc1_v1")]:
    if p not in sys.path:
        sys.path.insert(0, p)

sys.path.insert(0, str(PROJECT_ROOT / "docker_mqtt_service" / "machine_b" / "src"))

CKPT = PROJECT_ROOT / "bundle_hvdc1_v1" / "checkpoints" / "v1_seed42_1M" / "best_model.pt"

@pytest.fixture(autouse=True)
def set_env(tmp_dir, monkeypatch):
    monkeypatch.setenv("REGISTRY_DB",       str(tmp_dir / "registry.db"))
    monkeypatch.setenv("RECEIVED_FOLDER",   str(tmp_dir / "received"))
    monkeypatch.setenv("RESULTS_FOLDER",    str(tmp_dir / "results"))
    monkeypatch.setenv("CHECKPOINT_PATH",   str(CKPT))
    monkeypatch.setenv("BASE_RAW_PATH",     str(PROJECT_ROOT / "base_hvdc1" / "ieee118_hvdc1.raw"))
    monkeypatch.setenv("H5_FOLDER",         str(PROJECT_ROOT / "cpf_hvdc1_gen" / "escenarios_test"))
    monkeypatch.setenv("MAX_STEPS",         "5")
    monkeypatch.setenv("DEVICE",            "cpu")


def test_agent_runner_produces_outputs(tmp_dir, sample_raw):
    """agent_runner.run_one() debe generar _actions.json y _final.raw."""
    import agent_runner

    # reset singleton
    agent_runner._env   = None
    agent_runner._agent = None

    results_dir = tmp_dir / "results"
    result = agent_runner.run_one(sample_raw, results_dir)

    out_dir = Path(result["output_dir"])
    assert out_dir.exists()
    assert any(out_dir.glob("*_actions.json")), "actions.json missing"
    assert any(out_dir.glob("*_final.raw")),    "_final.raw missing"


def test_processor_processes_pending(tmp_dir, sample_raw):
    """processor.process_pending() debe procesar archivos con status=received."""
    import registry, processor

    recv_dir = tmp_dir / "received"
    recv_dir.mkdir()
    dst = recv_dir / sample_raw.name
    shutil.copy(sample_raw, dst)

    registry.register_received(sample_raw.name)
    assert len(registry.get_pending()) == 1

    processor.process_pending()

    pending = registry.get_pending()
    assert len(pending) == 0, "File should no longer be pending after processing"

    all_files = registry.get_all()
    processed = [f for f in all_files if f["status"] in ("done", "error")]
    assert len(processed) == 1


def test_no_duplicate_processing(tmp_dir, sample_raw):
    """Un archivo ya procesado no debe procesarse de nuevo."""
    import registry, processor, agent_runner

    agent_runner._env = None
    agent_runner._agent = None

    recv_dir = tmp_dir / "received"
    recv_dir.mkdir()
    shutil.copy(sample_raw, recv_dir / sample_raw.name)

    registry.register_received(sample_raw.name)
    processor.process_pending()
    processor.process_pending()  # segunda llamada

    all_files = registry.get_all()
    done = [f for f in all_files if f["status"] == "done"]
    assert len(done) == 1, "Should only be processed once"
