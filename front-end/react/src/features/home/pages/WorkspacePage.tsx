import { useMemo, useState } from "react";
import { ApiError } from "@/api";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/auth";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Compass, Home, Inbox, Search, X } from "lucide-react";
import HomePage from "./HomePage";
import ExplorePage from "@/features/explore/pages/ExplorePage";
import SearchPage from "@/features/search/pages/SearchPage";
import InboxPage from "@/features/inbox/pages/InboxPage";
import { HIERARCHY_QUERY_KEY, useHierarchy } from "@/features/hierarchy/useHierarchy";
import { hierarchyApi } from "@/features/hierarchy/hierarchyApi";
import type { HierarchyNode } from "@/features/hierarchy/types";
import { lifeAreas } from "@/features/hierarchy/model";

type WorkspaceView = "home" | "explore" | "search" | "inbox";
type CreateType = "life_area" | "subject" | "pursuit" | "activity" | "action";

function CreateDialog({ type, parent, areas, nodes, onClose, onSave, pending }: { type: CreateType; parent?: HierarchyNode; areas: HierarchyNode[]; nodes: HierarchyNode[]; onClose: () => void; onSave: (input: { type: CreateType; title: string; description: string; parentId: string; category: string }) => void; pending: boolean }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [parentId, setParentId] = useState(parent?.id ?? "");
  const [category, setCategory] = useState(parent && typeof parent.properties.category === "string" ? parent.properties.category : "other");
  const labels: Record<CreateType, string> = { life_area: "Life area", subject: "Subject", pursuit: "Pursuit", activity: "Activity", action: "Action / task" };
  const choices = type === "subject" || type === "pursuit" || type === "activity" ? areas : type === "action" ? nodes.filter((node) => node.type === "activity") : [];
  const selectedParent = parent ?? nodes.find((node) => node.id === parentId);
  const inheritedCategory = selectedParent?.properties.category;
  return <div className="fixed inset-0 z-50 grid place-items-center bg-[#1f2a2066] p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <form onSubmit={(event) => { event.preventDefault(); onSave({ type, title: title.trim(), description, parentId, category }); }} className="relative w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
      <button type="button" onClick={onClose} aria-label="Close dialog" className="absolute right-4 top-4 rounded-lg p-2 text-[#899187] hover:bg-[#f3f5f1]"><X size={17}/></button>
      <div><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Contextual capture</p><h2 className="mt-1 font-[Manrope] text-xl font-bold text-[#354137]">Create {labels[type].toLowerCase()}</h2><p className="mt-1 text-xs text-[#92998f]">{parent ? `Adding inside ${parent.title}` : "Add a record and place it in your hierarchy."}</p></div>
      <label className="block text-xs font-semibold text-[#667261]">Name<input autoFocus required value={title} onChange={(event) => setTitle(event.target.value)} className="mt-1 h-10 w-full rounded-lg border border-[#e3e9df] px-3 text-sm outline-[#9caf98]"/></label>
      <label className="block text-xs font-semibold text-[#667261]">Description<textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} className="mt-1 w-full rounded-lg border border-[#e3e9df] p-3 text-sm outline-[#9caf98]"/></label>
      {type !== "life_area" && !parent && <label className="block text-xs font-semibold text-[#667261]">Place in a life area{type === "action" ? " / activity" : ""}<select value={parentId} onChange={(event) => setParentId(event.target.value)} className="mt-1 h-10 w-full rounded-lg border border-[#e3e9df] bg-white px-3 text-sm"><option value="">Leave in Inbox</option>{choices.map((area) => <option key={area.id} value={area.id}>{area.title}</option>)}</select></label>}
      {(type === "activity" || type === "action") && <label className="block text-xs font-semibold text-[#667261]">Category<select value={type === "action" && typeof inheritedCategory === "string" ? inheritedCategory : category} onChange={(event) => setCategory(event.target.value)} disabled={type === "action" && typeof inheritedCategory === "string"} className="mt-1 h-10 w-full rounded-lg border border-[#e3e9df] bg-white px-3 text-sm disabled:bg-[#f4f6f2]"><option value="other">Other</option>{["reading","research","learning","exercise","development","creative","social","routine","outing"].map((item) => <option key={item} value={item}>{item[0].toUpperCase()+item.slice(1)}</option>)}</select></label>}
      <div className="flex justify-end gap-2 pt-2"><button type="button" onClick={onClose} className="h-9 rounded-lg border border-[#e3e9df] px-4 text-xs text-[#6f7c6d]">Cancel</button><button disabled={!title.trim() || pending} className="h-9 rounded-lg bg-[#506b59] px-4 text-xs font-semibold text-white disabled:opacity-50">{pending ? "Saving…" : "Save"}</button></div>
    </form>
  </div>;
}

export default function WorkspacePage() {
  const query = useHierarchy();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const client = useQueryClient();
  const [view, setView] = useState<WorkspaceView>("home");
  const [globalQuery, setGlobalQuery] = useState("");
  const [accountOpen, setAccountOpen] = useState(false);
  const [createState, setCreateState] = useState<{ type: CreateType; parent?: HierarchyNode } | null>(null);
  const [initialNode, setInitialNode] = useState<HierarchyNode | null>(null);
  const graph = query.data;
  const areas = useMemo(() => graph ? lifeAreas(graph) : [], [graph]);
  const routeNode = graph?.nodes.find((node) => node.id === searchParams.get("nodeId")) ?? null;
  const activeView = routeNode ? "explore" : view;
  const activeNode = routeNode ?? initialNode;
  const create = useMutation({
    mutationFn: async (input: { type: CreateType; title: string; description: string; parentId: string; category: string }) => {
      const parent = graph?.nodes.find((node) => node.id === input.parentId);
      const inheritedCategory = input.type === "action" && parent && typeof parent.properties.category === "string" ? parent.properties.category : input.category;
      const properties = input.type === "activity" || input.type === "action" ? { category: inheritedCategory } : {};
      const { node } = await hierarchyApi.createNode({ type: input.type, title: input.title, description: input.description || undefined, properties });
      if (parent) await hierarchyApi.createRelationship({ source_id: node.id, target_id: parent.id, type: "part of" });
      return node;
    },
    onSuccess: async (node) => {
      await client.invalidateQueries({ queryKey: HIERARCHY_QUERY_KEY });
      setCreateState(null);
      setInitialNode(node);
      setView("explore");
      if (searchParams.has("nodeId")) setSearchParams({});
    },
  });
  const assign = useMutation({
    mutationFn: ({ node, parent }: { node: HierarchyNode; parent: HierarchyNode }) =>
      hierarchyApi.createRelationship({ source_id: node.id, target_id: parent.id, type: "part of" }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: HIERARCHY_QUERY_KEY }); },
  });

  if (query.isPending) return <div className="grid min-h-[60vh] place-items-center text-sm text-[#899187]">Loading your memory…</div>;
  if (query.isError || !graph) {
    const permissionDenied = query.error instanceof ApiError && query.error.statusCode === 403;
    return <div className="mx-auto max-w-xl p-10 text-center"><h1 className="font-[Manrope] text-xl font-bold text-[#354137]">{permissionDenied ? "You don't have access to this workspace" : "Couldn't load your memory"}</h1><p className="mt-2 text-sm text-[#92998f]">{permissionDenied ? "Your account does not have permission to read these records. Ask an administrator to review your access." : "Your records are unchanged. Try loading them again."}</p>{!permissionDenied && <button onClick={() => query.refetch()} className="mt-4 rounded-lg bg-[#506b59] px-4 py-2 text-xs font-semibold text-white">Retry</button>}</div>;
  }

  const currentGraph = graph;
  function openNode(node: HierarchyNode) { const target = ["action", "task"].includes(node.type) ? currentGraph.nodes.find((candidate) => candidate.type === "activity" && currentGraph.relationships.some((edge) => edge.type === "part of" && edge.sourceId === node.id && edge.targetId === candidate.id)) ?? node : node; setInitialNode(target); setView("explore"); if (searchParams.has("nodeId")) setSearchParams({}); }
  const nav = [{ id: "home" as const, label: "Home", icon: Home }, { id: "explore" as const, label: "Explore", icon: Compass }, { id: "inbox" as const, label: "Inbox", icon: Inbox }];
  return <div className="min-h-[calc(100vh-4rem)] bg-[#f8f9f6] text-[#303a32]">
    <header className="sticky top-16 z-20 border-b border-[#e9ece6] bg-white/95 px-5 py-3 backdrop-blur sm:px-8">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3">
        <nav aria-label="PerOSna workspace" className="flex items-center gap-1 rounded-lg bg-[#f3f5f1] p-1">{nav.map(({ id, label, icon: Icon }) => <button key={id} onClick={() => { setView(id); setInitialNode(null); if (searchParams.has("nodeId")) setSearchParams({}); }} aria-current={activeView === id ? "page" : undefined} className={`inline-flex h-8 items-center gap-2 rounded-md px-3 text-xs ${activeView === id ? "bg-white font-semibold text-[#4f654f] shadow-sm" : "text-[#899187] hover:text-[#4f654f]"}`}><Icon size={14}/>{label}</button>)}</nav>
        <div className="ml-auto flex items-center gap-2"><label className="flex h-9 w-[min(42vw,290px)] items-center gap-2 rounded-lg border border-[#e9ece6] px-3 text-[#92998f]"><Search size={14}/><input value={globalQuery} onFocus={() => { setView("search"); if (searchParams.has("nodeId")) setSearchParams({}); }} onChange={(event) => { setGlobalQuery(event.target.value); setView("search"); if (searchParams.has("nodeId")) setSearchParams({}); }} placeholder="Search anything…" aria-label="Search all PerOSna" className="w-full bg-transparent text-xs text-[#354137] outline-none"/></label><button onClick={() => setCreateState({ type: "activity" })} className="h-9 rounded-lg bg-[#506b59] px-3 text-xs font-semibold text-white">+ Quick add</button><div className="relative"><button type="button" aria-label="Account menu" aria-expanded={accountOpen} onClick={() => setAccountOpen((open) => !open)} className="flex h-9 items-center gap-2 rounded-lg border border-[#e9ece6] bg-white px-3 text-xs font-semibold text-[#506b59]"><span className="grid h-6 w-6 place-items-center rounded-full bg-[#edf2eb] text-[10px]">{(user?.name ?? "U").trim().charAt(0).toUpperCase()}</span><span className="hidden max-w-32 truncate sm:inline">{user?.name ?? "Account"}</span></button>{accountOpen && <div role="menu" aria-label="Account" className="absolute right-0 top-11 z-40 min-w-44 rounded-xl border border-[#e9ece6] bg-white p-1.5 shadow-xl"><div className="border-b border-[#edf0ea] px-3 py-2"><p className="text-xs font-semibold text-[#354137]">{user?.name}</p><p className="mt-0.5 text-[11px] text-[#899187]">{user?.email}</p></div><Link role="menuitem" to="/settings" onClick={() => setAccountOpen(false)} className="block rounded-lg px-3 py-2 text-xs text-[#52604f] hover:bg-[#f3f5f1]">Settings</Link>{user?.permissions.includes("roles:manage") && <Link role="menuitem" to="/users" onClick={() => setAccountOpen(false)} className="block rounded-lg px-3 py-2 text-xs text-[#52604f] hover:bg-[#f3f5f1]">Users</Link>}<button role="menuitem" onClick={async () => { setAccountOpen(false); await logout(); navigate("/login", { replace: true }); }} className="block w-full rounded-lg px-3 py-2 text-left text-xs text-[#9b4545] hover:bg-[#fbf1ef]">Log out</button></div>}</div></div>
      </div>
    </header>
    {activeView === "home" && <HomePage graph={graph} onExplore={(node) => { setInitialNode(node ?? null); setView("explore"); }} onCreate={(type, parent) => setCreateState({ type, parent })}/>}
    {activeView === "explore" && <ExplorePage key={activeNode?.id ?? "root"} graph={graph} initialNode={activeNode} onCreate={(type, parent) => setCreateState({ type, parent })} onOpenNode={openNode}/>}
    {activeView === "search" && <SearchPage graph={graph} query={globalQuery} onQueryChange={setGlobalQuery} onOpen={(node) => { setGlobalQuery(""); openNode(node); }}/>}
    {activeView === "inbox" && <InboxPage graph={graph} onOpen={openNode} onAssign={(node, parent) => assign.mutate({ node, parent })}/>}
    {createState && <CreateDialog type={createState.type} parent={createState.parent} areas={areas} nodes={graph.nodes} pending={create.isPending} onClose={() => setCreateState(null)} onSave={(input) => create.mutate({ ...input, type: createState.type, parentId: createState.parent?.id ?? input.parentId })}/>}
  </div>;
}
