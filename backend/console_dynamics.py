"""Pulse-level virtual sequences. Frequencies are MHz, time is ns, phases are radians."""

from functools import lru_cache
import math
import numpy as np
from . import leeq_station as station

TAU = 2 * math.pi / 1000  # MHz × ns → rad
N = np.arange(3)
ANN = np.diag(np.sqrt([1.0, 2.0]), 1)
I3 = np.eye(3)
ANH = -230.0

COMPUTATIONAL = [0, 1, 3, 4]


def propagator(h, ns):
    w, v = np.linalg.eigh(h)
    return (v * np.exp(-1j * TAU * ns * w)) @ v.conj().T


@lru_cache(maxsize=384)
def envelope(shape, width):
    return station.pulse(shape, 1.0, 0.0, width)


@lru_cache(maxsize=2048)
def drive_unitary(shape, width, scale, phase, drag, detuning, gain):
    shape_samples = envelope(shape, width)
    # Central finite difference of a zero-padded envelope, in inverse ns.
    wave = (
        scale
        * np.exp(1j * phase)
        * (shape_samples + 1j * drag * np.gradient(np.pad(shape_samples, 1))[1:-1])
    )
    free = np.diag(-detuning * N + ANH * N * (N - 1) / 2)

    def step(sample, duration):
        return propagator(
            free + gain * (sample * ANN.T + sample.conjugate() * ANN), duration
        )

    if np.all(wave == wave[0]):
        unitary = step(wave[0], len(wave))
    else:
        unitary = I3
        for sample in wave:
            unitary = step(sample, 1) @ unitary
    return unitary, wave


def damping(rho, ns, which, pair, t1_ns, t2_ns):
    if ns <= 0:
        return rho
    eta = np.exp(-ns / t1_ns)
    operators = [
        np.diag([1.0, math.sqrt(eta), eta]),
        np.diag([math.sqrt(1 - eta), math.sqrt(2 * eta * (1 - eta))], 1),
        np.diag([1 - eta], 2),
    ]
    phase = np.exp(-ns * (1 / t2_ns - 0.5 / t1_ns) * (N[:, None] - N) ** 2)
    if pair:
        operators = [
            np.kron(op, I3) if which == 0 else np.kron(I3, op) for op in operators
        ]
        phase = (
            np.kron(phase, np.ones((3, 3)))
            if which == 0
            else np.kron(np.ones((3, 3)), phase)
        )
    return phase * sum(op @ rho @ op.T for op in operators)


class Sequence:
    def __init__(self, recipe, devices, observe=None):
        self.c = recipe["controls"]
        self.devices = devices
        self.targets = [recipe["qubit"]] + (
            [recipe["partner"]] if "partner" in recipe else []
        )
        self.pair = len(devices) == 2
        dim = 9 if self.pair else 3
        self.rho = np.zeros((dim, dim), complex)
        self.rho[0, 0] = 1.0
        self.t = 0
        self.observe = observe
        self.events = []
        self.first_xy = None

    def event(self, lane, start, width, label, **fields):
        self.events.append(
            dict(
                channel=lane,
                startNs=int(start),
                durationNs=int(width),
                label=label,
                **fields,
            )
        )

    def evolve(self, u, duration):
        self.rho = u @ self.rho @ u.conj().T
        for q in range(len(self.devices)):
            self.rho = damping(
                self.rho,
                duration,
                q,
                self.pair,
                1000 * self.c.get("t1Us", 50.0),
                1000 * self.c.get("t2Us", 40.0),
            )
        self.t += duration
        if self.observe is not None:
            self.observe(self.t, self.rho)

    def drive(
        self,
        which=0,
        turns=1.0,
        axis=0.0,
        *,
        width=None,
        delta=0.0,
        drag=0.0,
        bias=0.0,
        label=None,
    ):
        c = self.c
        device, _, cal, _ = self.devices[which]
        width = c["xyWidthNs"] if width is None else int(width)
        if width <= 0:
            return
        gain = cal[0]
        # A unit nominal pi gate is the area of a 40 ns square pulse.
        scale = (
            turns
            * c["xyScale"]
            * c.get("piAmplitude", 250 / (gain * station.DEFAULT["xyWidthNs"]))
        )
        phase = axis + math.radians(c["xyPhaseDeg"])
        offset = delta + c["driveDetuningMHz"]
        local, wave = drive_unitary(
            c["xyShape"], width, scale, phase, drag, offset - bias, gain
        )
        # Convert carrier-relative propagator back to the local f01 frame; tone phase is local to this pulse.
        local = np.diag(np.exp(-1j * TAU * offset * width * N)) @ local
        u = local
        if self.pair:
            spectator = np.diag(np.exp(-1j * TAU * width * ANH * N * (N - 1) / 2))
            u = np.kron(local, spectator) if which == 0 else np.kron(spectator, local)
        carrier = device.qubit_frequency + offset
        self.event(
            "XY " + self.targets[which],
            self.t,
            width,
            label or "XY",
            carrierMHz=carrier,
            peakAU=float(np.max(np.abs(wave))),
            wave=station.components(wave),
        )
        if self.first_xy is None:
            self.first_xy = (wave, carrier, self.t)
        self.evolve(u, width)

    def wait(self, ns, *, shift=0.0, label="自由演化"):
        ns = int(ns)
        if ns <= 0:
            return
        levels = ANH * N * (N - 1) / 2
        energies = (
            levels + shift * N
            if not self.pair
            else (levels[:, None] + levels[None, :] + shift * N[:, None]).ravel()
        )
        self.event(
            "Z " + self.targets[0] if shift else "Idle",
            self.t,
            ns,
            label,
            levelMHz=shift,
        )
        self.evolve(np.diag(np.exp(-1j * TAU * ns * energies)), ns)

    def interaction(
        self, ns, *, coupling=None, detune=0.0, cz=True, zz=0.0, label=None
    ):
        ns = int(ns)
        if ns <= 0:
            return
        j = self.c["couplingMHz"] if coupling is None else coupling
        # For CZ the target |2> is lowered to the |11> crossing by raising target f01 by -alpha.
        delta = detune - (ANH if cz else 0.0)
        n1, n2 = N[:, None], N[None, :]
        energies = ANH * (n1 * (n1 - 1) + n2 * (n2 - 1)) / 2 + delta * n2 + zz * n1 * n2
        h = np.diag(energies.ravel()) + j * (np.kron(ANN.T, ANN) + np.kron(ANN, ANN.T))
        # Express the common-frame gate in the two local idle frames.
        freq0 = self.devices[0][0].qubit_frequency
        freq1 = self.devices[1][0].qubit_frequency
        frame = np.tile(np.exp(1j * TAU * ns * (freq1 - freq0) * N), 3)
        self.event(
            "Z " + self.targets[1],
            self.t,
            ns,
            "工作点位移",
            levelMHz=float(freq0 - freq1 + delta),
        )
        self.event(
            "Coupler",
            self.t,
            ns,
            label or ("CZ 段" if cz else "共振交换"),
            levelMHz=float(j),
            zzMHz=float(zz),
        )
        self.evolve(frame[:, None] * propagator(h, ns), ns)

    def prepare(self, which, state):
        if state in ("1", "2"):
            self.drive(which, label="Xπ · 01")
            if state == "2":
                self.drive(which, 1 / math.sqrt(2), delta=ANH, label="Xπ · 12")
        elif state in ("+", "+i"):
            self.drive(
                which,
                0.5,
                math.pi / 2 if state == "+" else math.pi,
                label="制备 " + state,
            )

    def analyze(self, which, basis):
        if basis == "X":
            self.drive(which, -0.5, math.pi / 2, label="X 基分析")
        if basis == "Y":
            self.drive(which, 0.5, 0, label="Y 基分析")

    def populations(self):
        p = np.maximum(np.diag(self.rho).real, 0)
        return p / p.sum()


@lru_cache(maxsize=1)
def cliffords():
    # Breadth-first closure of X/2 and Y/2, modulo a global phase.
    generators = [ideal_rotation(0.5, angle) for angle in (0.0, math.pi / 2)]

    def key(matrix):
        pivot = next(z for z in matrix.ravel() if abs(z) > 1e-8)
        canonical = matrix * np.exp(-1j * np.angle(pivot))
        return tuple(np.round(np.r_[canonical.real.ravel(), canonical.imag.ravel()], 7))

    group = [(np.eye(2), ())]
    known = {key(group[0][0])}
    for matrix, word in group:
        for axis, g in enumerate(generators):
            product = g @ matrix
            if key(product) not in known:
                known.add(key(product))
                group.append((product, word + (axis,)))
    return group


def ideal_rotation(turns, angle):
    x = np.array([[0, np.exp(-1j * angle)], [np.exp(1j * angle), 0]])
    return (
        math.cos(math.pi * turns / 2) * np.eye(2)
        - 1j * math.sin(math.pi * turns / 2) * x
    )
