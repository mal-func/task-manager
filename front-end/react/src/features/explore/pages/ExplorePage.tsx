import { useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, ChevronRight, Network, Plus, Search, ZoomIn, ZoomOut } from "lucide-react";
import type { EngagementRecord, HierarchyGraph, HierarchyNode } from "@/features/hierarchy/types";
import { ACTION_TYPES, breadcrumbFor, childrenOf, descendantsOf, isSupportedEngagementRecord, parentOf, searchNodes, SECOND_LEVEL_TYPES } from "@/features/hierarchy/model";

type ViewMode = "chronological" | "network";
export interface ExplorePageProps {
  graph: HierarchyGraph;
  initialNode?: HierarchyNode | null;
  onCreate: (type: "life_area" | "subject" | "pursuit" | "activity" | "action", parent?: HierarchyNode) => void;
  onOpenNode?: (node: HierarchyNode) => void;
}

function durationLabel(seconds: number): string {
  const minutes = Math.round(Math.max(0, seconds) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
}

function aggregateGrossSeconds(sessions: EngagementRecord[]): number | null {
  if (!sessions.length || sessions.some((session) =>
    typeof session.grossTrackedSeconds !== "number" || !Number.isFinite(session.grossTrackedSeconds)
  )) return null;
  // Gross time intentionally counts overlapping sessions separately. It is
  // never presented as unique elapsed time.
  return sessions.reduce((total, session) => total + Math.max(0, session.grossTrackedSeconds!), 0);
}

function durationMetricLabel(sessions: EngagementRecord[]): string {
  return aggregateGrossSeconds(sessions) === null
    ? "Gross tracked duration unavailable"
    : "Gross tracked (overlaps counted)";
}

function sessionDuration(session: EngagementRecord): string {
  const state = session.status
    ? session.status[0].toUpperCase() + session.status.slice(1)
    : session.timerState === "paused" ? "Paused (legacy)"
      : session.timerState === "break" ? "Break (legacy)"
        : session.timerState === "active" ? "Active (legacy)"
          : session.endedAt ? "Completed" : "State unavailable";
  const gross = typeof session.grossTrackedSeconds === "number" && Number.isFinite(session.grossTrackedSeconds)
    ? `${durationLabel(session.grossTrackedSeconds)} gross tracked`
    : null;
  const current = (session.status === "focus" || session.status === "background") &&
    typeof session.currentStateElapsedSeconds === "number" && Number.isFinite(session.currentStateElapsedSeconds)
      ? `${durationLabel(session.currentStateElapsedSeconds)} in current ${session.status} state`
      : null;
  return [state, gross, current].filter(Boolean).join(" · ");
}

function NetworkView({ nodes, graph, onOpen }: { nodes: HierarchyNode[]; graph: HierarchyGraph; onOpen: (node: HierarchyNode) => void }) {
  const [zoom, setZoom] = useState(1);
  const childCount = Math.max(0, nodes.length - 1);
  const ringSize = 8;
  const ringCount = childCount ? Math.ceil(childCount / ringSize) : 0;
  const outerRadius = childCount ? 220 + (ringCount - 1) * 180 : 0;
  const width = Math.max(560, outerRadius * 2 + 220);
  const height = Math.max(440, outerRadius * 2 + 180);
  const centerX = width / 2;
  const centerY = height / 2;
  const positions = nodes.map((node, index) => {
    if (index === 0) return { node, x: centerX, y: centerY, isCenter: true };
    const childIndex = index - 1;
    const ring = Math.floor(childIndex / ringSize);
    const count = Math.min(ringSize, childCount - ring * ringSize);
    const slot = childIndex % ringSize;
    const angle = -Math.PI / 2 + (slot / count) * Math.PI * 2;
    const radius = 220 + ring * 180;
    return {
      node,
      x: centerX + Math.cos(angle) * radius,
      y: centerY + Math.sin(angle) * radius,
      isCenter: false,
    };
  });
  const byId = new Map(positions.map((item) => [item.node.id, item]));
  const links = graph.relationships.filter((edge) => byId.has(edge.sourceId) && byId.has(edge.targetId));

  return <section role="group" aria-label="Node-centered hierarchy network" className="overflow-hidden rounded-xl border border-[#e8ece5] bg-white">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#eef1eb] px-4 py-3">
      <div>
        <span className="block text-xs font-semibold text-[#536650]">Node-centered network</span>
        <span className="mt-0.5 block text-[10px] text-[#899187]">{childCount} connected {childCount === 1 ? "item" : "items"} · center node stays in focus</span>
      </div>
      <div className="flex gap-1">
        <button aria-label="Zoom out" onClick={() => setZoom((value) => Math.max(.65, value - .15))} className="rounded-md border border-[#e8ece5] p-2 text-[#6f7c6d]"><ZoomOut size={14}/></button>
        <button aria-label="Zoom in" onClick={() => setZoom((value) => Math.min(1.6, value + .15))} className="rounded-md border border-[#e8ece5] p-2 text-[#6f7c6d]"><ZoomIn size={14}/></button>
        <button onClick={() => setZoom(1)} className="rounded-md border border-[#e8ece5] px-2 text-[10px] text-[#6f7c6d]">Fit</button>
      </div>
    </div>
    {nodes.length ? <div className="max-h-[620px] overflow-auto p-3">
      <div style={{ width: width * zoom, height: height * zoom }} className="relative">
        <div style={{ width, height, transform: `scale(${zoom})`, transformOrigin: "top left" }} className="absolute left-0 top-0">
          <svg aria-hidden="true" width={width} height={height} className="absolute inset-0">
            {Array.from({ length: ringCount }, (_, ring) => <circle key={`ring-${ring}`} cx={centerX} cy={centerY} r={220 + ring * 180} fill="none" stroke="#edf1eb" strokeDasharray="4 8" strokeWidth="1"/>)}
            {links.map((edge) => {
              const a = byId.get(edge.sourceId)!;
              const b = byId.get(edge.targetId)!;
              const hierarchy = ["part of", "contains"].includes(edge.type);
              return <line key={edge.id} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={hierarchy ? "#cbd9c8" : "#8fa98b"} strokeWidth={hierarchy ? "2.5" : "1.8"} strokeDasharray={hierarchy ? undefined : "5 5"} opacity={hierarchy ? ".95" : ".8"}/>;
            })}
          </svg>
          {positions.map(({ node, x, y, isCenter }) => {
            const connections = graph.relationships.filter((edge) => edge.sourceId === node.id || edge.targetId === node.id).length;
            return <button
              key={node.id}
              aria-label={`${node.title} ${isCenter ? "current node" : "open network"}`}
              onClick={() => onOpen(node)}
              style={{ left: x - 82, top: y - 41 }}
              className={`absolute flex h-[82px] w-[164px] flex-col justify-center rounded-xl border px-3 text-left shadow-sm transition-all hover:shadow-md ${isCenter ? "border-[#506b59] bg-[#506b59] shadow-md hover:border-[#405b48]" : "border-[#dfe7dc] bg-[#fbfcfa] hover:border-[#a9bba6]"}`}
            >
              <span className={`text-[9px] font-bold uppercase tracking-wider ${isCenter ? "text-[#d9e5d7]" : "text-[#899b85]"}`}>{node.type.replace("_", " ")}</span>
              <strong className={`mt-1 line-clamp-2 text-xs ${isCenter ? "text-white" : "text-[#354137]"}`}>{node.title}</strong>
              <span className={`mt-1 text-[9px] ${isCenter ? "text-[#d9e5d7]" : "text-[#98a094]"}`}>{connections} connections</span>
            </button>;
          })}
        </div>
      </div>
    </div> : <p className="p-8 text-center text-sm text-[#92998f]">No connected items at this level yet.</p>}
    <div className="flex flex-wrap gap-4 border-t border-[#eef1eb] px-4 py-2.5 text-[10px] text-[#899187]">
      <span className="inline-flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm bg-[#506b59]"/>Selected node</span>
      <span className="inline-flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm border border-[#cbd9c8] bg-[#fbfcfa]"/>Connected items</span>
      <span className="inline-flex items-center gap-2"><i className="h-px w-5 bg-[#8fa98b]"/>Cross-area relationships</span>
    </div>
  </section>;
}

function Chronology({ nodes, sessions, onOpen }: { nodes: HierarchyNode[]; sessions: EngagementRecord[]; onOpen: (node: HierarchyNode) => void }) {
  const entries = sessions.filter((session) => isSupportedEngagementRecord(session) && session.nodeId && nodes.some((node) => node.id === session.nodeId)).sort((a, b) => Date.parse(b.startedAt) - Date.parse(a.startedAt));
  return <div className="overflow-hidden rounded-xl border border-[#e8ece5] bg-white">
    <div className="border-b border-[#eef1eb] px-4 py-3 text-xs text-[#899187]">Actual engagement history · ordered by session start</div>
    {entries.length ? <ol className="divide-y divide-[#f0f2ee]">{entries.map((session) => { const node = nodes.find((item) => item.id === session.nodeId)!; return <li key={session.id}><button onClick={() => onOpen(node)} className="flex w-full items-center gap-3 px-4 py-3.5 text-left hover:bg-[#fafbf9]"><span className="h-2 w-2 shrink-0 rounded-full bg-[#87a084]"/><span className="min-w-0 flex-1"><strong className="block text-sm text-[#3a443b]">{node.title}</strong><span className="mt-1 block text-xs text-[#92998f]">{new Date(session.startedAt).toLocaleString()}</span></span><span className="text-xs text-[#7c8877]">{sessionDuration(session)}</span><ChevronRight size={15} className="text-[#a3ab9f]"/></button></li>; })}</ol> : <p className="p-7 text-center text-sm text-[#92998f]">No sessions are recorded for these items yet.</p>}
  </div>;
}

function ActivityDetail({ node, graph, onCreate, onBack }: { node: HierarchyNode; graph: HierarchyGraph; onCreate: ExplorePageProps["onCreate"]; onBack: () => void }) {
  const breadcrumb = breadcrumbFor(node, graph);
  const ids = descendantsOf(node.id, graph.relationships, graph.nodes);
  const actions = graph.nodes.filter((item) => ACTION_TYPES.has(item.type) && parentOf(item, graph.relationships, graph.nodes)?.id === node.id);
  const sessions = graph.sessions.filter((session) => session.nodeId === node.id && isSupportedEngagementRecord(session)).sort((a, b) => Date.parse(b.startedAt) - Date.parse(a.startedAt));
  const totalGross = aggregateGrossSeconds(sessions);
  const related = graph.relationships.filter((edge) => edge.sourceId === node.id || edge.targetId === node.id).filter((edge) => !["part of", "contains"].includes(edge.type)).map((edge) => graph.nodes.find((item) => item.id === (edge.sourceId === node.id ? edge.targetId : edge.sourceId))).filter((item): item is HierarchyNode => Boolean(item));
  const checkpoint = typeof node.properties.checkpoint === "string" ? node.properties.checkpoint : "";
  const nextStep = typeof node.properties.nextStep === "string" ? node.properties.nextStep : "";
  const notes = typeof node.properties.notes === "string" ? node.properties.notes : "";
  const resources = typeof node.properties.resources === "string" ? node.properties.resources.split("\n").filter(Boolean) : [];
  return <div className="space-y-6">
    <button onClick={onBack} className="inline-flex items-center gap-2 text-xs font-semibold text-[#71836f]"><ArrowLeft size={14}/> Back to {breadcrumb.at(-2)?.title ?? "explore"}</button>
    <header><div className="flex flex-wrap items-center gap-2 text-[10px] text-[#92998f]">{breadcrumb.map((part, index) => <span key={part.id} className="inline-flex items-center gap-2">{index > 0 && <ChevronRight size={11}/>} {part.title}</span>)}</div><p className="mt-4 text-[10px] font-bold uppercase tracking-[.15em] text-[#899b85]">{node.type.replace("_", " ")} {typeof node.properties.category === "string" ? `· ${node.properties.category}` : ""}</p><h1 className="mt-1 font-[Manrope] text-3xl font-bold text-[#303a32]">{node.title}</h1>{node.description && <p className="mt-2 max-w-2xl text-sm leading-relaxed text-[#899187]">{node.description}</p>}</header>
    <section className="grid gap-3 sm:grid-cols-3" aria-label="Activity summary">
      {[{ label: "Sessions", value: String(sessions.length) }, { label: durationMetricLabel(sessions), value: totalGross === null ? "Unavailable" : durationLabel(totalGross) }, { label: "Actions and tasks", value: String(actions.length) }].map((metric) => <div key={metric.label} className="rounded-xl border border-[#e8ece5] bg-white px-4 py-3"><span className="block text-[10px] text-[#92998f]">{metric.label}</span><strong className="mt-1 block font-[Manrope] text-xl text-[#354137]">{metric.value}</strong></div>)}
    </section>
    {(checkpoint || nextStep) && <section className="grid gap-3 md:grid-cols-2"><div className="rounded-xl border border-[#e3ebe0] bg-[#f4f7f2] p-4"><p className="text-[10px] font-bold uppercase tracking-wider text-[#81917c]">Where you left off</p><p className="mt-2 text-sm leading-relaxed text-[#596657]">{checkpoint || "No checkpoint recorded."}</p></div><div className="rounded-xl border border-[#e3ebe0] bg-white p-4"><p className="text-[10px] font-bold uppercase tracking-wider text-[#81917c]">Next re-entry point</p><p className="mt-2 text-sm leading-relaxed text-[#596657]">{nextStep || "No next step recorded."}</p></div></section>}
    <section><div className="mb-3 flex items-center justify-between"><h2 className="font-[Manrope] text-lg font-bold text-[#354137]">Actions and tasks</h2><button onClick={() => onCreate("action", node)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#71836f]"><Plus size={14}/> Add action</button></div>{actions.length ? <div className="divide-y divide-[#f0f2ee] rounded-xl border border-[#e8ece5] bg-white">{actions.map((action) => <div key={action.id} className="flex items-center justify-between px-4 py-3"><span className="text-sm text-[#3a443b]">{action.title}</span><span className="text-[10px] text-[#92998f]">{String(action.properties.category ?? node.properties.category ?? "Action")}</span></div>)}</div> : <p className="rounded-xl border border-dashed border-[#dce3d9] p-5 text-sm text-[#92998f]">No actions or tasks have been added to this activity.</p>}</section>
    {notes && <section><h2 className="mb-3 font-[Manrope] text-lg font-bold text-[#354137]">Notes and outcomes</h2><p className="rounded-xl border border-[#e8ece5] bg-white p-4 text-sm leading-relaxed text-[#687665]">{notes}</p></section>}
    {resources.length > 0 && <section><h2 className="mb-3 font-[Manrope] text-lg font-bold text-[#354137]">Resources</h2><ul className="space-y-2">{resources.map((resource) => <li key={resource} className="rounded-lg border border-[#e8ece5] bg-white px-4 py-3 text-xs text-[#687665]">{resource}</li>)}</ul></section>}
    <section><h2 className="mb-3 font-[Manrope] text-lg font-bold text-[#354137]">Engagement history</h2>{sessions.length ? <ol className="divide-y divide-[#f0f2ee] rounded-xl border border-[#e8ece5] bg-white">{sessions.map((session) => <li key={session.id} className="px-4 py-3"><strong className="block text-sm text-[#3a443b]">{new Date(session.startedAt).toLocaleString()}</strong><span className="mt-1 block text-xs text-[#92998f]">{sessionDuration(session)}</span>{session.notes && <p className="mt-2 text-xs text-[#727d70]">{session.notes}</p>}</li>)}</ol> : <p className="rounded-xl border border-dashed border-[#dce3d9] p-5 text-sm text-[#92998f]">No sessions recorded yet.</p>}</section>
    {related.length > 0 && <section><h2 className="mb-3 font-[Manrope] text-lg font-bold text-[#354137]">Connected elsewhere</h2><div className="flex flex-wrap gap-2">{related.map((item) => <span key={item.id} className="rounded-full border border-[#e3e9df] bg-white px-3 py-1.5 text-xs text-[#687665]">{item.title}</span>)}</div></section>}
    <span className="sr-only">{ids.size} descendants</span>
  </div>;
}

function RecordDetail({ node, graph, onBack }: { node: HierarchyNode; graph: HierarchyGraph; onBack: () => void }) {
  const breadcrumb = breadcrumbFor(node, graph);
  const related = graph.relationships.filter((edge) => edge.sourceId === node.id || edge.targetId === node.id)
    .map((edge) => ({ edge, node: graph.nodes.find((item) => item.id === (edge.sourceId === node.id ? edge.targetId : edge.sourceId)) }))
    .filter((item): item is { edge: typeof graph.relationships[number]; node: HierarchyNode } => Boolean(item.node));
  return <div className="mx-auto max-w-5xl space-y-5 px-5 py-8 sm:px-8">
    <button onClick={onBack} className="inline-flex items-center gap-2 text-xs font-semibold text-[#71836f]"><ArrowLeft size={14}/> Back to inbox</button>
    <header><div className="flex flex-wrap items-center gap-2 text-[10px] text-[#92998f]">{breadcrumb.map((part, index) => <span key={part.id} className="inline-flex items-center gap-2">{index > 0 && <ChevronRight size={11}/>} {part.title}</span>)}</div><p className="mt-4 text-[10px] font-bold uppercase tracking-[.15em] text-[#899b85]">{node.type.replace("_", " ")}</p><h1 className="mt-1 font-[Manrope] text-3xl font-bold text-[#303a32]">{node.title}</h1>{node.description && <p className="mt-2 max-w-2xl text-sm leading-relaxed text-[#899187]">{node.description}</p>}</header>
    {typeof node.properties.notes === "string" && node.properties.notes && <section><h2 className="mb-2 font-[Manrope] text-lg font-bold text-[#354137]">Notes</h2><p className="rounded-xl border border-[#e8ece5] bg-white p-4 text-sm leading-relaxed text-[#687665]">{node.properties.notes}</p></section>}
    {related.length > 0 && <section><h2 className="mb-2 font-[Manrope] text-lg font-bold text-[#354137]">Relationships</h2><ul className="divide-y divide-[#f0f2ee] rounded-xl border border-[#e8ece5] bg-white">{related.map(({ edge, node: item }) => <li key={edge.id} className="flex items-center justify-between px-4 py-3"><span className="text-sm text-[#354137]">{item.title}</span><span className="text-[10px] text-[#92998f]">{edge.type}</span></li>)}</ul></section>}
  </div>;
}

export default function ExplorePage({ graph, initialNode = null, onCreate, onOpenNode }: ExplorePageProps) {
  const [currentId, setCurrentId] = useState<string | null>(initialNode?.id ?? null);
  const [mode, setMode] = useState<ViewMode>("chronological");
  const [query, setQuery] = useState("");
  const nodes = graph.nodes;
  const current = currentId ? nodes.find((node) => node.id === currentId) ?? null : null;
  const roots = nodes.filter((node) => node.type === "life_area").sort((a, b) => a.title.localeCompare(b.title));
  const children = current ? childrenOf(current.id, graph.relationships, nodes) : roots;
  const scopedChildren = useMemo(() => query.trim() && current ? searchNodes(graph, query, current.id).filter((node) => node.id !== current.id) : children.filter((node) => (node.title + " " + (node.description ?? "")).toLowerCase().includes(query.toLowerCase())), [children, current, graph, query]);
  const activity = current?.type === "activity" ? current : null;
  const record = current && !["life_area", "subject", "pursuit", "project", "activity"].includes(current.type) ? current : null;
   const currentDescendants = current ? descendantsOf(current.id, graph.relationships, nodes) : new Set<string>();
  const networkNodes = current
    ? [current, ...(query.trim() ? scopedChildren : nodes.filter((node) => currentDescendants.has(node.id) && node.id !== current.id))]
    : [];
  const sessions = (current ? graph.sessions.filter((session) => session.nodeId && currentDescendants.has(session.nodeId)) : graph.sessions).filter(isSupportedEngagementRecord);

  function open(node: HierarchyNode) {
    if (node.type === "activity" && onOpenNode) onOpenNode(node);
    else setCurrentId(node.id);
  }

  if (activity) return <div className="mx-auto max-w-6xl px-5 py-8 sm:px-8"><ActivityDetail node={activity} graph={graph} onCreate={onCreate} onBack={() => setCurrentId(parentOf(activity, graph.relationships, nodes)?.id ?? null)}/></div>;
  if (record) return <RecordDetail node={record} graph={graph} onBack={() => setCurrentId(null)}/>;

  return <div className="mx-auto max-w-7xl space-y-6 px-5 py-8 sm:px-8">
    <header className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Navigate your memory</p><h1 className="mt-2 font-[Manrope] text-3xl font-bold text-[#303a32]">{current?.title ?? "Explore"}</h1><p className="mt-2 text-sm text-[#899187]">{current ? "Explore the contents of this space, or inspect its connections." : "Start with a life area. Each level opens into its own context."}</p></div><div className="flex gap-2">{current?.type === "life_area" && <button onClick={() => onCreate("subject", current)} className="inline-flex h-9 items-center gap-2 rounded-lg border border-[#dfe7dc] bg-white px-3 text-xs font-semibold text-[#60775f]"><Plus size={14}/>Add subject</button>} {current?.type === "life_area" && <button onClick={() => onCreate("pursuit", current)} className="inline-flex h-9 items-center gap-2 rounded-lg border border-[#dfe7dc] bg-white px-3 text-xs font-semibold text-[#60775f]"><Plus size={14}/>Add pursuit</button>}{(current?.type === "life_area" || (current && SECOND_LEVEL_TYPES.has(current.type))) && <button onClick={() => {
      const parent = current.type === "life_area" ? current : parentOf(current, graph.relationships, nodes);
      onCreate("activity", parent ?? undefined);
    }} className="inline-flex h-9 items-center gap-2 rounded-lg bg-[#506b59] px-3 text-xs font-semibold text-white"><Plus size={14}/>Add activity</button>}
    {!current && <button onClick={() => onCreate("life_area")} className="inline-flex h-9 items-center gap-2 rounded-lg bg-[#506b59] px-3 text-xs font-semibold text-white"><Plus size={14}/>Add life area</button>}</div></header>
    {current && <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-2 text-xs text-[#8b9487]">{breadcrumbFor(current, graph).map((part, index, items) => <span key={part.id} className="inline-flex items-center gap-2"><button onClick={() => setCurrentId(index === 0 ? null : items[index - 1].id)} className={index === items.length - 1 ? "font-semibold text-[#4f654f]" : "hover:text-[#4f654f]"}>{part.title}</button>{index < items.length - 1 && <ChevronRight size={12}/>}</span>)}</nav>}
    {current && <button onClick={() => setCurrentId(parentOf(current, graph.relationships, nodes)?.id ?? null)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#71836f]"><ArrowLeft size={13}/> Up one level</button>}
    {current && <div className="grid gap-2 sm:grid-cols-4">{[{ label: "Direct items", value: childrenOf(current.id, graph.relationships, nodes).length }, { label: "Activities", value: [...descendantsOf(current.id, graph.relationships, nodes)].filter((id) => nodes.some((node) => node.id === id && node.type === "activity")).length }, { label: "Sessions", value: sessions.length }, { label: durationMetricLabel(sessions), value: aggregateGrossSeconds(sessions) === null ? "Unavailable" : durationLabel(aggregateGrossSeconds(sessions)!) }].map((metric) => <div key={metric.label} className="rounded-xl border border-[#e8ece5] bg-white px-4 py-3"><span className="block text-[10px] text-[#92998f]">{metric.label}</span><strong className="mt-1 block font-[Manrope] text-xl text-[#354137]">{metric.value}</strong></div>)}</div>}
    {current && <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e8ece5] bg-white p-3"><label className="flex min-w-[220px] flex-1 items-center gap-2 text-[#92998f]"><Search size={15}/><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`Search within ${current.title}…`} className="w-full bg-transparent text-xs text-[#3a443b] outline-none"/></label><div className="flex rounded-lg bg-[#f3f5f1] p-1"><button onClick={() => setMode("chronological")} className={`rounded-md px-3 py-1.5 text-xs ${mode === "chronological" ? "bg-white font-semibold text-[#4f654f] shadow-sm" : "text-[#899187]"}`}>Chronological</button><button onClick={() => setMode("network")} className={`inline-flex items-center gap-1 rounded-md px-3 py-1.5 text-xs ${mode === "network" ? "bg-white font-semibold text-[#4f654f] shadow-sm" : "text-[#899187]"}`}><Network size={13}/> Network</button></div></div>}
    {!current && roots.length > 0 && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{roots.map((area) => <button key={area.id} onClick={() => setCurrentId(area.id)} className="rounded-xl border border-[#e8ece5] bg-white p-5 text-left shadow-[0_3px_14px_#26342005] transition hover:-translate-y-0.5 hover:border-[#cbd7c8]"><span className="text-[9px] font-bold uppercase tracking-wider text-[#899b85]">Life area</span><strong className="mt-2 block font-[Manrope] text-lg text-[#354137]">{area.title}</strong><p className="mt-1 line-clamp-2 text-xs leading-relaxed text-[#899187]">{area.description || "Open this area to explore its contents."}</p><span className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-[#71836f]">Open area <ArrowRight size={13}/></span></button>)}</div>}
    {!current && roots.length === 0 && <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-8 text-center"><p className="text-sm text-[#899187]">Your hierarchy is empty. Create a life area to start organizing your memory.</p><button onClick={() => onCreate("life_area")} className="mt-3 rounded-lg bg-[#506b59] px-4 py-2 text-xs font-semibold text-white">Create life area</button></div>}
    {current && mode === "network" && <NetworkView nodes={networkNodes} graph={graph} onOpen={open}/>}
    {current && mode === "chronological" && <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_300px]"><section><div className="mb-3 flex items-center justify-between"><h2 className="font-[Manrope] text-lg font-bold text-[#354137]">{current.type === "life_area" ? "Subjects and activities" : "Activities and pursuits"}</h2><span className="text-xs text-[#92998f]">{scopedChildren.length} items</span></div><div className="grid gap-3 sm:grid-cols-2">{scopedChildren.map((node) => <button key={node.id} onClick={() => open(node)} className="rounded-xl border border-[#e8ece5] bg-white p-4 text-left hover:border-[#cbd7c8]"><span className="text-[9px] font-bold uppercase tracking-wider text-[#899b85]">{node.type.replace("_", " ")}</span><strong className="mt-1 block text-sm text-[#354137]">{node.title}</strong><p className="mt-1 line-clamp-2 text-xs text-[#92998f]">{node.description}</p>{query.trim() && <p className="mt-2 truncate text-[10px] text-[#a0a89c]">{breadcrumbFor(node, graph).map((part) => part.title).join(" / ")}</p>}<span className="mt-3 inline-flex items-center gap-1 text-[10px] font-semibold text-[#71836f]">{node.type === "activity" ? "Open details" : "Explore inside"} <ArrowRight size={12}/></span></button>)}</div></section><aside><h2 className="mb-3 font-[Manrope] text-base font-bold text-[#354137]">Recent engagement</h2><Chronology nodes={graph.nodes.filter((node) => descendantsOf(current.id, graph.relationships, nodes).has(node.id))} sessions={sessions} onOpen={open}/></aside></div>}
    {current && mode === "chronological" && !scopedChildren.length && <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-7 text-center text-sm text-[#92998f]">{query.trim() ? "No matching items in this context. Try a broader term." : "Nothing here yet. Capture something in this context to start building it."}</div>}
  </div>;
}
