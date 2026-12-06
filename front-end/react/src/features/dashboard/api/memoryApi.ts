import { apiClient } from "@/api";

export type MemoryNodeType = "life_area" | "subject" | "activity" | "task" | "resource" | "thing" | "pursuit" | "project" | "topic" | "chapter" | "action" | "artifact" | "moment" | "idea" | "person" | "place" | "event";
export interface MemoryNode { id:string; type:string; title:string; description:string|null; properties:Record<string,unknown>; status:string|null; createdAt:string; updatedAt:string; }
export interface MemoryRelationship { id:string; sourceId:string; targetId:string; type:string; properties:Record<string,unknown>; createdAt:string; }
export interface MemorySession { id:string; nodeId:string|null; title:string; startedAt:string; endedAt:string|null; contextBefore:string|null; notes:string|null; nextStep:string|null; createdAt:string; timerState:"active"|"paused"|"break"|"completed"; stateStartedAt:string|null; accumulatedSeconds:number; breakSeconds:number; breakStartedAt:string|null; }
export interface TimerState { active:MemorySession; paused:MemorySession[]; }
export interface MemoryGraph { nodes:MemoryNode[]; relationships:MemoryRelationship[]; sessions:MemorySession[]; }
export interface MemorySessionPage { sessions:MemorySession[]; pagination:{limit:number;offset:number;total:number}; }
export const memoryApi = {
 getGraph:()=>apiClient.get<MemoryGraph>("/memory/graph"),
 createNode:(payload:{type:string;title:string;description?:string;properties?:Record<string,unknown>;status?:string|null})=>apiClient.post<{node:MemoryNode}>("/memory/nodes",payload),
 updateNode:(id:string,payload:Partial<Pick<MemoryNode,"type"|"title"|"description"|"properties"|"status">>)=>apiClient.patch<{node:MemoryNode}>("/memory/nodes/"+id,payload),
 deleteNode:(id:string)=>apiClient.delete<{deleted:boolean;id:string}>("/memory/nodes/"+id),
 createRelationship:(payload:{source_id:string;target_id:string;type:string})=>apiClient.post<{relationship:MemoryRelationship}>("/memory/relationships",payload),
 deleteRelationship:(id:string)=>apiClient.delete<{deleted:boolean;id:string}>("/memory/relationships/"+id),
 createSession:(payload:{node_id?:string;title:string;started_at:string;context_before?:string})=>apiClient.post<{session:MemorySession}>("/memory/sessions",payload),
 getSessions:(limit=50,offset=0)=>apiClient.get<MemorySessionPage>("/memory/sessions?limit="+limit+"&offset="+offset),
 getNodeSessions:(nodeId:string,limit=50,offset=0)=>apiClient.get<MemorySessionPage>("/memory/nodes/"+nodeId+"/sessions?limit="+limit+"&offset="+offset),
 updateSession:(id:string,payload:{context_before?:string;ended_at?:string;notes?:string;next_step?:string})=>apiClient.patch<{session:MemorySession}>("/memory/sessions/"+id,payload),
 getTimer:()=>apiClient.get<TimerState>("/memory/timer"),
 startTimer:(node_id?:string|null)=>apiClient.post<{session:MemorySession}>("/memory/timer/start",{node_id:node_id??null}),
 startBreak:()=>apiClient.post<{session:MemorySession}>("/memory/timer/break",{}),
 resumeTimer:()=>apiClient.post<{session:MemorySession}>("/memory/timer/resume",{}),
 stopTimer:()=>apiClient.post<{session:MemorySession}>("/memory/timer/stop",{}),
};
