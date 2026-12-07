import { apiClient } from "@/api/client/apiClient";
import type { Reminder } from "../../tracking/contracts";
export const remindersApi={
 list:(status?:string)=>apiClient.get<{reminders:Reminder[]}>("/reminders",{status}),
 create:(payload:{occurrenceId?:string;scheduleId?:string;fireAt:string})=>apiClient.post<{reminder:Reminder}>("/reminders",payload),
 snooze:(id:string,minutes:number)=>apiClient.post<{reminder:Reminder}>(`/reminders/${id}/snooze`,{minutes,idempotencyKey:globalThis.crypto?.randomUUID?.()}),
 dismiss:(id:string)=>apiClient.post<{reminder:Reminder}>(`/reminders/${id}/dismiss`,{idempotencyKey:globalThis.crypto?.randomUUID?.()}),
};
