import { beforeEach,describe,expect,it,vi } from "vitest";
vi.mock("@/api/client/apiClient",()=>({apiClient:{get:vi.fn(),post:vi.fn(),patch:vi.fn()}}));
import { apiClient } from "@/api/client/apiClient";
import { remindersApi } from "./remindersApi";
beforeEach(()=>vi.clearAllMocks());
describe("reminder API contract",()=>{
 it("sends idempotencyKey in the create body, not an unsupported header",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({reminder:{id:"r"}});
  await remindersApi.create({scheduleId:"00000000-0000-0000-0000-000000000001",fireAt:"2026-12-08T09:00:00Z",timezone:"Asia/Kolkata"});
  expect(apiClient.post).toHaveBeenCalledWith("/reminders",expect.objectContaining({scheduleId:"00000000-0000-0000-0000-000000000001",idempotencyKey:expect.any(String)}));
 });
 it("sends durationSeconds for snooze",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({reminder:{id:"r"}});
  await remindersApi.snooze("r",10);
  expect(apiClient.post).toHaveBeenCalledWith("/reminders/r/snooze",{durationSeconds:600});
 });
});
