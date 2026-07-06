"""
test_03_receiver.py — Verifica que el receiver reconstruye correctamente el .raw.
"""
import hashlib, json, os, sys, time
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "machine_b" / "src"))


def test_sha256_validation(sample_raw, tmp_dir, monkeypatch):
    """Si el SHA256 no coincide, el archivo no debe guardarse."""
    import mqtt_receiver

    monkeypatch.setattr(mqtt_receiver, "RECEIVED_FOLDER", tmp_dir / "received")

    raw_bytes = sample_raw.read_bytes()
    file_id   = "test-uuid-001"
    manifest  = {
        "file_id":      file_id,
        "filename":     sample_raw.name,
        "total_chunks": 1,
        "sha256":       "bad_hash_intentional",
        "timestamp_utc": "2026-01-01T00:00:00Z",
    }

    mqtt_receiver._transfers[file_id] = {
        "manifest": manifest,
        "chunks":   {0: raw_bytes},
    }

    class FakeClient:
        def publish(self, *a, **kw): pass
        def unsubscribe(self, *a): pass

    mqtt_receiver._assemble(FakeClient(), file_id)
    assert not (tmp_dir / "received" / sample_raw.name).exists()


def test_reassembly_correct(sample_raw, tmp_dir, monkeypatch):
    """El archivo reensamblado debe ser idéntico al original."""
    import mqtt_receiver, registry

    recv_dir = tmp_dir / "received"
    monkeypatch.setattr(mqtt_receiver, "RECEIVED_FOLDER", recv_dir)
    monkeypatch.setenv("REGISTRY_DB", str(tmp_dir / "registry.db"))

    raw_bytes = sample_raw.read_bytes()
    sha256    = hashlib.sha256(raw_bytes).hexdigest()
    chunk_size= len(raw_bytes) // 2
    chunks    = {0: raw_bytes[:chunk_size], 1: raw_bytes[chunk_size:]}

    file_id  = "test-uuid-002"
    manifest = {
        "file_id":      file_id,
        "filename":     sample_raw.name,
        "total_chunks": 2,
        "sha256":       sha256,
        "timestamp_utc": "2026-01-01T00:00:00Z",
    }
    mqtt_receiver._transfers[file_id] = {"manifest": manifest, "chunks": chunks}

    class FakeClient:
        def publish(self, *a, **kw): pass
        def unsubscribe(self, *a): pass

    mqtt_receiver._assemble(FakeClient(), file_id)
    out_file = recv_dir / sample_raw.name
    assert out_file.exists()
    assert out_file.read_bytes() == raw_bytes
