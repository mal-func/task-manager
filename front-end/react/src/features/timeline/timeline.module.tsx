import { lazy } from "react";
import { CalendarClock } from "lucide-react";
import type { FeatureModule } from "@/config/navigation/featureModule";
import { ROUTE_SEGMENTS, ROUTES } from "@/routes/routeConfig";

// eslint-disable-next-line react-refresh/only-export-components
const TimelinePage = lazy(() => import("./TimelinePage"));

export const timelineModule: FeatureModule = {
  segment: ROUTE_SEGMENTS.TIMELINE,
  path: ROUTES.TIMELINE,
  element: <TimelinePage />,
  label: "Timeline",
  icon: CalendarClock,
};
