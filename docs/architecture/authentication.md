# Authentication

perOSn uses cookie-based session authentication with JWT access tokens, rotating opaque refresh tokens and CSRF protection.

## Implementation locations

| Layer | Files |
|---|---|
| FastAPI routes | `back-end/fastapi/app/routers/auth.py` |
| User and role routes | `back-end/fastapi/app/routers/users.py`, `roles.py` |
| Token and password security | `back-end/fastapi/app/security.py` |
| Settings | `back-end/fastapi/app/config.py` |
| React auth state | `front-end/react/src/auth/context/` |
| API client | `front-end/react/src/auth/api/`, `front-end/react/src/api/client/` |
| Sign-in and registration | `front-end/react/src/auth/pages/` and `components/AuthPageLayout.tsx` |
| Form logic | `front-end/react/src/auth/hooks/` |
| Route guards | `front-end/react/src/auth/components/` |

## Login

1. The React `LoginPage` renders the branded `AuthPageLayout` and `LoginForm`.
2. The login hook validates the form and calls the auth service/API client.
3. The client sends `POST /api/v1/auth/login`.
4. FastAPI verifies credentials and issues the access/refresh session cookies and readable CSRF cookie.
5. The frontend stores the authenticated user in its query cache and routes the user into the protected workspace.

## Registration

1. The login page requests `GET /api/v1/auth/options`.
2. The registration link is shown only when `selfRegistration` is enabled by the backend.
3. The registration page validates name, email, password and confirmation, then sends `POST /api/v1/auth/register`.
4. The backend checks `ALLOW_SELF_REGISTRATION` before creating the account.
5. A new account receives the standard user role and is signed in using the same cookie-based session flow.

When self-registration is disabled, direct visits to the registration route display an access explanation and the backend rejects registration requests.

## Session restore and refresh

On application startup, the auth provider requests `GET /api/v1/auth/me` to restore the current user from the access cookie. When an authenticated API request receives an eligible 401 response, the client coordinates a refresh request to `POST /api/v1/auth/refresh`, including the CSRF header. Refresh tokens are rotated; revoked-token reuse is treated as a compromised session and revokes active sessions for that user.

## Cookie and CSRF properties

- Access and refresh tokens are HTTP-only cookies.
- Refresh tokens are opaque random values; the database stores their SHA-256 hashes.
- The CSRF cookie is readable by the frontend and echoed in `X-CSRF-Token` for protected state-changing requests.
- Cookie paths and secure/same-site settings are configured by the backend.
- Use HTTPS in production. Configure trusted proxy hops only for proxies controlled by the deployment.

## Local development

The complete local application is served at `http://localhost:8080` through the integrated Compose stack. Host-based development uses React at `http://localhost:5173` and FastAPI at `http://localhost:4000`. See the root README for setup instructions.
