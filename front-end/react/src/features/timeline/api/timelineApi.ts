import { apiClient } from "@/api/client/apiClient";
import type { ActualTimeline,PlanningTimeline } from "../../tracking/contracts";
export const timelineApi={
 actual:(params:{from:string;to:string;timezone:string})=>apiClient.get<ActualTimeline>("/timeline/actual",params),
 planned:(params:{from:string;to:string;scopeNodeId?:string;includeUnscheduled?:boolean})=>apiClient.get<PlanningTimeline>("/timeline/planned",{...params,includeUnscheduled:params.includeUnscheduled??true}),
 contextual:(nodeId:string,params:{from?:string;to?:string}={})=>apiClient.get<{events:Array<{id:string;eventType:string;title:string;occurredAt:string}>}>(`/timeline/contextual/${nodeId}`,params),
};
