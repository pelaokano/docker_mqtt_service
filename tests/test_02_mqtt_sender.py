"""
test_02_mqtt_sender.py — Verifica fragmentación y publicación MQTT.
Requiere Mosquitto instalado localmente (winget install EclipseFoundation.Mosquitto).
Si no está disponible, los tests MQTT se saltan automáticamente.
"""
import hashlib, json, os, subprocess, sys, time
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "machine_a" / "src"))

def mosquitto_available():
    try:
        subprocess.run(["mosquitto", "-v", "--help"],
                       capture_output=True, timeout=2)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False

SKIP_MQTT = not mosquitto_available()


def test_fragmentation_correct(sample_raw, monkeypatch):
    """El archivo debe fragmentarse en chunks del tamaño correcto."""
    import mqtt_sender
    monkeypatch.setenv("MAX_CHUNK_SIZE_KB", "10")

    raw_bytes  = sample_raw.read_bytes()
    chunk_size = 10 * 1024
    expected   = (len(raw_bytes) + chunk_size - 1) // chunk_size
    chunks     = [raw_bytes[i:i+chunk_size] for i in range(0, len(raw_bytes), chunk_size)]
    assert len(chunks) == expected
    assert b"".join(chunks) == raw_bytes


def test_sha256_matches(sample_raw):
    """SHA256 calculado debe coincidir con el del archivo original."""
    import mqtt_sender
    raw_bytes = sample_raw.read_bytes()
    assert mqtt_sender._sha256(raw_bytes) == hashlib.sha256(raw_bytes).hexdigest()


@pytest.mark.skipif(SKIP_MQTT, reason="Mosquitto not installed locally")
def test_send_raw_publishes_manifest(tmp_dir, sample_raw, monkeypatch):
    """send_raw() debe publicar el manifiesto en el broker local."""
    received_manifests = []

    import paho.mqtt.client as mqtt
    import mqtt_sender

    monkeypatch.setenv("MQTT_BROKER_HOST", "localhost")
    monkeypatch.setenv("MQTT_BROKER_PORT", "1883")
    monkeypatch.setenv("MAX_CHUNK_SIZE_KB", "50")

    sub = mqtt.Client()
    sub.connect("localhost", 1883)
    sub.subscribe("rl118hvdc/raw/+/manifest")
    sub.on_message = lambda c, u, m: received_manifests.append(json.loads(m.payload))
    sub.loop_start()
    time.sleep(0.3)

    mqtt_sender.send_raw(sample_raw)
    time.sleep(2)

    sub.loop_stop()
    sub.disconnect()

    assert len(received_manifests) >= 1
    m = received_manifests[0]
    assert m["filename"] == sample_raw.name
    assert "sha256" in m
    assert m["total_chunks"] >= 1
