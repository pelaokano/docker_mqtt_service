"""
watcher.py — Monitorea una carpeta y envía cada .raw nuevo por MQTT.

Flujo:
  1. Poll periódico detecta archivos .raw nuevos en WATCH_FOLDER
  2. Los encola en una Queue thread-safe
  3. Worker thread consume la cola:
     a. Llama mqtt_sender.send_raw()
     b. Mueve el archivo a SENT_FOLDER/
"""
import logging, os, queue, shutil, threading, time
from pathlib import Path

from dotenv import load_dotenv

import mqtt_sender

load_dotenv()

WATCH_FOLDER  = Path(os.getenv("WATCH_FOLDER", "/data/input"))
SENT_FOLDER   = Path(os.getenv("SENT_FOLDER",  "/data/input/sent"))
LOG_LEVEL     = os.getenv("LOG_LEVEL", "INFO")
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL_S", 2))

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("watcher")


def worker(file_queue: queue.Queue):
    """Consume la cola: send → move."""
    SENT_FOLDER.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            raw_path = file_queue.get(timeout=5)
        except queue.Empty:
            continue

        if not raw_path.exists():
            log.warning("File no longer exists: %s", raw_path)
            file_queue.task_done()
            continue

        log.info("Sending: %s", raw_path.name)
        try:
            ok = mqtt_sender.send_raw(raw_path)
            dest = SENT_FOLDER / raw_path.name
            shutil.move(str(raw_path), str(dest))
            status = "sent+ACK" if ok else "sent+no-ACK"
            log.info("%s → %s [%s]", raw_path.name, dest, status)
        except Exception as exc:
            log.error("Error sending %s: %s", raw_path.name, exc)

        file_queue.task_done()


def main():
    WATCH_FOLDER.mkdir(parents=True, exist_ok=True)
    log.info("Watching: %s (poll every %.1fs)", WATCH_FOLDER, POLL_INTERVAL)

    file_queue = queue.Queue()
    seen = set()

    t = threading.Thread(target=worker, args=(file_queue,), daemon=True)
    t.start()

    while True:
        for f in sorted(WATCH_FOLDER.glob("*.raw")):
            if f.name not in seen:
                seen.add(f.name)
                log.info("Detected: %s", f.name)
                file_queue.put(f)
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
