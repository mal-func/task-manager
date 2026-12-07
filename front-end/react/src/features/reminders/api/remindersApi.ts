import { apiClient } from "@/api/client/apiClient";
import type { Reminder,ReminderNotification } from "../../tracking/contracts";
const key=()=>globalThis.crypto?.randomUUID?.()??`ui-${Date.now()}-${Math.random().toString(36).slice(2)}`;
const options=()=>({headers:{"Idempotency-Key":key()}});
export const remindersApi={
 list:async(status?:string)=>{const data=await apiClient.get<{reminders:Reminder[]}>("/reminders",{status});return {reminders:data.reminders.map(r=>{const target=r.notification?.data??{};return {...r,taskTitle:String(target.nodeTitle??r.notification?.title??"Scheduled activity"),parentTitle:typeof target.parentTitle==="string"?target.parentTitle:null,durationSeconds:typeof target.durationSeconds==="number"?target.durationSeconds:r.durationSeconds??null};})};},
 create:(payload:{occurrenceId?:string;scheduleId?:string;fireAt?:string;offsetSeconds?:number;timezone?:string;deliveryChannel?:string})=>apiClient.post<{reminder:Reminder}>("/reminders",payload,options()),
 update:(id:string,payload:{fireAt?:string;status?:"scheduled"|"dismissed"})=>apiClient.patch<{reminder:Reminder}>(`/reminders/${id}`,payload),
 snooze:(id:string,minutes:number)=>apiClient.post<{reminder:Reminder}>(`/reminders/${id}/snooze`,{durationSeconds:minutes*60},options()),
 dismiss:(id:string)=>apiClient.post<{reminder:Reminder}>(`/reminders/${id}/dismiss`,{},options()),
 notifications:(params:{unreadOnly?:boolean;limit?:number}={})=>apiClient.get<{notifications:ReminderNotification[]}>("/reminders/notifications",params),
 markNotificationRead:(id:string)=>apiClient.post<{notification:ReminderNotification}>(`/reminders/notifications/${id}/read`,{},options()),
};
