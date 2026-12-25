# VeriHerd Authoritative Backend-to-Frontend API Contract

> **Source-Verified Reference:** Extracted directly from `VeriHerd` (`integration/phase-1-backend` / `main`), updated to include `POST /api/v1/auth/provision` (`86` unique paths, `111` unique `(method, path)` operations, `144` OpenAPI component schemas/enums, `12` Alembic migrations ending at `0012_m10_idempotency_keys (head)`).
> **Integration Status:** All active Next.js routes under `frontend/src/app/` are wired directly to the FastAPI backend via `frontend/src/services/veriherd-api.ts` and `frontend/src/types/api.ts` (`0` mock data in active routes). Legacy files under `src/data/mock-data.ts` and `src/lib/services/api.ts` are unused.

---

## 1. Backend Architecture Overview

The VeriHerd backend (`backend/app/`) is a **FastAPI** application combining two integrated subsystems mounted in `backend/app/main.py` (`create_application()`):

1. **Phase 1 Core Platform (`app/api/v1/router.py`, 12 routers, 93 operations + 2 health/readiness probes):**
   - **Persistence:** PostgreSQL via SQLAlchemy 2.x (`app/db/session.py`, `app/models/*`, `app/repositories/*`), managed by 12 Alembic migrations (`backend/alembic/versions/0001` through `0012`).
   - **Authentication & RBAC:** Stateless Supabase **ES256** JWT verification via HTTPS JWKS (`app/core/security.py`), mapped to internal `users`, `farm_memberships`, `cooperative_memberships`, and `ngo_memberships` (`app/core/dependencies.py`).
   - **Domain Services (`app/services/`):** Identity & tenancy (`farms.py`, `cooperatives.py`), livestock & transfers (`animals.py`), reproduction & complications (`reproduction.py`), recovery & follow-ups/reminders (`recovery.py`), interventions & drug declarations (`interventions.py`), welfare rules & farm tiers (`welfare.py`), field checks & digital welfare passports with consent (`passports.py`), male calf care & NGO adoptions (`calfcare.py`), cooperative bonus runs & milk-batch QR traceability (`traceability.py`), deterministic grounded AI summaries (`ai.py`), media metadata (`media.py`), audit logging (`audit.py`), and HTTP idempotency (`idempotency.py`).
2. **Phase 2 Smart Shed CCTV Prototype (`app/api/v1/endpoints/smart_shed.py`, 12 operations):**
   - **Persistence:** Local filesystem JSON + media files under `SMART_SHED_STORAGE_DIR` (`data/smart_shed/{uploads,metadata,jobs,outputs}`) plus an in-memory job cache (`SmartShedJobManager` in `app/services/smart_shed/jobs.py`). **Not** persisted in PostgreSQL.
   - **ML & Behaviour Pipeline (`app/services/smart_shed/`):** OpenCV video inspection/frame extraction (`video_io.py`), Ultralytics YOLO11n detection (`detector.py`, COCO class `19` = `cow` only) + ByteTrack temporary tracking, optional YOLO11n-cls cattle posture classifier (`LYING`/`STANDING`) with conservative heuristic fallback (`behavior_classifier.py`), track-isolated temporal smoothing (`behavior_tracker.py`, `behavior_timeline.py`), and evidence-based welfare assessment (`welfare_features.py`, `welfare_confidence.py`, `welfare_explanations.py`, `welfare_assessment.py`).
   - **Feature Gate:** Disabled by default (`SMART_SHED_ENABLED=False`). Upload and process endpoints return HTTP `503` when disabled.

---

## 2. API Conventions and Base URL

- **Base URL Prefix:** `settings.API_V1_PREFIX` = `/api/v1` (from `app/core/config.py`). Default local frontend config (`frontend/src/lib/config.ts`) targets `http://127.0.0.1:8000/api/v1`.
- **CORS (`CORSMiddleware` in `app/main.py`):** Configured via `ALLOWED_ORIGINS` (default `["http://localhost:3000"]`), `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`.
- **Content Types:**
  - Standard requests/responses: `application/json` (UTF-8).
  - Smart Shed video upload (`POST /api/v1/smart-shed/videos/upload`): `multipart/form-data` (`file` field).
  - Smart Shed output video (`GET /api/v1/smart-shed/jobs/{job_id}/output`): `video/mp4` (`FileResponse`).
- **Correlation Header:** Optional `X-Request-ID` request header (sanitized if printable and `<= 128` chars; otherwise server generates UUID4). Returned/used internally for audit logs (`get_request_id` in `app/core/dependencies.py`).
- **Idempotency Header:** Optional `Idempotency-Key` header (`1..200` non-whitespace chars) on opted-in M10 mutation endpoints (`POST /api/v1/animals/{animal_id}/reproductive-events`, `POST /api/v1/recovery-cases/{case_id}/followups`, `POST /api/v1/farms/{farm_id}/field-checks`).
- **Pagination Convention:**
  - Phase 1 list endpoints: `limit` (`int`, default `50`, `ge=1, le=200`) and `offset` (`int`, default `0`, `ge=0`); responses wrap `{items: [...], total: int, limit: int, offset: int}`.
  - Smart Shed paginated endpoints (`/detections`, `/behaviors`): `offset` (`ge=0`, default `0`) and `limit` (`ge=1, le=500`, default `100` for detections, `200` for behaviors).
- **Identifiers & Timestamps:** Phase 1 uses UUID4 (`uuid.UUID`); Smart Shed uses server-generated 32-char hex UUIDs (`video_id`, `job_id`) and integer temporary `track_id >= 0`. All timestamps are UTC ISO-8601.

---

## 3. Authentication and Authorization

### 3.1 ES256 JWKS Verification (`app/core/security.py`)
- **Strict Algorithm Policy:** Accepts **only** `ES256` (`ALLOWED_JWT_ALGORITHMS = ("ES256",)`). `SUPABASE_JWT_ALGORITHMS` validator in `app/core/config.py` rejects any non-`ES256` algorithm. No `HS256` secret (`SUPABASE_JWT_SECRET` was removed) and no `alg=none`.
- **Key Validation:** Fetches public keys from HTTPS `effective_jwks_url` (defaults to `${SUPABASE_URL}/auth/v1/.well-known/jwks.json`), enforces EC P-256 (`SECP256R1`) key type, caches JWK Set for `JWT_JWKS_CACHE_SECONDS` (`300s`, `cache_keys=False`), and throttles unknown-`kid` refreshes with a `30.0s` cooldown.
- **Required JWT Claims:** `exp`, `sub` (non-empty, stripped, `<= 255` chars), `aud` (must match `SUPABASE_JWT_AUDIENCE`, default `"authenticated"`), `iss` (must match `effective_jwt_issuer`, default `${SUPABASE_URL}/auth/v1`). `JWT_LEEWAY_SECONDS = 10`.
- **User Resolution (`get_current_user`):** Looks up `TokenClaims.sub` in `users.auth_subject`. Unregistered or `is_active=False` users receive `401 Unauthorized` (`WWW-Authenticate: Bearer`). If JWKS is unconfigured or unreachable, returns `503 Service Unavailable`.

### 3.2 Scoped RBAC & Tenant Isolation (`app/core/dependencies.py` & Service Layer)
- **Farm Roles (`FarmMembership.membership_role`):** `owner`, `farmer`, `veterinarian`, `inspector`.
- **Cooperative Roles (`CooperativeMembership.membership_role`):** `coop_admin`, `coop_member`.
- **NGO Roles (`NgoMembership.membership_role`):** `ngo_admin`, `ngo_staff`.
- **Platform Governance Role (`User.platform_role`):** `platform_admin` (strictly governance: cooperatives, complication categories, welfare rule versions, NGO verification, farm membership governance; **never** grants automatic access to farm clinical data).
- **Anti-Leakage (`404` vs `403`):** Non-members (or inactive farms/cooperatives) receive **`404 Not Found`**, not `403`, to prevent cross-tenant resource enumeration. Active members lacking the required role receive **`403 Forbidden`**.

### 3.3 Endpoint Authorization Matrix Summary

| Category | Endpoints | Auth | Required Role / Access Rule |
|---|---|---|---|
| **Health & Public QR** | `GET /health`, `GET /ready`, `GET /public/milk-batches/{public_qr_code}` | Public | None (QR requires batch `status == 'published'`) |
| **Smart Shed (Prototype)** | All 12 `/smart-shed/*` routes | JWT + Active User | `owner`/`farmer`/`veterinarian` on `farm_id` for `upload` & `process` (`403` otherwise); any active farm member for reads (`404` non-member or legacy `farm_id=None`); `SMART_SHED_ENABLED=true` required for upload/process (`503` if `false`) |
| **Platform Admin Governance** | `POST /cooperatives`, `PATCH /ngo-organizations/{ngo_id}/verification`, `POST/PATCH /complication-categories*`, `POST /welfare-rule-versions`, `PATCH /welfare-rule-versions/{id}/approve` | JWT + Active User | `platform_role == 'platform_admin'` |
| **Cooperative Management** | `GET/PATCH /cooperatives/{id}*`, `POST /cooperatives/{id}/bonus-runs`, `POST /cooperatives/{id}/milk-batches`, `POST /bonus-runs/{id}/*`, `POST /milk-batches/{id}/*` | JWT + Active User | `coop_admin` for mutations (or `platform_admin` on coop metadata/memberships); any active coop member for reads |
| **Farm & Herd Operations** | `POST /farms/{id}/animals`, `PATCH /animals/{id}`, `POST /animals/{id}/transfers`, `POST /animal-transfers/{id}/*` | JWT + Active User | `owner`/`farmer` for animal writes; `owner` only for transfers & passport consents |
| **Clinical & Vet Verification** | `PATCH /animals/{id}/death-verification`, `PATCH /reproductive-events/{id}/verification`, `PATCH /complications/{id}/verification`, `POST /recovery-cases/{id}/close`, `PATCH /followups/{id}/verification`, `PATCH /interventions/{id}/verification`, `PATCH /drug-declarations/{id}/verification` | JWT + Active User | Active farm member with **`veterinarian`** role |
| **Inspector Field Checks** | `POST /farms/{farm_id}/field-checks` | JWT + Active User | Active farm member with **`inspector`** role |
| **Passport Access** | `GET /passports/{passport_id}` | JWT + Active User | Owning-farm active member (full) OR grantee with active `PassportConsent` (scope-filtered) |
| **Calf Adoption & NGOs** | `POST /calf-adoptions/{id}/claim`, `handover`, `survival-check` | JWT + Active User | `claim`: active member of **verified** NGO; `handover`/`survival-check`: farm `owner`/`veterinarian` OR verified NGO member |

---

## 4. Complete Endpoint Inventory (110 Operations Across 85 Paths)

Every operation is listed individually below with its exact source-verified contract.


### 4.1 System Health & Readiness (`app.main` — 2 operations)

#### `GET /api/v1/health` (`health_check`)
| Property | Details |
|---|---|
| **Purpose** | Service health check (`app.main:77-86`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | None |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `HealthResponse`) |
| **Error Codes** | 200 |
| **Authentication** | Public |
| **Authorization** | None |
| **Persistence** | Metadata-only (in-process status) |
| **Frontend Behavior** | Service health check |
| **Limitations** | Liveness probe (`status='ok'`). |

#### `GET /api/v1/ready` (`readiness_check`)
| Property | Details |
|---|---|
| **Purpose** | Database readiness check (`app.main:99-110`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | None |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ReadinessResponse`) |
| **Error Codes** | 200, 503 |
| **Authentication** | Public |
| **Authorization** | None |
| **Persistence** | DB probe (`SELECT 1`) |
| **Frontend Behavior** | Database readiness check |
| **Limitations** | Readiness probe; returns 503 if PostgreSQL is unreachable. |


### 4.2 Authentication & Current User (`app.api.v1.endpoints.auth` — 2 operations)

#### `POST /api/v1/auth/provision` (`provision_current_user`)
| Property | Details |
|---|---|
| **Purpose** | Idempotently provision a `standard` VeriHerd `User` row from a verified ES256 Supabase identity (`app.api.v1.endpoints.auth`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string`, required); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` (optional) -> `UserProvisionRequest` (`full_name`, `language_pref`; `extra="forbid"`) |
| **Response Body & Success Codes** | `201` (created) or `200` (existing active user returned unchanged) -> `CurrentUserResponse` |
| **Error Codes** | 401 (missing/invalid/expired token or inactive existing account), 409 (verified email already belongs to a different `auth_subject`), 422 (mass-assignment/validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_claims`) |
| **Authorization** | None beyond verified JWT; always provisions `platform_role='standard'` with zero memberships |
| **Persistence** | DB write (`users`, `audit_logs` on initial creation only) |
| **Frontend Behavior** | Called by interactive sign-in / sign-up flows in `auth-context.tsx` when `GET /api/v1/auth/me` returns `401` |
| **Limitations** | Never reactivates `is_active=False` accounts or merges accounts by email. |

#### `GET /api/v1/auth/me` (`read_current_user`)
| Property | Details |
|---|---|
| **Purpose** | Get authenticated user profile and active memberships (`app.api.v1.endpoints.auth:28-67`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CurrentUserResponse`) |
| **Error Codes** | 200, 401, 503 |
| **Authentication** | Authenticated |
| **Authorization** | Active `User` (`sub` -> `users.auth_subject`) |
| **Persistence** | DB read (`users`, `farm_memberships`, `cooperative_memberships`) |
| **Frontend Behavior** | Get authenticated user profile and active memberships |
| **Limitations** | Bootstrap user identity and active memberships after Supabase login. |


### 4.3 Cooperatives & Memberships (`app.api.v1.endpoints.cooperatives` — 7 operations)

#### `GET /api/v1/cooperatives` (`list_cooperatives`)
| Property | Details |
|---|---|
| **Purpose** | List accessible cooperatives (`app.api.v1.endpoints.cooperatives:65-84`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CooperativeListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (`list_farms`/`list_cooperatives` scoped to accessible memberships) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List accessible cooperatives |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/cooperatives` (`create_cooperative`)
| Property | Details |
|---|---|
| **Purpose** | Create a cooperative (`app.api.v1.endpoints.cooperatives:44-57`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CooperativeCreate` |
| **Response Body & Success Codes** | `201` (application/json: `CooperativeResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a cooperative |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/cooperatives/{cooperative_id}` (`get_cooperative`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a cooperative by ID (`app.api.v1.endpoints.cooperatives:92-98`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CooperativeResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allow_platform_admin=True |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a cooperative by ID |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/cooperatives/{cooperative_id}` (`update_cooperative`)
| Property | Details |
|---|---|
| **Purpose** | Update cooperative metadata (`app.api.v1.endpoints.cooperatives:106-128`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CooperativeUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `CooperativeResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'}, allow_platform_admin=True |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update cooperative metadata |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/cooperatives/{cooperative_id}/memberships` (`list_cooperative_memberships`)
| Property | Details |
|---|---|
| **Purpose** | List cooperative memberships (`app.api.v1.endpoints.cooperatives:136-155`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CooperativeMembershipListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'}, allow_platform_admin=True |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List cooperative memberships |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/cooperatives/{cooperative_id}/memberships` (`create_cooperative_membership`)
| Property | Details |
|---|---|
| **Purpose** | Grant a cooperative membership (`app.api.v1.endpoints.cooperatives:164-186`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CooperativeMembershipCreate` |
| **Response Body & Success Codes** | `201` (application/json: `CooperativeMembershipResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'}, allow_platform_admin=True |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Grant a cooperative membership |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/cooperatives/{cooperative_id}/memberships/{membership_id}` (`update_cooperative_membership`)
| Property | Details |
|---|---|
| **Purpose** | Update a cooperative membership (`app.api.v1.endpoints.cooperatives:194-218`) |
| **Path Parameters** | `membership_id` (`string (uuid)`, required); `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CooperativeMembershipUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `CooperativeMembershipResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'}, allow_platform_admin=True |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update a cooperative membership |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.4 Farms & Memberships (`app.api.v1.endpoints.farms` — 7 operations)

#### `GET /api/v1/farms` (`list_farms`)
| Property | Details |
|---|---|
| **Purpose** | List accessible farms (`app.api.v1.endpoints.farms:64-79`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `FarmListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (`list_farms`/`list_cooperatives` scoped to accessible memberships) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List accessible farms |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms` (`create_farm`)
| Property | Details |
|---|---|
| **Purpose** | Create a farm (`app.api.v1.endpoints.farms:43-56`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FarmCreate` |
| **Response Body & Success Codes** | `201` (application/json: `FarmResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (becomes `owner`; linking `cooperative_id` requires `coop_admin` or `platform_admin`) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}` (`get_farm`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a farm by ID (`app.api.v1.endpoints.farms:87-91`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `FarmResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a farm by ID |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/farms/{farm_id}` (`update_farm`)
| Property | Details |
|---|---|
| **Purpose** | Update farm metadata (`app.api.v1.endpoints.farms:99-117`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FarmUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `FarmResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update farm metadata |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/memberships` (`list_farm_memberships`)
| Property | Details |
|---|---|
| **Purpose** | List farm memberships (`app.api.v1.endpoints.farms:125-148`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `FarmMembershipListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `User` + service-level tenant/role check |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List farm memberships |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/memberships` (`create_farm_membership`)
| Property | Details |
|---|---|
| **Purpose** | Grant a farm membership (`app.api.v1.endpoints.farms:157-175`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FarmMembershipCreate` |
| **Response Body & Success Codes** | `201` (application/json: `FarmMembershipResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Farm `owner` or `platform_admin` |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Grant a farm membership |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/farms/{farm_id}/memberships/{membership_id}` (`update_farm_membership`)
| Property | Details |
|---|---|
| **Purpose** | Update a farm membership (`app.api.v1.endpoints.farms:183-203`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required); `membership_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FarmMembershipUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `FarmMembershipResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Farm `owner` or `platform_admin` |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update a farm membership |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.5 Animals, Deaths & Transfers (`app.api.v1.endpoints.animals` — 12 operations)

#### `POST /api/v1/animal-transfers/{transfer_id}/accept` (`accept_transfer`)
| Property | Details |
|---|---|
| **Purpose** | Accept a pending animal transfer (`app.api.v1.endpoints.animals:288-306`) |
| **Path Parameters** | `transfer_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalTransferActionRequest` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalTransferResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Accept a pending animal transfer |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animal-transfers/{transfer_id}/cancel` (`cancel_transfer`)
| Property | Details |
|---|---|
| **Purpose** | Cancel a pending animal transfer (`app.api.v1.endpoints.animals:340-358`) |
| **Path Parameters** | `transfer_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalTransferActionRequest` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalTransferResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Cancel a pending animal transfer |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animal-transfers/{transfer_id}/reject` (`reject_transfer`)
| Property | Details |
|---|---|
| **Purpose** | Reject a pending animal transfer (`app.api.v1.endpoints.animals:314-332`) |
| **Path Parameters** | `transfer_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalTransferActionRequest` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalTransferResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Reject a pending animal transfer |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/animals/{animal_id}` (`get_animal`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve an animal profile (`app.api.v1.endpoints.animals:106-118`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve an animal profile |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/animals/{animal_id}` (`update_animal`)
| Property | Details |
|---|---|
| **Purpose** | Update routine animal profile fields (`app.api.v1.endpoints.animals:126-144`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` or `farmer` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update routine animal profile fields |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/animals/{animal_id}/death-verification` (`verify_animal_death`)
| Property | Details |
|---|---|
| **Purpose** | Verify or flag a reported animal death (vet only) (`app.api.v1.endpoints.animals:204-222`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalDeathVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify or flag a reported animal death (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animals/{animal_id}/report-death` (`report_animal_death`)
| Property | Details |
|---|---|
| **Purpose** | Report an animal death (pending vet verification) (`app.api.v1.endpoints.animals:178-196`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalDeathReportRequest` |
| **Response Body & Success Codes** | `200` (application/json: `AnimalResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Report an animal death (pending vet verification) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/animals/{animal_id}/timeline` (`get_animal_timeline`)
| Property | Details |
|---|---|
| **Purpose** | Get animal profile and Option A timeline (`app.api.v1.endpoints.animals:152-170`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalTimelineResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | Computed/aggregated DB read across reproductive events, complications, recovery, interventions, transfers |
| **Frontend Behavior** | Get animal profile and Option A timeline |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/animals/{animal_id}/transfers` (`list_animal_transfers`)
| Property | Details |
|---|---|
| **Purpose** | List visible transfer records for an animal (`app.api.v1.endpoints.animals:257-280`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalTransferListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List visible transfer records for an animal |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animals/{animal_id}/transfers` (`initiate_transfer`)
| Property | Details |
|---|---|
| **Purpose** | Initiate an animal farm transfer (`app.api.v1.endpoints.animals:231-249`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalTransferCreate` |
| **Response Body & Success Codes** | `201` (application/json: `AnimalTransferResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Initiate an animal farm transfer |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/animals` (`list_farm_animals`)
| Property | Details |
|---|---|
| **Purpose** | List animals on a farm (`app.api.v1.endpoints.animals:76-98`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]); `status` (`string` \| `null`, default=`None`); `species` (`string` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List animals on a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/animals` (`register_animal`)
| Property | Details |
|---|---|
| **Purpose** | Register an animal under a farm (`app.api.v1.endpoints.animals:48-68`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AnimalCreate` |
| **Response Body & Success Codes** | `201` (application/json: `AnimalResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'farmer'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Register an animal under a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.6 Reproductive Events & Complications (`app.api.v1.endpoints.reproduction` — 10 operations)

#### `GET /api/v1/animals/{animal_id}/reproductive-events` (`list_reproductive_events`)
| Property | Details |
|---|---|
| **Purpose** | List reproductive events for an animal (Option A) (`app.api.v1.endpoints.reproduction:171-194`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ReproductiveEventListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List reproductive events for an animal (Option A) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animals/{animal_id}/reproductive-events` (`create_reproductive_event`)
| Property | Details |
|---|---|
| **Purpose** | Record a reproductive event (`app.api.v1.endpoints.reproduction:126-163`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Idempotency-Key` (`string` \| `null`, default=`None`); `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ReproductiveEventCreate` |
| **Response Body & Success Codes** | `201` (application/json: `ReproductiveEventResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Record a reproductive event |
| **Limitations** | Supports optional `Idempotency-Key` header (24h TTL, SHA-256 fingerprint). Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/complication-categories` (`list_complication_categories`)
| Property | Details |
|---|---|
| **Purpose** | List complication categories (`app.api.v1.endpoints.reproduction:47-69`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`50` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]); `include_inactive` (`boolean`, default=`False`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ComplicationCategoryListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (`list_farms`/`list_cooperatives` scoped to accessible memberships) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List complication categories |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/complication-categories` (`create_complication_category`)
| Property | Details |
|---|---|
| **Purpose** | Create a complication category (`app.api.v1.endpoints.reproduction:78-91`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ComplicationCategoryCreate` |
| **Response Body & Success Codes** | `201` (application/json: `ComplicationCategoryResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a complication category |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/complication-categories/{category_id}` (`update_complication_category`)
| Property | Details |
|---|---|
| **Purpose** | Update non-clinical complication category metadata (`app.api.v1.endpoints.reproduction:99-117`) |
| **Path Parameters** | `category_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ComplicationCategoryUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `ComplicationCategoryResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update non-clinical complication category metadata |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/complications/{complication_id}/verification` (`verify_complication`)
| Property | Details |
|---|---|
| **Purpose** | Verify or approve a complication category (vet only) (`app.api.v1.endpoints.reproduction:297-315`) |
| **Path Parameters** | `complication_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ComplicationVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `ComplicationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify or approve a complication category (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/reproductive-events/{event_id}` (`get_reproductive_event`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a reproductive event by ID (`app.api.v1.endpoints.reproduction:202-214`) |
| **Path Parameters** | `event_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ReproductiveEventResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a reproductive event by ID |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/reproductive-events/{event_id}/complications` (`list_complications`)
| Property | Details |
|---|---|
| **Purpose** | List complications linked to a reproductive event (`app.api.v1.endpoints.reproduction:275-289`) |
| **Path Parameters** | `event_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ComplicationListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List complications linked to a reproductive event |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/reproductive-events/{event_id}/complications` (`create_complication`)
| Property | Details |
|---|---|
| **Purpose** | Record a complication linked to a reproductive event (`app.api.v1.endpoints.reproduction:249-267`) |
| **Path Parameters** | `event_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ComplicationCreate` |
| **Response Body & Success Codes** | `201` (application/json: `ComplicationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Record a complication linked to a reproductive event |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/reproductive-events/{event_id}/verification` (`verify_reproductive_event`)
| Property | Details |
|---|---|
| **Purpose** | Verify or flag a reproductive event (vet only) (`app.api.v1.endpoints.reproduction:222-240`) |
| **Path Parameters** | `event_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ReproductiveEventVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `ReproductiveEventResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify or flag a reproductive event (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.7 Recovery Cases, Follow-ups, Reminders & Media (`app.api.v1.endpoints.recovery` — 18 operations)

#### `POST /api/v1/farms/{farm_id}/media` (`register_media_metadata`)
| Property | Details |
|---|---|
| **Purpose** | Register private media metadata (no upload/signed URL) (`app.api.v1.endpoints.recovery:441-461`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `MediaFileCreate` |
| **Response Body & Success Codes** | `201` (application/json: `MediaFileResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'farmer', 'veterinarian'} |
| **Persistence** | DB metadata (`media_files`) with server-generated `object_key` (follow up with `POST /media/{id}/upload-url`) |
| **Frontend Behavior** | Register private media metadata (no upload/signed URL) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/recovery-cases` (`list_farm_recovery_cases`)
| Property | Details |
|---|---|
| **Purpose** | List recovery cases for a farm (`app.api.v1.endpoints.recovery:90-114`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]); `status` (`string` \| `null`, default=`None`); `due_date` (`string (date)` \| `null`, default=`None`); `animal_id` (`string (uuid)` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `RecoveryCaseListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List recovery cases for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/reminders` (`list_farm_reminders`)
| Property | Details |
|---|---|
| **Purpose** | List reminder jobs for a farm (`app.api.v1.endpoints.recovery:358-378`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]); `status` (`string` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ReminderJobListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List reminder jobs for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/reminders/sync-overdue` (`sync_overdue_reminders`)
| Property | Details |
|---|---|
| **Purpose** | Idempotently detect overdue follow-ups and queue reminders (`app.api.v1.endpoints.recovery:386-403`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `OverdueSyncResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'farmer', 'veterinarian'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Idempotently detect overdue follow-ups and queue reminders |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/followups/{followup_id}/cancel` (`cancel_followup`)
| Property | Details |
|---|---|
| **Purpose** | Cancel a scheduled or overdue follow-up (`app.api.v1.endpoints.recovery:301-319`) |
| **Path Parameters** | `followup_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FollowupCancelRequest` |
| **Response Body & Success Codes** | `200` (application/json: `FollowupResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Cancel a scheduled or overdue follow-up |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/followups/{followup_id}/complete` (`complete_followup`)
| Property | Details |
|---|---|
| **Purpose** | Complete a follow-up observation (`app.api.v1.endpoints.recovery:275-293`) |
| **Path Parameters** | `followup_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FollowupCompleteRequest` |
| **Response Body & Success Codes** | `200` (application/json: `FollowupResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Complete a follow-up observation |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/followups/{followup_id}/verification` (`verify_followup`)
| Property | Details |
|---|---|
| **Purpose** | Verify a completed follow-up (vet only) (`app.api.v1.endpoints.recovery:327-345`) |
| **Path Parameters** | `followup_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FollowupVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `FollowupResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify a completed follow-up (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/media/{media_id}` (`get_media_metadata`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve private media metadata (`app.api.v1.endpoints.recovery:469-481`) |
| **Path Parameters** | `media_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MediaFileResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve private media metadata |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `DELETE /api/v1/media/{media_id}` (`delete_media`)
| Property | Details |
|---|---|
| **Purpose** | Soft-delete private media and remove its storage object (`app.api.v1.endpoints.recovery:537-553`) |
| **Path Parameters** | `media_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MediaFileResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` on `media.farm_id` with `owner`, `farmer`, or `veterinarian` role (`404` non-member/deleted, `403` e.g. `inspector`) |
| **Persistence** | Soft-deletes `media_files.status='deleted'` in PostgreSQL + removes object from Supabase Storage |
| **Frontend Behavior** | Soft-delete private media and remove its storage object |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/media/{media_id}/download-url` (`get_media_download_url`)
| Property | Details |
|---|---|
| **Purpose** | Issue a short-lived signed download URL for private media (`app.api.v1.endpoints.recovery:512-529`) |
| **Path Parameters** | `media_id` (`string (uuid)`, required) |
| **Query Parameters** | `expires_in` (`integer`, default=`300` [minimum=60, maximum=900]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MediaSignedUrlResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `media.farm_id` (`404` non-member/deleted) |
| **Persistence** | Server-signed short-lived Supabase Storage URL (never logged or persisted; `503` if unconfigured) |
| **Frontend Behavior** | Issue a short-lived signed download URL for private media |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/media/{media_id}/upload-url` (`create_media_upload_url`)
| Property | Details |
|---|---|
| **Purpose** | Issue a short-lived signed upload URL for private media (`app.api.v1.endpoints.recovery:489-504`) |
| **Path Parameters** | `media_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MediaSignedUrlResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` on `media.farm_id` with `owner`, `farmer`, or `veterinarian` role (`404` non-member/deleted, `403` e.g. `inspector`) |
| **Persistence** | Server-signed short-lived Supabase Storage URL (never logged or persisted; `503` if unconfigured) |
| **Frontend Behavior** | Issue a short-lived signed upload URL for private media |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/recovery-cases/{case_id}` (`get_recovery_case`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a recovery case (`app.api.v1.endpoints.recovery:122-134`) |
| **Path Parameters** | `case_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `RecoveryCaseResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a recovery case |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/recovery-cases/{case_id}` (`update_recovery_case`)
| Property | Details |
|---|---|
| **Purpose** | Update routine recovery case metadata (`app.api.v1.endpoints.recovery:142-160`) |
| **Path Parameters** | `case_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `RecoveryCaseUpdate` |
| **Response Body & Success Codes** | `200` (application/json: `RecoveryCaseResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Update routine recovery case metadata |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/recovery-cases/{case_id}/close` (`close_recovery_case`)
| Property | Details |
|---|---|
| **Purpose** | Close a recovery case (vet only) (`app.api.v1.endpoints.recovery:168-186`) |
| **Path Parameters** | `case_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `RecoveryCaseCloseRequest` |
| **Response Body & Success Codes** | `200` (application/json: `RecoveryCaseResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Close a recovery case (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/recovery-cases/{case_id}/followups` (`list_followups`)
| Property | Details |
|---|---|
| **Purpose** | List follow-ups for a recovery case (`app.api.v1.endpoints.recovery:245-267`) |
| **Path Parameters** | `case_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `FollowupListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List follow-ups for a recovery case |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/recovery-cases/{case_id}/followups` (`schedule_followup`)
| Property | Details |
|---|---|
| **Purpose** | Schedule a follow-up for a recovery case (`app.api.v1.endpoints.recovery:200-237`) |
| **Path Parameters** | `case_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Idempotency-Key` (`string` \| `null`, default=`None`); `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FollowupCreate` |
| **Response Body & Success Codes** | `201` (application/json: `FollowupResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Schedule a follow-up for a recovery case |
| **Limitations** | Supports optional `Idempotency-Key` header (24h TTL, SHA-256 fingerprint). Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/reminders/{reminder_id}/acknowledge` (`acknowledge_reminder`)
| Property | Details |
|---|---|
| **Purpose** | Acknowledge a reminder job (`app.api.v1.endpoints.recovery:411-427`) |
| **Path Parameters** | `reminder_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `ReminderJobResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Acknowledge a reminder job |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/reproductive-events/{event_id}/recovery-cases` (`open_recovery_case`)
| Property | Details |
|---|---|
| **Purpose** | Open a recovery case for a reproductive event (`app.api.v1.endpoints.recovery:64-82`) |
| **Path Parameters** | `event_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `RecoveryCaseCreate` |
| **Response Body & Success Codes** | `201` (application/json: `RecoveryCaseResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Open a recovery case for a reproductive event |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.8 Interventions & Drug Declarations (`app.api.v1.endpoints.interventions` — 6 operations)

#### `GET /api/v1/animals/{animal_id}/interventions` (`list_interventions`)
| Property | Details |
|---|---|
| **Purpose** | List interventions for an animal (Option A) (`app.api.v1.endpoints.interventions:72-95`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `InterventionListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List interventions for an animal (Option A) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animals/{animal_id}/interventions` (`create_intervention`)
| Property | Details |
|---|---|
| **Purpose** | Record a performed intervention (`app.api.v1.endpoints.interventions:46-64`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `InterventionCreate` |
| **Response Body & Success Codes** | `201` (application/json: `InterventionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner`, `farmer`, or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Record a performed intervention |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/drug-declarations/{declaration_id}/verification` (`verify_drug_declaration`)
| Property | Details |
|---|---|
| **Purpose** | Verify or flag a drug declaration (vet only) (`app.api.v1.endpoints.interventions:188-206`) |
| **Path Parameters** | `declaration_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `DrugDeclarationVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `DrugDeclarationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify or flag a drug declaration (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/drug-declarations` (`list_drug_declarations`)
| Property | Details |
|---|---|
| **Purpose** | List drug declarations for a farm (`app.api.v1.endpoints.interventions:158-180`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]); `declaration_type` (`string` \| `null`, default=`None`); `verification_status` (`string` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `DrugDeclarationListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List drug declarations for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/drug-declarations` (`create_drug_declaration`)
| Property | Details |
|---|---|
| **Purpose** | Create a drug declaration or pledge (`app.api.v1.endpoints.interventions:130-150`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `DrugDeclarationCreate` |
| **Response Body & Success Codes** | `201` (application/json: `DrugDeclarationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'farmer', 'veterinarian'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a drug declaration or pledge |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/interventions/{intervention_id}/verification` (`verify_intervention`)
| Property | Details |
|---|---|
| **Purpose** | Verify or flag an intervention log (vet only) (`app.api.v1.endpoints.interventions:103-121`) |
| **Path Parameters** | `intervention_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `InterventionVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `InterventionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `veterinarian` role (404 non-member, 403 non-vet) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify or flag an intervention log (vet only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.9 Phase 1 Welfare Rule Versions & Farm Tiers (`app.api.v1.endpoints.welfare` — 5 operations)

#### `GET /api/v1/farms/{farm_id}/welfare-tiers` (`list_farm_welfare_tiers`)
| Property | Details |
|---|---|
| **Purpose** | List welfare tier snapshots for a farm (`app.api.v1.endpoints.welfare:141-156`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `WelfareTierListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List welfare tier snapshots for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/welfare-tiers/calculate` (`calculate_welfare_tier`)
| Property | Details |
|---|---|
| **Purpose** | Calculate an immutable welfare tier snapshot for a farm (`app.api.v1.endpoints.welfare:113-133`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `WelfareTierCalculateRequest` |
| **Response Body & Success Codes** | `201` (application/json: `WelfareTierResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'veterinarian'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Calculate an immutable welfare tier snapshot for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/welfare-rule-versions` (`list_rule_versions`)
| Property | Details |
|---|---|
| **Purpose** | List welfare rule versions (`app.api.v1.endpoints.welfare:88-104`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `WelfareRuleVersionListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (`list_farms`/`list_cooperatives` scoped to accessible memberships) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List welfare rule versions |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/welfare-rule-versions` (`create_rule_version`)
| Property | Details |
|---|---|
| **Purpose** | Create a draft welfare rule version (`app.api.v1.endpoints.welfare:43-56`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `WelfareRuleVersionCreate` |
| **Response Body & Success Codes** | `201` (application/json: `WelfareRuleVersionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a draft welfare rule version |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/welfare-rule-versions/{rule_version_id}/approve` (`approve_rule_version`)
| Property | Details |
|---|---|
| **Purpose** | Approve a draft welfare rule version (`app.api.v1.endpoints.welfare:64-80`) |
| **Path Parameters** | `rule_version_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `WelfareRuleVersionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Approve a draft welfare rule version |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.10 Field Checks, Digital Welfare Passports & Consents (`app.api.v1.endpoints.passports` — 6 operations)

#### `POST /api/v1/animals/{animal_id}/passports` (`generate_passport`)
| Property | Details |
|---|---|
| **Purpose** | Generate a JSON-snapshot-only Digital Welfare Passport (`app.api.v1.endpoints.passports:120-138`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `WelfarePassportCreate` |
| **Response Body & Success Codes** | `201` (application/json: `WelfarePassportResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` or `veterinarian` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Generate a JSON-snapshot-only Digital Welfare Passport |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/field-checks` (`list_farm_field_checks`)
| Property | Details |
|---|---|
| **Purpose** | List field checks for a farm (`app.api.v1.endpoints.passports:94-111`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `FieldCheckListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'veterinarian', 'inspector'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List field checks for a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/field-checks` (`create_field_check`)
| Property | Details |
|---|---|
| **Purpose** | Create an append-only inspector field check (`app.api.v1.endpoints.passports:47-86`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Idempotency-Key` (`string` \| `null`, default=`None`); `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `FieldCheckCreate` |
| **Response Body & Success Codes** | `201` (application/json: `FieldCheckResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'inspector'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create an append-only inspector field check |
| **Limitations** | Supports optional `Idempotency-Key` header (24h TTL, SHA-256 fingerprint). Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/passport-consents/{consent_id}/revoke` (`revoke_passport_consent`)
| Property | Details |
|---|---|
| **Purpose** | Revoke a passport sharing consent (`app.api.v1.endpoints.passports:196-214`) |
| **Path Parameters** | `consent_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `PassportConsentRevokeRequest` |
| **Response Body & Success Codes** | `200` (application/json: `PassportConsentResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Revoke a passport sharing consent |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/passports/{passport_id}` (`get_passport`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a Digital Welfare Passport (farm member or active consent) (`app.api.v1.endpoints.passports:146-161`) |
| **Path Parameters** | `passport_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `WelfarePassportResponse` \| `SharedWelfarePassportResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Owning-farm active member OR user/org with active non-expired `PassportConsent` (`404` otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a Digital Welfare Passport (farm member or active consent) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/passports/{passport_id}/consents` (`grant_passport_consent`)
| Property | Details |
|---|---|
| **Purpose** | Grant independent sharing consent for a welfare passport (`app.api.v1.endpoints.passports:170-188`) |
| **Path Parameters** | `passport_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `PassportConsentCreate` |
| **Response Body & Success Codes** | `201` (application/json: `PassportConsentResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Grant independent sharing consent for a welfare passport |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.11 Calf Care, NGO Organizations & Adoptions (`app.api.v1.endpoints.calfcare` — 12 operations)

#### `GET /api/v1/calf-adoptions` (`list_calf_adoptions`)
| Property | Details |
|---|---|
| **Purpose** | List visible calf adoption records (`app.api.v1.endpoints.calfcare:259-285`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CalfAdoptionListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (filtered to own farms + verified NGOs; `available` listings visible to verified NGOs) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List visible calf adoption records |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/calf-adoptions/{adoption_id}/claim` (`claim_calf_adoption`)
| Property | Details |
|---|---|
| **Purpose** | Claim a listed male calf (verified NGO only) (`app.api.v1.endpoints.calfcare:293-311`) |
| **Path Parameters** | `adoption_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CalfAdoptionClaimRequest` |
| **Response Body & Success Codes** | `200` (application/json: `CalfAdoptionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `NgoMembership` (`ngo_admin` or `ngo_worker`) on a **verified** NGO |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Claim a listed male calf (verified NGO only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/calf-adoptions/{adoption_id}/handover` (`record_adoption_handover`)
| Property | Details |
|---|---|
| **Purpose** | Record handover of a claimed calf (`app.api.v1.endpoints.calfcare:319-337`) |
| **Path Parameters** | `adoption_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CalfAdoptionHandoverRequest` |
| **Response Body & Success Codes** | `200` (application/json: `CalfAdoptionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Farm `owner`/`veterinarian` OR active verified-NGO member (`ngo_admin`/`ngo_worker`) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Record handover of a claimed calf |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/calf-adoptions/{adoption_id}/survival-check` (`record_survival_check`)
| Property | Details |
|---|---|
| **Purpose** | Record post-handover survival check (`app.api.v1.endpoints.calfcare:345-363`) |
| **Path Parameters** | `adoption_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CalfAdoptionSurvivalCheckRequest` |
| **Response Body & Success Codes** | `200` (application/json: `CalfAdoptionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Farm `owner`/`veterinarian` OR active verified-NGO member (`ngo_admin`/`ngo_worker`) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Record post-handover survival check |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/calves/{calf_id}/adoptions` (`list_calf_for_adoption`)
| Property | Details |
|---|---|
| **Purpose** | List a male calf for verified NGO adoption (`app.api.v1.endpoints.calfcare:233-251`) |
| **Path Parameters** | `calf_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CalfAdoptionCreate` |
| **Response Body & Success Codes** | `201` (application/json: `CalfAdoptionResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` with `owner` role (accept/reject on destination farm; cancel/initiate on source farm) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List a male calf for verified NGO adoption |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/farms/{farm_id}/calves` (`list_farm_calves`)
| Property | Details |
|---|---|
| **Purpose** | List calves registered on a farm (`app.api.v1.endpoints.calfcare:209-224`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `CalfListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on `farm_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List calves registered on a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/farms/{farm_id}/calves` (`register_calf`)
| Property | Details |
|---|---|
| **Purpose** | Register a newborn calf on a farm (`app.api.v1.endpoints.calfcare:181-201`) |
| **Path Parameters** | `farm_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `CalfCreate` |
| **Response Body & Success Codes** | `201` (application/json: `CalfResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'owner', 'farmer', 'veterinarian'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Register a newborn calf on a farm |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/ngo-organizations` (`list_ngos`)
| Property | Details |
|---|---|
| **Purpose** | List NGO organizations (`app.api.v1.endpoints.calfcare:75-91`) |
| **Path Parameters** | None |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `NgoOrganizationListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List NGO organizations |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/ngo-organizations` (`register_ngo`)
| Property | Details |
|---|---|
| **Purpose** | Submit an NGO / Gaushala registration (starts pending) (`app.api.v1.endpoints.calfcare:54-67`) |
| **Path Parameters** | None |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `NgoOrganizationCreate` |
| **Response Body & Success Codes** | `201` (application/json: `NgoOrganizationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active user (creator becomes `ngo_admin`) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Submit an NGO / Gaushala registration (starts pending) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/ngo-organizations/{ngo_id}/memberships` (`list_ngo_memberships`)
| Property | Details |
|---|---|
| **Purpose** | List memberships for an NGO organization (`app.api.v1.endpoints.calfcare:152-172`) |
| **Path Parameters** | `ngo_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `NgoMembershipListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `NgoMembership` on `ngo_id` or `platform_admin` |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List memberships for an NGO organization |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/ngo-organizations/{ngo_id}/memberships` (`add_ngo_membership`)
| Property | Details |
|---|---|
| **Purpose** | Grant membership in an NGO organization (`app.api.v1.endpoints.calfcare:126-144`) |
| **Path Parameters** | `ngo_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `NgoMembershipCreate` |
| **Response Body & Success Codes** | `201` (application/json: `NgoMembershipResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `ngo_admin` on target NGO or `platform_admin` |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Grant membership in an NGO organization |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `PATCH /api/v1/ngo-organizations/{ngo_id}/verification` (`verify_ngo`)
| Property | Details |
|---|---|
| **Purpose** | Verify, suspend, or reject an NGO organization (platform_admin only) (`app.api.v1.endpoints.calfcare:99-117`) |
| **Path Parameters** | `ngo_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `NgoVerificationRequest` |
| **Response Body & Success Codes** | `200` (application/json: `NgoOrganizationResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | `platform_role == 'platform_admin'` (403 otherwise) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Verify, suspend, or reject an NGO organization (platform_admin only) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |


### 4.12 Cooperative Bonus Runs & Milk Batch Traceability (`app.api.v1.endpoints.traceability` — 10 operations)

#### `GET /api/v1/bonus-runs/{run_id}` (`get_bonus_run_detail`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve a cooperative bonus run and its lines (`app.api.v1.endpoints.traceability:101-121`) |
| **Path Parameters** | `run_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `BonusRunDetailResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `CooperativeMembership` on run's cooperative |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Retrieve a cooperative bonus run and its lines |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/bonus-runs/{run_id}/approve` (`approve_bonus_run`)
| Property | Details |
|---|---|
| **Purpose** | Approve a bonus run (maker-checker enforced) (`app.api.v1.endpoints.traceability:158-176`) |
| **Path Parameters** | `run_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `BonusRunApproveRequest` |
| **Response Body & Success Codes** | `200` (application/json: `BonusRunResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `CooperativeMembership` with `coop_admin` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Approve a bonus run (maker-checker enforced) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/bonus-runs/{run_id}/calculate` (`calculate_bonus_run`)
| Property | Details |
|---|---|
| **Purpose** | Calculate transparent farm bonus lines for a draft run (`app.api.v1.endpoints.traceability:129-150`) |
| **Path Parameters** | `run_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `BonusRunCalculateRequest` |
| **Response Body & Success Codes** | `200` (application/json: `BonusRunDetailResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `CooperativeMembership` with `coop_admin` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Calculate transparent farm bonus lines for a draft run |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/cooperatives/{cooperative_id}/bonus-runs` (`list_cooperative_bonus_runs`)
| Property | Details |
|---|---|
| **Purpose** | List cooperative bonus runs (`app.api.v1.endpoints.traceability:78-93`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `BonusRunListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `CooperativeMembership` on `cooperative_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List cooperative bonus runs |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/cooperatives/{cooperative_id}/bonus-runs` (`create_bonus_run`)
| Property | Details |
|---|---|
| **Purpose** | Create a draft cooperative bonus run (`app.api.v1.endpoints.traceability:49-70`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `BonusRunCreate` |
| **Response Body & Success Codes** | `201` (application/json: `BonusRunResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a draft cooperative bonus run |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/cooperatives/{cooperative_id}/milk-batches` (`list_cooperative_milk_batches`)
| Property | Details |
|---|---|
| **Purpose** | List cooperative milk batches (`app.api.v1.endpoints.traceability:214-229`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MilkBatchListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `CooperativeMembership` on `cooperative_id` (404 if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List cooperative milk batches |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/cooperatives/{cooperative_id}/milk-batches` (`create_milk_batch`)
| Property | Details |
|---|---|
| **Purpose** | Create a draft cooperative milk batch (`app.api.v1.endpoints.traceability:185-206`) |
| **Path Parameters** | `cooperative_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `MilkBatchCreate` |
| **Response Body & Success Codes** | `201` (application/json: `MilkBatchResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | allowed_roles={'coop_admin'} |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Create a draft cooperative milk batch |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/milk-batches/{batch_id}/publish` (`publish_milk_batch`)
| Property | Details |
|---|---|
| **Purpose** | Reconcile shares and publish a milk batch (`app.api.v1.endpoints.traceability:264-280`) |
| **Path Parameters** | `batch_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `MilkBatchResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `CooperativeMembership` with `coop_admin` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Reconcile shares and publish a milk batch |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/milk-batches/{batch_id}/shares` (`add_batch_farm_share`)
| Property | Details |
|---|---|
| **Purpose** | Add a cooperative farm share to a draft milk batch (`app.api.v1.endpoints.traceability:238-256`) |
| **Path Parameters** | `batch_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `BatchFarmShareInput` |
| **Response Body & Success Codes** | `201` (application/json: `BatchFarmShareResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 403 (insufficient role), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `CooperativeMembership` with `coop_admin` role |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | Add a cooperative farm share to a draft milk batch |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `GET /api/v1/public/milk-batches/{public_qr_code}` (`get_public_milk_batch`)
| Property | Details |
|---|---|
| **Purpose** | Public aggregate batch QR traceability lookup (`app.api.v1.endpoints.traceability:288-296`) |
| **Path Parameters** | `public_qr_code` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | None |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `PublicMilkBatchResponse`) |
| **Error Codes** | 200, 404 |
| **Authentication** | Public |
| **Authorization** | None (must be `published` batch) |
| **Persistence** | DB read (`milk_batches`, `batch_farm_shares`, `farms`, `cooperatives`) |
| **Frontend Behavior** | Public aggregate batch QR traceability lookup |
| **Limitations** | Consumer QR traceability view; never exposes farmer PII or unverified private records. |


### 4.13 Deterministic Grounded AI Summaries (`app.api.v1.endpoints.ai` — 2 operations)

#### `GET /api/v1/animals/{animal_id}/ai-summaries` (`list_ai_summaries`)
| Property | Details |
|---|---|
| **Purpose** | List grounded AI summaries for an animal (Option A) (`app.api.v1.endpoints.ai:58-83`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | `limit` (`integer`, default=`20` [minimum=1, maximum=100]); `offset` (`integer`, default=`0` [minimum=0]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AiSummaryListResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | DB-persisted (PostgreSQL) |
| **Frontend Behavior** | List grounded AI summaries for an animal (Option A) |
| **Limitations** | Standard Phase 1 tenant isolation (`404` on non-membership). |

#### `POST /api/v1/animals/{animal_id}/ai-summaries` (`generate_ai_summary`)
| Property | Details |
|---|---|
| **Purpose** | Generate a deterministic cited lifetime summary (no external LLM) (`app.api.v1.endpoints.ai:32-50`) |
| **Path Parameters** | `animal_id` (`string (uuid)`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`); `X-Request-ID` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `AiSummaryCreate` |
| **Response Body & Success Codes** | `201` (application/json: `AiSummaryResponse`) |
| **Error Codes** | 401 (unauthenticated/inactive user), 422 (validation), 503 (JWKS unconfigured/unreachable), 404 (missing or non-member), 409 (conflict / duplicate / state transition) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on the animal/resource's current farm (`404` if non-member) |
| **Persistence** | Computed deterministically from DB clinical records (`Option A`) & persisted in `ai_summaries` |
| **Frontend Behavior** | Generate a deterministic cited lifetime summary (no external LLM) |
| **Limitations** | Deterministic template grounded in DB UUIDs; does not diagnose or call external LLM. |


### 4.14 Phase 2 Smart Shed CCTV Pipeline (Prototype) (`app.api.v1.endpoints.smart_shed` — 12 operations)

#### `GET /api/v1/smart-shed/analytics/welfare` (`get_welfare_analytics_endpoint`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve aggregate welfare assessment analytics across authorized farm jobs (`app.api.v1.endpoints.smart_shed:557-605`) |
| **Path Parameters** | None |
| **Query Parameters** | `farm_id` (`string (uuid)` \| `null`, default=`None`); `job_id` (`string` \| `null`, default=`None`); `min_duration_seconds` (`number` \| `null`, default=`None`); `enable_scoring` (`boolean` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `WelfareAnalyticsResponse`) |
| **Error Codes** | 400 (bad ID), 401, 404 (farm/job not found or non-member), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` on requested `farm_id`/`job_id` (`404` non-member), or scoped to caller's active `FarmMembership`s when omitted |
| **Persistence** | Computed dynamically from persisted authorized farm job behaviors JSON |
| **Frontend Behavior** | Retrieve aggregate welfare assessment analytics across authorized farm jobs |
| **Limitations** | Excludes other farms and legacy `farm_id=None` jobs; numerical scoring disabled by default (`SMART_SHED_WELFARE_SCORING_ENABLED=false`); feeding/drinking `UNAVAILABLE`. |

#### `GET /api/v1/smart-shed/animals/{track_id}/welfare` (`get_animal_welfare_assessment`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve explainable welfare assessment for one temporary track ID (`app.api.v1.endpoints.smart_shed:475-509`) |
| **Path Parameters** | `track_id` (`integer`, required) |
| **Query Parameters** | `job_id` (`string`, required); `window_start` (`number` \| `null`, default=`None`); `window_end` (`number` \| `null`, default=`None`); `min_duration_seconds` (`number` \| `null`, default=`None`); `enable_scoring` (`boolean` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalWelfareAssessment`) |
| **Error Codes** | 400 (bad ID), 401, 404 (job/track not found, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on job's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Computed dynamically from persisted job detections/behaviors JSON |
| **Frontend Behavior** | Retrieve explainable welfare assessment for one temporary track ID |
| **Limitations** | Numerical scoring disabled by default (`SMART_SHED_WELFARE_SCORING_ENABLED=false`); feeding/drinking `UNAVAILABLE`. |

#### `GET /api/v1/smart-shed/jobs/{job_id}` (`get_job_status`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve processing job status and summary (`app.api.v1.endpoints.smart_shed:276-296`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `SmartShedJobResponse`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve processing job status and summary |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/analytics` (`get_job_behavior_analytics`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve video-level behaviour analytics summary (`app.api.v1.endpoints.smart_shed:431-452`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `VideoBehaviorAnalytics`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve video-level behaviour analytics summary |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/animals/{track_id}/timeline` (`get_animal_behavior_timeline`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve behaviour timeline for one temporary tracking ID (`app.api.v1.endpoints.smart_shed:401-423`) |
| **Path Parameters** | `job_id` (`string`, required); `track_id` (`integer`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `AnimalBehaviorTimeline`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve behaviour timeline for one temporary tracking ID |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/behaviors` (`get_job_behaviors`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve paginated behaviour observations for a completed job (`app.api.v1.endpoints.smart_shed:369-393`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | `offset` (`integer`, default=`0` [minimum=0]); `limit` (`integer`, default=`100` [minimum=1, maximum=500]); `track_id` (`integer` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `SmartShedBehaviorsResponse`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve paginated behaviour observations for a completed job |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/detections` (`get_job_detections`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve paginated per-frame detections and temporary tracking IDs (`app.api.v1.endpoints.smart_shed:304-327`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | `offset` (`integer`, default=`0` [minimum=0]); `limit` (`integer`, default=`100` [minimum=1, maximum=500]) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `SmartShedDetectionsResponse`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve paginated per-frame detections and temporary tracking IDs |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/output` (`get_job_output_video`)
| Property | Details |
|---|---|
| **Purpose** | Download or stream the annotated MP4 output video (`app.api.v1.endpoints.smart_shed:334-361`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `binary/empty`) |
| **Error Codes** | 400 (bad ID), 401, 404 (job/file missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on job's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local filesystem (`FileResponse` `video/mp4`) |
| **Frontend Behavior** | Download or stream the annotated MP4 output video |
| **Limitations** | H.264 MP4 when FFmpeg available; OpenCV fallback otherwise. |

#### `GET /api/v1/smart-shed/jobs/{job_id}/welfare` (`get_job_welfare_assessments`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve explainable welfare assessments for all tracks in a job (`app.api.v1.endpoints.smart_shed:517-549`) |
| **Path Parameters** | `job_id` (`string`, required) |
| **Query Parameters** | `window_start` (`number` \| `null`, default=`None`); `window_end` (`number` \| `null`, default=`None`); `min_duration_seconds` (`number` \| `null`, default=`None`); `enable_scoring` (`boolean` \| `null`, default=`None`) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `JobWelfareAssessmentResponse`) |
| **Error Codes** | 400 (bad ID), 401, 404 (job/track not found, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on job's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Computed dynamically from persisted job detections/behaviors JSON |
| **Frontend Behavior** | Retrieve explainable welfare assessments for all tracks in a job |
| **Limitations** | Numerical scoring disabled by default (`SMART_SHED_WELFARE_SCORING_ENABLED=false`); feeding/drinking `UNAVAILABLE`. |

#### `POST /api/v1/smart-shed/videos/upload` (`upload_video`)
| Property | Details |
|---|---|
| **Purpose** | Upload and validate a recorded shed video (`app.api.v1.endpoints.smart_shed:145-189`) |
| **Path Parameters** | None |
| **Query Parameters** | `farm_id` (`string (uuid)`, required) |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | `multipart/form-data` -> `Body_upload_video_api_v1_smart_shed_videos_upload_post` |
| **Response Body & Success Codes** | `201` (application/json: `SmartShedVideoMetadata`) |
| **Error Codes** | 400 (duration/corrupt/invalid), 401 (unauthenticated/inactive), 403 (insufficient role), 404 (farm not found/non-member), 413 (>max MB), 415 (bad ext), 422, 500, 503 (`SMART_SHED_ENABLED=false` or JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` on `farm_id` with `owner`, `farmer`, or `veterinarian` role (`404` non-member, `403` e.g. `inspector`) |
| **Persistence** | Local filesystem (`SMART_SHED_STORAGE_DIR/uploads/` + `metadata/*.json`, persisted with `farm_id`) |
| **Frontend Behavior** | Upload and validate a recorded shed video |
| **Limitations** | Requires `SMART_SHED_ENABLED=true` and `farm_id` query param; local JSON storage (not PostgreSQL); COCO `cow` class only (no buffalo). |

#### `GET /api/v1/smart-shed/videos/{video_id}` (`get_video_metadata`)
| Property | Details |
|---|---|
| **Purpose** | Retrieve validated metadata for an uploaded video (`app.api.v1.endpoints.smart_shed:197-217`) |
| **Path Parameters** | `video_id` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | None |
| **Response Body & Success Codes** | `200` (application/json: `SmartShedVideoMetadata`) |
| **Error Codes** | 400 (bad ID), 401, 404 (missing, non-member, or legacy unscoped), 409 (`OutputNotReadyError`), 422, 500, 503 (JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Any active `FarmMembership` on artifact's `farm_id` (`404` non-member or legacy `farm_id=None`) |
| **Persistence** | Local JSON read (`metadata/*.json`, `jobs/*.json`, `outputs/*/`) or computed from saved observations |
| **Frontend Behavior** | Retrieve validated metadata for an uploaded video |
| **Limitations** | Prototype local storage; no PostgreSQL persistence or permanent `Animal.id` linkage. |

#### `POST /api/v1/smart-shed/videos/{video_id}/process` (`start_video_processing`)
| Property | Details |
|---|---|
| **Purpose** | Queue animal detection and tracking for an uploaded video (`app.api.v1.endpoints.smart_shed:226-268`) |
| **Path Parameters** | `video_id` (`string`, required) |
| **Query Parameters** | None |
| **Header Parameters** | `Authorization` (`string` \| `null`, default=`None`) |
| **Request Body** | `application/json` -> `ProcessVideoRequest` \| `null` |
| **Response Body & Success Codes** | `202` (application/json: `SmartShedJobResponse`) |
| **Error Codes** | 400 (bad ID), 401 (unauthenticated/inactive), 403 (insufficient role), 404 (video not found/non-member/legacy unscoped), 422, 500, 503 (`SMART_SHED_ENABLED=false` or JWKS unavailable) |
| **Authentication** | Authenticated (ES256 Bearer JWT -> `get_current_user`) |
| **Authorization** | Active `FarmMembership` on video's `farm_id` with `owner`, `farmer`, or `veterinarian` role (`404` non-member or legacy `farm_id=None`, `403` e.g. `inspector`) |
| **Persistence** | Local filesystem (`jobs/*.json` preserving `farm_id`, `outputs/<job_id>/`) + FastAPI `BackgroundTasks` |
| **Frontend Behavior** | Queue animal detection and tracking for an uploaded video |
| **Limitations** | Requires `SMART_SHED_ENABLED=true`; `farm_id` preserved on background job; track IDs are temporary per-job ByteTrack IDs; CPU ~2.8–3 FPS. |


---

## 5. Exact Request and Response Schemas (`143` OpenAPI Components)

All Pydantic v2 models and enums extracted directly from `app.openapi()['components']['schemas']` (`backend/app/schemas/*.py` and `backend/app/main.py`). `*` = required, `?` = optional.


#### `AiSummaryCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `question_text` | `string` | Yes | minLength=`1`; maxLength=`1000` |

#### `AiSummaryListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`AiSummaryResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `AiSummaryResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `requested_by_user_id` | `string (uuid)` | Yes | — |
| `question_text` | `string` | Yes | — |
| `summary_text` | `string` | Yes | — |
| `retrieval_method` | `string` | Yes | — |
| `retrieval_scope` | `object` | Yes | — |
| `source_event_ids` | list[`string`] | Yes | — |
| `is_insufficient_evidence` | `boolean` | Yes | — |
| `model_name` | `string` \| `null` | Yes | — |
| `disclaimer_label` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |

#### `AnimalBehaviorTimeline` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `track_id` | `integer` | Yes | minimum=`0.0` |
| `first_seen_seconds` | `number` | Yes | minimum=`0.0` |
| `last_seen_seconds` | `number` | Yes | minimum=`0.0` |
| `total_observed_duration_seconds` | `number` | Yes | minimum=`0.0` |
| `duration_by_behavior_seconds` | `object` | Yes | — |
| `average_confidence_by_behavior` | `object` | Yes | — |
| `transition_count` | `integer` | Yes | minimum=`0.0` |
| `observation_count` | `integer` | Yes | minimum=`0.0` |
| `classification_methods_used` | list[`string`] | No | — |
| `segments` | list[`BehaviorSegment`] | No | — |
| `transitions` | list[`BehaviorTransition`] | No | — |
| `note` | `string` | No | default=`'Temporary tracking ID only — not a permanent animal identity. Behaviour labels are monitoring indicators, not veterinary diagnoses.'` |

#### `AnimalCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `pashu_aadhaar_tag` | `string` \| `null` | No | — |
| `display_name` | `string` \| `null` | No | — |
| `species` | `string` | Yes | — |
| `breed` | `string` \| `null` | No | — |
| `sex` | `string` | Yes | — |
| `dob` | `string (date)` \| `null` | No | — |
| `dob_is_estimated` | `boolean` | No | default=`False` |
| `mother_animal_id` | `string (uuid)` \| `null` | No | — |

#### `AnimalDeathReportRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `deceased_at` | `string (date-time)` | Yes | — |
| `note` | `string` \| `null` | No | — |

#### `AnimalDeathVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `death_verification_status` | `string` | Yes | — |
| `death_verification_note` | `string` \| `null` | No | — |

#### `AnimalDetection` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `class_id` | `integer` | Yes | minimum=`0.0` |
| `class_name` | `string` | Yes | — |
| `confidence` | `number` | Yes | minimum=`0.0`; maximum=`1.0` |
| `bbox` | `BoundingBox` | Yes | — |
| `frame_number` | `integer` | Yes | minimum=`0.0` |
| `timestamp_seconds` | `number` | Yes | minimum=`0.0` |
| `track_id` | `integer` \| `null` | No | — |
| `display_label` | `string` | Yes | — |

#### `AnimalListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`AnimalResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `AnimalResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `current_farm_id` | `string (uuid)` | Yes | — |
| `pashu_aadhaar_tag` | `string` \| `null` | Yes | — |
| `display_name` | `string` \| `null` | Yes | — |
| `species` | `string` | Yes | — |
| `breed` | `string` \| `null` | Yes | — |
| `sex` | `string` | Yes | — |
| `dob` | `string (date)` \| `null` | Yes | — |
| `dob_is_estimated` | `boolean` | Yes | — |
| `mother_animal_id` | `string (uuid)` \| `null` | Yes | — |
| `status` | `string` | Yes | — |
| `deceased_at` | `string (date-time)` \| `null` | Yes | — |
| `death_reported_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `death_verification_status` | `string` | Yes | — |
| `death_verified_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `death_verified_at` | `string (date-time)` \| `null` | Yes | — |
| `death_verification_note` | `string` \| `null` | Yes | — |
| `created_by_user_id` | `string (uuid)` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `AnimalTimelineResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `animal` | `AnimalResponse` | Yes | — |
| `entries` | list[`TimelineEntry`] | Yes | — |
| `visibility_note` | `string` | Yes | — |

#### `AnimalTransferActionRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `notes` | `string` \| `null` | No | — |

#### `AnimalTransferCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `to_farm_id` | `string (uuid)` | Yes | — |
| `notes` | `string` \| `null` | No | — |

#### `AnimalTransferListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`AnimalTransferResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `AnimalTransferResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `from_farm_id` | `string (uuid)` | Yes | — |
| `to_farm_id` | `string (uuid)` | Yes | — |
| `status` | `string` | Yes | — |
| `initiated_by_user_id` | `string (uuid)` | Yes | — |
| `approved_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `transferred_at` | `string (date-time)` \| `null` | Yes | — |
| `notes` | `string` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `AnimalUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `pashu_aadhaar_tag` | `string` \| `null` | No | — |
| `display_name` | `string` \| `null` | No | — |
| `breed` | `string` \| `null` | No | — |
| `sex` | `string` \| `null` | No | — |
| `dob` | `string (date)` \| `null` | No | — |
| `dob_is_estimated` | `boolean` \| `null` | No | — |
| `mother_animal_id` | `string (uuid)` \| `null` | No | — |
| `status` | `string` \| `null` | No | — |

#### `AnimalWelfareAssessment` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `track_id` | `integer` | Yes | minimum=`0.0` |
| `assessed_at` | `string (date-time)` | Yes | — |
| `status` | `string` | Yes | — |
| `scoring_enabled` | `boolean` | No | default=`False` |
| `provisional_score` | `number` \| `null` | No | — |
| `scoring_note` | `string` | Yes | — |
| `window` | `ObservationWindow` | Yes | — |
| `total_observed_duration_seconds` | `number` | Yes | minimum=`0.0` |
| `known_behavior_percent` | `number` | Yes | minimum=`0.0`; maximum=`100.0` |
| `behavior_breakdown` | `object` | Yes | — |
| `evidence` | `WelfareEvidenceEvaluation` | Yes | — |
| `indicators` | list[`WelfareIndicatorResult`] | Yes | — |
| `potential_concerns` | list[`string`] | No | — |
| `insufficiency_reasons` | list[`string`] | No | — |
| `explanation` | `string` | Yes | — |
| `recommended_action` | `string` | Yes | — |
| `limitations` | list[`string`] | No | — |
| `identity_note` | `string` | No | default=`'Temporary video-specific tracking ID only — not a permanent animal identity. Monitoring and decision-support output, not a veterinary diagnosis.'` |

#### `BatchFarmShareInput` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `farm_id` | `string (uuid)` | Yes | — |
| `welfare_tier_id` | `string (uuid)` \| `null` | No | — |
| `tier_at_collection` | `string` | Yes | — |
| `share_value` | `number` \| `string` | Yes | — |
| `share_unit` | `string` | Yes | — |

#### `BatchFarmShareResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `batch_id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `welfare_tier_id` | `string (uuid)` \| `null` | Yes | — |
| `tier_at_collection` | `string` | Yes | — |
| `share_value` | `string` | Yes | — |
| `share_unit` | `string` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |

#### `BehaviorAggregate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `behavior` | `string` | Yes | — |
| `duration_seconds` | `number` | Yes | minimum=`0.0` |
| `percent_of_observed_time` | `number` | Yes | minimum=`0.0`; maximum=`100.0` |
| `observation_count` | `integer` | Yes | minimum=`0.0` |
| `reliable_observation_count` | `integer` | Yes | minimum=`0.0` |
| `alert_reliable_observation_count` | `integer` | No | default=`0`; minimum=`0.0` |
| `average_confidence` | `number` \| `null` | No | — |
| `longest_bout_seconds` | `number` | Yes | minimum=`0.0` |
| `bout_count` | `integer` | Yes | minimum=`0.0` |

#### `BehaviorObservation` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `track_id` | `integer` | Yes | minimum=`0.0` |
| `frame_number` | `integer` | Yes | minimum=`0.0` |
| `timestamp_seconds` | `number` | Yes | minimum=`0.0` |
| `behavior` | `string` | Yes | — |
| `raw_behavior` | `string` | Yes | — |
| `confidence` | `number` | Yes | minimum=`0.0`; maximum=`1.0` |
| `raw_confidence` | `number` \| `null` | No | — |
| `evidence_quality` | `string` | Yes | — |
| `raw_evidence_quality` | `string` \| `null` | No | — |
| `smoothed_held` | `boolean` | No | default=`False` |
| `classification_method` | `string` | Yes | — |
| `evidence_source` | `string` | Yes | — |
| `supporting_features` | `object` | No | — |
| `notes` | `string` \| `null` | No | — |

#### `BehaviorSegment` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `track_id` | `integer` | Yes | minimum=`0.0` |
| `behavior` | `string` | Yes | — |
| `start_time_seconds` | `number` | Yes | minimum=`0.0` |
| `end_time_seconds` | `number` | Yes | minimum=`0.0` |
| `duration_seconds` | `number` | Yes | minimum=`0.0` |
| `observation_count` | `integer` | Yes | minimum=`1.0` |
| `average_confidence` | `number` | Yes | minimum=`0.0`; maximum=`1.0` |
| `evidence_quality` | `string` | Yes | — |
| `classification_method` | `string` | Yes | — |

#### `BehaviorTransition` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `track_id` | `integer` | Yes | minimum=`0.0` |
| `from_behavior` | `string` | Yes | — |
| `to_behavior` | `string` | Yes | — |
| `timestamp_seconds` | `number` | Yes | minimum=`0.0` |
| `frame_number` | `integer` | Yes | minimum=`0.0` |

#### `Body_upload_video_api_v1_smart_shed_videos_upload_post`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `file` | `string (binary)` | Yes | — |

#### `BonusLineInput` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `farm_id` | `string (uuid)` | Yes | — |
| `welfare_tier_id` | `string (uuid)` \| `null` | No | — |
| `litres` | `number` \| `string` | Yes | — |
| `verification_state` | `string` | No | default=`'not_verified'` |

#### `BonusRunApproveRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `notes` | `string` \| `null` | No | — |

#### `BonusRunCalculateRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `lines` | list[`BonusLineInput`] | Yes | — |

#### `BonusRunCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `period_start` | `string (date)` | Yes | — |
| `period_end` | `string (date)` | Yes | — |
| `rule_version_id` | `string (uuid)` \| `null` | No | — |
| `bonus_rule_config` | `object` | No | — |
| `run_number` | `integer` | Yes | minimum=`1.0` |
| `currency` | `string` | No | default=`'INR'`; minLength=`3`; maxLength=`3` |
| `notes` | `string` \| `null` | No | — |

#### `BonusRunDetailResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `run` | `BonusRunResponse` | Yes | — |
| `lines` | list[`FarmBonusLineResponse`] | Yes | — |

#### `BonusRunListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`BonusRunResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `BonusRunResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `period_start` | `string (date)` | Yes | — |
| `period_end` | `string (date)` | Yes | — |
| `rule_version_id` | `string (uuid)` \| `null` | Yes | — |
| `bonus_rule_config` | `object` | Yes | — |
| `run_number` | `integer` | Yes | — |
| `status` | `string` | Yes | — |
| `currency` | `string` | Yes | — |
| `total_amount` | `string` | Yes | — |
| `calculated_by_user_id` | `string (uuid)` | Yes | — |
| `calculated_at` | `string (date-time)` | Yes | — |
| `approved_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `approved_at` | `string (date-time)` \| `null` | Yes | — |
| `notes` | `string` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `BoundingBox` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `x1` | `number` | Yes | minimum=`0.0` |
| `y1` | `number` | Yes | minimum=`0.0` |
| `x2` | `number` | Yes | minimum=`0.0` |
| `y2` | `number` | Yes | minimum=`0.0` |

#### `CalfAdoptionClaimRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `ngo_organization_id` | `string (uuid)` | Yes | — |
| `version` | `integer` | Yes | minimum=`1.0` |
| `transport_notes` | `string` \| `null` | No | — |

#### `CalfAdoptionCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `transport_notes` | `string` \| `null` | No | — |

#### `CalfAdoptionHandoverRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `handover_at` | `string (date-time)` \| `null` | No | — |
| `transport_notes` | `string` \| `null` | No | — |
| `handover_file_id` | `string (uuid)` \| `null` | No | — |

#### `CalfAdoptionListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`CalfAdoptionResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `CalfAdoptionResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `calf_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `listing_status` | `string` | Yes | — |
| `claiming_ngo_id` | `string (uuid)` \| `null` | Yes | — |
| `claiming_ngo_user_id` | `string (uuid)` \| `null` | Yes | — |
| `listed_at` | `string (date-time)` | Yes | — |
| `claimed_at` | `string (date-time)` \| `null` | Yes | — |
| `handover_at` | `string (date-time)` \| `null` | Yes | — |
| `transport_notes` | `string` \| `null` | Yes | — |
| `handover_file_id` | `string (uuid)` \| `null` | Yes | — |
| `survival_check_status` | `string` | Yes | — |
| `survival_checked_at` | `string (date-time)` \| `null` | Yes | — |
| `survival_check_file_id` | `string (uuid)` \| `null` | Yes | — |
| `survival_notes` | `string` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `CalfAdoptionSurvivalCheckRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `survival_check_status` | `string` | Yes | — |
| `survival_checked_at` | `string (date-time)` \| `null` | No | — |
| `survival_notes` | `string` \| `null` | No | — |
| `survival_check_file_id` | `string (uuid)` \| `null` | No | — |

#### `CalfCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `mother_animal_id` | `string (uuid)` | Yes | — |
| `calving_event_id` | `string (uuid)` \| `null` | No | — |
| `calf_animal_id` | `string (uuid)` \| `null` | No | — |
| `sex` | `string` | Yes | — |
| `born_at` | `string (date-time)` | Yes | — |

#### `CalfListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`CalfResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `CalfResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `mother_animal_id` | `string (uuid)` | Yes | — |
| `calving_event_id` | `string (uuid)` \| `null` | Yes | — |
| `calf_animal_id` | `string (uuid)` \| `null` | Yes | — |
| `sex` | `string` | Yes | — |
| `born_at` | `string (date-time)` | Yes | — |
| `registration_status` | `string` | Yes | — |
| `created_by_user_id` | `string (uuid)` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `ComplicationCategoryCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `code` | `string` | Yes | minLength=`1`; maxLength=`64` |
| `label` | `string` | Yes | minLength=`1`; maxLength=`160` |
| `group_name` | `string` | Yes | minLength=`1`; maxLength=`80` |
| `description` | `string` \| `null` | No | — |

#### `ComplicationCategoryListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`ComplicationCategoryResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `ComplicationCategoryResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `code` | `string` | Yes | — |
| `label` | `string` | Yes | — |
| `group_name` | `string` | Yes | — |
| `description` | `string` \| `null` | Yes | — |
| `is_vet_approved` | `boolean` | Yes | — |
| `approved_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `approved_at` | `string (date-time)` \| `null` | Yes | — |
| `is_active` | `boolean` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `ComplicationCategoryUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `label` | `string` \| `null` | No | — |
| `group_name` | `string` \| `null` | No | — |
| `description` | `string` \| `null` | No | — |
| `is_active` | `boolean` \| `null` | No | — |

#### `ComplicationCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `category_id` | `string (uuid)` | Yes | — |
| `severity` | `string` | No | default=`'unknown'` |
| `description` | `string` \| `null` | No | — |

#### `ComplicationListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`ComplicationResponse`] | Yes | — |

#### `ComplicationResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `reproductive_event_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `category_id` | `string (uuid)` | Yes | — |
| `severity` | `string` | Yes | — |
| `description` | `string` \| `null` | Yes | — |
| `vet_approved_category` | `boolean` | Yes | — |
| `verified_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `ComplicationVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `vet_approved_category` | `boolean` | Yes | — |

#### `CooperativeCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `name` | `string` | Yes | minLength=`1`; maxLength=`160` |
| `code` | `string` | Yes | minLength=`1`; maxLength=`50` |
| `region` | `string` \| `null` | No | — |

#### `CooperativeListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`CooperativeResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `CooperativeMembershipCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `user_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | No | default=`'active'` |

#### `CooperativeMembershipListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`CooperativeMembershipResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `CooperativeMembershipResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `user_id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `granted_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `CooperativeMembershipSummary`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `membership_id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `cooperative_name` | `string` | Yes | — |
| `cooperative_code` | `string` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | Yes | const=`'active'` |

#### `CooperativeMembershipUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `membership_role` | `string` \| `null` | No | — |
| `status` | `string` \| `null` | No | — |

#### `CooperativeResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `name` | `string` | Yes | — |
| `code` | `string` | Yes | — |
| `region` | `string` \| `null` | Yes | — |
| `is_active` | `boolean` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `CooperativeUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `name` | `string` \| `null` | No | — |
| `region` | `string` \| `null` | No | — |
| `is_active` | `boolean` \| `null` | No | — |

#### `CurrentUserResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `full_name` | `string` | Yes | — |
| `email` | `string` \| `null` | Yes | — |
| `phone` | `string` \| `null` | Yes | — |
| `platform_role` | `string` | Yes | — |
| `language_pref` | `string` | Yes | — |
| `practitioner_license_no` | `string` \| `null` | Yes | — |
| `is_active` | `boolean` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `farm_memberships` | list[`FarmMembershipSummary`] | Yes | — |
| `cooperative_memberships` | list[`CooperativeMembershipSummary`] | Yes | — |

#### `DrugDeclarationCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `declaration_type` | `string` | Yes | — |
| `intervention_id` | `string (uuid)` \| `null` | No | — |
| `drug_name` | `string` \| `null` | No | — |
| `dose_text` | `string` \| `null` | No | — |
| `route_text` | `string` \| `null` | No | — |
| `withdrawal_days` | `integer` \| `null` | No | — |
| `statement_text` | `string` \| `null` | No | — |
| `declared_at` | `string (date-time)` \| `null` | No | — |

#### `DrugDeclarationListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`DrugDeclarationResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `DrugDeclarationResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `intervention_id` | `string (uuid)` \| `null` | Yes | — |
| `declaration_type` | `string` | Yes | — |
| `drug_name` | `string` \| `null` | Yes | — |
| `dose_text` | `string` \| `null` | Yes | — |
| `route_text` | `string` \| `null` | Yes | — |
| `withdrawal_days` | `integer` \| `null` | Yes | — |
| `statement_text` | `string` \| `null` | Yes | — |
| `declared_by_user_id` | `string (uuid)` | Yes | — |
| `declared_at` | `string (date-time)` | Yes | — |
| `verification_status` | `string` | Yes | — |
| `verified_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `DrugDeclarationVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `verification_status` | `string` | Yes | — |

#### `FarmBonusLineResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `bonus_run_id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `welfare_tier_id` | `string (uuid)` \| `null` | Yes | — |
| `litres` | `string` | Yes | — |
| `eligible_tier` | `string` | Yes | — |
| `rate_per_litre` | `string` | Yes | — |
| `amount` | `string` | Yes | — |
| `verification_state` | `string` | Yes | — |
| `calculation_snapshot` | `object` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |

#### `FarmCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `name` | `string` | Yes | minLength=`1`; maxLength=`160` |
| `cooperative_id` | `string (uuid)` \| `null` | No | — |
| `region` | `string` \| `null` | No | — |
| `address_text` | `string` \| `null` | No | — |
| `housing_type` | `string` | No | default=`'unknown'` |

#### `FarmListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`FarmResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `FarmMembershipCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `user_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | No | default=`'active'` |

#### `FarmMembershipListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`FarmMembershipResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `FarmMembershipResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `user_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `granted_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `FarmMembershipSummary`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `membership_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `farm_name` | `string` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | Yes | const=`'active'` |

#### `FarmMembershipUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `membership_role` | `string` \| `null` | No | — |
| `status` | `string` \| `null` | No | — |

#### `FarmResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` \| `null` | Yes | — |
| `name` | `string` | Yes | — |
| `region` | `string` \| `null` | Yes | — |
| `address_text` | `string` \| `null` | Yes | — |
| `housing_type` | `string` | Yes | — |
| `is_active` | `boolean` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `FarmUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `name` | `string` \| `null` | No | — |
| `cooperative_id` | `string (uuid)` \| `null` | No | — |
| `region` | `string` \| `null` | No | — |
| `address_text` | `string` \| `null` | No | — |
| `housing_type` | `string` \| `null` | No | — |
| `is_active` | `boolean` \| `null` | No | — |

#### `FieldCheckCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `check_type` | `string` | Yes | — |
| `linked_case_id` | `string (uuid)` \| `null` | No | — |
| `linked_animal_id` | `string (uuid)` \| `null` | No | — |
| `linked_declaration_id` | `string (uuid)` \| `null` | No | — |
| `checked_at` | `string (date-time)` | Yes | — |
| `findings` | `string` | Yes | minLength=`1`; maxLength=`4000` |
| `outcome_status` | `string` | Yes | — |
| `evidence_file_id` | `string (uuid)` \| `null` | No | — |

#### `FieldCheckListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`FieldCheckResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `FieldCheckResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `inspector_user_id` | `string (uuid)` | Yes | — |
| `check_type` | `string` | Yes | — |
| `linked_case_id` | `string (uuid)` \| `null` | Yes | — |
| `linked_animal_id` | `string (uuid)` \| `null` | Yes | — |
| `linked_declaration_id` | `string (uuid)` \| `null` | Yes | — |
| `checked_at` | `string (date-time)` | Yes | — |
| `findings` | `string` | Yes | — |
| `outcome_status` | `string` | Yes | — |
| `evidence_file_id` | `string (uuid)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |

#### `FollowupCancelRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `reason` | `string` \| `null` | No | — |

#### `FollowupCompleteRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `completed_at` | `string (date-time)` \| `null` | No | — |
| `notes` | `string` \| `null` | No | — |
| `evidence_file_id` | `string (uuid)` \| `null` | No | — |

#### `FollowupCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `due_at` | `string (date-time)` | Yes | — |
| `notes` | `string` \| `null` | No | — |
| `reminder_recipient_user_id` | `string (uuid)` \| `null` | No | — |

#### `FollowupListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`FollowupResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `FollowupResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `recovery_case_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `due_at` | `string (date-time)` | Yes | — |
| `completed_at` | `string (date-time)` \| `null` | Yes | — |
| `status` | `string` | Yes | — |
| `performed_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `notes` | `string` \| `null` | Yes | — |
| `evidence_file_id` | `string (uuid)` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `FollowupVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `notes` | `string` \| `null` | No | — |

#### `FrameTrackingResult` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `frame_number` | `integer` | Yes | minimum=`0.0` |
| `timestamp_seconds` | `number` | Yes | minimum=`0.0` |
| `animal_count` | `integer` | Yes | minimum=`0.0` |
| `detections` | list[`AnimalDetection`] | No | — |

#### `HTTPValidationError`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `detail` | list[`ValidationError`] | No | — |

#### `HealthResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `status` | `string` | Yes | — |
| `service` | `string` | Yes | — |
| `version` | `string` | Yes | — |
| `environment` | `string` | Yes | — |
| `database_configured` | `boolean` | Yes | — |
| `supabase_configured` | `boolean` | Yes | — |

#### `InterventionCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `reproductive_event_id` | `string (uuid)` \| `null` | No | — |
| `recovery_case_id` | `string (uuid)` \| `null` | No | — |
| `intervention_type` | `string` | Yes | minLength=`1`; maxLength=`80` |
| `clinical_reason` | `string` | Yes | minLength=`1`; maxLength=`2000` |
| `practitioner_user_id` | `string (uuid)` \| `null` | No | — |
| `practitioner_reg_no` | `string` \| `null` | No | — |
| `pre_condition` | `string` \| `null` | No | — |
| `outcome` | `string` \| `null` | No | — |
| `prescription_file_id` | `string (uuid)` \| `null` | No | — |
| `occurred_at` | `string (date-time)` | Yes | — |

#### `InterventionListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`InterventionResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `InterventionResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `reproductive_event_id` | `string (uuid)` \| `null` | Yes | — |
| `recovery_case_id` | `string (uuid)` \| `null` | Yes | — |
| `intervention_type` | `string` | Yes | — |
| `clinical_reason` | `string` | Yes | — |
| `practitioner_user_id` | `string (uuid)` | Yes | — |
| `practitioner_reg_no` | `string` \| `null` | Yes | — |
| `pre_condition` | `string` \| `null` | Yes | — |
| `outcome` | `string` \| `null` | Yes | — |
| `prescription_file_id` | `string (uuid)` \| `null` | Yes | — |
| `occurred_at` | `string (date-time)` | Yes | — |
| `recorded_by_user_id` | `string (uuid)` | Yes | — |
| `vet_verification_status` | `string` | Yes | — |
| `verified_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `InterventionVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `vet_verification_status` | `string` | Yes | — |

#### `JobWelfareAssessmentResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `assessed_at` | `string (date-time)` | Yes | — |
| `total_tracks_assessed` | `integer` | Yes | minimum=`0.0` |
| `status_counts` | `object` | Yes | — |
| `scoring_enabled` | `boolean` | No | default=`False` |
| `assessments` | list[`AnimalWelfareAssessment`] | No | — |
| `note` | `string` | No | default=`'Task 5 behaviour classifications are not yet fully validated against labeled cattle ground truth. Absence of evidence is always reported as INSUFFICIENT_EVIDENCE.'` |

#### `MediaFileCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `purpose` | `string` | Yes | — |
| `original_filename` | `string` | Yes | minLength=`1`; maxLength=`255` |
| `mime_type` | `string` | Yes | minLength=`1`; maxLength=`100` |
| `size_bytes` | `integer` | Yes | exclusiveMinimum=`0.0`; maximum=`20971520.0` |
| `sha256_checksum` | `string` \| `null` | No | — |

#### `MediaFileResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `uploaded_by_user_id` | `string (uuid)` | Yes | — |
| `storage_bucket` | `string` | Yes | — |
| `object_key` | `string` | Yes | — |
| `purpose` | `string` | Yes | — |
| `original_filename` | `string` | Yes | — |
| `mime_type` | `string` | Yes | — |
| `size_bytes` | `integer` | Yes | — |
| `sha256_checksum` | `string` \| `null` | Yes | — |
| `visibility` | `string` | Yes | const=`'private'` |
| `status` | `string` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `MediaSignedUrlResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `media_id` | `string (uuid)` | Yes | — |
| `storage_bucket` | `string` | Yes | — |
| `object_key` | `string` | Yes | — |
| `http_method` | `string` | Yes | — |
| `signed_url` | `string` | Yes | — |
| `token` | `string` \| `null` | No | — |
| `expires_in_seconds` | `integer` | Yes | minimum=`60.0`; maximum=`900.0` |

#### `MilkBatchCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `batch_code` | `string` | Yes | minLength=`1`; maxLength=`80` |
| `collection_period_start` | `string (date)` | Yes | — |
| `collection_period_end` | `string (date)` | Yes | — |
| `total_volume` | `number` \| `string` | Yes | — |
| `volume_unit` | `string` | No | default=`'litres'` |

#### `MilkBatchListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`MilkBatchResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `MilkBatchResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `cooperative_id` | `string (uuid)` | Yes | — |
| `batch_code` | `string` | Yes | — |
| `public_qr_code` | `string` | Yes | — |
| `collection_period_start` | `string (date)` | Yes | — |
| `collection_period_end` | `string (date)` | Yes | — |
| `total_volume` | `string` | Yes | — |
| `volume_unit` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `published_at` | `string (date-time)` \| `null` | Yes | — |
| `published_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `NgoMembershipCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `user_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |

#### `NgoMembershipListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`NgoMembershipResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `NgoMembershipResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `user_id` | `string (uuid)` | Yes | — |
| `ngo_organization_id` | `string (uuid)` | Yes | — |
| `membership_role` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `granted_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `NgoOrganizationCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `name` | `string` | Yes | minLength=`1`; maxLength=`200` |
| `registration_no` | `string` \| `null` | No | — |
| `region` | `string` \| `null` | No | — |
| `contact_name` | `string` \| `null` | No | — |
| `contact_phone` | `string` \| `null` | No | — |

#### `NgoOrganizationListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`NgoOrganizationResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `NgoOrganizationResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `name` | `string` | Yes | — |
| `registration_no` | `string` \| `null` | Yes | — |
| `region` | `string` \| `null` | Yes | — |
| `contact_name` | `string` \| `null` | Yes | — |
| `contact_phone` | `string` \| `null` | Yes | — |
| `verification_status` | `string` | Yes | — |
| `verified_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `verification_note` | `string` \| `null` | Yes | — |
| `is_active` | `boolean` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `NgoVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `verification_status` | `string` | Yes | — |
| `verification_note` | `string` \| `null` | No | — |

#### `ObservationWindow` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `requested_start_seconds` | `number` \| `null` | No | — |
| `requested_end_seconds` | `number` \| `null` | No | — |
| `actual_first_timestamp_seconds` | `number` \| `null` | No | — |
| `actual_last_timestamp_seconds` | `number` \| `null` | No | — |
| `span_seconds` | `number` | No | default=`0.0`; minimum=`0.0` |

#### `OverdueSyncResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `overdue_followups_marked` | `integer` | Yes | — |
| `overdue_cases_marked` | `integer` | Yes | — |
| `reminders_created` | `integer` | Yes | — |

#### `PassportConsentCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `recipient_user_id` | `string (uuid)` \| `null` | No | — |
| `recipient_farm_id` | `string (uuid)` \| `null` | No | — |
| `recipient_label` | `string` \| `null` | No | — |
| `shared_scope` | `object` | No | — |
| `expires_at` | `string (date-time)` \| `null` | No | — |

#### `PassportConsentResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `passport_id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `granted_by_user_id` | `string (uuid)` | Yes | — |
| `recipient_user_id` | `string (uuid)` \| `null` | Yes | — |
| `recipient_farm_id` | `string (uuid)` \| `null` | Yes | — |
| `recipient_label` | `string` \| `null` | Yes | — |
| `shared_scope` | `object` | Yes | — |
| `status` | `string` | Yes | — |
| `granted_at` | `string (date-time)` | Yes | — |
| `expires_at` | `string (date-time)` \| `null` | Yes | — |
| `revoked_at` | `string (date-time)` \| `null` | Yes | — |
| `revoked_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `revocation_reason` | `string` \| `null` | Yes | — |

#### `PassportConsentRevokeRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `reason` | `string` \| `null` | No | — |

#### `ProcessVideoRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `frame_stride` | `integer` \| `null` | No | — |
| `confidence_threshold` | `number` \| `null` | No | — |
| `iou_threshold` | `number` \| `null` | No | — |
| `image_size` | `integer` \| `null` | No | — |
| `behavior_enabled` | `boolean` \| `null` | No | — |
| `show_behavior_overlay` | `boolean` \| `null` | No | — |

#### `ProcessingSummary` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `output_video_id` | `string` | Yes | — |
| `output_video_path` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `video_duration_seconds` | `number` | Yes | exclusiveMinimum=`0.0` |
| `original_fps` | `number` | Yes | exclusiveMinimum=`0.0` |
| `output_fps` | `number` | Yes | exclusiveMinimum=`0.0` |
| `resolution` | `string` | Yes | — |
| `width` | `integer` | Yes | minimum=`1.0` |
| `height` | `integer` | Yes | minimum=`1.0` |
| `frame_stride` | `integer` | Yes | minimum=`1.0` |
| `total_frames_processed` | `integer` | Yes | minimum=`0.0` |
| `total_detections` | `integer` | Yes | minimum=`0.0` |
| `unique_tracking_ids` | `integer` | Yes | minimum=`0.0` |
| `average_confidence` | `number` \| `null` | No | — |
| `behavior_enabled` | `boolean` | No | default=`False` |
| `behavior_observations_count` | `integer` | No | default=`0` |
| `behavior_transitions_count` | `integer` | No | default=`0` |
| `unknown_behavior_percentage` | `number` \| `null` | No | — |
| `behavior_classification_methods` | list[`string`] | No | — |
| `processing_time_seconds` | `number` | Yes | minimum=`0.0` |
| `model_name` | `string` | Yes | — |
| `device_used` | `string` | Yes | — |
| `video_codec` | `string` | No | default=`'mp4v'` |
| `pipeline_version` | `string` | No | default=`'0.3.0'` |
| `warnings` | list[`string`] | No | — |
| `limitations` | list[`string`] | No | — |

#### `PublicMilkBatchResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `batch_code` | `string` | Yes | — |
| `collection_period_start` | `string (date)` | Yes | — |
| `collection_period_end` | `string (date)` | Yes | — |
| `total_volume` | `string` | Yes | — |
| `volume_unit` | `string` | Yes | — |
| `published_at` | `string (date-time)` | Yes | — |
| `tier_aggregates` | list[`PublicTierAggregate`] | Yes | — |
| `privacy_note` | `string` | Yes | — |

#### `PublicTierAggregate`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `tier` | `string` | Yes | — |
| `share_unit` | `string` | Yes | — |
| `total_share_value` | `string` | Yes | — |
| `share_percent` | `string` | Yes | — |

#### `ReadinessResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `status` | `string` | Yes | — |
| `database` | `string` | Yes | — |

#### `RecoveryCaseCloseRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `closure_note` | `string` \| `null` | No | — |

#### `RecoveryCaseCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `due_date` | `string (date)` | Yes | — |
| `assigned_vet_id` | `string (uuid)` \| `null` | No | — |
| `opened_at` | `string (date-time)` \| `null` | No | — |

#### `RecoveryCaseListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`RecoveryCaseResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `RecoveryCaseResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `linked_event_id` | `string (uuid)` | Yes | — |
| `opened_at` | `string (date-time)` | Yes | — |
| `due_date` | `string (date)` \| `null` | Yes | — |
| `status` | `string` | Yes | — |
| `assigned_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `closed_at` | `string (date-time)` \| `null` | Yes | — |
| `closed_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `closure_note` | `string` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `RecoveryCaseUpdate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `due_date` | `string (date)` \| `null` | No | — |
| `assigned_vet_id` | `string (uuid)` \| `null` | No | — |
| `status` | `string` \| `null` | No | — |

#### `ReminderJobListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`ReminderJobResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `ReminderJobResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `recovery_case_id` | `string (uuid)` | Yes | — |
| `followup_id` | `string (uuid)` \| `null` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `recipient_user_id` | `string (uuid)` | Yes | — |
| `reminder_type` | `string` | Yes | — |
| `scheduled_for` | `string (date-time)` | Yes | — |
| `idempotency_key` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `attempt_count` | `integer` | Yes | — |
| `last_attempt_at` | `string (date-time)` \| `null` | Yes | — |
| `dispatched_at` | `string (date-time)` \| `null` | Yes | — |
| `error_message` | `string` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `ReproductiveEventCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `event_type` | `string` | Yes | — |
| `occurred_at` | `string (date-time)` | Yes | — |
| `notes` | `string` \| `null` | No | — |

#### `ReproductiveEventListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`ReproductiveEventResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `ReproductiveEventResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `event_type` | `string` | Yes | — |
| `occurred_at` | `string (date-time)` | Yes | — |
| `notes` | `string` \| `null` | Yes | — |
| `created_by_user_id` | `string (uuid)` | Yes | — |
| `vet_verification_status` | `string` | Yes | — |
| `verified_by_vet_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |
| `verification_note` | `string` \| `null` | Yes | — |
| `version` | `integer` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `ReproductiveEventVerificationRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version` | `integer` | Yes | minimum=`1.0` |
| `vet_verification_status` | `string` | Yes | — |
| `verification_note` | `string` \| `null` | No | — |

#### `SharedWelfarePassportResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `passport_code` | `string` | Yes | — |
| `snapshot_payload` | `object` | Yes | — |
| `status` | `string` | Yes | — |
| `generated_at` | `string (date-time)` | Yes | — |
| `expires_at` | `string (date-time)` \| `null` | Yes | — |

#### `SmartShedBehaviorsResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `total_observations` | `integer` | Yes | minimum=`0.0` |
| `returned_observations` | `integer` | Yes | minimum=`0.0` |
| `track_id_filter` | `integer` \| `null` | No | — |
| `observations` | list[`BehaviorObservation`] | No | — |

#### `SmartShedDetectionsResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `total_frames` | `integer` | Yes | minimum=`0.0` |
| `returned_frames` | `integer` | Yes | minimum=`0.0` |
| `frames` | list[`FrameTrackingResult`] | No | — |

#### `SmartShedJobResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `status` | `string` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `started_at` | `string (date-time)` \| `null` | No | — |
| `completed_at` | `string (date-time)` \| `null` | No | — |
| `error_message` | `string` \| `null` | No | — |
| `output_available` | `boolean` | No | default=`False` |
| `behavior_available` | `boolean` | No | default=`False` |
| `summary` | `ProcessingSummary` \| `null` | No | — |
| `storage_note` | `string` | No | default=`'Prototype local JSON job storage. Jobs execute sequentially in an in-process background thread and pending jobs are not durable across restarts.'` |

#### `SmartShedVideoMetadata` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `original_filename` | `string` | Yes | — |
| `stored_filename` | `string` | Yes | — |
| `file_size_bytes` | `integer` | Yes | minimum=`1.0` |
| `duration_seconds` | `number` | Yes | exclusiveMinimum=`0.0` |
| `fps` | `number` | Yes | exclusiveMinimum=`0.0` |
| `total_frame_count` | `integer` | Yes | minimum=`1.0` |
| `width` | `integer` | Yes | minimum=`1.0` |
| `height` | `integer` | Yes | minimum=`1.0` |
| `uploaded_at` | `string (date-time)` | Yes | — |

#### `TimelineEntry`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `entry_type` | `string` | Yes | — |
| `entry_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `occurred_at` | `string (date-time)` | Yes | — |
| `summary` | `string` | Yes | — |
| `status` | `string` \| `null` | No | — |
| `parent_event_id` | `string (uuid)` \| `null` | No | — |

#### `ValidationError`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `loc` | list[`string` \| `integer`] | Yes | — |
| `msg` | `string` | Yes | — |
| `type` | `string` | Yes | — |
| `input` | `any` | No | — |
| `ctx` | `object` | No | — |

#### `VideoBehaviorAnalytics` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `job_id` | `string` | Yes | — |
| `video_id` | `string` | Yes | — |
| `farm_id` | `string (uuid)` \| `null` | No | — |
| `video_duration_seconds` | `number` | Yes | exclusiveMinimum=`0.0` |
| `total_temporary_tracking_ids` | `integer` | Yes | minimum=`0.0` |
| `total_observed_animal_time_seconds` | `number` | Yes | minimum=`0.0` |
| `behavior_distribution_seconds` | `object` | Yes | — |
| `behavior_distribution_percent` | `object` | Yes | — |
| `total_transitions` | `integer` | Yes | minimum=`0.0` |
| `unknown_observation_percentage` | `number` | Yes | minimum=`0.0`; maximum=`100.0` |
| `total_behavior_observations` | `integer` | Yes | minimum=`0.0` |
| `classification_methods_used` | list[`string`] | No | — |
| `processing_duration_seconds` | `number` | Yes | minimum=`0.0` |
| `limitations` | list[`string`] | No | — |

#### `WelfareAnalyticsResponse` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `generated_at` | `string (date-time)` | Yes | — |
| `scope_job_id` | `string` \| `null` | No | — |
| `total_jobs_evaluated` | `integer` | Yes | minimum=`0.0` |
| `total_tracks_assessed` | `integer` | Yes | minimum=`0.0` |
| `status_counts` | `object` | Yes | — |
| `evidence_quality_counts` | `object` | Yes | — |
| `average_known_behavior_percent` | `number` \| `null` | No | — |
| `scoring_enabled` | `boolean` | No | default=`False` |
| `top_insufficiency_reasons` | list[`string`] | No | — |
| `disclaimer` | `string` | No | default=`'Aggregate monitoring summary across temporary video-specific tracks. Not a veterinary diagnosis or farm cruelty finding.'` |

#### `WelfareEvidenceEvaluation` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `evidence_quality` | `string` | Yes | — |
| `is_sufficient_for_assessment` | `boolean` | Yes | — |
| `is_sufficient_for_alert` | `boolean` | Yes | — |
| `completeness_ratio` | `number` | Yes | minimum=`0.0`; maximum=`1.0` |
| `insufficiency_reasons` | list[`string`] | No | — |
| `quality_warnings` | list[`string`] | No | — |
| `classification_methods_used` | list[`string`] | No | — |

#### `WelfareIndicatorResult` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `indicator` | `string` | Yes | — |
| `display_name` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `available` | `boolean` | Yes | — |
| `score` | `number` \| `null` | No | — |
| `weight` | `number` \| `null` | No | — |
| `observed_duration_seconds` | `number` \| `null` | No | — |
| `observed_percent` | `number` \| `null` | No | — |
| `longest_bout_seconds` | `number` \| `null` | No | — |
| `evidence_summary` | `string` | Yes | — |
| `explanation` | `string` | Yes | — |

#### `WelfarePassportCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `rule_version_id` | `string (uuid)` \| `null` | No | — |
| `expires_at` | `string (date-time)` \| `null` | No | — |
| `notes` | `string` \| `null` | No | — |

#### `WelfarePassportResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `animal_id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `passport_code` | `string` | Yes | — |
| `pdf_file_id` | `string (uuid)` \| `null` | Yes | — |
| `snapshot_payload` | `object` | Yes | — |
| `rule_version_id` | `string (uuid)` \| `null` | Yes | — |
| `status` | `string` | Yes | — |
| `generated_by_user_id` | `string (uuid)` | Yes | — |
| `generated_at` | `string (date-time)` | Yes | — |
| `expires_at` | `string (date-time)` \| `null` | Yes | — |

#### `WelfareRuleVersionCreate` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `version_code` | `string` | Yes | minLength=`1`; maxLength=`64` |
| `name` | `string` | Yes | minLength=`1`; maxLength=`160` |
| `active_principles` | list[`string`] | Yes | — |
| `deferred_principles` | list[`string`] | No | — |
| `rule_config` | `object` | No | — |
| `effective_from` | `string (date)` \| `null` | No | — |
| `effective_to` | `string (date)` \| `null` | No | — |

#### `WelfareRuleVersionListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`WelfareRuleVersionResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `WelfareRuleVersionResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `version_code` | `string` | Yes | — |
| `name` | `string` | Yes | — |
| `status` | `string` | Yes | — |
| `active_principles` | list[`string`] | Yes | — |
| `deferred_principles` | list[`string`] | Yes | — |
| `rule_config` | `object` | Yes | — |
| `approved_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `approved_at` | `string (date-time)` \| `null` | Yes | — |
| `effective_from` | `string (date)` \| `null` | Yes | — |
| `effective_to` | `string (date)` \| `null` | Yes | — |
| `created_at` | `string (date-time)` | Yes | — |
| `updated_at` | `string (date-time)` | Yes | — |

#### `WelfareTierCalculateRequest` (`extra='forbid'`)
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `rule_version_id` | `string (uuid)` | Yes | — |
| `period_start` | `string (date)` | Yes | — |
| `period_end` | `string (date)` | Yes | — |
| `reproductive_health_score` | `number` \| `string` \| `null` | No | — |
| `indicator_inputs` | `object` | No | — |
| `confidence_score` | `number` \| `string` \| `null` | No | — |
| `confidence_breakdown` | `object` \| `null` | No | — |
| `critical_floor_breached` | `boolean` | No | default=`False` |
| `reasons` | list[`string`] | No | — |

#### `WelfareTierListResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `items` | list[`WelfareTierResponse`] | Yes | — |
| `total` | `integer` | Yes | — |
| `limit` | `integer` | Yes | — |
| `offset` | `integer` | Yes | — |

#### `WelfareTierResponse`
| Field | Type | Req | Default / Constraints |
|---|---|---|---|
| `id` | `string (uuid)` | Yes | — |
| `farm_id` | `string (uuid)` | Yes | — |
| `rule_version_id` | `string (uuid)` | Yes | — |
| `period_start` | `string (date)` | Yes | — |
| `period_end` | `string (date)` | Yes | — |
| `tier` | `string` | Yes | — |
| `principle_scores` | `object` | Yes | — |
| `indicator_inputs` | `object` | Yes | — |
| `confidence_score` | `string` \| `null` | Yes | — |
| `confidence_breakdown` | `object` \| `null` | Yes | — |
| `reasons` | list[`string`] | Yes | — |
| `critical_floor_breached` | `boolean` | Yes | — |
| `calculated_at` | `string (date-time)` | Yes | — |
| `calculated_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_by_user_id` | `string (uuid)` \| `null` | Yes | — |
| `verified_at` | `string (date-time)` \| `null` | Yes | — |

---

## 6. Error and Validation Behavior

### 6.1 Domain Exception Mapping (`app/services/exceptions.py`)
Every Phase 1 endpoint wraps service calls and maps `ServiceError` subclasses directly to `HTTPException(status_code=exc.status_code, detail=exc.detail)`:
- `NotFoundError` -> **`404 Not Found`**: Missing resource, inactive resource, or caller lacks active farm/cooperative membership (anti-enumeration).
- `ForbiddenError` -> **`403 Forbidden`**: Authenticated active member lacks the required role (e.g., `farmer` attempting `veterinarian` verification, or non-`platform_admin` calling governance routes).
- `ConflictError` -> **`409 Conflict`**: Unique constraint violation (e.g., duplicate ear tag/code), invalid lifecycle state transition (e.g., verifying already-verified record, closing already-closed recovery case), or idempotency key mismatch/contention.
- `UnprocessableError` -> **`422 Unprocessable Entity`**: Domain/biological/date sequence violation (e.g., future DOB, mother older/younger impossibility, malformed `Idempotency-Key`, invalid bonus rate config).
- Pydantic Request Validation -> **`422 Unprocessable Entity`**: Standard FastAPI `HTTPValidationError` (`{detail: [{loc, msg, type}]}`).

### 6.2 HTTP Idempotency (`app/services/idempotency.py`, Migration `0012`)
- **Opted-in Endpoints (3):**
  1. `POST /api/v1/animals/{animal_id}/reproductive-events`
  2. `POST /api/v1/recovery-cases/{case_id}/followups`
  3. `POST /api/v1/farms/{farm_id}/field-checks`
- **Rules:**
  - Header `Idempotency-Key` is optional; when provided, it must be non-empty/non-whitespace and `<= 200` chars (`422` otherwise).
  - Scope is `UNIQUE (actor_user_id, idempotency_key)` with a **24-hour TTL** (`_KEY_TTL = timedelta(hours=24)`).
  - Fingerprint is SHA-256 over `METHOD`, concrete `path`, sorted canonical `query`, and canonical JSON `body`.
  - **Replay:** Same actor + key + endpoint_scope + path + fingerprint returns the exact stored status code and JSON body (`IdempotentReplay`), *after* re-running current authorization against `record.farm_id`.
  - **Conflict (`409`):** Reusing a key with a different path, scope, or body returns `409` (`"Idempotency-Key was already used for a different request."`); concurrent in-flight contention returns `409` (`"Idempotency-Key request is temporarily contended; please retry."`).

---

## 7. Smart Shed API Contract (Phase 2 CCTV Prototype)

### 7.1 Complete 9-Step Video-Processing Workflow
1. **Upload Video:** `POST /api/v1/smart-shed/videos/upload?farm_id={farm_id}` (`multipart/form-data`, `file`). Requires ES256 JWT + `owner`/`farmer`/`veterinarian` membership on `farm_id` (`404` non-member, `403` read-only role) and `SMART_SHED_ENABLED=true` (`503`). Streams file to disk enforcing `SMART_SHED_MAX_UPLOAD_MB=100` (`413`), allowed extensions `[".mp4", ".avi", ".mov", ".mkv"]` (`415`), and OpenCV decodability + `SMART_SHED_MAX_DURATION_SECONDS=300` (`400`). Persists `farm_id` and returns `SmartShedVideoMetadata` (`video_id`, `farm_id`, `201`).
2. **Retrieve Video Metadata:** `GET /api/v1/smart-shed/videos/{video_id}` -> `SmartShedVideoMetadata` (requires active `FarmMembership` on `metadata.farm_id`, `404` otherwise).
3. **Start Processing:** `POST /api/v1/smart-shed/videos/{video_id}/process` (optional `ProcessVideoRequest`: `frame_stride`, `confidence_threshold`, `iou_threshold`, `image_size`, `behavior_enabled`, `show_behavior_overlay`). Requires `owner`/`farmer`/`veterinarian` membership on `metadata.farm_id` and `SMART_SHED_ENABLED=true`. Propagates `farm_id` into `SmartShedJobResponse`, queues `BackgroundTasks` job (`run_job` preserves `farm_id`), and returns `SmartShedJobResponse` (`status="pending"`, `202`).
4. **Poll Job Status:** `GET /api/v1/smart-shed/jobs/{job_id}` -> `SmartShedJobResponse` (`pending` -> `processing` -> `completed` | `failed`; includes `ProcessingSummary` when completed; scoped to `job.farm_id`).
5. **Retrieve Detections:** `GET /api/v1/smart-shed/jobs/{job_id}/detections?offset=0&limit=100` -> `SmartShedDetectionsResponse` (`404` non-member before `409` if job not `completed`).
6. **Retrieve Behaviour Observations:** `GET /api/v1/smart-shed/jobs/{job_id}/behaviors?offset=0&limit=200&track_id=...` -> `SmartShedBehaviorsResponse` (`404` non-member before `409` if not `completed`).
7. **Retrieve Animal Behaviour Timeline:** `GET /api/v1/smart-shed/jobs/{job_id}/animals/{track_id}/timeline` -> `AnimalBehaviorTimeline` (segments, transitions, durations, limitations).
8. **Retrieve Video Behaviour Analytics:** `GET /api/v1/smart-shed/jobs/{job_id}/analytics` -> `VideoBehaviorAnalytics`.
9. **Retrieve Welfare Assessments:**
   - Per job: `GET /api/v1/smart-shed/jobs/{job_id}/welfare` -> `JobWelfareAssessmentResponse`.
   - Per track: `GET /api/v1/smart-shed/animals/{track_id}/welfare?job_id=...` -> `AnimalWelfareAssessment`.
   - Cross-job analytics: `GET /api/v1/smart-shed/analytics/welfare?farm_id=...&job_id=...` -> `WelfareAnalyticsResponse` (when `farm_id` and `job_id` are omitted, aggregates only across caller's active `FarmMembership`s and excludes legacy `farm_id=None` jobs).
   - Annotated MP4 video: `GET /api/v1/smart-shed/jobs/{job_id}/output` -> `FileResponse` (`video/mp4`).

### 7.2 Smart Shed Operational Constraints & Ethical Safeguards
- **Feature Gate:** `SMART_SHED_ENABLED=False` by default (`upload` and `process` return `503`).
- **Authentication & Tenant Isolation:** All 12 `/api/v1/smart-shed/*` routes enforce ES256 JWT authentication (`get_current_user`) and farm-level isolation via `require_active_farm_member`. Write operations (`upload`, `process`) require `owner`, `farmer`, or `veterinarian` (`403` for `inspector`); all reads require active farm membership (`404` for non-members or legacy `farm_id=None` artifacts, checked prior to `409 OutputNotReadyError`).
- **Storage:** Local filesystem under `data/smart_shed/{uploads,metadata,jobs,outputs}` + in-memory job dict; never exposes absolute server paths.
- **Temporary Track IDs:** `track_id` values (`Cow #1`, etc.) are **ephemeral ByteTrack IDs scoped to a single video job**, never permanent `Animal.id` UUIDs.
- **Supported vs Unsupported Behaviours:**
  - `LYING` & `STANDING`: Supported via trained YOLO11n-cls posture model (when `SMART_SHED_BEHAVIOR_MODEL_PATH` is configured, default `""` falls back to conservative multi-feature heuristic) with `SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD=0.85` and `SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED=True`.
  - `WALKING` & `INACTIVE`: Supported via ByteTrack normalized displacement/speed thresholds (`SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD=0.05`, `SMART_SHED_BEHAVIOR_INACTIVE_SECONDS=15.0`).
  - `FEEDING` & `DRINKING`: **Unsupported** in current CCTV classifier (no validated dataset/model; `WelfareIndicatorResult` marks them `UNAVAILABLE` with `IndicatorStatus`). Proximity to configured zones alone never classifies `FEEDING`/`DRINKING`.
  - `UNKNOWN` & `INSUFFICIENT_EVIDENCE`: Low-confidence, edge-clipped, or short/sparse tracks abstain to `UNKNOWN` (`BehaviorLabel`) and `INSUFFICIENT_EVIDENCE` (`WelfareAssessmentStatus`). Held smoothed observations (`smoothed_held=True`) do not inflate reliable evidence counts for `ATTENTION_REQUIRED`.
  - **Numerical Scoring:** Disabled by default (`SMART_SHED_WELFARE_SCORING_ENABLED=False`).
  - **Reproductive Health:** CCTV estrus/heat detection is **not implemented**; reproductive monitoring is strictly human/vet-recorded in Phase 1 (`/reproductive-events`).

---

## 8. Frontend Page-to-Endpoint Mapping (`frontend/src/app/`)

The frontend currently has **13 `page.tsx` routes** (1 root redirect `/` -> `/dashboard`, plus 12 feature routes) powered exclusively by `useVeriHerdStore()` + `veriHerdService.getInitialDataset()` (`src/lib/mock-data.ts`).

| Frontend Route | File | Mock Data Used | Matching Backend Endpoints | Missing Backend / Unsupported UI |
|---|---|---|---|---|
| `/` | `app/page.tsx` | None (redirects to `/dashboard`) | None | N/A |
| `/dashboard` | `app/dashboard/page.tsx` | `farms`, `cooperatives`, `animals`, `recoveryCases`, `alerts`, `records` | **Selected-farm architecture (`farm_id`):** `GET /auth/me`, `GET /farms` (selector), `GET /farms/{farm_id}`, `GET /farms/{farm_id}/animals`, `GET /farms/{farm_id}/recovery-cases`, `GET /farms/{farm_id}/reminders`, `GET /farms/{farm_id}/welfare-tiers`, `GET /farms/{farm_id}/calves` | `alerts` map only to `ReminderJob` (`sync-overdue`, `acknowledge`); no raw farm audit-log feed endpoint |
| `/animals` | `app/animals/page.tsx` | `animals` | `GET /farms/{farm_id}/animals`, `POST /farms/{farm_id}/animals` | Frontend `Animal` has `lactationNumber`, `bodyConditionNote`, `housingPen`, `coatColor`, `weightKg` not in `AnimalCreate`/`AnimalResponse`; no cross-farm animal search endpoint |
| `/animals/[id]` | `app/animals/[id]/page.tsx` | `animals`, `farms`, `reproductiveEvents`, `recoveryCases` | `GET /animals/{id}`, `PATCH /animals/{id}`, `GET /animals/{id}/timeline`, `GET/POST /animals/{id}/reproductive-events`, `GET/POST /animals/{id}/interventions`, `GET/POST /animals/{id}/ai-summaries`, `POST /animals/{id}/passports` | Frontend has mock `reproductiveStatus` summary field on `Animal`; backend computes clinical history via timeline/events |
| `/reproductive-care` | `app/reproductive-care/page.tsx` | `animals`, `reproductiveEvents`, `recoveryCases` | `GET/POST /animals/{id}/reproductive-events`, `PATCH /reproductive-events/{id}/verification`, `POST /reproductive-events/{id}/complications`, `POST /reproductive-events/{id}/recovery-cases`, `GET/PATCH /recovery-cases/{id}`, `POST /recovery-cases/{id}/close`, `GET/POST /recovery-cases/{id}/followups` | Backend requires `animal_id` or `farm_id` scoping; no global `/reproductive-events` or `/followups` list across all farms |
| `/smart-shed` | `app/smart-shed/page.tsx` | `animals` (simulated shed cameras/observations) | `POST /smart-shed/videos/upload`, `POST /smart-shed/videos/{id}/process`, `GET /smart-shed/jobs/{id}`, `.../detections`, `.../behaviors`, `.../animals/{track_id}/timeline`, `.../analytics`, `.../welfare`, `.../output` | Frontend shows simulated live `ShedCamera` feeds and `feedingMinutes`/`drinkingEvents`/`tetheringObserved` — backend is **recorded-video only**, has **no** live RTSP, **no** tethering detector, and **no** feeding/drinking recognition |
| `/welfare` | `app/welfare/page.tsx` | `farms`, `records` (mock `WelfareAssessment` principles & monthly trend) | `GET /welfare-rule-versions`, `POST /farms/{id}/welfare-tiers/calculate`, `GET /farms/{id}/welfare-tiers`, `GET /smart-shed/jobs/{id}/welfare` | Phase 1 backend computes `WelfareTier` from `input_metrics` + `WelfareRuleVersion`; does not return frontend's 4-principle monthly trend chart (`reproductive`, `calfCare`, `feeding`, `housing`) |
| `/alerts` | `app/alerts/page.tsx` | `alerts`, `animals` | `GET /farms/{id}/reminders`, `POST /farms/{id}/reminders/sync-overdue`, `POST /reminders/{id}/acknowledge` | Backend `ReminderJob` only covers followup reminders (`pending`/`sent`/`acknowledged`/`cancelled`), not general `Behaviour Anomaly` or `Environmental Alert` items; no `assignedVet` reassignment on reminder |
| `/calfcare` | `app/calfcare/page.tsx` | `calves`, `animals`, `records` | `GET/POST /farms/{id}/calves`, `POST /calves/{id}/adoptions`, `GET /calf-adoptions`, `POST /calf-adoptions/{id}/claim`, `handover`, `survival-check`, `GET/POST /ngo-organizations*` | Frontend `AdoptionApplication` is farm-applicant form (`intendedPurpose`, `shelterVerified`), whereas backend requires an organization (`NgoOrganization` verified by `platform_admin`) to `claim` a `CalfAdoption` |
| `/traceability` | `app/traceability/page.tsx` | `milkBatches`, `farms`, `records` | `GET/POST /cooperatives/{id}/milk-batches`, `POST /milk-batches/{id}/shares`, `POST /milk-batches/{id}/publish`, `GET/POST /cooperatives/{id}/bonus-runs*` | Frontend `MilkBatch` uses `participatingFarmIds` & `verifiedEvidencePercent`; backend uses `MilkBatchCreate` + `BatchFarmShareInput` (`share_percent`) under a cooperative |
| `/traceability/[batchId]` | `app/traceability/[batchId]/page.tsx` | `milkBatches`, `farms` | `GET /api/v1/public/milk-batches/{public_qr_code}` | Backend looks up by `public_qr_code` (not internal `batchId` UUID) and only returns `published` batches |
| `/reports` | `app/reports/page.tsx` | `animals`, `cooperatives`, `farms`, `milkBatches`, `recoveryCases`, `reproductiveEvents` | Individual list endpoints + `POST /animals/{id}/ai-summaries` | No backend PDF/CSV export or cross-cooperative report aggregation endpoint |
| `/settings` | `app/settings/page.tsx` | `alerts`, `animals`, `records` (UI mode/demo toggles) | `GET /auth/me`, `GET/PATCH /farms/{id}*`, `GET/PATCH /cooperatives/{id}*` | No backend user-preferences endpoint; login/session is handled by Supabase client |

---

## 9. Backend/Frontend Capability Gaps & Integration Blockers

1. **Authentication Flow Missing in Frontend:** Frontend has no Supabase Auth SDK/login screen and sends zero `Authorization: Bearer <ES256 JWT>` headers; backend strictly requires Supabase ES256 JWKS tokens for all Phase 1 routes.
2. **DTO & Naming Mismatch:** Frontend uses `camelCase` (`earTagId`, `farmId`) and string IDs (`VH-ANM-1001`); backend uses `snake_case` (`ear_tag`, `current_farm_id`) and UUID4s.
3. **Selected-Farm vs Global Views:** `/dashboard` is designed for a selected `farm_id` using existing `/farms/{farm_id}/*` endpoints; global cross-farm lists for `/reproductive-care` and `/reports` do not exist (drill down by selected `farm_id` -> `animal_id`).
4. **Smart Shed DB Disconnection:** `/smart-shed/*` routes enforce ES256 JWT auth and `farm_id` tenant isolation, but store videos/jobs in local JSON + filesystem (not PostgreSQL) and use ephemeral `track_id`s not linked to `Animal.id` UUIDs.
5. **Simulated vs Real Feature Gaps:** Frontend UI displays simulated `ShedCamera` live feeds, `tetheringObserved`, `feedingMinutes`, `drinkingEvents`, and `provisionalWelfareScore` — none of which exist in the Smart Shed backend (`SMART_SHED_WELFARE_SCORING_ENABLED=False`, feeding/drinking `UNAVAILABLE`, recorded-video only).
6. **Supabase Storage Configuration:** `POST /farms/{id}/media` + `POST /media/{id}/upload-url` + `GET /media/{id}/download-url` + `DELETE /media/{id}` implement server-signed Supabase Storage URLs, returning `503` if `SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY` are not configured.

---

## 10. Security and Privacy Requirements

- **Strict ES256 + HTTPS JWKS:** Frontend must authenticate via Supabase Auth producing ES256 JWTs; never use HS256 shared secrets.
- **Tenant Isolation (`404` vs `403`):** Frontend must treat `404` on `/farms/{id}/*`, `/animals/{id}/*`, and `/cooperatives/{id}/*` as either "not found" or "no active membership", and `403` as "member lacks required role (e.g., `veterinarian`, `owner`, `inspector`, `coop_admin`)".
- **Public Milk-Batch QR (`GET /public/milk-batches/{public_qr_code}`):** Safe for unauthenticated consumer pages; returns only `published` batch summary (`PublicMilkBatchResponse`) without farmer PII or private clinical records.
- **Digital Welfare Passports (`GET /passports/{id}`):** Consented external viewers receive `SharedWelfarePassportResponse` filtered by `ConsentScope` (`summary_only`, `clinical_events`, `welfare_tiers`, `full_audit`), never raw unauthorized farm data.
- **Smart Shed Prototype Scope:** All 12 `/api/v1/smart-shed/*` routes now enforce ES256 JWT auth and `farm_id` membership isolation (`404` for non-members/legacy unscoped artifacts, `403` for read-only roles on upload/process), while `SMART_SHED_ENABLED=False` remains the default and artifacts remain stored locally on disk.

---

## 11. Implementation Dependencies and Recommended Integration Order

1. **Auth & Session Bootstrap:** Integrate Supabase Auth (ES256) in Next.js, attach `Authorization: Bearer <token>`, and call `GET /api/v1/auth/me` to hydrate `CurrentUserResponse` (roles, active farm/cooperative memberships).
2. **Core Registry & Navigation:** Wire `GET/POST /farms`, `GET /cooperatives`, and `GET/POST /farms/{farm_id}/animals` + `GET /animals/{animal_id}` to replace mock `farms` and `animals`.
3. **Clinical & Welfare Workflows:** Wire `/animals/{id}/reproductive-events`, `/recovery-cases`, `/followups`, `/reminders`, `/interventions`, and `/farms/{id}/welfare-tiers` (including `Idempotency-Key` headers on the 3 opted-in endpoints).
4. **Traceability, Passports & Calf Care:** Wire `/public/milk-batches/{public_qr_code}`, `/cooperatives/{id}/milk-batches`, `/bonus-runs`, `/passports`, `/field-checks`, and `/calf-adoptions` + `/ngo-organizations`.
5. **Smart Shed Prototype Integration (Gated):** Wire `/smart-shed/videos/upload` -> `process` -> `jobs/{id}` polling -> `timeline`/`welfare`/`output` behind an explicit "Recorded Video Prototype (Local)" UI badge, keeping `FEEDING`/`DRINKING` as `UNAVAILABLE` and `INSUFFICIENT_EVIDENCE` / `UNKNOWN` clearly displayed.
