import type { LucideIcon } from "lucide-react";
import { homeModule } from "@/features/home";
import { trackingModule } from "@/features/tracking/tracking.module";
import { timelineModule } from "@/features/timeline/timeline.module";

export interface NavigationItem {
  label: string;
  path: string;
  icon?: LucideIcon;
  permission?: string;
  children?: NavigationItem[];
}

// The Home feature is the single PerOSna workspace entry point.
export const navigationConfig: NavigationItem[] = [
  {
    label: homeModule.label,
    path: homeModule.path,
    icon: homeModule.icon,
    permission: homeModule.permission,
  },
  {
    label: timelineModule.label,
    path: timelineModule.path,
    icon: timelineModule.icon,
    permission: timelineModule.permission,
  },
  {
    label: trackingModule.label,
    path: trackingModule.path,
    icon: trackingModule.icon,
    permission: trackingModule.permission,
  },
];
