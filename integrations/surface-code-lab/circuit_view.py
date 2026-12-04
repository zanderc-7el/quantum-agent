"""Interactive metadata and bounded SVG windows for the reference ID diagram."""
from dataclasses import dataclass
from functools import lru_cache
import json
import re
from xml.etree import ElementTree as ET

from simulation import build_case
from noise_controls import site_parameter
from qec_demo.circuit_ids import circuit_ids_svg


SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
WINDOW = 3
# The bundled renderer writes one group per operation/site in circuit order.
# Index offsets in its immutable string to retain the original globally aligned
# wires and probability labels without materialising a 13k-node XML tree.
NODE = re.compile(r'<g data-id="[^"]+" data-tick="(\d+)" [^>]*?data-kind="(operation|noise)"')
FOOTER = "</g></svg>"


@dataclass(frozen=True)
class Diagram:
    svg: str
    offsets: dict
    operations: int
    sites: int
    memory: dict

    def window(self, tick):
        keys = list(self.offsets)
        if tick not in self.offsets:
            raise ValueError(f"tick 必须介于 {keys[0]} 与 {keys[-1]}。")
        index = keys.index(tick) // WINDOW * WINDOW
        visible = keys[index:index + WINDOW]
        stop = self.offsets[keys[index + WINDOW]] if index + WINDOW < len(keys) else self.svg.rindex(FOOTER)
        header = self.svg[:self.offsets[keys[0]]]
        return header + self.svg[self.offsets[visible[0]]:stop] + FOOTER, [visible[0], visible[-1]]


@lru_cache(maxsize=1)
def _diagram(config_key):
    experiment = build_case(json.loads(config_key))
    svg = circuit_ids_svg(experiment, labels="id_probability", include_disabled=True)
    offsets = {}
    operations = sites = 0
    for match in NODE.finditer(svg):
        offsets.setdefault(int(match[1]), match.start())
        if match[2] == "noise":
            sites += 1
        else:
            operations += 1
    # Read the actual preparation and measurement instructions, including the
    # ordered set of data wires resolved by the final destructive measurement.
    tick = 0
    prepares = {}
    readouts = {}
    for op in experiment.ideal_circuit.flattened():
        if op.name == "TICK":
            tick += 1
        elif tick == 0 and op.name in ("R", "RX"):
            for target in op.targets_copy():
                prepares[target.value] = op.name
        elif op.name in ("M", "MX"):
            readouts.setdefault(tick, {}).update((t.value, op.name) for t in op.targets_copy())
    last = max(readouts)
    qubits = sorted(readouts[last])
    readout = readouts[last][qubits[0]]
    memory = dict(basis={"M": "Z", "MX": "X"}[readout], data_qubits=qubits,
                  preparation=dict(tick=0, name=prepares[qubits[0]]), readout=dict(tick=last, name=readout))
    return Diagram(svg, offsets, operations, sites, memory)


def circuit_view(request):
    if not isinstance(request, dict) or not isinstance(request.get("config"), dict):
        raise ValueError("电路浏览需要当前实验配置。")
    config = request["config"]
    diagram = _diagram(json.dumps(config, sort_keys=True, allow_nan=False))
    page = None
    if len(diagram.memory["data_qubits"]) > 9:
        tick = request.get("tick", 0)
        if type(tick) is not int:
            raise ValueError("窗口 tick 必须为整数。")
        svg, page = diagram.window(tick)
    else:
        svg = diagram.svg
    root = ET.fromstring(svg)
    panel = root.find(f"{SVG}g")
    ticks = []
    previous = None
    for element in panel:
        if element.tag == f"{SVG}text" and (element.text or "").startswith("tick "):
            ticks.append(dict(tick=int(element.text[5:]), x=float(previous.get("x")),
                              width=float(previous.get("width"))))
        previous = element
        if not element.get("data-id"):
            continue
        title = element.find(f"{SVG}title")
        row = json.loads(title.text, parse_constant=lambda _: None)
        if element.get("data-kind") == "noise":
            row["source_parameter"] = site_parameter(row)
        title.text = json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for element in list(root):
        if element.tag == f"{SVG}text":
            root.remove(element)
    panel.set("transform", "translate(0,8)")
    width = float(root.get("width"))
    height = float(root.get("height")) - 68
    root.set("height", str(height))
    root.set("viewBox", f"0 0 {width:g} {height:g}")
    return dict(svg=ET.tostring(root, encoding="unicode"), ticks=ticks, width=width,
                height=height, operations=diagram.operations, sites=diagram.sites,
                memory=diagram.memory, page=page)
