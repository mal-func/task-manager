import { lazy } from "react";
import { House } from "lucide-react";
import type { FeatureModule } from "@/config/navigation/featureModule";
import { ROUTE_SEGMENTS, ROUTES } from "@/routes/routeConfig";

// The protected router owns the single authenticated workspace entry point.
// Home, Explore, Search and Inbox are views composed inside this feature.
const WorkspacePage = lazy(() => import("./pages/WorkspacePage"));

// eslint-disable-next-line react-refresh/only-export-components
export const homeModule: FeatureModule = {
  segment: ROUTE_SEGMENTS.DASHBOARD,
  path: ROUTES.DASHBOARD,
  element: <WorkspacePage />,
  label: "Home",
  icon: House,
};
