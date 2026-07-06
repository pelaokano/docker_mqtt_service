"""
processor.py — Procesa archivos RAW pendientes en la registry.

Loop cada POLL_INTERVAL_S:
  1. Consulta registry.get_pending()
  2. Por cada archivo con status='received':
     a. mark_processing()
     b. agent_runner.run_one()
     c. mark_done() o mark_error()
"""
import logging, os, time
from pathlib import Path
from dotenv import load_dotenv

import registry
import agent_runner

load_dotenv()

RECEIVED_FOLDER = Path(os.getenv("RECEIVED_FOLDER", "/data/output/received"))
RESULTS_FOLDER  = Path(os.getenv("RESULTS_FOLDER",  "/data/output/results"))
POLL_INTERVAL   = float(os.getenv("POLL_INTERVAL_S", 5))
LOG_LEVEL       = os.getenv("LOG_LEVEL", "INFO")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("processor")


def process_pending():
    # leer en cada llamada para que los tests puedan sobreescribir via env
    received_folder = Path(os.getenv("RECEIVED_FOLDER", "/data/output/received"))
    results_folder  = Path(os.getenv("RESULTS_FOLDER",  "/data/output/results"))

    pending = registry.get_pending()
    if not pending:
        return

    log.info("%d file(s) pending", len(pending))
    results_folder.mkdir(parents=True, exist_ok=True)

    for entry in pending:
        filename = entry["filename"]
        raw_path = received_folder / filename

        if not raw_path.exists():
            log.warning("File not found: %s — marking error", filename)
            registry.mark_error(filename, "File not found in received folder")
            continue

        registry.mark_processing(filename)
        try:
            result = agent_runner.run_one(raw_path, results_folder)
            registry.mark_done(filename, result["output_dir"])
        except Exception as exc:
            log.exception("Error processing %s: %s", filename, exc)
            registry.mark_error(filename, str(exc))


def main():
    log.info("Processor started. Polling every %.1fs...", POLL_INTERVAL)
    while True:
        try:
            process_pending()
        except Exception as exc:
            log.exception("Unexpected error in process loop: %s", exc)
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
