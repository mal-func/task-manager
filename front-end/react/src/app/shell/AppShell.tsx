import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/auth";
import { appConfig } from "@/config/appConfig";

export default function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [accountOpen, setAccountOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#f8f9f6]">
      <header className="sticky top-0 z-40 h-16 border-b border-[#e9ece6] bg-white/95 px-5 backdrop-blur sm:px-8">
        <div className="mx-auto flex h-full max-w-7xl items-center gap-6">
          <Link to="/dashboard" aria-label={appConfig.app.name + " home"} className="flex shrink-0 items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-[#506b59] font-[Manrope] text-lg font-extrabold text-white">P</span>
            <span className="hidden leading-tight sm:block"><span className="block text-sm font-bold tracking-wide text-[#354137]">{appConfig.app.name}</span><span className="block text-[9px] font-semibold tracking-[.16em] text-[#899187]">PERSONAL OS</span></span>
          </Link>
          <nav aria-label="Primary navigation" className="flex min-w-0 flex-1 items-center gap-1">
            {[{to:"/dashboard",label:"Home"},{to:"/tracking",label:"Tracking"},{to:"/timeline",label:"Timeline"}].map(({to,label}) => (
              <NavLink key={to} to={to} className={({isActive}) => `rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${isActive ? "bg-[#edf2eb] text-[#405a45]" : "text-[#899187] hover:bg-[#f3f5f1] hover:text-[#405a45]"}`}>{label}</NavLink>
            ))}
          </nav>
          {location.pathname !== "/dashboard" && (
            <div className="relative shrink-0">
              <button type="button" aria-label="Account menu" aria-expanded={accountOpen} onClick={() => setAccountOpen((open) => !open)} className="flex h-9 items-center gap-2 rounded-lg border border-[#e9ece6] bg-white px-3 text-xs font-semibold text-[#506b59]">
                <span className="grid h-6 w-6 place-items-center rounded-full bg-[#edf2eb] text-[10px]">{(user?.name ?? "U").trim().charAt(0).toUpperCase()}</span>
                <span className="hidden max-w-32 truncate sm:inline">{user?.name ?? "Account"}</span>
              </button>
              {accountOpen && <div role="menu" aria-label="Account" className="absolute right-0 top-11 z-50 min-w-48 rounded-xl border border-[#e9ece6] bg-white p-1.5 shadow-xl">
                <div className="border-b border-[#edf0ea] px-3 py-2"><p className="text-xs font-semibold text-[#354137]">{user?.name}</p><p className="mt-0.5 text-[11px] text-[#899187]">{user?.email}</p></div>
                <Link role="menuitem" to="/settings" onClick={() => setAccountOpen(false)} className="block rounded-lg px-3 py-2 text-xs text-[#52604f] hover:bg-[#f3f5f1]">Settings</Link>
                {user?.permissions.includes("users:read") && <Link role="menuitem" to="/users" onClick={() => setAccountOpen(false)} className="block rounded-lg px-3 py-2 text-xs text-[#52604f] hover:bg-[#f3f5f1]">Users</Link>}
                <button role="menuitem" onClick={async () => { setAccountOpen(false); await logout(); navigate("/login", { replace: true }); }} className="block w-full rounded-lg px-3 py-2 text-left text-xs text-[#9b4545] hover:bg-[#fbf1ef]">Log out</button>
              </div>}
            </div>
  
          )}
        </div>
      </header>
      <Outlet />
    </div>
  );
}
