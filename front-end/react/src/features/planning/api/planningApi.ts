import { apiClient } from "@/api/client/apiClient";
import type { Schedule } from "../../tracking/contracts";
const idempotencyOptions=()=>({headers:{"Idempotency-Key":globalThis.crypto?.randomUUID?.()??`planning-${Date.now()}-${Math.random().toString(36).slice(2)}`}});
export interface ScheduleInput{nodeId:string|null;plannedStartAt:string|null;plannedEndAt:string|null;plannedStartDate?:string|null;plannedEndDate?:string|null;deadlineAt:string|null;targetDurationSeconds:number|null;timezone:string;scheduleKind:"period"|"time_block"|"deadline"|"availability";}
export const planningApi={
 list:(params:{from?:string;to?:string;nodeId?:string}={})=>apiClient.get<{schedules:Schedule[]}>("/planning/schedules",params),
 create:(payload:ScheduleInput)=>apiClient.post<{schedule:Schedule}>("/planning/schedules",payload,idempotencyOptions()),
 update:(id:string,payload:Partial<ScheduleInput>)=>{const changes={...payload};delete changes.nodeId;return apiClient.patch<{schedule:Schedule}>(`/planning/schedules/${id}`,changes);},
 remove:(id:string)=>apiClient.delete<{deleted:true;id:string}>(`/planning/schedules/${id}`),
};
