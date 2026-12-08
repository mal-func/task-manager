/**
 * -----------------------------------------------------------------------------
 * File: routeConfig.ts
 * -----------------------------------------------------------------------------
 *
 * Layer:
 * Routing
 *
 * Purpose:
 * Centralize all application route definitions.
 *
 * Responsibilities:
 * - Define reusable route segments.
 * - Define complete application URLs.
 * - Provide a single source of truth for routing.
 *
 * Not Responsible For:
 * - Creating the router.
 * - Route guards.
 * - Authentication.
 * - Authorization.
 * - Navigation rendering.
 *
 * Dependencies:
 * - None
 *
 * Consumers:
 * - AppRouter
 * - publicRoutes
 * - protectedRoutes
 * - Navigation Configuration
 * - Route Guards
 *
 * Pattern:
 * Centralized Route Configuration
 * -----------------------------------------------------------------------------
 */

/**
 * -----------------------------------------------------------------------------
 * Route Segments
 * -----------------------------------------------------------------------------
 *
 * Used when defining nested routes.
 * -----------------------------------------------------------------------------
 */

export const ROUTE_SEGMENTS = {
    LOGIN: "login",
    REGISTER: "register",
    FORBIDDEN: "forbidden",

    DASHBOARD: "dashboard",
    TRACKING: "tracking",
    TIMELINE: "timeline",
    USERS: "users",
    SETTINGS: "settings",
    GRAPHS: "graphs",
    CHARTS: "charts",
    TABLES: "tables",
} as const;

/**
 * -----------------------------------------------------------------------------
 * Absolute Application Routes
 * -----------------------------------------------------------------------------
 *
 * Used everywhere outside router configuration.
 * -----------------------------------------------------------------------------
 */

export const ROUTES = {
    HOME: "/",

    LOGIN: `/${ROUTE_SEGMENTS.LOGIN}`,
    REGISTER: `/${ROUTE_SEGMENTS.REGISTER}`,
    FORBIDDEN: `/${ROUTE_SEGMENTS.FORBIDDEN}`,

    DASHBOARD: `/${ROUTE_SEGMENTS.DASHBOARD}`,
    TRACKING: `/${ROUTE_SEGMENTS.TRACKING}`,
    TIMELINE: `/${ROUTE_SEGMENTS.TIMELINE}`,
    USERS: `/${ROUTE_SEGMENTS.USERS}`,
    SETTINGS: `/${ROUTE_SEGMENTS.SETTINGS}`,
    GRAPHS: `/${ROUTE_SEGMENTS.GRAPHS}`,
    CHARTS: `/${ROUTE_SEGMENTS.CHARTS}`,
    TABLES: `/${ROUTE_SEGMENTS.TABLES}`,
} as const;