import { useMemo } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import type { HierarchyGraph, HierarchyNode } from "@/features/hierarchy/types";
import { breadcrumbFor, searchNodes } from "@/features/hierarchy/model";

export default function SearchPage({ graph, query, onQueryChange, onOpen }: { graph: HierarchyGraph; query: string; onQueryChange: (value: string) => void; onOpen: (node: HierarchyNode) => void }) {
  const results = useMemo(() => searchNodes(graph, query), [graph, query]);
  return <div className="mx-auto max-w-5xl space-y-6 px-5 py-8 sm:px-8">
    <header><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Global search</p><h1 className="mt-2 font-[Manrope] text-3xl font-bold text-[#303a32]">Find anything</h1><p className="mt-2 text-sm text-[#899187]">Search life areas, pursuits, activities, actions, resources and memories.</p></header>
    <label className="flex h-12 items-center gap-3 rounded-xl border border-[#dfe7dc] bg-white px-4 shadow-sm"><Search size={18} className="text-[#8d9988]"/><input autoFocus value={query} onChange={(event) => onQueryChange(event.target.value)} placeholder="Search your memory…" aria-label="Search your memory" className="w-full bg-transparent text-sm text-[#354137] outline-none"/></label>
    {query.trim() && <p className="text-xs text-[#92998f]">{results.length} result{results.length === 1 ? "" : "s"}</p>}
    {query.trim() && results.length > 0 && <div className="overflow-hidden rounded-xl border border-[#e8ece5] bg-white">{results.map((node) => <button key={node.id} onClick={() => onOpen(node)} className="flex w-full items-center gap-4 border-b border-[#f0f2ee] px-4 py-4 text-left last:border-0 hover:bg-[#fafbf9]"><span className="min-w-0 flex-1"><strong className="block text-sm text-[#354137]">{node.title}</strong><span className="mt-1 block text-[10px] uppercase tracking-wider text-[#899b85]">{node.type.replace("_", " ")}</span><span className="mt-1 block truncate text-xs text-[#92998f]">{breadcrumbFor(node, graph).map((item) => item.title).join(" / ")}</span></span><ArrowUpRight size={16} className="text-[#91a08b]"/></button>)}</div>}
    {query.trim() && results.length === 0 && <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-8 text-center text-sm text-[#92998f]">No matching items. Try a broader term.</div>}
    {!query.trim() && <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-8 text-center text-sm text-[#92998f]">Search is across your whole memory graph. Open a life area to narrow the search to its contents.</div>}
  </div>;
}
