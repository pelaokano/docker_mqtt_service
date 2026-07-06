"""
mqtt_receiver.py — Suscriptor MQTT que recibe archivos .raw fragmentados.

Flujo por archivo:
  1. Recibe manifiesto → almacena metadata en memoria
  2. Suscribe dinámicamente a chunks/{file_id}/+
  3. Recibe todos los chunks → reensambla
  4. Valida SHA256
  5. Guarda .raw en RECEIVED_FOLDER/
  6. Registra en registry.db (status='received')
  7. Publica ACK
"""
import hashlib, json, logging, os, time
from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

import registry

load_dotenv()

BROKER_HOST     = os.getenv("MQTT_BROKER_HOST", "mosquitto")
BROKER_PORT     = int(os.getenv("MQTT_BROKER_PORT", 1883))
MQTT_USER       = os.getenv("MQTT_USERNAME", "")
MQTT_PASS       = os.getenv("MQTT_PASSWORD", "")
TOPIC_BASE      = os.getenv("MQTT_TOPIC_BASE", "rl118hvdc/raw")
QOS             = int(os.getenv("MQTT_QOS", 1))
RECEIVED_FOLDER = Path(os.getenv("RECEIVED_FOLDER", "/data/output/received"))
LOG_LEVEL       = os.getenv("LOG_LEVEL", "INFO")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("receiver")

# estado en memoria: { file_id: { manifest, chunks: {idx: bytes} } }
_transfers: dict = {}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def on_connect(client, userdata, flags, rc):
    manifest_topic = f"{TOPIC_BASE}/+/manifest"
    client.subscribe(manifest_topic, qos=QOS)
    log.info("Connected to broker. Subscribed to: %s", manifest_topic)


def on_message(client, userdata, msg):
    topic = msg.topic

    # ── manifiesto ────────────────────────────────────────────────────────────
    if topic.endswith("/manifest"):
        try:
            manifest = json.loads(msg.payload.decode("utf-8"))
        except Exception as e:
            log.error("Bad manifest: %s", e)
            return

        file_id = manifest["file_id"]
        filename = manifest["filename"]
        log.info("Manifest received: %s (file_id=%s, chunks=%d)",
                 filename, file_id, manifest["total_chunks"])

        _transfers[file_id] = {"manifest": manifest, "chunks": {}}
        chunk_topic = f"{TOPIC_BASE}/{file_id}/chunks/+"
        client.subscribe(chunk_topic, qos=QOS)
        return

    # ── chunk ─────────────────────────────────────────────────────────────────
    parts = topic.split("/")
    if len(parts) >= 4 and parts[-2] == "chunks":
        try:
            file_id   = parts[-3]
            chunk_idx = int(parts[-1])
        except (ValueError, IndexError):
            return

        if file_id not in _transfers:
            log.warning("Chunk for unknown file_id=%s ignored", file_id)
            return

        _transfers[file_id]["chunks"][chunk_idx] = msg.payload
        received  = len(_transfers[file_id]["chunks"])
        total     = _transfers[file_id]["manifest"]["total_chunks"]
        log.debug("Chunk %d/%d for file_id=%s", received, total, file_id)

        if received == total:
            _assemble(client, file_id)


def _assemble(client, file_id: str):
    entry    = _transfers.pop(file_id)
    manifest = entry["manifest"]
    chunks   = entry["chunks"]
    filename = manifest["filename"]
    total    = manifest["total_chunks"]

    raw_bytes = b"".join(chunks[i] for i in range(total))
    computed  = _sha256(raw_bytes)

    if computed != manifest["sha256"]:
        log.error("SHA256 mismatch for %s! expected=%s got=%s",
                  filename, manifest["sha256"], computed)
        return

    RECEIVED_FOLDER.mkdir(parents=True, exist_ok=True)
    out_path = RECEIVED_FOLDER / filename
    out_path.write_bytes(raw_bytes)
    log.info("Saved: %s (%d bytes)", out_path, len(raw_bytes))

    registered = registry.register_received(filename)
    if not registered:
        log.warning("Duplicate file ignored: %s", filename)
        out_path.unlink(missing_ok=True)
        return

    ack_topic = f"{TOPIC_BASE}/{file_id}/ack"
    client.publish(ack_topic, "OK", qos=QOS)
    log.info("ACK published for file_id=%s", file_id)

    # desuscribir chunks de este file_id
    client.unsubscribe(f"{TOPIC_BASE}/{file_id}/chunks/+")


def main():
    client = mqtt.Client()
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message

    while True:
        try:
            client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
            break
        except Exception as e:
            log.warning("Broker not ready (%s), retrying in 3s...", e)
            time.sleep(3)

    log.info("Receiver started. Waiting for RAW files...")
    client.loop_forever()


if __name__ == "__main__":
    main()
