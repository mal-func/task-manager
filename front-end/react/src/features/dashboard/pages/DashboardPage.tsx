import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, ArrowLeft, ArrowRight, BookOpen, Check, Clock3, Compass,
  FolderKanban, GitBranch, Link2, ListTodo, Network, Plus, Search,
  Sparkles, Timer, Trash2, X, Zap,
} from "lucide-react";
import { memoryApi, type MemoryNode, type MemorySession } from "../api/memoryApi";

type View = "Home" | "Explore" | "Threads" | "Timeline" | "Inbox";
type GraphMode = "hierarchy" | "connections";
type Modal = "node" | "edit-node" | "relationship" | "finish-session" | "edit-session" | null;
const nodeTypes = ["life_area", "thing", "pursuit", "subject", "topic", "chapter", "project", "activity", "action", "task", "resource", "artifact", "moment", "idea", "person", "place", "event", "custom"];
const relationTypes = ["related to", "part of", "contains", "uses", "explains", "contradicts", "relevant to", "inspired by", "derived from", "continues", "references", "prerequisite for", "created during"];
const typeColors: Record<string,string> = {
  life_area:"#71957a", pursuit:"#7c8f79", subject:"#8980b7", topic:"#a49acb", project:"#c18d62",
  activity:"#6f9a9a", resource:"#7897b3", idea:"#c28b9c", person:"#ad986d",
  place:"#8097a8", event:"#9a8d78", task:"#779b80", thing:"#8d958c",
};
const typeIcon = (type:string) => {
  if (["subject","topic","idea"].includes(type)) return BookOpen;
  if (["project","pursuit"].includes(type)) return FolderKanban;
  if (type==="task") return ListTodo;
  if (type==="activity") return Activity;
  if (type==="resource") return BookOpen;
  return Sparkles;
};
const formatDate = (value:string) => new Date(value).toLocaleDateString(undefined,{day:"numeric",month:"short",year:"numeric"});
const relative = (value:string) => {
  const days=Math.floor((Date.now()-new Date(value).getTime())/86400000);
  if(days<=0)return "Today";
  if(days===1)return "Yesterday";
  if(days<7)return days+" days ago";
  if(days<30)return Math.floor(days/7)+" weeks ago";
  if(days<365)return Math.floor(days/30)+" months ago";
  return Math.floor(days/365)+" years ago";
};

export default function DashboardPage() {
  const client=useQueryClient();
  const graphQuery=useQuery({queryKey:["memory-graph"],queryFn:memoryApi.getGraph});
  const graph=graphQuery.data;
  const nodes=graph?.nodes??[];
  const relationships=graph?.relationships??[];
  const sessions=graph?.sessions??[];
  const [view,setView]=useState<View>("Home");
  const [selectedId,setSelectedId]=useState<string|null>(null);
  const [explorePath,setExplorePath]=useState<MemoryNode[]>([]);
  const [graphMode,setGraphMode]=useState<GraphMode>("hierarchy");
  const [typeFilter,setTypeFilter]=useState("all");
  const [captureParentId,setCaptureParentId]=useState<string|null>(null);
  const [modal,setModal]=useState<Modal>(null);
  const [search,setSearch]=useState("");
  const [nodeTitle,setNodeTitle]=useState("");
  const [nodeType,setNodeType]=useState("thing");
  const [customType,setCustomType]=useState("");
  const [nodeDescription,setNodeDescription]=useState("");
  const [sourceId,setSourceId]=useState("");
  const [targetId,setTargetId]=useState("");
  const [relationType,setRelationType]=useState("related to");
  const activeSession=sessions.find(s=>!s.endedAt)??null;
  const [pendingNodeId,setPendingNodeId]=useState<string|null>(null);
  const [sessionNotes,setSessionNotes]=useState("");
  const [nextStep,setNextStep]=useState("");
  const [sessionContext,setSessionContext]=useState("");
  const [editingSessionId,setEditingSessionId]=useState<string|null>(null);
  const [notice,setNotice]=useState("");
  const selected=nodes.find(n=>n.id===selectedId)??null;
  const selectedSessionsQuery=useInfiniteQuery({
    queryKey:["memory-sessions",selectedId],
    queryFn:({pageParam})=>memoryApi.getNodeSessions(selectedId as string,50,pageParam),
    initialPageParam:0,
    getNextPageParam:(lastPage)=>lastPage.pagination.offset+lastPage.sessions.length<lastPage.pagination.total
      ?lastPage.pagination.offset+lastPage.sessions.length:undefined,
    enabled:Boolean(selectedId),
  });
  const selectedSessions=selectedSessionsQuery.data?.pages.flatMap(page=>page.sessions)??sessions.filter(session=>session.nodeId===selectedId);
  const timelineQuery=useInfiniteQuery({
    queryKey:["memory-timeline"],
    queryFn:({pageParam})=>memoryApi.getSessions(50,pageParam),
    initialPageParam:0,
    getNextPageParam:(lastPage)=>lastPage.pagination.offset+lastPage.sessions.length<lastPage.pagination.total
      ?lastPage.pagination.offset+lastPage.sessions.length:undefined,
    enabled:view==="Timeline",
  });
  const timelineSessions=timelineQuery.data?.pages.flatMap(page=>page.sessions)??sessions;
  const currentParent=explorePath[explorePath.length-1]??null;
  const isChildOf=(nodeId:string,parentId:string)=>relationships.some(edge=>
    (edge.type==="part of"&&edge.sourceId===nodeId&&edge.targetId===parentId)||
    (edge.type==="contains"&&edge.sourceId===parentId&&edge.targetId===nodeId)
  );
  const childrenOf=(parentId:string)=>nodes.filter(node=>isChildOf(node.id,parentId));
  function navigateToNode(node:MemoryNode){
    const ancestors:MemoryNode[]=[];
    const visited=new Set<string>([node.id]);
    let cursor=node.id;
    while(true){
      const parentEdge=relationships.find(edge=>
        (edge.type==="part of"&&edge.sourceId===cursor)||
        (edge.type==="contains"&&edge.targetId===cursor)
      );
      if(!parentEdge)break;
      const parentId=parentEdge.type==="part of"?parentEdge.targetId:parentEdge.sourceId;
      if(visited.has(parentId))break;
      const parent=nodes.find(item=>item.id===parentId);
      if(!parent)break;
      visited.add(parentId);ancestors.unshift(parent);cursor=parentId;
    }
    setExplorePath([...ancestors,node]);setSelectedId(node.id);setView("Explore");setSearch("");setGraphMode("hierarchy");
  }
  function openNetwork(node:MemoryNode){
    setExplorePath(path=>[...path,node]);setSelectedId(node.id);setView("Explore");setSearch("");setTypeFilter("all");setGraphMode("hierarchy");
  }
  const rootAreas=nodes.filter(node=>node.type==="life_area"&&!relationships.some(edge=>
    (edge.type==="part of"&&edge.sourceId===node.id)||(edge.type==="contains"&&edge.targetId===node.id)
  ));
  const unclassifiedNodes=nodes.filter(node=>node.type!=="life_area"&&!relationships.some(edge=>
    (edge.type==="part of"&&edge.sourceId===node.id)||(edge.type==="contains"&&edge.targetId===node.id)
  ));
  const scopedNodes=currentParent?childrenOf(currentParent.id):rootAreas;
  const relatedIds=new Set<string>();
  if(currentParent){
    for(const child of scopedNodes){
      for(const edge of relationships){
        if(edge.type==="part of"||edge.type==="contains")continue;
        if(edge.sourceId===child.id&&edge.targetId!==currentParent.id)relatedIds.add(edge.targetId);
        if(edge.targetId===child.id&&edge.sourceId!==currentParent.id)relatedIds.add(edge.sourceId);
      }
    }
  }
  const contextualNodes=currentParent?nodes.filter(node=>relatedIds.has(node.id)&&!scopedNodes.some(child=>child.id===node.id)):[];
  const connectionNodes=currentParent?nodes.filter(node=>node.id===currentParent.id||relationships.some(edge=>
    (edge.sourceId===currentParent.id&&edge.targetId===node.id)||(edge.targetId===currentParent.id&&edge.sourceId===node.id)
  )):[];
  const graphNodes=graphMode==="connections"&&currentParent?connectionNodes:[...scopedNodes,...contextualNodes];
  const filtered=useMemo(()=>graphNodes.filter(n=>(typeFilter==="all"||n.type===typeFilter)&&(n.title+" "+n.type+" "+(n.description??"")).toLowerCase().includes(search.toLowerCase())),[graphNodes,search,typeFilter]);
  const descendantsOf=(rootId:string)=>{
    const found=new Set<string>();const queue=[rootId];
    while(queue.length){const parent=queue.shift()!;for(const child of childrenOf(parent)){if(!found.has(child.id)){found.add(child.id);queue.push(child.id);}}}
    return [...found].map(id=>nodes.find(node=>node.id===id)).filter((node):node is MemoryNode=>Boolean(node));
  };
  const areaMetrics=(area:MemoryNode)=>{
    const descendants=descendantsOf(area.id);
    const ids=new Set([area.id,...descendants.map(node=>node.id)]);
    const areaSessions=sessions.filter(session=>session.nodeId&&ids.has(session.nodeId));
    const latest=[area,...descendants].sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt))[0];
    return {total:descendants.length,direct:childrenOf(area.id).length,projects:descendants.filter(node=>["project","pursuit"].includes(node.type)).length,sessions:areaSessions.length,latest:latest?.updatedAt??area.updatedAt};
  };
  const networkNodes=currentParent?[currentParent,...filtered.filter(node=>node.id!==currentParent.id)]:filtered;
  const invalidate=()=>client.invalidateQueries({queryKey:["memory-graph"]});
  const createNode=useMutation({mutationFn:memoryApi.createNode,onSuccess:async({node})=>{
    if(captureParentId){
      await memoryApi.createRelationship({source_id:node.id,target_id:captureParentId,type:"part of"});
    }
    await invalidate();setSelectedId(node.id);setModal(null);setNodeTitle("");setNodeDescription("");setCaptureParentId(null);flash(captureParentId?"Added inside this area":"Added to your memory");
  }});
  const updateNode=useMutation({mutationFn:({id,...payload}:{id:string;type:string;title:string;description:string})=>memoryApi.updateNode(id,payload),onSuccess:async()=>{await invalidate();setModal(null);flash("Memory updated");}});
  const createRelationship=useMutation({mutationFn:memoryApi.createRelationship,onSuccess:async()=>{await invalidate();setModal(null);flash("Connection created");}});
  const deleteRelationship=useMutation({mutationFn:memoryApi.deleteRelationship,onSuccess:invalidate});
  const deleteNode=useMutation({mutationFn:memoryApi.deleteNode,onSuccess:async()=>{await invalidate();setSelectedId(null);flash("Item deleted");}});
  const startSession=useMutation({mutationFn:memoryApi.createSession,onSuccess:async()=>{await invalidate();flash("Session started");}});
  const finishSession=useMutation({mutationFn:({id,...payload}:{id:string;ended_at:string;notes:string;next_step:string})=>memoryApi.updateSession(id,payload),onSuccess:async()=>{await invalidate();await client.invalidateQueries({queryKey:["memory-sessions"]});setModal(null);setSessionNotes("");setNextStep("");setSessionContext("");flash("Context saved for next time");if(pendingNodeId){const next=nodes.find(n=>n.id===pendingNodeId);setPendingNodeId(null);if(next)startSession.mutate({node_id:next.id,title:next.title,started_at:new Date().toISOString(),context_before:next.description??undefined});}}});
  const updatePastSession=useMutation({mutationFn:({id,...payload}:{id:string;context_before:string;notes:string;next_step:string})=>memoryApi.updateSession(id,payload),onSuccess:async()=>{await invalidate();await client.invalidateQueries({queryKey:["memory-sessions",selectedId]});setModal(null);setEditingSessionId(null);flash("Re-entry context updated");}});
  function flash(message:string){setNotice(message);window.setTimeout(()=>setNotice(""),2400);}
  function openNodeModal(){setNodeTitle("");setNodeDescription("");setNodeType("thing");setCustomType("");setCaptureParentId(view==="Explore"?(currentParent?.id??null):null);setModal("node");}
  function openEditNode(){if(!selected)return;setNodeTitle(selected.title);setNodeDescription(selected.description??"");setNodeType(nodeTypes.includes(selected.type)?selected.type:"custom");setCustomType(nodeTypes.includes(selected.type)?"":selected.type);setModal("edit-node");}
  function openRelationshipModal(){setSourceId(selectedId??nodes[0]?.id??"");setTargetId(nodes.find(n=>n.id!==selectedId)?.id??"");setRelationType("related to");setModal("relationship");}
  function beginSession(node:MemoryNode){
    if(activeSession){if(activeSession.nodeId===node.id)return;setPendingNodeId(node.id);setModal("finish-session");return;}
    const previous=node.id===selectedId?selectedSessions[0]:sessions.find(session=>session.nodeId===node.id&&session.endedAt);
    const resumeContext=previous?.nextStep||previous?.contextBefore||previous?.notes||node.description||undefined;
    startSession.mutate({node_id:node.id,title:node.title,started_at:new Date().toISOString(),context_before:resumeContext});
  }
  function openReentryEditor(session:MemorySession){
    setEditingSessionId(session.id);setSessionContext(session.contextBefore??"");setSessionNotes(session.notes??"");setNextStep(session.nextStep??"");setModal("edit-session");
  }
  const recentNodes=[...nodes].sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt)).slice(0,5);
  const recentSessions=[...sessions].slice(0,5);
  const activeThreads=nodes.filter(n=>["pursuit","project","subject","activity"].includes(n.type));
  const selectedEdges=selected?relationships.filter(e=>e.sourceId===selected.id||e.targetId===selected.id):[];

  const nodePosition=(index:number,total:number)=>{
    if(index===0)return {x:50,y:50};
    const angle=(-Math.PI/2)+((index-1)/Math.max(1,total-1))*Math.PI*2;
    const radius=total<=5?29:total<=9?36:41;
    return {x:50+Math.cos(angle)*radius,y:50+Math.sin(angle)*radius};
  };
  if(graphQuery.isPending)return <div className="memory-app"><div className="memory-loading"><div className="memory-spinner"/><span>Opening your memory…</span></div></div>;
  if(graphQuery.isError)return <div className="memory-app"><div className="memory-error"><h2>Couldn't load your memory</h2><p>{graphQuery.error.message}</p><button className="m-primary" onClick={()=>graphQuery.refetch()}>Try again</button></div></div>;
  return <div className="memory-app">
    <aside className="memory-sidebar">
      <div className="memory-brand"><div className="memory-mark"><Network size={19}/></div><div><b>PerOSna</b><small>YOUR PERSONAL MEMORY</small></div></div>
      <div className="memory-nav-label">YOUR SPACE</div>
      <nav>{([{name:"Home",icon:Activity},{name:"Explore",icon:Compass},{name:"Threads",icon:GitBranch},{name:"Timeline",icon:Clock3},{name:"Inbox",icon:Plus}] as const).map(item=><button key={item.name} className={view===item.name?"active":""} onClick={()=>{setView(item.name);setSelectedId(null);setGraphMode("hierarchy");if(item.name==="Explore")setExplorePath([]);}}><item.icon size={17}/>{item.name}</button>)}</nav>
      <div className="memory-sidebar-bottom"><div className="memory-thought"><Sparkles size={16}/><b>Nothing needs to be perfectly organized.</b><span>Capture it now. Connect it when it makes sense.</span></div><div className="memory-user"><div className="memory-avatar">M</div><div><b>Your workspace</b><small>Personal memory</small></div></div></div>
    </aside>
    <main className="memory-main">
      <header className="memory-topbar"><div className="memory-breadcrumb">PerOSna <span>/</span> {view}</div><div className="memory-top-actions"><label className="memory-search"><Search size={15}/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Find anything…"/></label><button className="m-primary" onClick={openNodeModal}><Plus size={15}/> Capture</button></div></header>
      <div className="memory-content">
        {view==="Home"&&<><div className="memory-welcome"><div><div className="m-eyebrow">YOUR PERSONAL MEMORY</div><h1>Pick up any thread.</h1><p>Your pursuits, ideas and unfinished thoughts — kept in context, ready when you are.</p></div><button className="m-primary" onClick={openNodeModal}><Plus size={16}/> Capture something</button></div>
          <div className="memory-home-grid"><section className="memory-main-col">
            <div className="m-section-head"><div><div className="m-eyebrow">RETURN TO SOMETHING</div><h2>Threads you can pick up</h2><p>There is no limit to how many things you can keep alive.</p></div><button className="m-link" onClick={()=>setView("Threads")}>All threads <ArrowRight size={14}/></button></div>
            {activeThreads.length===0?<Empty title="Your first thread starts here" text="Add a pursuit, subject, project or anything you want to keep track of. It doesn't need a predefined structure." action="Create your first item" onAction={openNodeModal}/>:<div className="memory-thread-list">{activeThreads.slice(0,6).map(n=><button key={n.id} className="memory-thread-row" onClick={()=>{navigateToNode(n);}}><span className="m-node-dot" style={{background:typeColors[n.type]??typeColors.thing}}/><span className="m-thread-copy"><b>{n.title}</b><small>{n.type} · Updated {relative(n.updatedAt)}</small></span><ArrowRight size={15}/></button>)}</div>}
            <div className="m-section-head m-space-top"><div><div className="m-eyebrow">RECENTLY TOUCHED</div><h2>Recent memory</h2><p>Things you've added or returned to recently.</p></div><button className="m-link" onClick={()=>setView("Explore")}>Explore all <ArrowRight size={14}/></button></div>
            <div className="memory-recent-grid">{recentNodes.slice(0,4).map(n=><button key={n.id} className="memory-recent-card" onClick={()=>{navigateToNode(n);}}><span className="m-card-type" style={{color:typeColors[n.type]??typeColors.thing}}>{n.type}</span><b>{n.title}</b><small>{relative(n.updatedAt)}</small></button>)}</div>
          </section><aside className="memory-home-aside"><div className="m-side-card"><div className="m-eyebrow">YOUR MEMORY</div><div className="m-stats"><div><b>{nodes.length}</b><span>Things</span></div><div><b>{relationships.length}</b><span>Connections</span></div><div><b>{sessions.length}</b><span>Sessions</span></div></div><div className="m-card-rule"/><p>Let your memory grow naturally. You can connect things now or later.</p></div><div className="m-side-card"><div className="m-side-title"><div><div className="m-eyebrow">RECENT SESSIONS</div><h3>Where you left off</h3></div><Clock3 size={17}/></div>{recentSessions.length===0?<p className="m-muted">Your sessions and re-entry notes will appear here.</p>:recentSessions.map(s=><button className="m-session-row" key={s.id} onClick={()=>{if(s.nodeId){const node=nodes.find(item=>item.id===s.nodeId);if(node)navigateToNode(node);}}}><b>{s.title}</b><small>{formatDate(s.startedAt)}{s.nextStep?" · Next: "+s.nextStep:""}</small></button>)}</div><div className="m-gentle"><Zap size={17}/><b>Follow curiosity.</b><span>Nothing here needs to be finished to be worth keeping.</span></div></aside></div>
        </>}
        {view==="Explore"&&<><div className="memory-view-heading"><div><div className="m-eyebrow">YOUR CONNECTED MEMORY</div><h1>Explore</h1><p>Move between things and follow the connections that matter.</p></div><div className="memory-heading-actions"><button className="m-secondary" onClick={openRelationshipModal} disabled={nodes.length<2}><Link2 size={15}/> Connect</button><button className="m-primary" onClick={openNodeModal}><Plus size={15}/> Add item</button></div></div>
          <div className="memory-explore-layout"><section className="memory-graph-panel">
            <div className="memory-panel-head"><div><b>{graphMode==="connections"&&selected?"Connections around "+selected.title:currentParent?currentParent.title:"Life areas"}</b><small>{filtered.length} items in this view · {relationships.length} total connections</small></div><span><button className={graphMode==="hierarchy"?"m-link":"m-secondary"} onClick={()=>{setGraphMode("hierarchy");setTypeFilter("all");}}>Hierarchy</button><button className={graphMode==="connections"?"m-link":"m-secondary"} onClick={()=>{setGraphMode("connections");setTypeFilter("all");}} disabled={!selected}>Connections</button><select aria-label="Filter graph by type" value={typeFilter} onChange={event=>setTypeFilter(event.target.value)}><option value="all">All types</option>{Array.from(new Set(graphNodes.map(node=>node.type))).sort().map(type=><option key={type} value={type}>{type.replace("_"," ")}</option>)}</select></span></div>
            <div className="memory-hierarchy-crumbs"><button onClick={()=>{setExplorePath([]);setSelectedId(null);setGraphMode("hierarchy");}}>Life areas</button>{explorePath.map((item,index)=><span key={item.id}> / <button onClick={()=>{setExplorePath(explorePath.slice(0,index+1));setSelectedId(item.id);setGraphMode("hierarchy");}}>{item.title}</button></span>)}</div>
            {!currentParent?<div className="memory-area-list">{filtered.map(area=>{const metrics=areaMetrics(area);return <button className="memory-area-card" key={area.id} onClick={()=>openNetwork(area)}><span className="memory-area-icon" style={{background:typeColors[area.type]??typeColors.thing}}><Network size={18}/></span><span className="memory-area-main"><b>{area.title}</b><small>{area.description||"A space for the things connected to this part of your life."}</small><span className="memory-area-meta"><span><strong>{metrics.total}</strong> nodes</span><span><strong>{metrics.direct}</strong> direct items</span><span><strong>{metrics.projects}</strong> pursuits & projects</span><span><strong>{metrics.sessions}</strong> sessions</span></span><span className="memory-area-updated">Updated {relative(metrics.latest)}</span></span><ArrowRight size={17}/></button>;})}{filtered.length===0&&<Empty title={search?"No matching life areas":"Your life map starts here"} text={search?"Try another search term.":"Create a few broad areas such as Research, Work, Health or Personal interests. Keep this overview intentionally small."} action="Create a life area" onAction={()=>{setNodeType("life_area");setNodeTitle("");setNodeDescription("");setCaptureParentId(null);setModal("node");}}/>}</div>
            :filtered.length===0?<Empty title={search?"No matching nodes":"This network is quiet"} text={search?"Try another search term.":"Add a child node or connect this area to something relevant. The network will expand as you add memories."} action="Add something here" onAction={openNodeModal}/>:<div className="memory-network-stage" key={currentParent.id}><div className="memory-network-hint"><span className="memory-network-pulse"/>{networkNodes.length-1} nearby items · Select a node to open its network</div><div className="memory-map memory-network-map" style={{minHeight:Math.max(500,Math.ceil(networkNodes.length/5)*110)}}><svg className="memory-map-lines" viewBox="0 0 100 100" preserveAspectRatio="none">{relationships.map(edge=>{const a=networkNodes.findIndex(node=>node.id===edge.sourceId);const b=networkNodes.findIndex(node=>node.id===edge.targetId);if(a<0||b<0)return null;const p1=nodePosition(a,networkNodes.length),p2=nodePosition(b,networkNodes.length);return <line className={edge.type==="part of"||edge.type==="contains"?"hierarchy-edge":"cross-edge"} key={edge.id} x1={p1.x+"%"} y1={p1.y+"%"} x2={p2.x+"%"} y2={p2.y+"%"}><title>{edge.type}</title></line>;})}</svg>{networkNodes.map((node,index)=>{const pos=nodePosition(index,networkNodes.length);const Icon=typeIcon(node.type);const isCenter=index===0;return <button key={node.id} className={"memory-map-node memory-network-node "+(isCenter?"network-center ":"")+(selectedId===node.id?"selected":"")} style={{left:pos.x+"%",top:pos.y+"%",borderColor:typeColors[node.type]??typeColors.thing, animationDelay:index*45+"ms"}} onClick={()=>{if(!isCenter)navigateToNode(node);else setSelectedId(node.id);}}><span style={{background:typeColors[node.type]??typeColors.thing}}><Icon size={isCenter?19:16}/></span><b>{node.title}</b><small>{isCenter?"YOU ARE HERE":node.type.replace("_"," ")}</small>{!isCenter&&<i className="memory-node-open">Open network</i>}</button>;})}</div></div>}</section>
            <aside className="memory-detail-panel">{selected?<><div className="memory-detail-top"><button className="m-back" onClick={()=>{setSelectedId(null);setGraphMode("hierarchy");}}><ArrowLeft size={14}/> All items</button><div><button className="m-icon-button" onClick={openEditNode} title="Edit item">Edit</button><button className="m-icon-button" onClick={()=>deleteNode.mutate(selected.id)} title="Delete item"><Trash2 size={15}/></button></div></div><div className="m-detail-type" style={{color:typeColors[selected.type]??typeColors.thing}}>{selected.type}</div>{explorePath.length>0&&<div className="m-muted">In {explorePath.map(item=>item.title).join(" / ")}</div>}<h2>{selected.title}</h2><p className="m-detail-description">{selected.description||"No description yet. Add a little context to make returning to this easier."}</p>{selectedSessions[0]&&(selectedSessions[0].nextStep||selectedSessions[0].contextBefore||selectedSessions[0].notes)&&<div className="m-reentry-card"><b>Where you left off</b>{selectedSessions[0].nextStep&&<p><strong>Next:</strong> {selectedSessions[0].nextStep}</p>}{selectedSessions[0].contextBefore&&<p><strong>Context:</strong> {selectedSessions[0].contextBefore}</p>}{selectedSessions[0].notes&&<p><strong>Last session:</strong> {selectedSessions[0].notes}</p>}<button className="m-link" onClick={()=>openReentryEditor(selectedSessions[0])}>Edit re-entry context</button></div>}<button className="m-primary m-resume" onClick={()=>beginSession(selected)} disabled={activeSession?.nodeId===selected.id||startSession.isPending}><Timer size={15}/>{activeSession?.nodeId===selected.id?"Session in progress":activeSession?"Switch to this thread":"Start a session"}</button>{activeSession&&<p className="m-active-session">Session in progress: {activeSession.title}</p>}<div className="m-detail-section"><div className="m-detail-heading"><b>Connections</b><button onClick={openRelationshipModal}><Plus size={14}/> Connect</button></div>{selectedEdges.length===0?<p className="m-muted">No connections yet. Connect this to a subject, resource, project or anything relevant.</p>:selectedEdges.map(e=>{const other=nodes.find(n=>n.id===(e.sourceId===selected.id?e.targetId:e.sourceId));return other?<div className="m-connection" key={e.id}><span className="m-node-dot" style={{background:typeColors[other.type]??typeColors.thing}}/><div><button className="m-link" onClick={()=>navigateToNode(other)}>{other.title}</button><small>{e.type}</small></div><button onClick={()=>deleteRelationship.mutate(e.id)} title="Remove connection"><X size={13}/></button></div>:null;})}</div><div className="m-detail-section"><b>Recent sessions</b>{selectedSessionsQuery.isPending?<p className="m-muted">Loading session history…</p>:selectedSessions.length===0?<p className="m-muted">No sessions recorded yet.</p>:selectedSessions.map(s=><div className="m-past-session" key={s.id}><time>{formatDate(s.startedAt)}</time><b>{s.title}</b>{s.contextBefore&&<p>Context: {s.contextBefore}</p>}{s.notes&&<p>{s.notes}</p>}{s.nextStep&&<small>Next: {s.nextStep}</small>}<button className="m-link" onClick={()=>openReentryEditor(s)}>Edit context</button></div>)}{selectedSessionsQuery.hasNextPage&&<button className="m-link" onClick={()=>selectedSessionsQuery.fetchNextPage()} disabled={selectedSessionsQuery.isFetchingNextPage}>{selectedSessionsQuery.isFetchingNextPage?"Loading…":"Load older sessions"}</button>}</div><div className="m-detail-footer"><span>Updated {relative(selected.updatedAt)}</span><button onClick={()=>deleteNode.mutate(selected.id)}>Delete item</button></div></>:<div className="memory-detail-empty"><Network size={25}/><b>Select something to explore</b><p>Its description, connections and previous sessions will appear here.</p><button className="m-secondary" onClick={openNodeModal}><Plus size={14}/> Add a new item</button></div>}</aside></div>
        </>}
        {view==="Threads"&&<><div className="memory-view-heading"><div><div className="m-eyebrow">ONGOING PURSUITS</div><h1>Threads</h1><p>Keep many interests alive without forcing them into a priority queue.</p></div><button className="m-primary" onClick={openNodeModal}><Plus size={15}/> New thread</button></div><div className="memory-thread-grid">{activeThreads.map(n=><button className="memory-thread-card" key={n.id} onClick={()=>navigateToNode(n)}><span className="m-card-type" style={{color:typeColors[n.type]??typeColors.thing}}>{n.type}</span><b>{n.title}</b><p>{n.description||"No context added yet."}</p><small>Updated {relative(n.updatedAt)} <ArrowRight size={13}/></small></button>)}</div>{activeThreads.length===0&&<Empty title="No threads yet" text="Create a pursuit, subject, project or activity. You can keep as many going as you like." action="Create a thread" onAction={openNodeModal}/>}</>}
        {view==="Inbox"&&<><div className="memory-view-heading"><div><div className="m-eyebrow">UNSORTED CAPTURES</div><h1>Inbox</h1><p>Things you've captured but haven't placed in a life area yet.</p></div><button className="m-primary" onClick={openNodeModal}><Plus size={15}/> Capture</button></div>{unclassifiedNodes.length===0?<Empty title="Inbox is clear" text="New captures without a parent will appear here. Nothing needs to be organized immediately." action="Capture something" onAction={openNodeModal}/>:<div className="memory-thread-grid">{unclassifiedNodes.map(n=><button className="memory-thread-card" key={n.id} onClick={()=>{navigateToNode(n);}}><span className="m-card-type">{n.type}</span><b>{n.title}</b><p>{n.description||"No context added yet."}</p><small>Captured {relative(n.createdAt)} <ArrowRight size={13}/></small></button>)}</div>}</>}
        {view==="Timeline"&&<><div className="memory-view-heading"><div><div className="m-eyebrow">YOUR HISTORY</div><h1>Timeline</h1><p>Previous sessions and the context you left behind.</p></div></div>{timelineQuery.isPending?<p className="m-muted">Loading your history…</p>:timelineSessions.length===0?<Empty title="Your history starts with a session" text="Start a session from any item. When you finish, save what happened and what you want to remember for next time." action="Explore your memory" onAction={()=>setView("Explore")}/>:<><div className="memory-timeline">{timelineSessions.map(s=><div className="memory-timeline-entry" key={s.id}><time>{formatDate(s.startedAt)}</time><i/><section><b>{s.title}</b><small>{s.endedAt? "Session completed":"Session started"} · {relative(s.startedAt)}</small>{s.contextBefore&&<p>Before: {s.contextBefore}</p>}{s.notes&&<p>{s.notes}</p>}{s.nextStep&&<div className="m-next-step">Re-entry point: {s.nextStep}</div>}{s.nodeId&&<button onClick={()=>{const node=nodes.find(item=>item.id===s.nodeId);if(node)navigateToNode(node);}}>Open connected item <ArrowRight size={13}/></button>}</section></div>)}</div>{timelineQuery.hasNextPage&&<button className="m-link" onClick={()=>timelineQuery.fetchNextPage()} disabled={timelineQuery.isFetchingNextPage}>{timelineQuery.isFetchingNextPage?"Loading…":"Load older history"}</button>}</>}</>}
      </div>
    </main>
    {modal&&<div className="m-modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)setModal(null);}}><form className="m-modal" onSubmit={e=>{e.preventDefault();if(modal==="node")createNode.mutate({type:nodeType==="custom"?customType.trim():nodeType,title:nodeTitle.trim(),description:nodeDescription.trim()||undefined});if(modal==="edit-node"&&selected)updateNode.mutate({id:selected.id,type:nodeType==="custom"?customType.trim():nodeType,title:nodeTitle.trim(),description:nodeDescription.trim()});if(modal==="relationship")createRelationship.mutate({source_id:sourceId,target_id:targetId,type:relationType});if(modal==="finish-session"&&activeSession)finishSession.mutate({id:activeSession.id,ended_at:new Date().toISOString(),notes:sessionNotes,next_step:nextStep});if(modal==="edit-session"&&editingSessionId)updatePastSession.mutate({id:editingSessionId,context_before:sessionContext,notes:sessionNotes,next_step:nextStep});}}><button type="button" className="m-modal-close" onClick={()=>setModal(null)}><X size={17}/></button>
      {(modal==="node"||modal==="edit-node")&&<><div className="m-eyebrow">{modal==="node"?"QUICK CAPTURE":"EDIT MEMORY"}</div><h2>{modal==="node"?"Add something to your memory":"Update this memory"}</h2><p className="m-modal-intro">{modal==="node"?"It doesn't need a parent, category or complete structure. Just capture it.":"Change its context or type. Its connections and history will stay intact."}</p><label>What is it called?<input autoFocus value={nodeTitle} onChange={e=>setNodeTitle(e.target.value)} placeholder="e.g. Guitar, Robotics, a book, an idea…" required/></label><label>What kind of thing is it?<select value={nodeType} onChange={e=>setNodeType(e.target.value)}>{nodeTypes.map(t=><option key={t} value={t}>{t==="thing"?"Unclassified thing":t==="life_area"?"Life area":t[0].toUpperCase()+t.slice(1)}</option>)}</select></label>{captureParentId&&<p className="m-modal-intro">This will be placed inside {nodes.find(n=>n.id===captureParentId)?.title??"the current area"}.</p>}{nodeType==="custom"&&<label>Custom type<input value={customType} onChange={e=>setCustomType(e.target.value)} placeholder="e.g. Recipe, Instrument, Course…" required/></label>}<label>A little context <span>Optional</span><textarea value={nodeDescription} onChange={e=>setNodeDescription(e.target.value)} placeholder="What do you want to remember about it?" rows={3}/></label><div className="m-modal-actions"><button type="button" className="m-secondary" onClick={()=>setModal(null)}>Cancel</button><button className="m-primary" disabled={!nodeTitle.trim()||(nodeType==="custom"&&!customType.trim())||createNode.isPending||updateNode.isPending}>{modal==="node"?"Save to memory":"Save changes"}</button></div></>}
      {modal==="relationship"&&<><div className="m-eyebrow">MAKE A CONNECTION</div><h2>How are these things related?</h2><p className="m-modal-intro">Connections are flexible. Nothing needs to live inside anything else.</p><label>From<select value={sourceId} onChange={e=>setSourceId(e.target.value)}>{nodes.map(n=><option key={n.id} value={n.id}>{n.title}</option>)}</select></label><label>Relationship<select value={relationType} onChange={e=>setRelationType(e.target.value)}>{relationTypes.map(t=><option key={t} value={t}>{t}</option>)}</select></label><label>To<select value={targetId} onChange={e=>setTargetId(e.target.value)}>{nodes.filter(n=>n.id!==sourceId).map(n=><option key={n.id} value={n.id}>{n.title}</option>)}</select></label><div className="m-modal-actions"><button type="button" className="m-secondary" onClick={()=>setModal(null)}>Cancel</button><button className="m-primary" disabled={!sourceId||!targetId||sourceId===targetId||createRelationship.isPending}>Create connection</button></div></>}
      {modal==="edit-session"&&<><div className="m-eyebrow">EDIT RE-ENTRY CONTEXT</div><h2>Preserve the thread</h2><p className="m-modal-intro">Update what you were doing, what you learned and where you want to continue. This edits the saved session context without changing its history.</p><label>What were you doing?<textarea rows={3} value={sessionContext} onChange={e=>setSessionContext(e.target.value)} placeholder="The context you want to remember…"/></label><label>What happened in that session?<textarea rows={3} value={sessionNotes} onChange={e=>setSessionNotes(e.target.value)} placeholder="Notes and discoveries…"/></label><label>Where should you pick up next time?<textarea rows={2} value={nextStep} onChange={e=>setNextStep(e.target.value)} placeholder="A page, an idea, a next action…"/></label><div className="m-modal-actions"><button type="button" className="m-secondary" onClick={()=>setModal(null)}>Cancel</button><button className="m-primary" disabled={updatePastSession.isPending}>Save context</button></div></>}
      {modal==="finish-session"&&<><div className="m-eyebrow">SAVE YOUR CONTEXT</div><h2>What should future-you know?</h2><p className="m-modal-intro">A few words now can make it much easier to return later.</p><label>What did you work on?<textarea rows={3} value={sessionNotes} onChange={e=>setSessionNotes(e.target.value)} placeholder="What happened in this session?"/></label><label>Where should you pick up next time?<textarea rows={2} value={nextStep} onChange={e=>setNextStep(e.target.value)} placeholder="A page, an idea, a next action…"/></label><div className="m-modal-actions"><button type="button" className="m-secondary" onClick={()=>setModal(null)}>Keep session open</button><button className="m-primary">Save context</button></div></>}
    </form></div>}
    {activeSession&&<div className="m-session-bar"><span className="m-live-dot"/><div><b>{activeSession.title}</b><small>Session in progress</small></div><button className="m-primary" onClick={()=>setModal("finish-session")}><Check size={14}/> Finish & save context</button></div>}
    {notice&&<div className="m-toast"><Check size={15}/>{notice}</div>}
  </div>;
}

function Empty({title,text,action,onAction}:{title:string;text:string;action:string;onAction:()=>void}) {
  return <div className="memory-empty"><div><Sparkles size={20}/></div><h3>{title}</h3><p>{text}</p><button className="m-primary" onClick={onAction}>{action} <ArrowRight size={14}/></button></div>;
}
