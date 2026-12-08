import { beforeEach,describe,expect,it,vi } from "vitest";
vi.mock("@/api/client/apiClient",()=>({apiClient:{get:vi.fn(),post:vi.fn(),delete:vi.fn()}}));
import { apiClient } from "@/api/client/apiClient";
import { trackingApi } from "./trackingApi";
beforeEach(()=>vi.clearAllMocks());
describe("tracking API contract adapter",()=>{
 it("requires serverNow and normalizes currentFocusGroup for reload recovery",async()=>{
  vi.mocked(apiClient.get).mockResolvedValueOnce({serverNow:"2026-12-07T12:00:00Z",currentFocusGroup:{id:"g",title:"Research",status:"open",createdAt:"2026-12-07T10:00:00Z",closedAt:null,sessionIds:["s"]},sessions:[]});
  const state=await trackingApi.getState();
  expect(state.serverNow).toBe("2026-12-07T12:00:00Z");expect(state.focusGroup?.sessionIds).toEqual(["s"]);
 });
 it("rejects a state response without an authoritative server clock",async()=>{
  vi.mocked(apiClient.get).mockResolvedValueOnce({currentFocusGroup:null,sessions:[]});
  await expect(trackingApi.getState()).rejects.toThrow("serverNow");
 });
 it("sends snake-case start fields and excludes focus-group membership for Background",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({sessionId:"s"});
  await trackingApi.start({nodeId:"n",title:"Music",mode:"background",focusGroupId:"g"});
  expect(apiClient.post).toHaveBeenCalledWith("/tracking/sessions/start",expect.objectContaining({node_id:"n",mode:"background",focus_group_id:null}),expect.objectContaining({headers:expect.objectContaining({"Idempotency-Key":expect.any(String)})}));
 });
 it("sends a list of session IDs when adding focus-group members",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({focusGroupId:"g",sessionIds:["s"]});
  await trackingApi.addToFocusGroup("g","s");
  expect(apiClient.post).toHaveBeenCalledWith("/tracking/focus-groups/g/members",{session_ids:["s"]},expect.any(Object));
 });
 it("sends corrected segments and an audit reason",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({sessionId:"s",corrected:true});
  await trackingApi.correct("s",{segments:[{mode:"focus",startedAt:"2026-12-07T10:00:00Z",endedAt:"2026-12-07T11:00:00Z"}],reason:"Missed stop"});
  expect(apiClient.post).toHaveBeenCalledWith("/tracking/sessions/s/correct",{segments:[{mode:"focus",started_at:"2026-12-07T10:00:00Z",ended_at:"2026-12-07T11:00:00Z"}],reason:"Missed stop"},expect.any(Object));
 });
});
