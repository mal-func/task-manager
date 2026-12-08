import { apiClient } from "@/api/client/apiClient";
import type { RecurrenceRule,TaskOccurrence } from "../../tracking/contracts";
const idempotencyOptions=()=>({headers:{"Idempotency-Key":globalThis.crypto?.randomUUID?.()??`recurrence-${Date.now()}-${Math.random().toString(36).slice(2)}`}});
export interface RecurrenceInput{nodeId:string;frequency:RecurrenceRule["frequency"];interval:number;byWeekday:number[];localTime:string|null;timezone:string;startDate:string;endDate:string|null;maxOccurrences:number|null;durationSeconds:number|null;reminderOffsetSeconds:number|null;}
interface OccurrenceResponse extends Omit<TaskOccurrence,"nodeTitle">{nodeTitle?:string;node?:{title:string};}
export interface OccurrenceUpdate{status?:"in_progress"|"completed"|"skipped"|"dismissed";scheduledStartAt?:string|null;scheduledDate?:string|null;scheduledEndAt?:string|null;deadlineAt?:string|null;}
export const recurrenceApi={
 listRules:(nodeId?:string)=>apiClient.get<{rules:RecurrenceRule[]}>("/recurrence/rules",{nodeId}),
 createRule:(payload:RecurrenceInput)=>apiClient.post<{rule:RecurrenceRule}>("/recurrence/rules",payload,idempotencyOptions()),
 updateRule:(id:string,payload:Partial<RecurrenceInput>)=>apiClient.patch<{rule:RecurrenceRule}>(`/recurrence/rules/${id}`,payload),
 pauseRule:(id:string)=>apiClient.post<{rule:RecurrenceRule}>(`/recurrence/rules/${id}/pause`,{}),
 resumeRule:(id:string)=>apiClient.post<{rule:RecurrenceRule}>(`/recurrence/rules/${id}/resume`,{}),
 occurrences:async(params:{from?:string;to?:string;nodeId?:string;status?:string}={})=>{const data=await apiClient.get<{occurrences:OccurrenceResponse[]}>("/recurrence/occurrences",params);return {occurrences:data.occurrences.map(o=>({...o,nodeTitle:o.node?.title??o.nodeTitle??o.nodeId})) as TaskOccurrence[]};},
 updateOccurrence:(id:string,payload:OccurrenceUpdate)=>apiClient.patch<{occurrence:TaskOccurrence}>(`/recurrence/occurrences/${id}`,payload),
};
