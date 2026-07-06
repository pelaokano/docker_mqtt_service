"""
mqtt_sender.py — Fragmenta un archivo .raw y lo publica en MQTT.

Protocolo:
  Topic manifiesto : {TOPIC_BASE}/{file_id}/manifest   (retain=True)
  Topic chunks     : {TOPIC_BASE}/{file_id}/chunks/{n}
  Topic ACK        : {TOPIC_BASE}/{file_id}/ack

Manifiesto JSON:
  { file_id, filename, total_chunks, sha256, timestamp_utc }
"""
import hashlib, json, math, os, time, uuid, logging
from pathlib import Path
import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()

BROKER_HOST    = os.getenv("MQTT_BROKER_HOST", "localhost")
BROKER_PORT    = int(os.getenv("MQTT_BROKER_PORT", 1883))
MQTT_USER      = os.getenv("MQTT_USERNAME", "")
MQTT_PASS      = os.getenv("MQTT_PASSWORD", "")
TOPIC_BASE     = os.getenv("MQTT_TOPIC_BASE", "rl118hvdc/raw")
QOS            = int(os.getenv("MQTT_QOS", 1))
MAX_CHUNK_BYTES= int(os.getenv("MAX_CHUNK_SIZE_KB", 100)) * 1024
ACK_TIMEOUT_S  = 30

log = logging.getLogger(__name__)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def send_raw(raw_path: Path) -> bool:
    """
    Fragmenta y publica raw_path via MQTT.
    Retorna True si recibió ACK, False si timeout.
    """
    raw_bytes = raw_path.read_bytes()
    file_id   = str(uuid.uuid4())
    sha256    = _sha256(raw_bytes)

    # fragmentar
    chunks = [
        raw_bytes[i:i + MAX_CHUNK_BYTES]
        for i in range(0, len(raw_bytes), MAX_CHUNK_BYTES)
    ]
    total_chunks = len(chunks)

    manifest = {
        "file_id":      file_id,
        "filename":     raw_path.name,
        "total_chunks": total_chunks,
        "sha256":       sha256,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

    ack_received = {"value": False}

    def on_connect(client, userdata, flags, rc):
        ack_topic = f"{TOPIC_BASE}/{file_id}/ack"
        client.subscribe(ack_topic, qos=QOS)
        log.debug("Subscribed to ACK topic: %s", ack_topic)

    def on_message(client, userdata, msg):
        ack_received["value"] = True
        log.info("ACK received for file_id=%s", file_id)

    client = mqtt.Client()
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
    client.loop_start()

    # publicar manifiesto
    client.publish(
        f"{TOPIC_BASE}/{file_id}/manifest",
        json.dumps(manifest),
        qos=QOS,
        retain=True,
    )
    log.info("Published manifest: %s (%d chunks, %d bytes)",
             raw_path.name, total_chunks, len(raw_bytes))

    # esperar a que el receiver se suscriba al topic de chunks
    time.sleep(0.5)

    # publicar chunks
    for idx, chunk in enumerate(chunks):
        client.publish(
            f"{TOPIC_BASE}/{file_id}/chunks/{idx}",
            chunk,
            qos=QOS,
        )
        log.debug("Chunk %d/%d published", idx + 1, total_chunks)

    # esperar ACK
    deadline = time.time() + ACK_TIMEOUT_S
    while not ack_received["value"] and time.time() < deadline:
        time.sleep(0.2)

    client.loop_stop()
    client.disconnect()

    if not ack_received["value"]:
        log.warning("ACK timeout for %s (file_id=%s)", raw_path.name, file_id)

    return ack_received["value"]
