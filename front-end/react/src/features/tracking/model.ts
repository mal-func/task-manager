import type { TrackingSession } from "./contracts";
export function formatDuration(totalSeconds:number):string{const safe=Math.max(0,Math.floor(totalSeconds));const hours=Math.floor(safe/3600);const minutes=Math.floor((safe%3600)/60);const seconds=safe%60;return hours>0?`${hours}h ${String(minutes).padStart(2,"0")}m`:`${minutes}m ${String(seconds).padStart(2,"0")}s`;}
export function elapsedSeconds(session:TrackingSession,nowMs:number):number{
 const segments=session.segments??[];
 if(segments.length){
  const recorded=segments.reduce((total,segment)=>{const start=Date.parse(segment.startedAt);const end=segment.endedAt?Date.parse(segment.endedAt):((session.status==="focus"||session.status==="background")?nowMs:start);return total+Math.max(0,(end-start)/1000);},0);
  const hasOpen=segments.some(segment=>segment.endedAt===null);
  if(!hasOpen&&(session.status==="focus"||session.status==="background")&&session.currentStateSince)return recorded+Math.max(0,(nowMs-Date.parse(session.currentStateSince))/1000);
  return recorded;
 }
 if(session.status!=="focus"&&session.status!=="background")return 0;
 const start=session.currentStateSince?Date.parse(session.currentStateSince):Date.parse(session.startedAt);
 return Math.max(0,(nowMs-start)/1000);
}
export function activeSessions(sessions:TrackingSession[]):TrackingSession[]{return sessions.filter(s=>s.status==="focus"||s.status==="background");}
export function sessionReviewCandidates(sessions:TrackingSession[],nowMs:number):TrackingSession[]{void nowMs;return activeSessions(sessions).filter(s=>s.inactivityReviewRecommended===true);}
