import { apiClient } from "@/api/client/apiClient";
import type { ActualTimeline,PlanningTimeline } from "../../tracking/contracts";
const instant=(value:string,end=false)=>/^\d{4}-\d{2}-\d{2}$/.test(value)?`${value}T${end?"23:59:59.999":"00:00:00.000"}Z`:value;
interface ActualResponse{from:string;to:string;asOf:string;intervals:Array<{id:string;sessionId:string;nodeId:string|null;title:string;mode:"focus"|"background";start:string;end:string|null;breadcrumb?:string[];originalStart?:string|null;originalEnd?:string|null;isOpen?:boolean}>;pausedIntervals?:Array<{sessionId:string;start:string;end:string|null;kind:string}>;unassignedIntervals?:Array<{start:string;end:string}>;events:Array<{id:string;eventType:string;entityId:string;occurredAt:string;metadata?:Record<string,unknown>}>;}
interface PlannedResponse{from:string;to:string;schedules:Array<{id:string;nodeId:string|null;node?:{title:string};scheduleKind:string;plannedStartAt:string|null;plannedEndAt:string|null;deadlineAt:string|null;status:string}>;occurrences:Array<{id:string;nodeId:string;node?:{title:string};scheduledStartAt:string|null;scheduledEndAt:string|null;deadlineAt:string|null;status:string;recurrenceRuleId?:string|null}>;unscheduledNodes:Array<{id:string;title:string;type?:string}>;}
export const timelineApi={
 actual:async(params:{from:string;to:string;timezone?:string}):Promise<ActualTimeline>=>{
  const data=await apiClient.get<ActualResponse>("/timeline/actual",{from:instant(params.from),to:instant(params.to,true),timezone:params.timezone??Intl.DateTimeFormat().resolvedOptions().timeZone});
  return {from:data.from,to:data.to,serverNow:data.asOf,intervals:data.intervals.map(i=>({id:i.id,sessionId:i.sessionId,nodeId:i.nodeId,nodeTitle:i.title,mode:i.mode,startedAt:i.start,endedAt:i.end,breadcrumb:i.breadcrumb,originalStart:i.originalStart,originalEnd:i.originalEnd,isOpen:i.isOpen})),pausedIntervals:(data.pausedIntervals??[]).map(i=>({sessionId:i.sessionId,startedAt:i.start,endedAt:i.end,kind:i.kind})),unassignedIntervals:(data.unassignedIntervals??[]).map(i=>({startedAt:i.start,endedAt:i.end})),events:data.events.map(e=>({id:e.id,eventType:e.eventType,entityId:e.entityId,title:String(e.metadata?.title??e.eventType),occurredAt:e.occurredAt}))};
 },
 planned:async(params:{from:string;to:string;scopeNodeId?:string;includeUnscheduled?:boolean}):Promise<PlanningTimeline>=>{
  const data=await apiClient.get<PlannedResponse>("/timeline/planned",{from:instant(params.from),to:instant(params.to,true),scopeNodeId:params.scopeNodeId,includeUnscheduled:params.includeUnscheduled??true});
  const schedules=data.schedules.map(s=>({id:s.id,nodeId:s.nodeId,title:s.node?.title??(s.scheduleKind==="availability"?"Availability":s.nodeId??"Untitled schedule"),itemType:"schedule" as const,startAt:s.plannedStartAt,endAt:s.plannedEndAt,deadlineAt:s.deadlineAt,status:s.status}));
  const occurrences=data.occurrences.map(o=>({id:o.id,nodeId:o.nodeId,title:o.node?.title??o.nodeId,itemType:"occurrence" as const,startAt:o.scheduledStartAt,endAt:o.scheduledEndAt,deadlineAt:o.deadlineAt,status:o.status,recurrenceRuleId:o.recurrenceRuleId}));
  return {from:data.from,to:data.to,items:[...schedules,...occurrences],unscheduled:data.unscheduledNodes.map(n=>({id:n.id,nodeId:n.id,title:n.title,status:"unscheduled"}))};
 },
 contextual:(nodeId:string,params:{from?:string;to?:string}={})=>apiClient.get<{events:Array<{id:string;eventType:string;title:string;occurredAt:string}>}>(`/timeline/contextual/${nodeId}`,params),
};
