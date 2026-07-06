"""
test_01_watcher.py — Verifica que el watcher detecta archivos .raw nuevos y los encola.
No requiere Docker ni MQTT.
"""
import queue, shutil, time
import pytest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "machine_a" / "src"))


def test_watcher_detects_new_file(tmp_dir, sample_raw):
    """Copiando un .raw al watch_folder debe aparecer en la cola."""
    from watchdog.observers import Observer
    from watcher import RawFileHandler

    watch_folder = tmp_dir / "input"
    watch_folder.mkdir()

    file_queue = queue.Queue()
    handler = RawFileHandler(file_queue)

    # patch WATCH_FOLDER
    import watcher as w_module
    original = w_module.WATCH_FOLDER
    w_module.WATCH_FOLDER = watch_folder

    observer = Observer()
    observer.schedule(handler, str(watch_folder), recursive=False)
    observer.start()

    # depositar RAW
    shutil.copy(sample_raw, watch_folder / sample_raw.name)
    time.sleep(2)

    observer.stop()
    observer.join()
    w_module.WATCH_FOLDER = original

    assert not file_queue.empty(), "Queue should have 1 item"
    item = file_queue.get_nowait()
    assert item.suffix == ".raw"


def test_watcher_ignores_non_raw(tmp_dir):
    """Archivos que no son .raw no deben encolarse."""
    import watcher as w_module
    from watcher import RawFileHandler

    watch_folder = tmp_dir / "input"
    watch_folder.mkdir()
    w_module.WATCH_FOLDER = watch_folder

    file_queue = queue.Queue()
    handler = RawFileHandler(file_queue)

    (watch_folder / "datos.csv").write_text("a,b,c")
    # simular evento manualmente
    from watchdog.events import FileCreatedEvent
    handler.on_created(FileCreatedEvent(str(watch_folder / "datos.csv")))

    assert file_queue.empty(), "Non-.raw files should not be enqueued"


def test_multiple_files_queued(tmp_dir, sample_raw):
    """Varios .raw depositados deben estar todos en la cola."""
    import watcher as w_module
    from watcher import RawFileHandler

    watch_folder = tmp_dir / "input"
    watch_folder.mkdir()
    w_module.WATCH_FOLDER = watch_folder

    file_queue = queue.Queue()
    handler = RawFileHandler(file_queue)

    from watchdog.observers import Observer
    observer = Observer()
    observer.schedule(handler, str(watch_folder), recursive=False)
    observer.start()

    for i in range(3):
        dst = watch_folder / f"scenario_{i:03d}.raw"
        shutil.copy(sample_raw, dst)
    time.sleep(2)

    observer.stop()
    observer.join()

    assert file_queue.qsize() == 3, f"Expected 3 items, got {file_queue.qsize()}"
