"""
base_hvdc1/test_hvdc1.py

Suite de tests para el modelo IEEE 118 + HVDC_C único (bus 89 -> bus 12, 150 MW).
Organizada en 4 fases según el plan acordado.

Importa módulos desde ../modelo/ — no duplica código.
"""
import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "modelo"))

from raw_parser_v5    import RawParserV5
from island_filter_v2 import FiltroIslaPrincipalV2
from df_to_arr        import dataframes_to_arrays
from ac_power_flow_v6 import ACPowerFlowV6

RAW_HVDC1 = str(Path(__file__).parent / "ieee118_hvdc1.raw")
RAW_BASE  = str(Path(__file__).parent.parent / "cpf_ac_app_fase6_2" / "ieee118_corrected.raw")


# ────────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────────

def _pipeline(raw_path):
    """Parser → island_filter → df_to_arr con validación."""
    p = RawParserV5()
    p.leer_archivo(raw_path)
    data = p.obtener_dataframes()
    flt  = FiltroIslaPrincipalV2(data)
    data = flt.obtener_datos()
    arr  = dataframes_to_arrays(data, validate=True)
    return data, arr


def _solve(raw_path, vsc_p_dc_override=None):
    """Pipeline completo + NR.
    vsc_p_dc_override: list o array en pu; se aplica ANTES de instanciar el solver."""
    data, arr = _pipeline(raw_path)
    if vsc_p_dc_override is not None:
        arr['vsc_p_dc_set'] = np.array(vsc_p_dc_override, dtype=np.float64)
    pf = ACPowerFlowV6(arr)
    ok = pf.resolver(tol=1e-6, max_iter=50, verbose=False)
    return pf, data, arr, ok


def _line_loading(pf, from_bus, to_bus):
    """Cargabilidad (%) de una rama entre dos buses."""
    fl = pf.P_flows
    mask = (((fl['from_bus'] == from_bus) & (fl['to_bus'] == to_bus)) |
            ((fl['from_bus'] == to_bus)   & (fl['to_bus'] == from_bus)))
    rows = fl.loc[mask]
    assert len(rows) > 0, f"Rama {from_bus}-{to_bus} no encontrada en P_flows"
    return float(rows['loading_pct'].iloc[0])


# ============================================================================
# FASE 1 — Convergencia del caso base
# ============================================================================

def test_T1_1_pipeline_converges():
    """Pipeline completo converge con mismatch < 1e-6."""
    pf, _, _, ok = _solve(RAW_HVDC1)
    assert ok,                          "resolver() retornó False"
    assert pf.converged,                "pf.converged es False"
    assert pf.mismatch_final < 1e-6,    f"mismatch={pf.mismatch_final:.2e}"


def test_T1_2_vsc_parsed_correctly():
    """Parser detecta 1 enlace VSC con vsc_p_dc_set=1.5 pu y buses 89/12."""
    data, arr = _pipeline(RAW_HVDC1)

    df_vsc = data['hvdc_vsc']
    assert df_vsc is not None,   "data['hvdc_vsc'] es None"
    assert len(df_vsc) == 1,     f"Se esperaba 1 enlace VSC, hay {len(df_vsc)}"

    assert np.isclose(arr['vsc_p_dc_set'][0], 1.5, atol=1e-6), \
        f"vsc_p_dc_set={arr['vsc_p_dc_set'][0]:.6f}, se esperaba 1.5 pu"

    # bus_num accesible vía el solver (se establece en el constructor)
    pf = ACPowerFlowV6(arr)
    bus_i = int(pf.bus_num[arr['vsc_bus_i_idx'][0]])
    bus_j = int(pf.bus_num[arr['vsc_bus_j_idx'][0]])
    assert bus_i == 89, f"vsc_bus_i_idx → bus {bus_i}, se esperaba 89"
    assert bus_j == 12, f"vsc_bus_j_idx → bus {bus_j}, se esperaba 12"


def test_T1_3_no_oltc_no_svs():
    """Sin shunts conmutados (SVS) en el caso base."""
    data, arr = _pipeline(RAW_HVDC1)

    ssh = data.get('shunts_switched')
    ssh_empty = ssh is None or (hasattr(ssh, '__len__') and len(ssh) == 0)
    assert ssh_empty, f"Se encontraron {len(ssh)} SVS, se esperaban 0"

    n_ssh = len(arr.get('ssh_status', []))
    assert n_ssh == 0, f"arr contiene {n_ssh} shunts conmutados"


def test_T1_4_global_power_balance():
    """Mismatch residual del NR < 1e-6 (P y Q balanceados)."""
    pf, _, _, ok = _solve(RAW_HVDC1)
    assert ok
    _, mis = pf._mismatch(pf.theta, pf.Vmag)
    assert mis < 1e-6, f"mismatch residual={mis:.2e}"


def test_T1_5_voltage_profile_bounds():
    """Todas las tensiones dentro del rango físico [0.90, 1.10] pu."""
    pf, _, _, ok = _solve(RAW_HVDC1)
    assert ok
    v_min = float(np.min(pf.Vmag))
    v_max = float(np.max(pf.Vmag))
    assert v_min >= 0.90, f"V_min={v_min:.4f} pu < 0.90"
    assert v_max <= 1.10, f"V_max={v_max:.4f} pu > 1.10"


def test_T1_6_hvdc_flow_direction():
    """Bus 89 drena potencia (ΔP_sch < −1.0 pu) y bus 12 recibe
    (ΔP_sch > +1.0 pu) al activar HVDC vs P_set=0."""
    pf_on,  _, arr_on,  ok_on  = _solve(RAW_HVDC1)                         # P_set=1.5 pu
    pf_off, _, _,       ok_off = _solve(RAW_HVDC1, vsc_p_dc_override=[0.0]) # P_set=0

    assert ok_on  and pf_on.converged,  "Caso HVDC on no convergió"
    assert ok_off and pf_off.converged, "Caso HVDC off no convergió"

    idx_89 = int(np.where(pf_on.bus_num == 89)[0][0])
    idx_12 = int(np.where(pf_on.bus_num == 12)[0][0])

    delta_89 = float(pf_on.P_sch[idx_89] - pf_off.P_sch[idx_89])
    delta_12 = float(pf_on.P_sch[idx_12] - pf_off.P_sch[idx_12])

    assert delta_89 < -1.0, \
        f"Bus 89: ΔP_sch={delta_89:.4f} pu — se esperaba < −1.0 (HVDC drena)"
    assert delta_12 > +1.0, \
        f"Bus 12: ΔP_sch={delta_12:.4f} pu — se esperaba > +1.0 (HVDC inyecta)"


# ============================================================================
# FASE 2 — Medida remedial: cambio de setpoint HVDC
# ============================================================================

def test_T2_1_hvdc_setpoint_sweep():
    """Setpoints [0.0, 0.5, 1.0, 1.5, 2.0] pu — todos deben converger."""
    for p_set in [0.0, 0.5, 1.0, 1.5, 2.0]:
        pf, _, _, ok = _solve(RAW_HVDC1, vsc_p_dc_override=[p_set])
        assert ok and pf.converged, \
            f"No convergió con P_set={p_set} pu (mismatch={pf.mismatch_final:.2e})"
        assert pf.mismatch_final < 1e-6, \
            f"P_set={p_set}: mismatch={pf.mismatch_final:.2e}"


def test_T2_2_hvdc_zero_equals_no_hvdc():
    """P_set=0 produce flujos AC ≈ ieee118_corrected.raw (sin HVDC), atol=1e-3 pu."""
    pf_zero, _, _, ok_zero = _solve(RAW_HVDC1, vsc_p_dc_override=[0.0])
    pf_base, _, _, ok_base = _solve(RAW_BASE)

    assert ok_zero and ok_base

    # Comparar perfiles de tensión
    assert np.allclose(pf_zero.Vmag,  pf_base.Vmag,  atol=1e-3), \
        f"Vmag max diff={np.max(np.abs(pf_zero.Vmag - pf_base.Vmag)):.4e}"
    assert np.allclose(pf_zero.theta, pf_base.theta, atol=1e-3), \
        f"theta max diff={np.max(np.abs(pf_zero.theta - pf_base.theta)):.4e}"


def test_T2_3_hvdc_reduces_loading_line_89_90():
    """P_set=1.5 reduce la cargabilidad de la línea 89-90 respecto a P_set=0."""
    pf_on,  _, _, ok_on  = _solve(RAW_HVDC1)
    pf_off, _, _, ok_off = _solve(RAW_HVDC1, vsc_p_dc_override=[0.0])

    assert ok_on and ok_off

    ld_on  = _line_loading(pf_on,  89, 90)
    ld_off = _line_loading(pf_off, 89, 90)

    assert ld_on < ld_off, \
        f"Línea 89-90: con HVDC={ld_on:.1f}% >= sin HVDC={ld_off:.1f}%"


def test_T2_4_hvdc_near_capacity():
    """P_set=2.9 pu (97% de S_n=3.0) converge con saturación Q del convertidor."""
    pf, _, _, ok = _solve(RAW_HVDC1, vsc_p_dc_override=[2.9])
    assert ok and pf.converged, \
        f"No convergió con P_set=2.9 pu (97% S_n), mismatch={pf.mismatch_final:.2e}"
    assert pf.mismatch_final < 1e-6


# ============================================================================
# FASE 3 — Medidas remediales: generadores y líneas
# ============================================================================

def test_T3_1_disconnect_generator_bus89():
    """Desconectar el generador de bus 89 (607 MW): sistema converge
    y P_slack aumenta más de 500 MW respecto al caso base."""
    # Caso base (con HVDC activo)
    pf_base, _, _, ok_base = _solve(RAW_HVDC1)
    assert ok_base
    p_slack_base = float(pf_base.S_gen_slack.real)

    # Desconectar gen bus 89: status=0 en dataframe de generadores
    data, arr = _pipeline(RAW_HVDC1)
    df_gen = data['generadores'].copy()
    mask = df_gen['bus_numero'] == 89
    assert mask.any(), "No se encontró generador en bus 89"
    df_gen.loc[mask, 'status'] = 0
    data['generadores'] = df_gen
    arr2 = dataframes_to_arrays(data, validate=True)
    pf2  = ACPowerFlowV6(arr2)
    ok2  = pf2.resolver(tol=1e-6, max_iter=50, verbose=False)

    assert ok2 and pf2.converged, "Sistema no convergió tras desconectar gen bus 89"
    p_slack_new = float(pf2.S_gen_slack.real)
    delta_mw    = (p_slack_new - p_slack_base) * pf2.base_mva

    assert delta_mw > 500.0, \
        f"P_slack aumentó solo {delta_mw:.1f} MW (se esperaba > 500 MW)"


def test_T3_2_redispatch_multiple_generators():
    """Redespacho: +10% gen bus 10, −10% gen bus 25, −10% gen bus 31.
    El sistema converge y el balance de potencia se mantiene."""
    data, arr = _pipeline(RAW_HVDC1)
    df_gen = data['generadores'].copy()

    for bus, delta_frac in [(10, +0.10), (25, -0.10), (31, -0.10)]:
        mask = df_gen['bus_numero'] == bus
        assert mask.any(), f"No se encontró generador en bus {bus}"
        df_gen.loc[mask, 'P_pu'] = df_gen.loc[mask, 'P_pu'] * (1.0 + delta_frac)

    data['generadores'] = df_gen
    arr2 = dataframes_to_arrays(data, validate=True)
    pf   = ACPowerFlowV6(arr2)
    ok   = pf.resolver(tol=1e-6, max_iter=50, verbose=False)

    assert ok and pf.converged, "Sistema no convergió tras redespacho múltiple"
    assert pf.mismatch_final < 1e-6, f"mismatch={pf.mismatch_final:.2e}"


def test_T3_3_disconnect_line_89_90():
    """Abrir línea 89-90 (N-1 en zona HVDC): sistema converge
    y la línea 89-92 aumenta su cargabilidad."""
    data, arr = _pipeline(RAW_HVDC1)
    df_lin = data['lineas'].copy()
    mask = (((df_lin['from_bus_numero'] == 89) & (df_lin['to_bus_numero'] == 90)) |
            ((df_lin['from_bus_numero'] == 90) & (df_lin['to_bus_numero'] == 89)))
    assert mask.any(), "Línea 89-90 no encontrada"
    df_lin.loc[mask, 'status'] = 0
    data['lineas'] = df_lin

    arr2 = dataframes_to_arrays(data, validate=True)
    pf_n1  = ACPowerFlowV6(arr2)
    ok_n1  = pf_n1.resolver(tol=1e-6, max_iter=50, verbose=False)

    assert ok_n1 and pf_n1.converged, "Sistema no convergió bajo N-1 línea 89-90"
    assert pf_n1.mismatch_final < 1e-6

    # La línea paralela 89-92 debe asumir más carga
    pf_base, _, _, _ = _solve(RAW_HVDC1)
    ld_base = _line_loading(pf_base, 89, 92)
    ld_n1   = _line_loading(pf_n1,  89, 92)
    assert ld_n1 > ld_base, \
        f"Línea 89-92: N-1={ld_n1:.1f}% <= base={ld_base:.1f}%"


def test_T3_4_combined_hvdc_plus_redispatch():
    """HVDC P_set=2.0 pu + redespacho gen bus 89 −100 MW simultáneos: converge."""
    data, arr = _pipeline(RAW_HVDC1)

    # Aumentar HVDC a 2.0 pu
    arr['vsc_p_dc_set'] = np.array([2.0], dtype=np.float64)

    # Redespachar gen bus 89: −100 MW
    df_gen = data['generadores'].copy()
    mask   = df_gen['bus_numero'] == 89
    assert mask.any()
    df_gen.loc[mask, 'P_pu'] -= (100.0 / 100.0)   # base_mva=100
    data['generadores'] = df_gen

    # Reconstruir arr con el generador modificado + el vsc_p_dc_set ya sobreescrito
    arr2 = dataframes_to_arrays(data, validate=True)
    arr2['vsc_p_dc_set'] = np.array([2.0], dtype=np.float64)

    pf = ACPowerFlowV6(arr2)
    ok = pf.resolver(tol=1e-6, max_iter=50, verbose=False)

    assert ok and pf.converged, \
        f"Combinación HVDC 2.0 pu + redespacho no convergió (mismatch={pf.mismatch_final:.2e})"
    assert pf.mismatch_final < 1e-6


# ============================================================================
# FASE 4 — Robustez y errores esperados
# ============================================================================

def test_T4_1_hvdc_above_capacity_raises():
    """P_set=3.5 pu > S_n=3.0 pu debe ser rechazado por validate_arr con ValueError."""
    from df_to_arr import validate_arr

    data, arr = _pipeline(RAW_HVDC1)   # validación OK con 1.5 pu
    arr_bad = {k: v.copy() if hasattr(v, 'copy') else v for k, v in arr.items()}
    arr_bad['vsc_p_dc_set'] = np.array([3.5], dtype=np.float64)

    with pytest.raises(ValueError, match="VSC"):
        validate_arr(arr_bad)


def test_T4_2_hvdc_negative_setpoint_no_crash():
    """P_set=−0.5 pu (flujo invertido): el sistema no debe lanzar una
    excepción no controlada. Puede converger (flujo invertido) o no,
    pero debe terminar limpiamente."""
    data, arr = _pipeline(RAW_HVDC1)
    arr['vsc_p_dc_set'] = np.array([-0.5], dtype=np.float64)
    pf = ACPowerFlowV6(arr)
    try:
        ok = pf.resolver(tol=1e-6, max_iter=50, verbose=False)
        # Si llega aquí: terminó limpiamente (puede o no haber convergido)
        assert isinstance(ok, bool), "resolver() no retornó bool"
    except (ValueError, RuntimeError, OverflowError) as e:
        # Excepción controlada aceptable
        pass
    except Exception as e:
        pytest.fail(f"Excepción no controlada con P_set negativo: {type(e).__name__}: {e}")


def test_T4_3_disconnect_all_gens_diverges():
    """Desconectar todos los generadores no-slack: el solver debe detectar
    divergencia (converged=False) sin lanzar excepción no controlada."""
    data, arr = _pipeline(RAW_HVDC1)
    df_gen = data['generadores'].copy()

    # Identificar bus slack (tipo=3) para NO desconectarlo
    df_bus  = data['buses']
    slack_buses = set(df_bus.loc[df_bus['tipo'] == 3, 'numero'].tolist())

    mask_non_slack = ~df_gen['bus_numero'].isin(slack_buses)
    df_gen.loc[mask_non_slack, 'status'] = 0
    data['generadores'] = df_gen

    arr2 = dataframes_to_arrays(data, validate=True)
    pf   = ACPowerFlowV6(arr2)

    try:
        ok = pf.resolver(tol=1e-6, max_iter=50, verbose=False)
        assert not pf.converged, \
            "El solver convergió sin generadores — resultado físicamente inválido"
    except (ValueError, RuntimeError, OverflowError):
        pass  # Excepción controlada aceptable
    except Exception as e:
        pytest.fail(f"Excepción no controlada: {type(e).__name__}: {e}")


def test_T4_4_island_detection():
    """Crear isla de 2 buses (25+26) abriendo sus 3 conexiones externas:
    líneas 23-25, 25-27, 26-30. El trafo 26-25 permanece activo, formando
    el par aislado. FiltroIslaPrincipalV2 debe detectarlo y filtrar ambos
    buses antes de pasar al solver."""
    p = RawParserV5()
    p.leer_archivo(RAW_HVDC1)
    data_raw = p.obtener_dataframes()

    # Cortar las 3 conexiones externas del par 25+26
    df_lin = data_raw['lineas'].copy()
    for fb, tb in [(23, 25), (25, 27), (26, 30)]:
        mask = (((df_lin['from_bus_numero'] == fb) & (df_lin['to_bus_numero'] == tb)) |
                ((df_lin['from_bus_numero'] == tb) & (df_lin['to_bus_numero'] == fb)))
        df_lin.loc[mask, 'status'] = 0
    data_raw['lineas'] = df_lin

    flt           = FiltroIslaPrincipalV2(data_raw)
    data_filtered = flt.obtener_datos()
    buses_restantes = set(data_filtered['buses']['numero'].tolist())

    # Ambos buses aislados deben haberse eliminado
    assert 25 not in buses_restantes, "Bus 25 no fue filtrado"
    assert 26 not in buses_restantes, "Bus 26 no fue filtrado"

    # La isla secundaria detectada debe ser exactamente [25, 26]
    islas = flt.estadisticas.get('islas_secundarias', [])
    assert any(set(isla) == {25, 26} for isla in islas), \
        f"Isla [25,26] no detectada. Islas secundarias: {islas}"

    # El sistema reducido (116 buses) debe seguir convergiendo
    assert flt.estadisticas['isla_principal_size'] == 116
    arr = dataframes_to_arrays(data_filtered, validate=True)
    pf  = ACPowerFlowV6(arr)
    ok  = pf.resolver(tol=1e-6, max_iter=50, verbose=False)
    assert ok and pf.converged, "Sistema reducido de 116 buses no convergió"
