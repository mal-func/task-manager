import type { LucideIcon } from "lucide-react";
import { dashboardModule } from "@/features/dashboard";

export interface NavigationItem {
  label: string;
  path: string;
  icon?: LucideIcon;
  permission?: string;
  children?: NavigationItem[];
}

// The dashboard feature is the PerOSna workspace entry point.
export const navigationConfig: NavigationItem[] = [
  {
    label: dashboardModule.label,
    path: dashboardModule.path,
    icon: dashboardModule.icon,
    permission: dashboardModule.permission,
  },
];
