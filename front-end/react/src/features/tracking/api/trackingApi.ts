import { apiClient } from "@/api/client/apiClient";
import type { FocusGroup, SessionMode, TrackingMetrics, TrackingSession, TrackingState } from "../contracts";
const key=()=>globalThis.crypto?.randomUUID?.()??`ui-${Date.now()}-${Math.random().toString(36).slice(2)}`;
const options=()=>({headers:{"Idempotency-Key":key()}});
interface TrackingStateResponse extends Omit<TrackingState,"focusGroup">{currentFocusGroup:FocusGroup|null;focusGroup?:FocusGroup|null;}
export const trackingApi={
 getState:async()=>{
  const data=await apiClient.get<TrackingStateResponse>("/tracking/state");
  if(!data.serverNow)throw new Error("Tracking API must return serverNow for authoritative timer recovery.");
  return {...data,focusGroup:data.currentFocusGroup??data.focusGroup??null} as TrackingState;
 },
 getSessions:(params:{from?:string;to?:string;nodeId?:string;status?:string}={})=>apiClient.get<{sessions:TrackingSession[]}>("/tracking/sessions",params),
 metrics:(params:{from:string;to:string})=>apiClient.get<TrackingMetrics>("/tracking/metrics",params),
 start:(payload:{nodeId:string|null;title?:string;mode:SessionMode;focusGroupId?:string|null;persistentBackground?:boolean})=>apiClient.post<{sessionId:string}>("/tracking/sessions/start",{node_id:payload.nodeId,title:payload.title,mode:payload.mode,focus_group_id:payload.mode==="focus"?(payload.focusGroupId??null):null,persistent_background:payload.persistentBackground??false},options()),
 pause:(id:string)=>apiClient.post<{sessionId:string;transition:"pause"}>(`/tracking/sessions/${id}/pause`,{},options()),
 resume:(id:string,mode:SessionMode)=>apiClient.post<{sessionId:string;transition:"resume"}>(`/tracking/sessions/${id}/resume`,{mode},options()),
 setMode:(id:string,mode:SessionMode)=>apiClient.post<{sessionId:string;transition:"set-mode"}>(`/tracking/sessions/${id}/set-mode`,{mode},options()),
 complete:(id:string)=>apiClient.post<{sessionId:string;transition:"complete"}>(`/tracking/sessions/${id}/complete`,{},options()),
 correct:(id:string,payload:{segments:Array<{mode:SessionMode;startedAt:string;endedAt:string}>;reason:string})=>apiClient.post<{sessionId:string;corrected:true}>(`/tracking/sessions/${id}/correct`,{segments:payload.segments.map(s=>({mode:s.mode,started_at:s.startedAt,ended_at:s.endedAt})),reason:payload.reason},options()),
 review:(id:string)=>apiClient.post<{sessionId:string;reviewed:true}>(`/tracking/sessions/${id}/review`,{},options()),
 currentFocusGroup:()=>apiClient.get<{focusGroup:FocusGroup|null}>("/tracking/focus-groups/current"),
 createFocusGroup:(title:string)=>apiClient.post<{focusGroupId:string}>("/tracking/focus-groups",{title},options()),
 addToFocusGroup:(groupId:string,sessionId:string)=>apiClient.post<{focusGroupId:string;sessionIds:string[]}>(`/tracking/focus-groups/${groupId}/members`,{session_ids:[sessionId]},options()),
 removeFromFocusGroup:(groupId:string,sessionId:string)=>apiClient.delete<{focusGroupId:string;sessionId:string;removed:true}>(`/tracking/focus-groups/${groupId}/members/${sessionId}`),
 closeFocusGroup:(groupId:string)=>apiClient.post<{focusGroupId:string;closed:true}>(`/tracking/focus-groups/${groupId}/close`,{},options()),
};
