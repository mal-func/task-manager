import { apiClient } from "@/api/client/apiClient";
import type { FocusGroup, SessionMode, TrackingSession, TrackingState } from "../contracts";
const key=()=>globalThis.crypto?.randomUUID?.()??`ui-${Date.now()}-${Math.random().toString(36).slice(2)}`;
export const trackingApi={
 getState:()=>apiClient.get<TrackingState>("/tracking/state"),
 getSessions:(params:{from?:string;to?:string;nodeId?:string;status?:string}={})=>apiClient.get<{sessions:TrackingSession[]}>("/tracking/sessions",params),
 start:(payload:{nodeId:string|null;title?:string;mode:SessionMode;focusGroupId?:string|null})=>apiClient.post<{session:TrackingSession}>("/tracking/sessions/start",{...payload,idempotencyKey:key()}),
 pause:(id:string)=>apiClient.post<{session:TrackingSession}>(`/tracking/sessions/${id}/pause`,{idempotencyKey:key()}),
 resume:(id:string,mode:SessionMode)=>apiClient.post<{session:TrackingSession}>(`/tracking/sessions/${id}/resume`,{mode,idempotencyKey:key()}),
 setMode:(id:string,mode:SessionMode)=>apiClient.post<{session:TrackingSession}>(`/tracking/sessions/${id}/set-mode`,{mode,idempotencyKey:key()}),
 complete:(id:string)=>apiClient.post<{session:TrackingSession}>(`/tracking/sessions/${id}/complete`,{idempotencyKey:key()}),
 correct:(id:string,payload:{startedAt:string;endedAt:string;reason:string})=>apiClient.post<{session:TrackingSession}>(`/tracking/sessions/${id}/correct`,{...payload,idempotencyKey:key()}),
 currentFocusGroup:()=>apiClient.get<{focusGroup:FocusGroup|null}>("/tracking/focus-groups/current"),
 createFocusGroup:(title:string)=>apiClient.post<{focusGroup:FocusGroup}>("/tracking/focus-groups",{title,idempotencyKey:key()}),
 addToFocusGroup:(groupId:string,sessionId:string)=>apiClient.post<{focusGroup:FocusGroup}>(`/tracking/focus-groups/${groupId}/members`,{sessionId,idempotencyKey:key()}),
 removeFromFocusGroup:(groupId:string,sessionId:string)=>apiClient.delete<{success:boolean}>(`/tracking/focus-groups/${groupId}/members/${sessionId}`),
 closeFocusGroup:(groupId:string)=>apiClient.post<{focusGroup:FocusGroup}>(`/tracking/focus-groups/${groupId}/close`,{idempotencyKey:key()}),
};
