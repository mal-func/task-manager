import type { LucideIcon } from "lucide-react";
import { homeModule } from "@/features/home";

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
];
