import { Outlet } from "react-router-dom";

// PerOSna renders its workspace navigation within the dashboard feature.
// Keep the scaffold's route and authentication boundaries unchanged.
function AppShell() {
  return <Outlet />;
}

export default AppShell;
