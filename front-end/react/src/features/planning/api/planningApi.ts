import { apiClient } from "@/api/client/apiClient";
import type { Schedule } from "../../tracking/contracts";
export interface ScheduleInput{nodeId:string;plannedStartAt:string|null;plannedEndAt:string|null;plannedStartDate?:string|null;plannedEndDate?:string|null;deadlineAt:string|null;targetDurationSeconds:number|null;timezone:string;scheduleKind:"period"|"time_block"|"deadline";}
export const planningApi={
 list:(params:{from?:string;to?:string;nodeId?:string}={})=>apiClient.get<{schedules:Schedule[]}>("/planning/schedules",params),
 create:(payload:ScheduleInput)=>apiClient.post<{schedule:Schedule}>("/planning/schedules",payload),
 update:(id:string,payload:Partial<ScheduleInput>)=>apiClient.patch<{schedule:Schedule}>(`/planning/schedules/${id}`,payload),
 remove:(id:string)=>apiClient.delete<{deleted:true;id:string}>(`/planning/schedules/${id}`),
};
