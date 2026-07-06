"""
estadisticas_resultados.py — Resume estadísticas de resultados del agente SAC.

Uso:
    python estadisticas_resultados.py <carpeta_results>
    python estadisticas_resultados.py C:/RL_data/output/results
"""
import json, sys
from pathlib import Path
from collections import Counter

def cargar_jsons(results_folder: Path) -> list[dict]:
    datos = []
    for json_file in sorted(results_folder.rglob("*_actions.json")):
        try:
            datos.append(json.loads(json_file.read_text(encoding="utf-8")))
        except Exception as e:
            print(f"  [WARN] No se pudo leer {json_file.name}: {e}")
    return datos

def media(valores):
    v = [x for x in valores if x is not None]
    return sum(v) / len(v) if v else float("nan")

def pct(n, total):
    return f"{n}/{total} ({100*n/total:.1f}%)" if total else "0/0"

def imprimir_separador(titulo=""):
    ancho = 60
    if titulo:
        print(f"\n{'─'*4} {titulo} {'─'*(ancho - len(titulo) - 6)}")
    else:
        print("─" * ancho)

def main(results_folder: Path):
    datos = cargar_jsons(results_folder)
    n = len(datos)
    if n == 0:
        print("No se encontraron archivos *_actions.json en:", results_folder)
        return

    exitosos   = [d for d in datos if d.get("success")]
    fallidos   = [d for d in datos if not d.get("success")]

    imprimir_separador("RESUMEN GENERAL")
    print(f"  Escenarios procesados : {n}")
    print(f"  Éxito                 : {pct(len(exitosos), n)}")
    print(f"  Fallo                 : {pct(len(fallidos), n)}")

    imprimir_separador("SOBRECARGA")
    print(f"  Carga máx. inicial promedio : {media([d.get('initial_max_loading_pct') for d in datos]):.2f} %")
    print(f"  Carga máx. final  promedio  : {media([d.get('final_max_loading_pct')   for d in datos]):.2f} %")
    print(f"  Sobrecargas iniciales prom. : {media([d.get('initial_n_overloads')     for d in datos]):.2f}")
    print(f"  Sobrecargas finales   prom. : {media([d.get('final_n_overloads')       for d in datos]):.2f}")

    imprimir_separador("PASOS DEL AGENTE")
    steps_vals = [d.get("n_steps") for d in datos if d.get("n_steps") is not None]
    dist = Counter(steps_vals)
    print(f"  Pasos promedio : {media(steps_vals):.2f}")
    print(f"  Distribución   : { {k: dist[k] for k in sorted(dist)} }")

    imprimir_separador("ACCIONES")
    print(f"  MW movidos promedio         : {media([d.get('total_mw_moved') for d in datos]):.2f}")
    print(f"  Recompensa total promedio   : {media([d.get('total_reward')   for d in datos]):.4f}")

    imprimir_separador("HVDC")
    print(f"  P inicial promedio (pu) : {media([d.get('hvdc_p_initial_pu') for d in datos]):.4f}")
    print(f"  P final   promedio (pu) : {media([d.get('hvdc_p_final_pu')   for d in datos]):.4f}")
    print(f"  Delta     promedio (pu) : {media([d.get('hvdc_p_delta_pu')   for d in datos]):.4f}")

    imprimir_separador("DESCONEXIONES")
    n_disc = [d.get("outage_summary", {}).get("n_agent_disconnections", 0) for d in datos]
    print(f"  Desconexiones por episodio (prom.) : {media(n_disc):.2f}")
    print(f"  Distribución : { {k: v for k, v in sorted(Counter(n_disc).items())} }")

    imprimir_separador("VERIFICACIÓN FLUJO FINAL")
    convergidos = [d for d in datos if d.get("final_flow_verification", {}).get("converged")]
    print(f"  Convergidos  : {pct(len(convergidos), n)}")
    max_load_final = [d.get("final_flow_verification", {}).get("max_loading_pct")
                      for d in datos if d.get("final_flow_verification")]
    print(f"  Carga máx. verificada prom. : {media(max_load_final):.2f} %")

    imprimir_separador()
    print(f"  Escenarios fallidos ({len(fallidos)}):")
    for d in fallidos:
        print(f"    - {d.get('scenario_id')}  "
              f"steps={d.get('n_steps')}  "
              f"final_load={d.get('final_max_loading_pct')}%  "
              f"overloads={d.get('final_n_overloads')}")
    if not fallidos:
        print("    (ninguno)")

if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/RL_data/output/results")
    if not folder.exists():
        print(f"Carpeta no encontrada: {folder}")
        sys.exit(1)
    print(f"\nAnalizando: {folder}")
    main(folder)
