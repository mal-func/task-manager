import type { ReactNode } from "react";

import { ArrowUpRight, CalendarDays, Compass, Layers3, Sparkles, Timer } from "lucide-react";

import { appConfig } from "@/config/appConfig";

const PILLARS = [
  { icon: Layers3, title: "Keep life connected", description: "Bring areas, activities and projects into one clear structure." },
  { icon: Timer, title: "See where time goes", description: "Track overlapping work and make your history useful." },
  { icon: CalendarDays, title: "Make plans that stick", description: "Keep intentions, routines and real activity in context." },
];

export function AuthPageLayout({ children }: { children: ReactNode }) {
  return (
    <main className="min-h-screen bg-[#f8faf7] text-[#2e3b31] lg:grid lg:grid-cols-[1.08fr_0.92fr]">
      <section className="relative hidden min-h-screen flex-col justify-between overflow-hidden bg-[#edf2eb] px-12 py-10 lg:flex xl:px-16">
        <div aria-hidden="true" className="pointer-events-none absolute -left-36 -top-32 h-[28rem] w-[28rem] rounded-full border border-[#d9e4d7]" />
        <div aria-hidden="true" className="pointer-events-none absolute -left-20 -top-16 h-[20rem] w-[20rem] rounded-full border border-[#d9e4d7]" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-48 -right-24 h-[34rem] w-[34rem] rounded-full bg-[#dce8d8]/70 blur-2xl" />
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-30 [background-image:radial-gradient(#8fa48e_0.7px,transparent_0.7px)] [background-size:22px_22px]" />

        <div className="relative flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#405b48] text-white shadow-sm">
            <Compass aria-hidden="true" className="h-6 w-6" strokeWidth={1.7} />
          </span>
          <span className="font-[Manrope] text-xl font-extrabold tracking-[-0.06em] text-[#304535]">{appConfig.app.name}</span>
        </div>

        <div className="relative my-14 max-w-xl">
          <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-[#d4dfd1] bg-white/60 px-3 py-1.5 text-[10px] font-bold tracking-[0.18em] text-[#647b64]">
            <Sparkles aria-hidden="true" className="h-3.5 w-3.5" />
            YOUR LIFE, IN CONTEXT
          </p>
          <h1 className="max-w-lg font-[Manrope] text-5xl font-semibold leading-[1.12] tracking-[-0.055em] text-[#2d4032] xl:text-6xl">
            Make space for what matters.
          </h1>
          <p className="mt-6 max-w-md text-base leading-7 text-[#718071]">
            A personal workspace for the things you are learning, building, caring for and becoming.
          </p>
          <div className="mt-11 grid gap-4">
            {PILLARS.map(({ icon: Icon, title, description }) => (
              <div key={title} className="flex items-start gap-4">
                <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-[#dce6d9] bg-white/75 text-[#58735b]">
                  <Icon aria-hidden="true" className="h-4 w-4" strokeWidth={1.8} />
                </span>
                <div>
                  <h2 className="text-sm font-semibold text-[#3c5140]">{title}</h2>
                  <p className="mt-1 text-xs leading-5 text-[#7e8d7c]">{description}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative flex items-center justify-between border-t border-[#d9e3d6] pt-5 text-[11px] text-[#8a9887]">
          <span>A calmer view of your everyday.</span>
          <span className="flex items-center gap-1.5 font-medium text-[#6b8069]">
            Personal by design <ArrowUpRight aria-hidden="true" className="h-3.5 w-3.5" />
          </span>
        </div>
      </section>

      <section className="flex min-h-screen flex-col items-center justify-center px-5 py-10 sm:px-8">
        <div className="mb-8 flex items-center gap-2.5 lg:hidden">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#405b48] text-white">
            <Compass aria-hidden="true" className="h-5 w-5" strokeWidth={1.7} />
          </span>
          <span className="font-[Manrope] text-lg font-extrabold tracking-[-0.05em] text-[#304535]">{appConfig.app.name}</span>
        </div>
        <div className="w-full max-w-md rounded-[1.75rem] border border-[#e6ece3] bg-white px-6 py-8 shadow-[0_24px_80px_-48px_rgba(43,68,47,0.28)] sm:px-10 sm:py-10">
          {children}
        </div>
        <p className="mt-7 text-center text-[11px] text-[#9aa598]">A little more clarity, one day at a time.</p>
      </section>
    </main>
  );
}
