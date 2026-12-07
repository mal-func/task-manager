import { useEffect,useState } from "react";
/** Presentation clock anchored to the latest server timestamp and a monotonic clock. */
export function useServerClock(serverNow:string|undefined,refreshMs=1000):number{
 const[now,setNow]=useState(()=>serverNow?Date.parse(serverNow):Date.now());
 useEffect(()=>{if(!serverNow)return;const anchor=Date.parse(serverNow);const monotonic=performance.now();setNow(anchor);const tick=()=>setNow(anchor+(performance.now()-monotonic));const id=window.setInterval(tick,refreshMs);window.addEventListener("focus",tick);document.addEventListener("visibilitychange",tick);return()=>{window.clearInterval(id);window.removeEventListener("focus",tick);document.removeEventListener("visibilitychange",tick);};},[serverNow,refreshMs]);
 return now;
}
