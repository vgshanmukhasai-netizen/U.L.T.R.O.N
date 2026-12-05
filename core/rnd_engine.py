"""Engineering calculations, physics/circuit simulations, and arXiv technical search."""

from __future__ import annotations

import logging
import math
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import httpx
import numpy as np

_log = logging.getLogger("ultron.rnd")


def calculate_circuit(formula: str, params: dict[str, Any]) -> dict[str, Any]:
    """Compute electrical/circuit engineering parameters cleanly with SI units."""
    kind = formula.strip().lower().replace(" ", "_")

    if kind in {"ohms_law", "ohm"}:
        v = params.get("voltage")
        i = params.get("current")
        r = params.get("resistance")
        if v is None and i is not None and r is not None:
            v = float(i) * float(r)
        elif i is None and v is not None and r is not None:
            i = float(v) / max(1e-12, float(r))
        elif r is None and v is not None and i is not None:
            r = float(v) / max(1e-12, float(i))
        else:
            raise ValueError("Provide any two of voltage, current, resistance.")
        power = float(v) * float(i)
        return {
            "formula": "ohms_law",
            "voltage_v": round(float(v), 4),
            "current_a": round(float(i), 4),
            "resistance_ohm": round(float(r), 4),
            "power_w": round(power, 4),
            "summary": f"V={float(v):.3g} V, I={float(i):.3g} A, R={float(r):.3g} Ω, P={power:.3g} W",
        }

    if kind in {"rc_filter", "rc_cutoff", "rc"}:
        r = float(params["resistance"])
        c = float(params["capacitance"])
        fc = 1.0 / (2.0 * math.pi * max(1e-12, r * c))
        tau = r * c
        return {
            "formula": "rc_filter",
            "cutoff_hz": round(fc, 4),
            "time_constant_s": round(tau, 6),
            "summary": f"RC cutoff f_c = {fc:.2f} Hz, time constant τ = {tau*1000:.3f} ms",
        }

    if kind in {"rlc_resonance", "rlc"}:
        r = float(params.get("resistance", 10.0))
        l = float(params["inductance"])
        c = float(params["capacitance"])
        f0 = 1.0 / (2.0 * math.pi * math.sqrt(max(1e-18, l * c)))
        q_factor = (1.0 / max(1e-12, r)) * math.sqrt(max(1e-18, l / c))
        return {
            "formula": "rlc_resonance",
            "resonant_hz": round(f0, 4),
            "q_factor": round(q_factor, 4),
            "summary": f"Resonant frequency f0 = {f0:.2f} Hz, Quality factor Q = {q_factor:.2f}",
        }

    if kind in {"voltage_divider", "divider"}:
        vin = float(params["vin"])
        r1 = float(params["r1"])
        r2 = float(params["r2"])
        vout = vin * r2 / max(1e-12, r1 + r2)
        return {
            "formula": "voltage_divider",
            "vout_v": round(vout, 4),
            "summary": f"Voltage Divider Vout = {vout:.3f} V (from Vin={vin} V)",
        }

    if kind in {"led_resistor", "led"}:
        v_supply = float(params["v_supply"])
        v_led = float(params.get("v_led", 2.0))
        i_ma = float(params.get("current_ma", 20.0))
        r_ohm = (v_supply - v_led) / max(1e-6, i_ma / 1000.0)
        p_mw = (v_supply - v_led) * i_ma
        return {
            "formula": "led_resistor",
            "resistor_ohm": round(r_ohm, 2),
            "power_mw": round(p_mw, 2),
            "summary": f"Recommended LED series resistor ≈ {r_ohm:.1f} Ω ({p_mw:.1f} mW dissipation)",
        }

    raise ValueError(f"Unsupported circuit formula '{formula}'.")


def calculate_mechanics(formula: str, params: dict[str, Any]) -> dict[str, Any]:
    """Compute mechanical, thermal, or aerospace engineering parameters."""
    kind = formula.strip().lower().replace(" ", "_")

    if kind in {"cantilever_beam", "beam"}:
        force_n = float(params["force_n"])
        length_m = float(params["length_m"])
        width_m = float(params["width_m"])
        height_m = float(params["height_m"])
        modulus_gpa = float(params.get("modulus_gpa", 69.0))  # Aluminum 6061 default
        e_pa = modulus_gpa * 1e9
        inertia = (width_m * (height_m ** 3)) / 12.0
        deflection_m = (force_n * (length_m ** 3)) / (3.0 * e_pa * max(1e-18, inertia))
        max_stress_mpa = ((force_n * length_m) * (height_m / 2.0) / max(1e-18, inertia)) / 1e6
        return {
            "formula": "cantilever_beam",
            "deflection_mm": round(deflection_m * 1000.0, 4),
            "max_stress_mpa": round(max_stress_mpa, 3),
            "summary": f"Tip deflection = {deflection_m*1000:.3f} mm, Max bending stress = {max_stress_mpa:.2f} MPa",
        }

    if kind in {"torque_power", "motor_power"}:
        torque_nm = float(params["torque_nm"])
        rpm = float(params["rpm"])
        omega = rpm * 2.0 * math.pi / 60.0
        power_w = torque_nm * omega
        return {
            "formula": "torque_power",
            "omega_rad_s": round(omega, 3),
            "power_w": round(power_w, 3),
            "summary": f"Shaft power = {power_w:.2f} W ({power_w/745.7:.3f} hp) at {rpm} RPM",
        }

    if kind in {"heatsink", "thermal"}:
        power_w = float(params["power_w"])
        t_max_c = float(params.get("t_max_c", 85.0))
        t_amb_c = float(params.get("t_ambient_c", 25.0))
        r_th_max = (t_max_c - t_amb_c) / max(1e-6, power_w)
        return {
            "formula": "heatsink",
            "max_thermal_resistance_c_per_w": round(r_th_max, 3),
            "summary": f"Max allowable thermal resistance R_th <= {r_th_max:.3f} °C/W for {power_w} W load",
        }

    if kind in {"orbital_velocity", "orbit"}:
        altitude_km = float(params.get("altitude_km", 400.0))
        mu_earth = 3.986004418e14
        r_m = (6371.0 + altitude_km) * 1000.0
        v_mps = math.sqrt(mu_earth / r_m)
        period_min = (2.0 * math.pi * r_m / v_mps) / 60.0
        return {
            "formula": "orbital_velocity",
            "velocity_km_s": round(v_mps / 1000.0, 3),
            "period_min": round(period_min, 2),
            "summary": f"LEO @ {altitude_km} km: v = {v_mps/1000:.2f} km/s, period = {period_min:.1f} min",
        }

    raise ValueError(f"Unsupported mechanical formula '{formula}'.")


def run_simulation(kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run numerical NumPy simulations returning plottable (x, y) series."""
    cfg = params or {}
    sim = kind.strip().lower().replace(" ", "_")

    if sim in {"damped_oscillator", "oscillator"}:
        omega = float(cfg.get("omega", 8.0))
        zeta = float(cfg.get("zeta", 0.14))
        duration = float(cfg.get("duration_s", 3.0))
        t = np.linspace(0.0, duration, 120)
        wd = omega * math.sqrt(max(0.01, 1.0 - zeta * zeta))
        y = np.exp(-zeta * omega * t) * np.cos(wd * t)
        return {
            "simulation": "damped_oscillator",
            "x_label": "Time (s)",
            "y_label": "Amplitude",
            "points": [{"x": round(float(tx), 4), "y": round(float(ty), 4)} for tx, ty in zip(t, y)],
            "summary": f"Damped harmonic oscillator (ω={omega} rad/s, ζ={zeta}): peak settling within {duration:.1f}s.",
        }

    if sim in {"rlc_step", "rlc"}:
        r = float(cfg.get("resistance", 12.0))
        l = float(cfg.get("inductance", 0.01))
        c = float(cfg.get("capacitance", 1e-4))
        t_end = float(cfg.get("duration_s", 0.05))
        n_steps = 120
        dt = t_end / n_steps
        vc = 0.0
        i_cur = 0.0
        points: list[dict[str, float]] = []
        for idx in range(n_steps):
            t_val = idx * dt
            di = (1.0 - vc - r * i_cur) / max(1e-9, l)
            i_cur += di * dt
            vc += (i_cur / max(1e-12, c)) * dt
            points.append({"x": round(t_val * 1000.0, 3), "y": round(vc, 4)})
        return {
            "simulation": "rlc_step",
            "x_label": "Time (ms)",
            "y_label": "Capacitor Voltage (V / Vin)",
            "points": points,
            "summary": f"RLC step response (R={r} Ω, L={l*1000:.1f} mH, C={c*1e6:.1f} µF): final Vc={points[-1]['y']:.3f} V.",
        }

    if sim in {"thermal_cooling", "thermal"}:
        t0 = float(cfg.get("t_initial_c", 95.0))
        t_amb = float(cfg.get("t_ambient_c", 24.0))
        k = float(cfg.get("cooling_rate", 0.12))
        duration = float(cfg.get("duration_min", 30.0))
        t = np.linspace(0.0, duration, 100)
        temp = t_amb + (t0 - t_amb) * np.exp(-k * t)
        return {
            "simulation": "thermal_cooling",
            "x_label": "Time (min)",
            "y_label": "Temperature (°C)",
            "points": [{"x": round(float(tx), 3), "y": round(float(ty), 2)} for tx, ty in zip(t, temp)],
            "summary": f"Thermal cooling curve from {t0}°C -> {float(temp[-1]):.1f}°C over {duration} min.",
        }

    if sim in {"projectile", "ballistics"}:
        v0 = float(cfg.get("velocity_mps", 45.0))
        angle_deg = float(cfg.get("angle_deg", 45.0))
        g = 9.81
        rad = math.radians(angle_deg)
        vx = v0 * math.cos(rad)
        vy = v0 * math.sin(rad)
        t_flight = max(0.2, 2.0 * vy / g)
        t = np.linspace(0.0, t_flight, 100)
        x = vx * t
        y = np.maximum(0.0, vy * t - 0.5 * g * t * t)
        return {
            "simulation": "projectile",
            "x_label": "Range (m)",
            "y_label": "Altitude (m)",
            "points": [{"x": round(float(px), 2), "y": round(float(py), 2)} for px, py in zip(x, y)],
            "summary": f"Projectile (v0={v0} m/s, θ={angle_deg}°): max range {float(x[-1]):.1f} m, apex {float(np.max(y)):.1f} m.",
        }

    raise ValueError(f"Unsupported simulation '{kind}'.")


def search_arxiv(query: str, max_results: int = 5, timeout: float = 10.0) -> dict[str, Any]:
    """Query arXiv technical database and return structured paper summaries."""
    clean = query.strip()
    if not clean:
        return {"query": "", "papers": []}
    url = f"https://export.arxiv.org/api/query?search_query=all:{quote_plus(clean)}&start=0&max_results={max(1, min(10, int(max_results)))}"
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    papers: list[dict[str, str]] = []
    for entry in root.findall("atom:entry", ns):
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ns) or "").split())
        summary = " ".join((entry.findtext("atom:summary", default="", namespaces=ns) or "").split())[:350]
        link = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        published = (entry.findtext("atom:published", default="", namespaces=ns) or "")[:10]
        papers.append({"title": title, "summary": summary, "url": link, "published": published})
    return {"query": clean, "papers": papers}
