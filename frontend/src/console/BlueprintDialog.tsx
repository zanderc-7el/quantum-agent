import { useState } from "react";
import { ArrowRight, Search } from "lucide-react";
import type { Catalog } from "./model";
import { Modal } from "./RunDialogs";

export default function BlueprintDialog({
  catalog,
  onPick,
  onClose,
}: {
  catalog: Catalog;
  onPick: (id: string) => void;
  onClose: () => void;
}) {
  const [search, setSearch] = useState(""),
    [active, setActive] = useState(catalog.blueprint[0].id);
  const term = search.trim().toLowerCase();
  const groups = catalog.blueprint
    .map((g) => ({
      ...g,
      methods: g.methods.filter((p) =>
        [g.label, p.label, p.id, p.purpose, p.source, ...p.observables].some((v) =>
          v.toLowerCase().includes(term),
        ),
      ),
    }))
    .filter((g) => g.methods.length);
  const group = groups.find((g) => g.id === active) ?? groups[0];
  return (
    <Modal title="实验蓝图" onClose={onClose}>
      <div className="blueprint-library">
        <label className="catalog-search">
          <Search size={16} />
          <input
            aria-label="搜索实验蓝图"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜索实验、方法编号或观测量"
          />
        </label>
        {group ? (
          <div className="blueprint-columns">
            <nav aria-label="蓝图步骤">
              {groups.map((g) => (
                <button key={g.id} aria-pressed={group.id === g.id} onClick={() => setActive(g.id)}>
                  <small>
                    {g.domain} · {g.id.slice(1, 3)}
                  </small>
                  <span>{g.label}</span>
                </button>
              ))}
            </nav>
            <section className="catalog-methods">
              <h3>{group.label}</h3>
              {!!group.dependsOn.length && (
                <p>
                  前置步骤 ·{" "}
                  {group.dependsOn
                    .map((id) => catalog.blueprint.find((g) => g.id === id)?.label ?? id)
                    .join("、")}
                </p>
              )}
              {group.methods.map((m) => (
                <article key={m.id}>
                  <div className="catalog-method-head">
                    <strong>{m.label}</strong>
                    <small>
                      {m.source}
                      {m.primary ? " · 主方法" : ""}
                    </small>
                  </div>
                  <code>{m.id}</code>
                  <p>{m.purpose}</p>
                  {m.sequence.length > 0 && (
                    <details>
                      <summary>蓝图流程与观测量</summary>
                      <ol>
                        {m.sequence.map((s) => (
                          <li key={s}>{s}</li>
                        ))}
                      </ol>
                      <p>{m.observables.join(" · ")}</p>
                    </details>
                  )}
                  <button className="quiet" onClick={() => onPick(m.method)}>
                    {m.kind === "compile" ? "配置编译预览" : "配置虚拟采集"}
                    <ArrowRight size={14} />
                  </button>
                </article>
              ))}
            </section>
          </div>
        ) : (
          <p role="status">没有匹配的实验。</p>
        )}
      </div>
    </Modal>
  );
}
