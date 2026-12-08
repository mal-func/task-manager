import { lazy } from "react";
import { Timer } from "lucide-react";
import type { FeatureModule } from "@/config/navigation/featureModule";
import { ROUTE_SEGMENTS, ROUTES } from "@/routes/routeConfig";

// eslint-disable-next-line react-refresh/only-export-components
const TrackingPage = lazy(() => import("./TrackingPage"));

export const trackingModule: FeatureModule = {
  segment: ROUTE_SEGMENTS.TRACKING,
  path: ROUTES.TRACKING,
  element: <TrackingPage />,
  label: "Tracking",
  icon: Timer,
};
