"""On-demand model views for a single archived point. No acquisition or archive writes."""

import numpy as np

from . import leeq_station as station
from .common import APIError


def local_components(rho):
    """Unnormalised Pauli expectations and the |0>,|1> weight for each local system."""
    if len(rho) == 9:
        joint = rho.reshape(3, 3, 3, 3)
        states = (joint.trace(axis1=1, axis2=3), joint.trace(axis1=0, axis2=2))
    else:
        states = (rho,)
    return [
        [
            float(2 * r[0, 1].real),
            float(-2 * r[0, 1].imag),
            float((r[0, 0] - r[1, 1]).real),
            float((r[0, 0] + r[1, 1]).real),
        ]
        for r in states
    ]


def model_track(runs, run_id, index):
    run = runs.get(run_id)
    p = runs.point(run_id, index)["point"]
    recipe = run["recipe"]
    targets = [run["qubit"]] + ([recipe["partner"]] if recipe.get("partner") else [])
    result = {"id": run_id, "index": index, "targets": targets}
    if run.get("kind") == "program":
        return {**result, "kind": "program", "frames": []}
    if "incident" in p:
        return {**result, "kind": "ground", "frames": [[0, [[0, 0, 1, 1]]]]}
    frozen = np.asarray(p["rho"]["real"]) + 1j * np.asarray(p["rho"]["imag"])
    snapshot = {
        **result,
        "kind": "snapshot",
        "frames": [[p["readStartNs"], local_components(frozen)]],
    }
    frames = [[0, [[0, 0, 1, 1] for _ in targets]]]

    def observe(time_ns, rho):
        frames.append([time_ns, local_components(rho)])

    try:
        engine = station.runtime()[2]
    except APIError:
        return snapshot
    if run["engine"] != engine:
        return snapshot
    if run["experiment"] in ("rabi", "resonator"):
        device, source, calibration, _ = station.qubit_model(recipe)
        evidence = (
            None if "scan" in recipe else station.sweep_axis(recipe, device, source)[2]
        )
        if (
            station.model_identity(recipe, device, calibration, engine, evidence)
            != run["modelId"]
        ):
            return snapshot
        samples = np.asarray(p["xy"]["i"]) + 1j * np.asarray(p["xy"]["q"])
        dt = p["dtNs"]
        start = p.get("xyStartNs", 0)
        device.reset_state()
        for k, sample in enumerate(samples, 1):
            device.apply_drive(
                p["driveMHz"], np.array([sample * calibration[0]]), 1000 / dt
            )
            observe(start + k * dt, device._density_matrix)
        # The original detuned station sequence also evolves in its 24 ns guard.
        if recipe["controls"]["driveDetuningMHz"]:
            guard_start = start + len(samples) * dt
            for k in range(1, int((p["readStartNs"] - guard_start) / dt) + 1):
                device.apply_drive(p["driveMHz"], np.zeros(1), 1000 / dt)
                observe(guard_start + k * dt, device._density_matrix)
        final = device._density_matrix
        kind = "samples"
    else:
        from . import console_acquisition as acquisition, console_blueprint as bp

        if (
            run["experiment"] not in bp.MODELS
            or acquisition.model_identity(engine, recipe) != run["modelId"]
        ):
            return snapshot
        branch = run["slices"][p["slice"]]
        devices = [
            station.qubit_model({**recipe, "qubit": target}, 3) for target in targets
        ]
        family = bp.MODELS[run["experiment"]][0]
        seq, _, _ = acquisition.compile_point(
            recipe,
            devices,
            family,
            p["x"],
            branch["parameters"],
            index - branch["start"],
            observe,
        )
        seq.wait(24, label="读出前保护间隔")
        archived = [
            e
            for e in p["events"]
            if not e["channel"].startswith(("Read in ", "Read out ", "ADC "))
        ]
        if seq.t != p["readStartNs"] or seq.events != archived:
            return snapshot
        final = seq.rho
        kind = "boundaries"
    if not np.allclose(final, frozen, atol=2e-8, rtol=1e-8):
        return snapshot
    return {**result, "kind": kind, "frames": frames}
