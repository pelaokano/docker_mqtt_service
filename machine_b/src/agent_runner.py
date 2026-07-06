"""
agent_runner.py — Wrapper singleton para el agente SAC.

Carga env y agente UNA sola vez al primer uso (costoso).
run_one() procesa un único archivo .raw y retorna las rutas de salida.
"""
import logging, os, sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# paths desde env
CHECKPOINT_PATH = Path(os.getenv("CHECKPOINT_PATH",
    "/app/bundle_hvdc1_v1/checkpoints/v1_seed42_1M/best_model.pt"))
BASE_RAW_PATH   = Path(os.getenv("BASE_RAW_PATH",
    "/app/base_hvdc1/ieee118_hvdc1.raw"))
H5_FOLDER       = Path(os.getenv("H5_FOLDER",
    "/app/cpf_hvdc1_gen/escenarios_test"))
MAX_STEPS       = int(os.getenv("MAX_STEPS", 10))
DEVICE          = os.getenv("DEVICE", "cpu")

# añadir paths del proyecto al sys.path
# NOTA: no añadir /app/pipeline_hvdc1 — causaría que pipeline_hvdc1.py
# (el script orquestador) sombree el paquete pipeline_hvdc1/
for p in ["/app", "/app/modelo", "/app/bundle_hvdc1_v1"]:
    if p not in sys.path:
        sys.path.insert(0, p)

from pipeline_hvdc1.raw_to_obs        import raw_to_arr
from pipeline_hvdc1.run_agent         import build_agent, run_episode
from pipeline_hvdc1.agent_to_raw_json import save_result
from bundle_hvdc1_v1.env.power_grid_env_hvdc1 import PowerGridEnvHVDC1

log = logging.getLogger(__name__)

# singleton
_env   = None
_agent = None


def _get_env_and_agent():
    global _env, _agent
    if _env is None:
        log.info("Initializing PowerGridEnvHVDC1...")
        _env = PowerGridEnvHVDC1(
            raw_path  = str(BASE_RAW_PATH),
            h5_path   = str(H5_FOLDER),
            max_steps = MAX_STEPS,
            split     = "test",
        )
        log.info("Loading SAC agent from %s", CHECKPOINT_PATH.name)
        _agent = build_agent(_env, CHECKPOINT_PATH, device=DEVICE)
        log.info("Agent ready.")
    return _env, _agent


def run_one(raw_path: Path, results_folder: Path) -> dict:
    """
    Procesa un .raw con el agente SAC.
    Retorna dict con rutas de salida.
    """
    env, agent = _get_env_and_agent()

    scenario_id = raw_path.stem
    out_dir     = results_folder / scenario_id
    out_dir.mkdir(parents=True, exist_ok=True)

    log.info("Processing: %s", raw_path.name)
    result = run_episode(raw_path, env, agent, max_steps=MAX_STEPS)

    saved = save_result(
        result        = result,
        env           = env,
        base_raw_path = BASE_RAW_PATH,
        out_folder    = out_dir,
        scenario_id   = scenario_id,
    )

    log.info("Done: %s | success=%s | steps=%d",
             raw_path.name, result["success"], result["n_steps"])

    return {
        "scenario_id":  scenario_id,
        "success":      result["success"],
        "n_steps":      result["n_steps"],
        "output_dir":   str(out_dir),
        "final_raw":    saved.get("raw_path", ""),
        "actions_json": saved.get("json_path", ""),
    }
