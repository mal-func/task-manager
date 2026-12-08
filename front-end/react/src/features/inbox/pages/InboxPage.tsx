import { useState } from "react";
import { ArrowRight, Inbox as InboxIcon, Link2 } from "lucide-react";
import type { HierarchyGraph, HierarchyNode } from "@/features/hierarchy/types";
import { ACTION_TYPES, breadcrumbFor, SECOND_LEVEL_TYPES, unclassifiedNodes } from "@/features/hierarchy/model";

export default function InboxPage({ graph, onOpen, onAssign }: { graph: HierarchyGraph; onOpen: (node: HierarchyNode) => void; onAssign: (node: HierarchyNode, parent: HierarchyNode) => void }) {
  const items = unclassifiedNodes(graph);
  const [targets, setTargets] = useState<Record<string, string>>({});
  return <div className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
    <header><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Capture first, organize later</p><h1 className="mt-2 font-[Manrope] text-3xl font-bold text-[#303a32]">Inbox</h1><p className="mt-2 text-sm text-[#899187]">Unclassified items stay here until you decide where they belong.</p></header>
    <div className="flex items-center gap-3 rounded-xl border border-[#e8ece5] bg-white p-4"><span className="grid h-10 w-10 place-items-center rounded-xl bg-[#eff3ed] text-[#60775f]"><InboxIcon size={18}/></span><div><strong className="block font-[Manrope] text-xl text-[#354137]">{items.length}</strong><span className="text-xs text-[#92998f]">items waiting for context</span></div></div>
    {items.length ? <div className="space-y-3">{items.map((node) => {
      const isAction = ACTION_TYPES.has(node.type);
      const isSecondLevel = SECOND_LEVEL_TYPES.has(node.type);
      const destinations = graph.nodes.filter((candidate) => isAction
        ? candidate.type === "activity"
        : isSecondLevel ? candidate.type === "life_area" : false).sort((a, b) => a.title.localeCompare(b.title));
      return <article key={node.id} className="rounded-xl border border-[#e8ece5] bg-white p-4 sm:flex sm:items-center sm:gap-5"><button onClick={() => onOpen(node)} className="min-w-0 flex-1 text-left"><span className="text-[9px] font-bold uppercase tracking-wider text-[#899b85]">{node.type.replace("_", " ")}</span><strong className="mt-1 block text-sm text-[#354137]">{node.title}</strong><span className="mt-1 block text-xs text-[#92998f]">{node.description || "No description"}</span></button><div className="mt-4 flex flex-wrap items-center gap-2 sm:mt-0"><select disabled={!destinations.length} aria-label={`Choose a place for ${node.title}`} value={targets[node.id] ?? ""} onChange={(event) => setTargets((current) => ({ ...current, [node.id]: event.target.value }))} className="h-9 max-w-[240px] rounded-lg border border-[#e3e9df] bg-white px-2 text-xs text-[#596657]"><option value="">{destinations.length ? (isAction ? "Choose an activity" : "Choose a life area") : "No primary hierarchy parent"}</option>{destinations.map((destination) => <option key={destination.id} value={destination.id}>{breadcrumbFor(destination, graph).map((part) => part.title).join(" / ")}</option>)}</select><button disabled={!targets[node.id] || !destinations.length} onClick={() => { const parent = destinations.find((item) => item.id === targets[node.id]); if (parent) onAssign(node, parent); }} className="inline-flex h-9 items-center gap-1 rounded-lg bg-[#506b59] px-3 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-40"><Link2 size={13}/> Place item</button>{!destinations.length && <span className="text-[10px] text-[#92998f]">This record type is outside the primary hierarchy.</span>}<button onClick={() => onOpen(node)} aria-label={`Open ${node.title}`} className="rounded-lg border border-[#e3e9df] p-2 text-[#71836f]"><ArrowRight size={14}/></button></div></article>;
    })}</div> : <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-10 text-center"><InboxIcon size={22} className="mx-auto text-[#9aa695]"/><h2 className="mt-3 font-[Manrope] text-lg font-bold text-[#354137]">Your inbox is clear</h2><p className="mt-1 text-sm text-[#92998f]">New unclassified captures will appear here.</p></div>}
  </div>;
}
