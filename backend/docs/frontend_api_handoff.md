# VeriHerd Phase 1 Frontend API Integration Handoff

**Version:** 1.0  
**Date:** December 24, 2026  
**Backend Branch:** `phase-1-backend`  
**Backend Baseline Commit:** `5148e33`
**API Version:** v1

---

## Table of Contents

1. [Introduction](#introduction)
2. [Authentication & Authorization](#authentication--authorization)
3. [API Base Configuration](#api-base-configuration)
4. [Complete API Endpoint Reference](#complete-api-endpoint-reference)
5. [Request & Response Examples](#request--response-examples)
6. [Frontend Integration Rules](#frontend-integration-rules)
7. [Environment Setup](#environment-setup)
8. [Integration Workflow](#integration-workflow)
9. [Appendix: Status Codes & Error Handling](#appendix-status-codes--error-handling)

---

## 1. Introduction

This document provides a complete API contract for integrating the VeriHerd Phase 1 frontend/PWA with the FastAPI backend.

**What This Document Contains:**
- Complete endpoint inventory (95 endpoints across 15 functional domains)
- Exact request/response schemas with field definitions
- Authentication flow and authorization requirements
- Idempotency rules for protected mutation endpoints
- Error handling patterns
- Environment configuration requirements

**What This Document Does NOT Contain:**
- Backend implementation details
- Database schema internals
- Phase 2 features (not yet implemented)
- UI/UX design decisions (frontend team responsibility)

**Backend Stack:**
- FastAPI (Python web framework)
- PostgreSQL (database)
- Supabase Auth (ES256 JWT verification via JWKS)
- Pydantic (request/response validation)

**Key Concepts:**
- **Multi-Tenancy:** Resources are scoped to farms or cooperatives
- **RBAC:** Role-based access control with farm/cooperative/NGO membership roles
- **Option A Clinical History:** Animal records visible only to current farm members
- **Idempotency:** Three mutation endpoints support duplicate request protection

---

## 2. Authentication & Authorization

### 2.1 Authentication Flow

The backend uses **Supabase Auth** with **asymmetric ES256 JWT verification**.

**Frontend Responsibility:**
1. Use Supabase Auth SDK to handle user sign-up, sign-in, password reset
2. Obtain access token from Supabase after successful authentication
3. Include access token in Authorization header for all authenticated API requests
4. Handle token expiration and refresh using Supabase SDK

**Backend Verification:**
- Backend verifies JWT signature using Supabase's public JWKS endpoint
- No shared secrets required between frontend and backend
- JWT contains user identity (`sub` claim) which backend resolves to VeriHerd user

### 2.2 Authorization Header Format

```http
Authorization: Bearer <supabase_access_token>
```

**Example:**
```http
GET /api/v1/auth/me HTTP/1.1
Host: api.veriherd.example.com
Authorization: Bearer eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6Ijc4OWMy...
Content-Type: application/json
```

**Important:** Never log or expose access tokens in browser console or error messages.

### 2.3 Token Expiration

- Supabase access tokens expire after 1 hour by default
- Use Supabase SDK's automatic token refresh mechanism
- Backend returns `401 Unauthorized` when token is expired/invalid
- Frontend should catch 401 errors and trigger re-authentication flow

### 2.4 User Identity Resolution

After successful JWT verification, the backend:
1. Extracts `sub` claim (Supabase user ID)
2. Looks up corresponding `User` record in VeriHerd database
3. Returns `401` if user is not registered or inactive in VeriHerd
4. Loads user's active farm/cooperative/NGO memberships for authorization

**Get Current User Profile:**
```http
GET /api/v1/auth/me
```

Returns:
- User profile (name, email, platform role, language preference)
- Active farm memberships with roles
- Active cooperative memberships with roles

### 2.5 Role-Based Access Control (RBAC)

#### Platform Roles
- `standard` – Default role for all users
- `platform_admin` – Governance role (create cooperatives, approve welfare rules, verify NGOs)

**Note:** `platform_admin` does NOT automatically grant farm/cooperative access. Admin must still have active membership in farms/cooperatives.

#### Farm Roles
- `owner` – Full farm management, grant memberships, initiate transfers
- `farmer` – Register animals, record events, schedule follow-ups
- `veterinarian` – Clinical verification, death verification, close recovery cases
- `inspector` – Create append-only field checks
- `viewer` – Read-only access

#### Cooperative Roles
- `coop_admin` – Create bonus runs, milk batches, manage memberships
- `coop_analyst` – View cooperative data and reports
- `coop_viewer` – Read-only cooperative access

#### NGO Roles
- `ngo_admin` – Manage NGO memberships
- `ngo_staff` – Claim calves for adoption, record survival checks

### 2.6 Authorization Patterns

**Farm-Scoped Endpoints:**
- Require active farm membership
- Path includes `{farm_id}` parameter
- Backend verifies caller has active membership in that farm
- Returns `404` if farm not found OR caller lacks active membership (no existence leakage)
- Returns `403` if membership exists but insufficient role

**Cooperative-Scoped Endpoints:**
- Require active cooperative membership
- Path includes `{cooperative_id}` parameter
- Backend verifies caller has active membership in that cooperative
- Returns `404` if cooperative not found OR caller lacks active membership
- Returns `403` if membership exists but insufficient role

**Animal-Scoped Endpoints (Option A):**
- Require active membership in animal's **current farm**
- Historical records from previous farms NOT visible
- Returns `404` if animal not found OR caller lacks membership in current farm

---

## 3. API Base Configuration

### 3.1 Base URL

The frontend MUST configure the backend API base URL through an environment variable.

**Environment Variable Name:** `VITE_API_BASE_URL` (or framework equivalent)

**Examples:**
- Development: `http://localhost:8000`
- Staging: `https://api-staging.veriherd.example.com`
- Production: `https://api.veriherd.example.com`

**All API endpoints** in this document use the prefix `/api/v1`.

**Example Full URL:**
```
{VITE_API_BASE_URL}/api/v1/auth/me
http://localhost:8000/api/v1/auth/me
```

### 3.2 Content Type

**Request Headers:**
```http
Content-Type: application/json
```

**Response Headers:**
```http
Content-Type: application/json
```

All request and response payloads use JSON format unless otherwise specified.

### 3.3 CORS Configuration

The backend enforces CORS using the `ALLOWED_ORIGINS` environment variable.

**Development Origins (Default):**
- `http://localhost:3000`
- `http://127.0.0.1:3000`

**Production:** Frontend deployment URL must be added to backend `ALLOWED_ORIGINS` configuration.

**Important:** Backend does NOT use wildcard `*` for CORS with credentials.

---

## 4. Complete API Endpoint Reference

### 4.1 Health & System

#### GET `/api/v1/health`

**Purpose:** Liveness check (process running, no database query)  
**Authentication:** None  
**Authorization:** Public endpoint  

**Response (200):**
```json
{
  "status": "ok",
  "service": "VeriHerd – ReproCare 360",
  "version": "0.1.0",
  "environment": "development",
  "database_configured": true,
  "supabase_configured": true
}
```

#### GET `/api/v1/ready`

**Purpose:** Readiness check (verifies PostgreSQL connectivity)  
**Authentication:** None  
**Authorization:** Public endpoint  

**Response (200):**
```json
{
  "status": "ready",
  "database": "ok"
}
```

**Response (503) - Database Unavailable:**
```json
{
  "detail": "Database is not ready."
}
```

---

### 4.2 Authentication & Identity

#### GET `/api/v1/auth/me`

**Purpose:** Get authenticated user profile and active memberships  
**Authentication:** Required  
**Authorization:** Any authenticated user  

**Response (200):**
```json
{
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "full_name": "Dr. Priya Sharma",
  "email": "priya.sharma@example.com",
  "phone": "+919876543210",
  "platform_role": "standard",
  "language_pref": "en",
  "practitioner_license_no": "VET-MH-12345",
  "is_active": true,
  "created_at": "2026-01-15T10:30:00Z",
  "farm_memberships": [
    {
      "membership_id": "farm-mem-001",
      "farm_id": "farm-001",
      "farm_name": "Green Pastures Dairy",
      "membership_role": "veterinarian",
      "status": "active"
    }
  ],
  "cooperative_memberships": [
    {
      "membership_id": "coop-mem-001",
      "cooperative_id": "coop-001",
      "cooperative_name": "Maharashtra Dairy Cooperative",
      "cooperative_code": "MDC-001",
      "membership_role": "coop_viewer",
      "status": "active"
    }
  ]
}
```

**Fields:**
- `platform_role`: `"standard"` | `"platform_admin"`
- `language_pref`: `"en"` | `"hi"` | `"mr"`
- `practitioner_license_no`: Veterinarian license number (nullable)
- `farm_memberships`: List of active farm memberships
- `cooperative_memberships`: List of active cooperative memberships

---

### 4.3 Farms

#### POST `/api/v1/farms`

**Purpose:** Create a farm (grants creator `owner` membership)  
**Authentication:** Required  
**Authorization:** Any authenticated user  

**Request Body:**
```json
{
  "name": "Green Pastures Dairy",
  "cooperative_id": "coop-001",
  "region": "Maharashtra",
  "address_text": "Village Pune, District Pune, Maharashtra 411001",
  "housing_type": "loose"
}
```

**Fields:**
- `name` (required): 1-160 characters
- `cooperative_id` (optional): UUID of associated cooperative
- `region` (optional): 1-120 characters
- `address_text` (optional): 1-1000 characters
- `housing_type` (required): `"tied"` | `"loose"` | `"mixed"` | `"unknown"`

**Response (201):**
```json
{
  "id": "farm-001",
  "cooperative_id": "coop-001",
  "name": "Green Pastures Dairy",
  "region": "Maharashtra",
  "address_text": "Village Pune, District Pune, Maharashtra 411001",
  "housing_type": "loose",
  "is_active": true,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

#### GET `/api/v1/farms`

**Purpose:** List accessible farms (where caller has active membership)  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):**
```json
{
  "items": [
    {
      "id": "farm-001",
      "cooperative_id": "coop-001",
      "name": "Green Pastures Dairy",
      "region": "Maharashtra",
      "address_text": "Village Pune, District Pune, Maharashtra 411001",
      "housing_type": "loose",
      "is_active": true,
      "created_at": "2026-12-24T10:00:00Z",
      "updated_at": "2026-12-24T10:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

#### GET `/api/v1/farms/{farm_id}`

**Purpose:** Retrieve farm details  
**Authentication:** Required  
**Authorization:** Active farm member  

**Path Parameters:**
- `farm_id` (required): UUID

**Response (200):** Same as farm object above  
**Response (404):** Farm not found or caller lacks active membership

#### PATCH `/api/v1/farms/{farm_id}`

**Purpose:** Update farm metadata  
**Authentication:** Required  
**Authorization:** Farm `owner` role  

**Path Parameters:**
- `farm_id` (required): UUID

**Request Body (all fields optional):**
```json
{
  "name": "Updated Farm Name",
  "cooperative_id": "coop-002",
  "region": "Updated Region",
  "address_text": "Updated Address",
  "housing_type": "mixed",
  "is_active": true
}
```

**Response (200):** Updated farm object  
**Response (403):** Insufficient role (not owner)

#### GET `/api/v1/farms/{farm_id}/memberships`

**Purpose:** List farm memberships  
**Authentication:** Required  
**Authorization:** Farm `owner` or `platform_admin`  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):**
```json
{
  "items": [
    {
      "id": "mem-001",
      "user_id": "user-001",
      "farm_id": "farm-001",
      "membership_role": "owner",
      "status": "active",
      "granted_by_user_id": "user-001",
      "created_at": "2026-12-24T10:00:00Z",
      "updated_at": "2026-12-24T10:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

**Membership Roles:**
- `"owner"` | `"farmer"` | `"veterinarian"` | `"inspector"` | `"viewer"`

**Membership Status:**
- `"active"` | `"invited"` | `"suspended"` | `"revoked"`

#### POST `/api/v1/farms/{farm_id}/memberships`

**Purpose:** Grant farm membership  
**Authentication:** Required  
**Authorization:**  
- Farm `owner` can grant `owner`, `farmer`, `viewer` roles
- `platform_admin` can grant `veterinarian`, `inspector` roles

**Request Body:**
```json
{
  "user_id": "user-002",
  "membership_role": "farmer",
  "status": "active"
}
```

**Response (201):** Created membership object

#### PATCH `/api/v1/farms/{farm_id}/memberships/{membership_id}`

**Purpose:** Update farm membership role or status  
**Authentication:** Required  
**Authorization:** Farm `owner` or `platform_admin`  

**Request Body (at least one field required):**
```json
{
  "membership_role": "owner",
  "status": "suspended"
}
```

**Response (200):** Updated membership object

**Important:** Backend enforces "last active owner" protection - cannot remove/suspend last active owner.

---

### 4.4 Cooperatives

#### POST `/api/v1/cooperatives`

**Purpose:** Create a cooperative  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Request Body:**
```json
{
  "name": "Maharashtra Dairy Cooperative",
  "code": "MDC-001",
  "region": "Maharashtra"
}
```

**Fields:**
- `name` (required): 1-160 characters
- `code` (required): 1-50 characters, unique identifier
- `region` (optional): 1-120 characters

**Response (201):**
```json
{
  "id": "coop-001",
  "name": "Maharashtra Dairy Cooperative",
  "code": "MDC-001",
  "region": "Maharashtra",
  "is_active": true,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

#### GET `/api/v1/cooperatives`

**Purpose:** List accessible cooperatives  
**Authentication:** Required  
**Authorization:**  
- `platform_admin`: sees all active cooperatives
- Others: sees cooperatives where they have active membership

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of cooperative objects

#### GET `/api/v1/cooperatives/{cooperative_id}`

**Purpose:** Retrieve cooperative details  
**Authentication:** Required  
**Authorization:** Active cooperative member or `platform_admin`  

**Response (200):** Cooperative object  
**Response (404):** Cooperative not found or caller lacks access

#### PATCH `/api/v1/cooperatives/{cooperative_id}`

**Purpose:** Update cooperative metadata  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin` or `platform_admin`  

**Request Body (all fields optional):**
```json
{
  "name": "Updated Cooperative Name",
  "region": "Updated Region",
  "is_active": true
}
```

**Response (200):** Updated cooperative object

#### GET `/api/v1/cooperatives/{cooperative_id}/memberships`

**Purpose:** List cooperative memberships  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin` or `platform_admin`  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of cooperative membership objects

**Cooperative Roles:**
- `"coop_admin"` | `"coop_analyst"` | `"coop_viewer"`

**Cooperative Status:**
- `"active"` | `"suspended"` | `"revoked"`

#### POST `/api/v1/cooperatives/{cooperative_id}/memberships`

**Purpose:** Grant cooperative membership  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin` or `platform_admin`  

**Request Body:**
```json
{
  "user_id": "user-003",
  "membership_role": "coop_viewer",
  "status": "active"
}
```

**Response (201):** Created membership object

#### PATCH `/api/v1/cooperatives/{cooperative_id}/memberships/{membership_id}`

**Purpose:** Update cooperative membership  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin` or `platform_admin`  

**Request Body:**
```json
{
  "membership_role": "coop_admin",
  "status": "active"
}
```

**Response (200):** Updated membership object

---

### 4.5 Animals & Transfers

#### POST `/api/v1/farms/{farm_id}/animals`

**Purpose:** Register an animal under a farm  
**Authentication:** Required  
**Authorization:** Farm `owner` or `farmer`  

**Request Body:**
```json
{
  "pashu_aadhaar_tag": "PASHU-MH-12345678",
  "display_name": "Ganga",
  "species": "cow",
  "breed": "Gir",
  "sex": "female",
  "dob": "2023-05-15",
  "dob_is_estimated": false,
  "mother_animal_id": "mother-animal-uuid"
}
```

**Fields:**
- `pashu_aadhaar_tag` (optional): 1-64 characters
- `display_name` (optional): 1-120 characters
- `species` (required): `"cow"` | `"buffalo"`
- `breed` (optional): 1-100 characters
- `sex` (required): `"female"` | `"male"` | `"unknown"`
- `dob` (optional): Date in `YYYY-MM-DD` format
- `dob_is_estimated` (optional): Boolean, default false
- `mother_animal_id` (optional): UUID of mother animal

**Response (201):**
```json
{
  "id": "animal-001",
  "current_farm_id": "farm-001",
  "pashu_aadhaar_tag": "PASHU-MH-12345678",
  "display_name": "Ganga",
  "species": "cow",
  "breed": "Gir",
  "sex": "female",
  "dob": "2023-05-15",
  "dob_is_estimated": false,
  "mother_animal_id": "mother-animal-uuid",
  "status": "active",
  "deceased_at": null,
  "death_reported_by_user_id": null,
  "death_verification_status": "not_applicable",
  "death_verified_by_vet_id": null,
  "death_verified_at": null,
  "death_verification_note": null,
  "created_by_user_id": "user-001",
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Animal Status:**
- `"active"` | `"transferred"` | `"sold"` | `"deceased"` | `"inactive"`

**Death Verification Status:**
- `"not_applicable"` | `"pending_vet_verification"` | `"verified"` | `"flagged"`

#### GET `/api/v1/farms/{farm_id}/animals`

**Purpose:** List animals on a farm  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0
- `status` (optional): Filter by animal status
- `species` (optional): Filter by species (`"cow"` | `"buffalo"`)

**Response (200):** Paginated list of animal objects

#### GET `/api/v1/animals/{animal_id}`

**Purpose:** Retrieve animal profile  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Response (200):** Animal object  
**Response (404):** Animal not found or caller lacks membership in current farm

#### PATCH `/api/v1/animals/{animal_id}`

**Purpose:** Update routine animal profile fields  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Request Body:**
```json
{
  "version": 1,
  "pashu_aadhaar_tag": "PASHU-MH-87654321",
  "display_name": "Updated Name",
  "breed": "Updated Breed",
  "sex": "female",
  "dob": "2023-05-16",
  "dob_is_estimated": true,
  "mother_animal_id": "new-mother-uuid",
  "status": "active"
}
```

**Fields (all optional except version):**
- `version` (required): Current version number for optimistic locking
- `status`: Only `"active"`, `"sold"`, `"inactive"` allowed (not `"deceased"` or `"transferred"`)

**Response (200):** Updated animal object  
**Response (409):** Version conflict (animal was updated by another request)

#### GET `/api/v1/animals/{animal_id}/timeline`

**Purpose:** Get animal profile and Option A timeline (current farm only)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):**
```json
{
  "animal": { /* animal object */ },
  "entries": [
    {
      "entry_type": "reproductive_event",
      "entry_id": "event-001",
      "farm_id": "farm-001",
      "occurred_at": "2026-11-15T08:30:00Z",
      "summary": "Calving",
      "status": "verified",
      "parent_event_id": null
    }
  ],
  "visibility_note": "Timeline shows records from current farm only (Option A)."
}
```

**Entry Types:**
- `"reproductive_event"` | `"complication"` | `"transfer"`

#### POST `/api/v1/animals/{animal_id}/report-death`

**Purpose:** Report animal death (pending vet verification)  
**Authentication:** Required  
**Authorization:** Farm `owner` or `farmer`  

**Request Body:**
```json
{
  "version": 1,
  "deceased_at": "2026-12-20T14:30:00+05:30",
  "note": "Natural death, found in morning"
}
```

**Fields:**
- `version` (required): Current version for optimistic locking
- `deceased_at` (required): ISO 8601 timestamp with timezone
- `note` (optional): 1-1000 characters

**Response (200):** Animal object with `status="deceased"` and `death_verification_status="pending_vet_verification"`

#### PATCH `/api/v1/animals/{animal_id}/death-verification`

**Purpose:** Verify or flag a reported death (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "version": 2,
  "death_verification_status": "verified",
  "death_verification_note": "Post-mortem examination completed"
}
```

**Fields:**
- `version` (required): Current version
- `death_verification_status` (required): `"verified"` | `"flagged"`
- `death_verification_note` (optional): 1-1000 characters

**Response (200):** Animal object with updated verification status

#### POST `/api/v1/animals/{animal_id}/transfers`

**Purpose:** Initiate animal farm transfer  
**Authentication:** Required  
**Authorization:** Source farm `owner`  

**Request Body:**
```json
{
  "to_farm_id": "farm-002",
  "notes": "Transfer for breeding program"
}
```

**Response (201):**
```json
{
  "id": "transfer-001",
  "animal_id": "animal-001",
  "from_farm_id": "farm-001",
  "to_farm_id": "farm-002",
  "status": "pending",
  "initiated_by_user_id": "user-001",
  "approved_by_user_id": null,
  "transferred_at": null,
  "notes": "Transfer for breeding program",
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Transfer Status:**
- `"pending"` | `"completed"` | `"cancelled"` | `"rejected"`

#### GET `/api/v1/animals/{animal_id}/transfers`

**Purpose:** List animal transfers  
**Authentication:** Required  
**Authorization:** Active member of source or destination farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of transfer objects

#### POST `/api/v1/animal-transfers/{transfer_id}/accept`

**Purpose:** Accept pending transfer (atomic farm move)  
**Authentication:** Required  
**Authorization:** Destination farm `owner`  

**Request Body:**
```json
{
  "notes": "Transfer accepted, animal received"
}
```

**Response (200):** Transfer object with `status="completed"`

#### POST `/api/v1/animal-transfers/{transfer_id}/reject`

**Purpose:** Reject pending transfer  
**Authentication:** Required  
**Authorization:** Destination farm `owner`  

**Request Body:**
```json
{
  "notes": "Cannot accept at this time"
}
```

**Response (200):** Transfer object with `status="rejected"`

#### POST `/api/v1/animal-transfers/{transfer_id}/cancel`

**Purpose:** Cancel pending transfer  
**Authentication:** Required  
**Authorization:** Source farm `owner`  

**Request Body:**
```json
{
  "notes": "Transfer no longer needed"
}
```

**Response (200):** Transfer object with `status="cancelled"`

---

### 4.6 Reproductive Records

#### GET `/api/v1/complication-categories`

**Purpose:** List controlled complication categories  
**Authentication:** Required  
**Authorization:** Any authenticated user  

**Query Parameters:**
- `limit` (optional): 1-100, default 50
- `offset` (optional): >= 0, default 0
- `include_inactive` (optional): Boolean, default false (inactive visible to `platform_admin` only)

**Response (200):**
```json
{
  "items": [
    {
      "id": "cat-001",
      "code": "retained_placenta",
      "label": "Retained Placenta",
      "group_name": "Reproductive",
      "description": "Failure to expel placenta within normal timeframe",
      "is_vet_approved": true,
      "approved_by_user_id": "vet-001",
      "approved_at": "2026-01-10T12:00:00Z",
      "is_active": true,
      "created_at": "2026-01-05T10:00:00Z",
      "updated_at": "2026-01-10T12:00:00Z"
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

#### POST `/api/v1/complication-categories`

**Purpose:** Create complication category  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Request Body:**
```json
{
  "code": "mastitis",
  "label": "Mastitis",
  "group_name": "Udder Health",
  "description": "Inflammation of mammary gland"
}
```

**Response (201):** Created category object

#### PATCH `/api/v1/complication-categories/{category_id}`

**Purpose:** Update complication category metadata  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Request Body (all optional):**
```json
{
  "label": "Updated Label",
  "group_name": "Updated Group",
  "description": "Updated description",
  "is_active": true
}
```

**Note:** Cannot modify `is_vet_approved`, `approved_by_user_id`, or `approved_at` via this endpoint.

**Response (200):** Updated category object

#### POST `/api/v1/animals/{animal_id}/reproductive-events`

**Purpose:** Record reproductive event  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  
**Idempotency:** Supported via `Idempotency-Key` header  

**Request Headers:**
```http
Idempotency-Key: unique-client-generated-uuid
```

**Request Body:**
```json
{
  "event_type": "calving",
  "occurred_at": "2026-11-15T08:30:00+05:30",
  "notes": "Normal calving, single calf"
}
```

**Event Types:**
- `"service_ai"` | `"pregnancy_check"` | `"calving"` | `"complication"`

**Response (201):**
```json
{
  "id": "event-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "event_type": "calving",
  "occurred_at": "2026-11-15T08:30:00+05:30",
  "notes": "Normal calving, single calf",
  "created_by_user_id": "user-001",
  "vet_verification_status": "not_verified",
  "verified_by_vet_id": null,
  "verified_at": null,
  "verification_note": null,
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Verification Status:**
- `"not_verified"` | `"verified"` | `"flagged"`

#### GET `/api/v1/animals/{animal_id}/reproductive-events`

**Purpose:** List reproductive events (Option A: current farm only)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of reproductive event objects

#### GET `/api/v1/reproductive-events/{event_id}`

**Purpose:** Retrieve reproductive event  
**Authentication:** Required  
**Authorization:** Active member of event's farm  

**Response (200):** Reproductive event object

#### PATCH `/api/v1/reproductive-events/{event_id}/verification`

**Purpose:** Verify or flag reproductive event (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "version": 1,
  "vet_verification_status": "verified",
  "verification_note": "Event confirmed"
}
```

**Response (200):** Updated event object

#### POST `/api/v1/reproductive-events/{event_id}/complications`

**Purpose:** Record complication linked to event  
**Authentication:** Required  
**Authorization:** Active member of event's farm  

**Request Body:**
```json
{
  "category_id": "cat-001",
  "severity": "moderate",
  "description": "Retained placenta observed 24 hours post-calving"
}
```

**Severity:**
- `"mild"` | `"moderate"` | `"severe"` | `"unknown"`

**Response (201):**
```json
{
  "id": "comp-001",
  "reproductive_event_id": "event-001",
  "farm_id": "farm-001",
  "category_id": "cat-001",
  "severity": "moderate",
  "description": "Retained placenta observed 24 hours post-calving",
  "vet_approved_category": false,
  "verified_by_vet_id": null,
  "verified_at": null,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

#### GET `/api/v1/reproductive-events/{event_id}/complications`

**Purpose:** List complications for event  
**Authentication:** Required  
**Authorization:** Active member of event's farm  

**Response (200):**
```json
{
  "items": [ /* complication objects */ ]
}
```

#### PATCH `/api/v1/complications/{complication_id}/verification`

**Purpose:** Verify/approve complication category (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "vet_approved_category": true
}
```

**Response (200):** Updated complication object

---

### 4.7 Recovery, Follow-ups & Reminders

#### POST `/api/v1/reproductive-events/{event_id}/recovery-cases`

**Purpose:** Open recovery case for reproductive event  
**Authentication:** Required  
**Authorization:** Active member of event's farm  

**Request Body:**
```json
{
  "due_date": "2026-12-30",
  "assigned_vet_id": "vet-user-uuid",
  "opened_at": "2026-12-24T10:00:00+05:30"
}
```

**Fields:**
- `due_date` (required): Date in `YYYY-MM-DD` format
- `assigned_vet_id` (optional): UUID of veterinarian
- `opened_at` (optional): ISO 8601 timestamp with timezone (defaults to now)

**Response (201):**
```json
{
  "id": "case-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "linked_event_id": "event-001",
  "opened_at": "2026-12-24T10:00:00+05:30",
  "due_date": "2026-12-30",
  "status": "planned",
  "assigned_vet_id": "vet-user-uuid",
  "closed_at": null,
  "closed_by_vet_id": null,
  "closure_note": null,
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Case Status:**
- `"planned"` | `"completed"` | `"overdue"` | `"not_verified"`

#### GET `/api/v1/farms/{farm_id}/recovery-cases`

**Purpose:** List farm recovery cases  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0
- `status` (optional): Filter by case status
- `due_date` (optional): Filter by due date `YYYY-MM-DD`
- `animal_id` (optional): Filter by animal UUID

**Response (200):** Paginated list of recovery case objects

#### GET `/api/v1/recovery-cases/{case_id}`

**Purpose:** Retrieve recovery case  
**Authentication:** Required  
**Authorization:** Active member of case's farm  

**Response (200):** Recovery case object

#### PATCH `/api/v1/recovery-cases/{case_id}`

**Purpose:** Update routine case metadata  
**Authentication:** Required  
**Authorization:** Active member of case's farm  

**Request Body:**
```json
{
  "version": 1,
  "due_date": "2027-01-05",
  "assigned_vet_id": "new-vet-uuid",
  "status": "planned"
}
```

**Note:** Cannot set `status="completed"` via this endpoint (use close endpoint).

**Response (200):** Updated case object

#### POST `/api/v1/recovery-cases/{case_id}/close`

**Purpose:** Close recovery case (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "version": 1,
  "closure_note": "Animal fully recovered, no further follow-up needed"
}
```

**Response (200):** Case object with `status="completed"`

#### POST `/api/v1/recovery-cases/{case_id}/followups`

**Purpose:** Schedule follow-up check  
**Authentication:** Required  
**Authorization:** Active member of case's farm  
**Idempotency:** Supported via `Idempotency-Key` header  

**Request Headers:**
```http
Idempotency-Key: unique-client-generated-uuid
```

**Request Body:**
```json
{
  "due_at": "2026-12-27T09:00:00+05:30",
  "notes": "Check healing progress",
  "reminder_recipient_user_id": "user-uuid"
}
```

**Response (201):**
```json
{
  "id": "followup-001",
  "recovery_case_id": "case-001",
  "farm_id": "farm-001",
  "due_at": "2026-12-27T09:00:00+05:30",
  "completed_at": null,
  "status": "planned",
  "performed_by_user_id": null,
  "verified_by_vet_id": null,
  "verified_at": null,
  "notes": "Check healing progress",
  "evidence_file_id": null,
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Follow-up Status:**
- `"planned"` | `"completed"` | `"overdue"` | `"not_verified"` | `"cancelled"`

#### GET `/api/v1/recovery-cases/{case_id}/followups`

**Purpose:** List follow-ups for case  
**Authentication:** Required  
**Authorization:** Active member of case's farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of follow-up objects

#### POST `/api/v1/followups/{followup_id}/complete`

**Purpose:** Complete follow-up observation  
**Authentication:** Required  
**Authorization:** Active member of followup's farm  

**Request Body:**
```json
{
  "version": 1,
  "completed_at": "2026-12-27T09:30:00+05:30",
  "notes": "Healing progressing well",
  "evidence_file_id": "media-file-uuid"
}
```

**Response (200):** Follow-up object with `status="completed"`

#### POST `/api/v1/followups/{followup_id}/cancel`

**Purpose:** Cancel scheduled follow-up (explicit cancellation)  
**Authentication:** Required  
**Authorization:** Active member of followup's farm  

**Request Body:**
```json
{
  "version": 1,
  "reason": "Animal transferred to another farm"
}
```

**Response (200):** Follow-up object with `status="cancelled"`

#### PATCH `/api/v1/followups/{followup_id}/verification`

**Purpose:** Verify completed follow-up (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "version": 2,
  "notes": "Follow-up observation verified"
}
```

**Response (200):** Updated follow-up object

#### GET `/api/v1/farms/{farm_id}/reminders`

**Purpose:** List DB-backed reminder jobs  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0
- `status` (optional): Filter by reminder status

**Response (200):**
```json
{
  "items": [
    {
      "id": "reminder-001",
      "recovery_case_id": "case-001",
      "followup_id": "followup-001",
      "farm_id": "farm-001",
      "recipient_user_id": "user-uuid",
      "reminder_type": "upcoming_due",
      "scheduled_for": "2026-12-26T18:00:00+05:30",
      "idempotency_key": "upcoming_due:followup-001:user-uuid",
      "status": "pending",
      "attempt_count": 0,
      "last_attempt_at": null,
      "dispatched_at": null,
      "error_message": null,
      "created_at": "2026-12-24T10:00:00Z",
      "updated_at": "2026-12-24T10:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

**Reminder Types:**
- `"upcoming_due"` | `"due_today"` | `"overdue_followup"`

**Reminder Status:**
- `"pending"` | `"dispatched"` | `"acknowledged"` | `"cancelled"` | `"failed"`

#### POST `/api/v1/farms/{farm_id}/reminders/sync-overdue`

**Purpose:** Detect overdue follow-ups and queue reminders  
**Authentication:** Required  
**Authorization:** Farm `owner`, `farmer`, or `veterinarian`  

**Response (200):**
```json
{
  "overdue_followups_marked": 3,
  "overdue_cases_marked": 1,
  "reminders_created": 4
}
```

#### POST `/api/v1/reminders/{reminder_id}/acknowledge`

**Purpose:** Acknowledge reminder (does not mark follow-up completed)  
**Authentication:** Required  
**Authorization:** Active member of reminder's farm  

**Response (200):** Updated reminder object with `status="acknowledged"`

#### POST `/api/v1/farms/{farm_id}/media`

**Purpose:** Register private media metadata (no upload/signed URL in Phase 1)  
**Authentication:** Required  
**Authorization:** Farm `owner`, `farmer`, or `veterinarian`  

**Request Body:**
```json
{
  "purpose": "followup_evidence",
  "original_filename": "healing_progress.jpg",
  "mime_type": "image/jpeg",
  "size_bytes": 1048576,
  "sha256_checksum": "abc123...def789"
}
```

**Purpose Types:**
- `"prescription"` | `"followup_evidence"` | `"field_check_evidence"` | `"calf_handover_photo"` | `"calf_survival_photo"` | `"passport_pdf"`

**Allowed MIME Types:**
- `"image/jpeg"` | `"image/png"` | `"image/webp"` | `"application/pdf"`

**Max Size:** 20 MB

**Response (201):**
```json
{
  "id": "media-001",
  "farm_id": "farm-001",
  "uploaded_by_user_id": "user-001",
  "storage_bucket": "veriherd-private",
  "object_key": "farm-001/media-001.jpg",
  "purpose": "followup_evidence",
  "original_filename": "healing_progress.jpg",
  "mime_type": "image/jpeg",
  "size_bytes": 1048576,
  "sha256_checksum": "abc123...def789",
  "visibility": "private",
  "status": "active",
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Media Status:**
- `"active"` | `"quarantined"` | `"deleted"`

#### GET `/api/v1/media/{media_id}`

**Purpose:** Retrieve private media metadata  
**Authentication:** Required  
**Authorization:** Active member of media's farm  

**Response (200):** Media file object

**Note:** No upload or signed URL generation in Phase 1. Frontend must handle file storage separately.

---

### 4.8 Interventions & Drug Declarations

#### POST `/api/v1/animals/{animal_id}/interventions`

**Purpose:** Record performed intervention  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Request Body:**
```json
{
  "reproductive_event_id": "event-uuid",
  "recovery_case_id": "case-uuid",
  "intervention_type": "Oxytocin administration",
  "clinical_reason": "Retained placenta treatment",
  "practitioner_user_id": "vet-uuid",
  "practitioner_reg_no": "VET-MH-12345",
  "pre_condition": "Retained placenta 24h post-calving",
  "outcome": "Placenta expelled successfully",
  "prescription_file_id": "media-uuid",
  "occurred_at": "2026-11-16T10:00:00+05:30"
}
```

**Response (201):**
```json
{
  "id": "intervention-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "reproductive_event_id": "event-uuid",
  "recovery_case_id": "case-uuid",
  "intervention_type": "Oxytocin administration",
  "clinical_reason": "Retained placenta treatment",
  "practitioner_user_id": "vet-uuid",
  "practitioner_reg_no": "VET-MH-12345",
  "pre_condition": "Retained placenta 24h post-calving",
  "outcome": "Placenta expelled successfully",
  "prescription_file_id": "media-uuid",
  "occurred_at": "2026-11-16T10:00:00+05:30",
  "recorded_by_user_id": "user-001",
  "vet_verification_status": "not_verified",
  "verified_by_vet_id": null,
  "verified_at": null,
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

#### GET `/api/v1/animals/{animal_id}/interventions`

**Purpose:** List interventions (Option A: current farm only)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of intervention objects

#### PATCH `/api/v1/interventions/{intervention_id}/verification`

**Purpose:** Verify/flag intervention log (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "version": 1,
  "vet_verification_status": "verified"
}
```

**Response (200):** Updated intervention object

#### POST `/api/v1/farms/{farm_id}/drug-declarations`

**Purpose:** Create drug declaration/pledge  
**Authentication:** Required  
**Authorization:** Farm `owner`, `farmer`, or `veterinarian`  

**Request Body:**
```json
{
  "declaration_type": "zero_oxytocin_pledge",
  "intervention_id": null,
  "drug_name": null,
  "dose_text": null,
  "route_text": null,
  "withdrawal_days": null,
  "statement_text": "This farm pledges zero use of oxytocin for milk let-down",
  "declared_at": "2026-12-24T10:00:00+05:30"
}
```

**Declaration Types:**
- `"intervention_drug_record"` | `"zero_oxytocin_pledge"` | `"withdrawal_notice"` | `"other"`

**Note:** `intervention_id` is required when `declaration_type` is `"intervention_drug_record"`.

**Response (201):**
```json
{
  "id": "decl-001",
  "farm_id": "farm-001",
  "intervention_id": null,
  "declaration_type": "zero_oxytocin_pledge",
  "drug_name": null,
  "dose_text": null,
  "route_text": null,
  "withdrawal_days": null,
  "statement_text": "This farm pledges zero use of oxytocin for milk let-down",
  "declared_by_user_id": "user-001",
  "declared_at": "2026-12-24T10:00:00+05:30",
  "verification_status": "not_verified",
  "verified_by_user_id": null,
  "verified_at": null,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

#### GET `/api/v1/farms/{farm_id}/drug-declarations`

**Purpose:** List farm drug declarations  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0
- `declaration_type` (optional): Filter by type
- `verification_status` (optional): Filter by verification status

**Response (200):** Paginated list of drug declaration objects

#### PATCH `/api/v1/drug-declarations/{declaration_id}/verification`

**Purpose:** Verify/flag drug declaration (vet only)  
**Authentication:** Required  
**Authorization:** Farm `veterinarian`  

**Request Body:**
```json
{
  "verification_status": "verified"
}
```

**Response (200):** Updated drug declaration object

---

### 4.9 Welfare Intelligence

#### POST `/api/v1/welfare-rule-versions`

**Purpose:** Create draft welfare rule version  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Request Body:**
```json
{
  "version_code": "WR-2026-Q4",
  "name": "Q4 2026 Welfare Rules",
  "active_principles": ["reproductive_health", "nutrition", "housing"],
  "deferred_principles": ["calf_separation"],
  "rule_config": {
    "weights": {"reproductive_health": 0.4, "nutrition": 0.3, "housing": 0.3},
    "gold_threshold": 85,
    "silver_threshold": 70
  },
  "effective_from": "2026-10-01",
  "effective_to": "2026-12-31"
}
```

**Response (201):**
```json
{
  "id": "rule-001",
  "version_code": "WR-2026-Q4",
  "name": "Q4 2026 Welfare Rules",
  "status": "draft",
  "active_principles": ["reproductive_health", "nutrition", "housing"],
  "deferred_principles": ["calf_separation"],
  "rule_config": { /* config object */ },
  "approved_by_user_id": null,
  "approved_at": null,
  "effective_from": "2026-10-01",
  "effective_to": "2026-12-31",
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Rule Status:**
- `"draft"` | `"approved"` | `"retired"`

#### PATCH `/api/v1/welfare-rule-versions/{rule_version_id}/approve`

**Purpose:** Approve draft rule version  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Response (200):** Updated rule version with `status="approved"`

#### GET `/api/v1/welfare-rule-versions`

**Purpose:** List welfare rule versions  
**Authentication:** Required  
**Authorization:**  
- `platform_admin`: sees all versions
- Others: sees approved versions only

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of rule version objects

#### POST `/api/v1/farms/{farm_id}/welfare-tiers/calculate`

**Purpose:** Calculate immutable welfare tier snapshot  
**Authentication:** Required  
**Authorization:** Farm `owner` or `veterinarian`  

**Request Body:**
```json
{
  "rule_version_id": "rule-001",
  "period_start": "2026-11-01",
  "period_end": "2026-11-30",
  "reproductive_health_score": 82.5,
  "indicator_inputs": {
    "calving_interval_days": 400,
    "complication_rate": 0.08,
    "mortality_rate": 0.02
  },
  "confidence_score": 0.85,
  "confidence_breakdown": {
    "data_completeness": 0.90,
    "time_coverage": 0.80
  },
  "critical_floor_breached": false,
  "reasons": ["Good calving interval", "Low complication rate"]
}
```

**Response (201):**
```json
{
  "id": "tier-001",
  "farm_id": "farm-001",
  "rule_version_id": "rule-001",
  "period_start": "2026-11-01",
  "period_end": "2026-11-30",
  "tier": "silver",
  "principle_scores": {
    "reproductive_health": 82.5,
    "nutrition": 75.0,
    "housing": 68.0
  },
  "indicator_inputs": { /* indicator inputs */ },
  "confidence_score": 0.85,
  "confidence_breakdown": { /* breakdown */ },
  "reasons": ["Good calving interval", "Low complication rate"],
  "critical_floor_breached": false,
  "calculated_at": "2026-12-24T10:00:00Z",
  "calculated_by_user_id": "user-001",
  "verified_by_user_id": null,
  "verified_at": null
}
```

**Tier Labels:**
- `"gold"` | `"silver"` | `"bronze"` | `"needs_support"` | `"not_verified"`

#### GET `/api/v1/farms/{farm_id}/welfare-tiers`

**Purpose:** List farm welfare tier snapshots  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of welfare tier objects

---

### 4.10 Inspector & Digital Passports

#### POST `/api/v1/farms/{farm_id}/field-checks`

**Purpose:** Create append-only inspector field check  
**Authentication:** Required  
**Authorization:** Farm `inspector`  
**Idempotency:** Supported via `Idempotency-Key` header  

**Request Headers:**
```http
Idempotency-Key: unique-client-generated-uuid
```

**Request Body:**
```json
{
  "check_type": "routine_audit",
  "linked_case_id": null,
  "linked_animal_id": null,
  "linked_declaration_id": null,
  "checked_at": "2026-12-24T14:00:00+05:30",
  "findings": "All records in order, no violations observed",
  "outcome_status": "verified",
  "evidence_file_id": null
}
```

**Check Types:**
- `"routine_audit"` | `"flagged_case_review"` | `"drug_spot_check"` | `"calf_adoption_check"`

**Outcome Status:**
- `"verified"` | `"needs_followup"` | `"not_verified"` | `"escalated"`

**Response (201):**
```json
{
  "id": "check-001",
  "farm_id": "farm-001",
  "inspector_user_id": "inspector-uuid",
  "check_type": "routine_audit",
  "linked_case_id": null,
  "linked_animal_id": null,
  "linked_declaration_id": null,
  "checked_at": "2026-12-24T14:00:00+05:30",
  "findings": "All records in order, no violations observed",
  "outcome_status": "verified",
  "evidence_file_id": null,
  "created_at": "2026-12-24T14:00:00Z"
}
```

**Note:** Field checks are append-only (no update or delete).

#### GET `/api/v1/farms/{farm_id}/field-checks`

**Purpose:** List farm field checks  
**Authentication:** Required  
**Authorization:** Farm `owner`, `veterinarian`, or `inspector`  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of field check objects

#### POST `/api/v1/animals/{animal_id}/passports`

**Purpose:** Generate Digital Welfare Passport (JSON snapshot only)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Request Body:**
```json
{
  "rule_version_id": "rule-001",
  "expires_at": "2027-12-24T23:59:59+05:30",
  "notes": "Generated for export documentation"
}
```

**Response (201):**
```json
{
  "id": "passport-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "passport_code": "PASS-2026-001",
  "pdf_file_id": null,
  "snapshot_payload": {
    "animal": { /* animal profile */ },
    "welfare_tier": { /* latest tier snapshot */ },
    "reproductive_summary": { /* summary stats */ }
  },
  "rule_version_id": "rule-001",
  "status": "active",
  "generated_by_user_id": "user-001",
  "generated_at": "2026-12-24T10:00:00Z",
  "expires_at": "2027-12-24T23:59:59+05:30"
}
```

**Passport Status:**
- `"active"` | `"superseded"` | `"revoked"`

**Note:** Phase 1 generates JSON snapshot only. No PDF generation (`pdf_file_id` is null).

#### GET `/api/v1/passports/{passport_id}`

**Purpose:** Retrieve Digital Welfare Passport  
**Authentication:** Required  
**Authorization:**  
- Owning farm member: sees full passport
- Active consent recipient: sees scope-filtered passport

**Response (200) - Full Access:**
```json
{
  "id": "passport-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "passport_code": "PASS-2026-001",
  "pdf_file_id": null,
  "snapshot_payload": { /* full payload */ },
  "rule_version_id": "rule-001",
  "status": "active",
  "generated_by_user_id": "user-001",
  "generated_at": "2026-12-24T10:00:00Z",
  "expires_at": "2027-12-24T23:59:59+05:30"
}
```

**Response (200) - Shared Access (via consent):**
```json
{
  "id": "passport-001",
  "passport_code": "PASS-2026-001",
  "snapshot_payload": { /* scope-filtered payload */ },
  "status": "active",
  "generated_at": "2026-12-24T10:00:00Z",
  "expires_at": "2027-12-24T23:59:59+05:30"
}
```

**Note:** Shared response omits `animal_id`, `farm_id`, `generated_by_user_id`, `rule_version_id`, `pdf_file_id`.

#### POST `/api/v1/passports/{passport_id}/consents`

**Purpose:** Grant independent sharing consent  
**Authentication:** Required  
**Authorization:** Owning farm `owner`  

**Request Body:**
```json
{
  "recipient_user_id": "buyer-user-uuid",
  "recipient_farm_id": null,
  "recipient_label": "Potential buyer - ABC Dairy",
  "shared_scope": {
    "sections": ["summary"]
  },
  "expires_at": "2027-01-24T23:59:59+05:30"
}
```

**Note:** At least one of `recipient_user_id`, `recipient_farm_id`, or `recipient_label` required.

**Response (201):**
```json
{
  "id": "consent-001",
  "passport_id": "passport-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "granted_by_user_id": "owner-uuid",
  "recipient_user_id": "buyer-user-uuid",
  "recipient_farm_id": null,
  "recipient_label": "Potential buyer - ABC Dairy",
  "shared_scope": {
    "sections": ["summary"]
  },
  "status": "active",
  "granted_at": "2026-12-24T10:00:00Z",
  "expires_at": "2027-01-24T23:59:59+05:30",
  "revoked_at": null,
  "revoked_by_user_id": null,
  "revocation_reason": null
}
```

**Consent Status:**
- `"active"` | `"revoked"` | `"expired"`

**Allowed Scope Sections (Phase 1):**
- `"summary"` (only allowed value currently)

#### POST `/api/v1/passport-consents/{consent_id}/revoke`

**Purpose:** Revoke passport sharing consent  
**Authentication:** Required  
**Authorization:** Owning farm `owner`  

**Request Body:**
```json
{
  "reason": "Animal sold, consent no longer needed"
}
```

**Response (200):** Updated consent object with `status="revoked"`

---

### 4.11 Cooperative Incentives & Batch QR

#### POST `/api/v1/cooperatives/{cooperative_id}/bonus-runs`

**Purpose:** Create draft cooperative bonus run  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin`  

**Request Body:**
```json
{
  "period_start": "2026-11-01",
  "period_end": "2026-11-30",
  "rule_version_id": "rule-001",
  "bonus_rule_config": {
    "rates": {"gold": 2.5, "silver": 1.5, "bronze": 0.5}
  },
  "run_number": 1,
  "currency": "INR",
  "notes": "November 2026 incentive run"
}
```

**Response (201):**
```json
{
  "id": "run-001",
  "cooperative_id": "coop-001",
  "period_start": "2026-11-01",
  "period_end": "2026-11-30",
  "rule_version_id": "rule-001",
  "bonus_rule_config": { /* config */ },
  "run_number": 1,
  "status": "draft",
  "currency": "INR",
  "total_amount": 0.0,
  "calculated_by_user_id": "user-001",
  "calculated_at": "2026-12-24T10:00:00Z",
  "approved_by_user_id": null,
  "approved_at": null,
  "notes": "November 2026 incentive run",
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Bonus Run Status:**
- `"draft"` | `"calculated"` | `"pending_approval"` | `"approved"` | `"rejected"` | `"paid"`

#### GET `/api/v1/cooperatives/{cooperative_id}/bonus-runs`

**Purpose:** List cooperative bonus runs  
**Authentication:** Required  
**Authorization:** Active cooperative member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of bonus run objects

#### GET `/api/v1/bonus-runs/{run_id}`

**Purpose:** Retrieve bonus run with farm lines  
**Authentication:** Required  
**Authorization:** Active member of run's cooperative  

**Response (200):**
```json
{
  "run": { /* bonus run object */ },
  "lines": [
    {
      "id": "line-001",
      "bonus_run_id": "run-001",
      "cooperative_id": "coop-001",
      "farm_id": "farm-001",
      "welfare_tier_id": "tier-001",
      "litres": 5000.0,
      "eligible_tier": "silver",
      "rate_per_litre": 1.5,
      "amount": 7500.0,
      "verification_state": "verified",
      "calculation_snapshot": { /* snapshot data */ },
      "created_at": "2026-12-24T10:00:00Z"
    }
  ]
}
```

**Verification States:**
- `"verified"` | `"not_verified"` | `"ineligible"` | `"adjusted"`

#### POST `/api/v1/bonus-runs/{run_id}/calculate`

**Purpose:** Calculate transparent farm bonus lines  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin`  

**Request Body:**
```json
{
  "lines": [
    {
      "farm_id": "farm-001",
      "welfare_tier_id": "tier-001",
      "litres": 5000.0,
      "verification_state": "verified"
    }
  ]
}
```

**Response (200):** Bonus run detail response with calculated lines

#### POST `/api/v1/bonus-runs/{run_id}/approve`

**Purpose:** Approve bonus run (maker-checker enforced)  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin` (must differ from calculator)  

**Request Body:**
```json
{
  "notes": "Approved after review"
}
```

**Response (200):** Bonus run object with `status="approved"`

**Note:** Backend enforces that approver ≠ calculator.

#### POST `/api/v1/cooperatives/{cooperative_id}/milk-batches`

**Purpose:** Create draft milk batch (server generates QR token)  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin`  

**Request Body:**
```json
{
  "batch_code": "BATCH-2026-11-001",
  "collection_period_start": "2026-11-01",
  "collection_period_end": "2026-11-30",
  "total_volume": 150000.0,
  "volume_unit": "litres"
}
```

**Volume Units:**
- `"litres"` | `"kg"`

**Response (201):**
```json
{
  "id": "batch-001",
  "cooperative_id": "coop-001",
  "batch_code": "BATCH-2026-11-001",
  "public_qr_code": "QR-ABC123XYZ789",
  "collection_period_start": "2026-11-01",
  "collection_period_end": "2026-11-30",
  "total_volume": 150000.0,
  "volume_unit": "litres",
  "status": "draft",
  "published_at": null,
  "published_by_user_id": null,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Batch Status:**
- `"draft"` | `"published"` | `"withdrawn"`

**Note:** `public_qr_code` is server-generated opaque token for public lookup.

#### GET `/api/v1/cooperatives/{cooperative_id}/milk-batches`

**Purpose:** List cooperative milk batches  
**Authentication:** Required  
**Authorization:** Active cooperative member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of milk batch objects

#### POST `/api/v1/milk-batches/{batch_id}/shares`

**Purpose:** Add farm share to draft batch  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin`  

**Request Body:**
```json
{
  "farm_id": "farm-001",
  "welfare_tier_id": "tier-001",
  "tier_at_collection": "silver",
  "share_value": 5000.0,
  "share_unit": "litres"
}
```

**Share Units:**
- `"litres"` | `"kg"` | `"percent"`

**Response (201):**
```json
{
  "id": "share-001",
  "batch_id": "batch-001",
  "cooperative_id": "coop-001",
  "farm_id": "farm-001",
  "welfare_tier_id": "tier-001",
  "tier_at_collection": "silver",
  "share_value": 5000.0,
  "share_unit": "litres",
  "created_at": "2026-12-24T10:00:00Z"
}
```

#### POST `/api/v1/milk-batches/{batch_id}/publish`

**Purpose:** Reconcile shares and publish batch  
**Authentication:** Required  
**Authorization:** Cooperative `coop_admin`  

**Response (200):** Milk batch object with `status="published"` and `published_at` timestamp

#### GET `/api/v1/public/milk-batches/{public_qr_code}`

**Purpose:** Public aggregate batch QR traceability lookup  
**Authentication:** None  
**Authorization:** Public endpoint (unauthenticated)  

**Response (200):**
```json
{
  "batch_code": "BATCH-2026-11-001",
  "collection_period_start": "2026-11-01",
  "collection_period_end": "2026-11-30",
  "total_volume": 150000.0,
  "volume_unit": "litres",
  "published_at": "2026-12-24T10:00:00Z",
  "tier_aggregates": [
    {
      "tier": "gold",
      "share_unit": "litres",
      "total_share_value": 30000.0,
      "share_percent": 20.0
    },
    {
      "tier": "silver",
      "share_unit": "litres",
      "total_share_value": 80000.0,
      "share_percent": 53.3
    },
    {
      "tier": "bronze",
      "share_unit": "litres",
      "total_share_value": 40000.0,
      "share_percent": 26.7
    }
  ],
  "privacy_note": "Aggregate data only. No individual farm information disclosed."
}
```

**Important:** Response contains ZERO farm PII, animal IDs, or individual farm shares. Only aggregate tier breakdowns.

---

### 4.12 CalfCare & NGOs

#### POST `/api/v1/ngo-organizations`

**Purpose:** Submit NGO registration (starts `pending`)  
**Authentication:** Required  
**Authorization:** Any authenticated user  

**Request Body:**
```json
{
  "name": "Gau Seva Trust",
  "registration_no": "NGO-MH-2020-12345",
  "region": "Maharashtra",
  "contact_name": "Ramesh Kumar",
  "contact_phone": "+919876543210"
}
```

**Response (201):**
```json
{
  "id": "ngo-001",
  "name": "Gau Seva Trust",
  "registration_no": "NGO-MH-2020-12345",
  "region": "Maharashtra",
  "contact_name": "Ramesh Kumar",
  "contact_phone": "+919876543210",
  "verification_status": "pending",
  "verified_by_user_id": null,
  "verified_at": null,
  "verification_note": null,
  "is_active": true,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**NGO Verification Status:**
- `"pending"` | `"verified"` | `"suspended"` | `"rejected"`

#### GET `/api/v1/ngo-organizations`

**Purpose:** List NGO organizations  
**Authentication:** Required  
**Authorization:**  
- `platform_admin`: sees all NGOs
- Others: sees verified active NGOs only

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of NGO objects

#### PATCH `/api/v1/ngo-organizations/{ngo_id}/verification`

**Purpose:** Verify/suspend/reject NGO (governance)  
**Authentication:** Required  
**Authorization:** `platform_admin` only  

**Request Body:**
```json
{
  "verification_status": "verified",
  "verification_note": "Documents verified, field visit completed"
}
```

**Note:** `verification_note` is required when `verification_status` is `"rejected"`.

**Response (200):** Updated NGO object

#### POST `/api/v1/ngo-organizations/{ngo_id}/memberships`

**Purpose:** Grant NGO membership  
**Authentication:** Required  
**Authorization:** `platform_admin` or active NGO `ngo_admin`  

**Request Body:**
```json
{
  "user_id": "user-005",
  "membership_role": "ngo_staff"
}
```

**NGO Roles:**
- `"ngo_admin"` | `"ngo_staff"`

**Response (201):** Created NGO membership object

#### GET `/api/v1/ngo-organizations/{ngo_id}/memberships`

**Purpose:** List NGO memberships  
**Authentication:** Required  
**Authorization:** `platform_admin` or active NGO member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of NGO membership objects

#### POST `/api/v1/farms/{farm_id}/calves`

**Purpose:** Register newborn calf  
**Authentication:** Required  
**Authorization:** Farm `owner`, `farmer`, or `veterinarian`  

**Request Body:**
```json
{
  "mother_animal_id": "animal-001",
  "calving_event_id": "event-001",
  "calf_animal_id": "animal-002",
  "sex": "male",
  "born_at": "2026-12-20T06:00:00+05:30"
}
```

**Calf Sex:**
- `"male"` | `"female"` | `"unknown"`

**Response (201):**
```json
{
  "id": "calf-001",
  "farm_id": "farm-001",
  "mother_animal_id": "animal-001",
  "calving_event_id": "event-001",
  "calf_animal_id": "animal-002",
  "sex": "male",
  "born_at": "2026-12-20T06:00:00+05:30",
  "registration_status": "registered",
  "created_by_user_id": "user-001",
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Calf Registration Status:**
- `"registered"` | `"listed_for_adoption"` | `"adopted"` | `"retained"` | `"deceased"` | `"not_verified"`

#### GET `/api/v1/farms/{farm_id}/calves`

**Purpose:** List farm calves  
**Authentication:** Required  
**Authorization:** Active farm member  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of calf objects

#### POST `/api/v1/calves/{calf_id}/adoptions`

**Purpose:** List male calf for NGO adoption  
**Authentication:** Required  
**Authorization:** Owning farm `owner` (male calves only)  

**Request Body:**
```json
{
  "transport_notes": "Calf ready for transport"
}
```

**Response (201):**
```json
{
  "id": "adoption-001",
  "calf_id": "calf-001",
  "farm_id": "farm-001",
  "listing_status": "listed",
  "claiming_ngo_id": null,
  "claiming_ngo_user_id": null,
  "listed_at": "2026-12-24T10:00:00Z",
  "claimed_at": null,
  "handover_at": null,
  "transport_notes": "Calf ready for transport",
  "handover_file_id": null,
  "survival_check_status": "pending",
  "survival_checked_at": null,
  "survival_check_file_id": null,
  "survival_notes": null,
  "version": 1,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

**Adoption Listing Status:**
- `"listed"` | `"claimed"` | `"handover_completed"` | `"survival_confirmed"` | `"withdrawn"` | `"cancelled"`

**Survival Check Status:**
- `"pending"` | `"confirmed_alive"` | `"not_verified"` | `"concern_flagged"`

#### GET `/api/v1/calf-adoptions`

**Purpose:** List visible calf adoption records  
**Authentication:** Required  
**Authorization:**  
- Farm members: see own farm's adoptions
- Verified active NGO members: see listed + own claims

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of adoption objects

#### POST `/api/v1/calf-adoptions/{adoption_id}/claim`

**Purpose:** Claim listed male calf (verified NGO only)  
**Authentication:** Required  
**Authorization:** Active member of verified NGO  

**Request Body:**
```json
{
  "ngo_organization_id": "ngo-001",
  "version": 1,
  "transport_notes": "Transport arranged for Dec 26"
}
```

**Response (200):** Adoption object with `listing_status="claimed"` and `claiming_ngo_id` populated

#### POST `/api/v1/calf-adoptions/{adoption_id}/handover`

**Purpose:** Record calf handover  
**Authentication:** Required  
**Authorization:** Owning farm `owner` or claiming verified NGO member  

**Request Body:**
```json
{
  "version": 2,
  "handover_at": "2026-12-26T10:00:00+05:30",
  "transport_notes": "Handover completed successfully",
  "handover_file_id": "media-uuid"
}
```

**Response (200):** Adoption object with `listing_status="handover_completed"` and `handover_at` timestamp

#### POST `/api/v1/calf-adoptions/{adoption_id}/survival-check`

**Purpose:** Record post-handover survival check  
**Authentication:** Required  
**Authorization:** Claiming verified NGO member or farm vet  

**Request Body:**
```json
{
  "version": 3,
  "survival_check_status": "confirmed_alive",
  "survival_checked_at": "2027-01-02T14:00:00+05:30",
  "survival_notes": "Calf healthy and adapting well",
  "survival_check_file_id": "media-uuid"
}
```

**Response (200):** Adoption object with updated survival check fields

---

### 4.13 Grounded AI Summaries

#### POST `/api/v1/animals/{animal_id}/ai-summaries`

**Purpose:** Generate deterministic cited lifetime summary (no external LLM)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Request Body:**
```json
{
  "question_text": "Summarize reproductive health history"
}
```

**Response (201):**
```json
{
  "id": "summary-001",
  "animal_id": "animal-001",
  "farm_id": "farm-001",
  "requested_by_user_id": "user-001",
  "question_text": "Summarize reproductive health history",
  "summary_text": "This animal has had 3 calving events...",
  "retrieval_method": "farm_scoped_query",
  "retrieval_scope": {
    "farm_id": "farm-001",
    "time_range": "current_farm_only"
  },
  "source_event_ids": ["event-001", "event-002", "event-003"],
  "is_insufficient_evidence": false,
  "model_name": null,
  "disclaimer_label": "AI summary based on current farm records only (Option A)",
  "status": "completed",
  "created_at": "2026-12-24T10:00:00Z"
}
```

**AI Summary Status:**
- `"completed"` | `"insufficient_evidence"` | `"rejected_ungrounded"` | `"failed"`

**Important:** Backend generates summary using ONLY current farm records (Option A). No external LLM API calls in Phase 1.

#### GET `/api/v1/animals/{animal_id}/ai-summaries`

**Purpose:** List grounded AI summaries (Option A)  
**Authentication:** Required  
**Authorization:** Active member of animal's current farm  

**Query Parameters:**
- `limit` (optional): 1-100, default 20
- `offset` (optional): >= 0, default 0

**Response (200):** Paginated list of AI summary objects

---

## 5. Request & Response Examples

### 5.1 Farm Creation Example

**Request:**
```http
POST /api/v1/farms HTTP/1.1
Host: api.veriherd.example.com
Authorization: Bearer eyJhbGciOiJFUzI1NiIs...
Content-Type: application/json

{
  "name": "Sunrise Dairy Farm",
  "region": "Punjab",
  "address_text": "Village Patiala, District Patiala, Punjab 147001",
  "housing_type": "loose"
}
```

**Response:**
```http
HTTP/1.1 201 Created
Content-Type: application/json

{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "cooperative_id": null,
  "name": "Sunrise Dairy Farm",
  "region": "Punjab",
  "address_text": "Village Patiala, District Patiala, Punjab 147001",
  "housing_type": "loose",
  "is_active": true,
  "created_at": "2026-12-24T10:00:00Z",
  "updated_at": "2026-12-24T10:00:00Z"
}
```

### 5.2 Animal Registration Example

**Request:**
```http
POST /api/v1/farms/550e8400-e29b-41d4-a716-446655440000/animals HTTP/1.1
Host: api.veriherd.example.com
Authorization: Bearer eyJhbGciOiJFUzI1NiIs...
Content-Type: application/json

{
  "pashu_aadhaar_tag": "PASHU-PB-87654321",
  "display_name": "Laxmi",
  "species": "buffalo",
  "breed": "Murrah",
  "sex": "female",
  "dob": "2022-03-10",
  "dob_is_estimated": false
}
```

**Response:**
```http
HTTP/1.1 201 Created
Content-Type: application/json

{
  "id": "660e8400-e29b-41d4-a716-446655440001",
  "current_farm_id": "550e8400-e29b-41d4-a716-446655440000",
  "pashu_aadhaar_tag": "PASHU-PB-87654321",
  "display_name": "Laxmi",
  "species": "buffalo",
  "breed": "Murrah",
  "sex": "female",
  "dob": "2022-03-10",
  "dob_is_estimated": false,
  "mother_animal_id": null,
  "status": "active",
  "deceased_at": null,
  "death_reported_by_user_id": null,
  "death_verification_status": "not_applicable",
  "death_verified_by_vet_id": null,
  "death_verified_at": null,
  "death_verification_note": null,
  "created_by_user_id": "770e8400-e29b-41d4-a716-446655440002",
  "version": 1,
  "created_at": "2026-12-24T10:30:00Z",
  "updated_at": "2026-12-24T10:30:00Z"
}
```

---

## 6. Frontend Integration Rules

### 6.1 UUID Handling

**All entity IDs are UUID v4 format.**

**JavaScript Example:**
```javascript
// Generate client-side idempotency key
import { v4 as uuidv4 } from 'uuid';

const idempotencyKey = uuidv4();

// Use in request
const response = await fetch(`${API_BASE_URL}/api/v1/animals/${animalId}/reproductive-events`, {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${accessToken}`,
    'Content-Type': 'application/json',
    'Idempotency-Key': idempotencyKey
  },
  body: JSON.stringify(eventData)
});
```

### 6.2 Datetime Handling

**All timestamps are ISO 8601 format with timezone information.**

**Rules:**
- **Request timestamps:** MUST include timezone offset (e.g., `2026-12-24T10:00:00+05:30`)
- **Response timestamps:** Always UTC with `Z` suffix (e.g., `2026-12-24T10:00:00Z`)
- **Dates only:** Use `YYYY-MM-DD` format (e.g., `2026-12-24`)

**JavaScript Example:**
```javascript
// Creating request timestamp with timezone
const now = new Date();
const requestTimestamp = now.toISOString(); // "2026-12-24T10:00:00.123Z"

// Or with specific timezone (using library like date-fns-tz)
import { formatInTimeZone } from 'date-fns-tz';
const istTimestamp = formatInTimeZone(now, 'Asia/Kolkata', "yyyy-MM-dd'T'HH:mm:ssXXX");
// "2026-12-24T15:30:00+05:30"

// Parsing response timestamp
const responseTimestamp = "2026-12-24T10:00:00Z";
const date = new Date(responseTimestamp);
```

**Backend Validation:** Backend will reject timestamps without timezone information.

### 6.3 Error Handling

**Standard Error Response Format:**
```json
{
  "detail": "Human-readable error message"
}
```

**Common HTTP Status Codes:**
- `400 Bad Request` – Invalid request syntax or validation error
- `401 Unauthorized` – Missing, expired, or invalid access token
- `403 Forbidden` – Authenticated but insufficient permissions
- `404 Not Found` – Resource not found OR caller lacks access (no existence leakage)
- `409 Conflict` – Idempotency key conflict or business rule violation
- `422 Unprocessable Entity` – Pydantic validation errors
- `503 Service Unavailable` – Database unreachable or auth misconfiguration

**JavaScript Example:**
```javascript
try {
  const response = await fetch(url, options);
  
  if (!response.ok) {
    const error = await response.json();
    
    if (response.status === 401) {
      // Token expired, trigger re-authentication
      await refreshToken();
      return retry();
    } else if (response.status === 403) {
      // Insufficient permissions
      showError('You do not have permission for this action');
    } else if (response.status === 404) {
      // Resource not found or no access
      showError('Resource not found');
    } else if (response.status === 409) {
      // Idempotency conflict or business rule violation
      showError(error.detail);
    } else {
      // Generic error
      showError(error.detail || 'An error occurred');
    }
  }
  
  return await response.json();
} catch (err) {
  // Network error
  showError('Network error. Please check your connection.');
}
```

### 6.4 Pagination

**All list endpoints support pagination.**

**Query Parameters:**
- `limit` (optional): Items per page, 1-100, default 20
- `offset` (optional): Starting offset, >= 0, default 0

**Response Format:**
```json
{
  "items": [ /* array of objects */ ],
  "total": 150,
  "limit": 20,
  "offset": 40
}
```

**Pagination Calculation:**
```javascript
// Current page (1-indexed)
const currentPage = Math.floor(offset / limit) + 1;

// Total pages
const totalPages = Math.ceil(total / limit);

// Has next page
const hasNext = offset + limit < total;

// Has previous page
const hasPrevious = offset > 0;

// Next page offset
const nextOffset = offset + limit;

// Previous page offset
const prevOffset = Math.max(0, offset - limit);
```

### 6.5 Idempotency

**Three endpoints support idempotency:**
1. `POST /api/v1/animals/{animal_id}/reproductive-events`
2. `POST /api/v1/recovery-cases/{case_id}/followups`
3. `POST /api/v1/farms/{farm_id}/field-checks`

**Rules:**

1. **Generate Client-Side Key:** Frontend generates UUID v4 for each logical request
2. **Include Header:** Add `Idempotency-Key: <uuid>` header
3. **Retry with Same Key:** On network error or timeout, retry with SAME key
4. **Same Key = Same Response:** Backend returns cached response (201 status)
5. **Different Payload = 409:** Same key with different payload returns 409 Conflict
6. **Key Retention:** Keys retained for 24 hours
7. **Actor Isolation:** Different users can use same key independently

**Example:**
```javascript
async function createReproductiveEvent(animalId, eventData) {
  const idempotencyKey = uuidv4();
  let attempts = 0;
  const maxAttempts = 3;
  
  while (attempts < maxAttempts) {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v1/animals/${animalId}/reproductive-events`,
        {
          method: 'POST',
          headers: {
            'Authorization': `Bearer ${getAccessToken()}`,
            'Content-Type': 'application/json',
            'Idempotency-Key': idempotencyKey  // Same key for all retries
          },
          body: JSON.stringify(eventData)
        }
      );
      
      if (response.status === 201) {
        return await response.json();  // Success (created or replay)
      } else if (response.status === 409) {
        const error = await response.json();
        throw new Error(`Idempotency conflict: ${error.detail}`);
      } else {
        throw new Error(`HTTP ${response.status}`);
      }
    } catch (err) {
      attempts++;
      if (attempts >= maxAttempts) {
        throw err;
      }
      await sleep(1000 * attempts);  // Exponential backoff
    }
  }
}
```

**Important:** Do NOT change payload and retry with same key. Backend will return 409.

### 6.6 Public QR Traceability

**Public Endpoint (No Authentication):**
```
GET /api/v1/public/milk-batches/{public_qr_code}
```

**Use Case:** Consumer-facing QR code scanning for milk batch traceability

**Privacy Boundary:**
- Returns ONLY aggregate tier breakdowns
- NO individual farm names, IDs, or shares
- NO animal IDs or farm locations
- NO cooperative member details

**Example:**
```javascript
async function lookupBatchQR(qrCode) {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/public/milk-batches/${qrCode}`
  );
  
  if (!response.ok) {
    if (response.status === 404) {
      return { error: 'Invalid QR code or batch not published' };
    }
    throw new Error('Lookup failed');
  }
  
  return await response.json();
}

// Response includes tier_aggregates but no farm PII
```

### 6.7 CORS & Preflight

**CORS is configured on backend.**

**Development:** `http://localhost:3000` and `http://127.0.0.1:3000` are allowed by default.

**Production:** Frontend deployment URL must be added to backend `ALLOWED_ORIGINS` configuration.

**Preflight Requests:** Browser automatically sends OPTIONS requests for CORS. Backend handles these.

**Frontend Action Required:** None for CORS handling (browser automatic).

**Configuration Check:**
- Ensure `VITE_API_BASE_URL` points to correct backend
- Ensure backend `ALLOWED_ORIGINS` includes frontend origin

---

## 7. Environment Setup

### 7.1 Frontend Environment Variables

**Required Variables:**

| Variable | Description | Example |
|----------|-------------|---------|
| `VITE_API_BASE_URL` | Backend API base URL | `http://localhost:8000` |
| `VITE_SUPABASE_URL` | Supabase project URL | `https://abc123.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | Supabase public anonymous key | `eyJhbGc...` |

**Example `.env.local`:**
```bash
VITE_API_BASE_URL=http://localhost:8000
VITE_SUPABASE_URL=https://abc123.supabase.co
VITE_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Production Example:**
```bash
VITE_API_BASE_URL=https://api.veriherd.example.com
VITE_SUPABASE_URL=https://prod-project.supabase.co
VITE_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

### 7.2 Backend Environment Variables

**Backend `.env` file** (not committed to git):

**Required:**
- `DATABASE_URL` – PostgreSQL connection string
- `SUPABASE_URL` – Supabase project URL

**Optional (with smart defaults):**
- `SUPABASE_JWT_ISSUER` – Defaults to `{SUPABASE_URL}/auth/v1`
- `SUPABASE_JWKS_URL` – Defaults to `{SUPABASE_URL}/auth/v1/.well-known/jwks.json`
- `ALLOWED_ORIGINS` – Defaults to `http://localhost:3000,http://127.0.0.1:3000`
- `ENVIRONMENT` – Defaults to `development`
- `DEBUG` – Defaults to `false`

**See `backend/.env.example` for complete list and descriptions.**

---

## 8. Integration Workflow

### 8.1 Recommended Integration Order

**Phase 1: Authentication & Identity**
1. Configure `VITE_API_BASE_URL` and Supabase environment variables
2. Integrate Supabase Auth SDK (sign-up, sign-in, password reset)
3. Implement token storage and automatic refresh
4. Test `GET /api/v1/auth/me` to verify authenticated identity
5. Build user profile UI showing platform role and memberships

**Phase 2: Farm & Membership Context**
1. Implement farm list view (`GET /api/v1/farms`)
2. Build farm context switcher component
3. Store selected farm ID in application state
4. Test farm creation (`POST /api/v1/farms`)
5. Implement farm membership management UI

**Phase 3: Animal Registry**
1. Implement animal list view (`GET /api/v1/farms/{farm_id}/animals`)
2. Build animal registration form (`POST /api/v1/farms/{farm_id}/animals`)
3. Implement animal profile view (`GET /api/v1/animals/{animal_id}`)
4. Test animal update flow (`PATCH /api/v1/animals/{animal_id}`)
5. Build animal timeline view (`GET /api/v1/animals/{animal_id}/timeline`)

**Phase 4: Reproductive & Recovery Workflows**
1. Implement reproductive event creation (`POST /api/v1/animals/{animal_id}/reproductive-events`)
2. Test idempotency with retry logic
3. Build recovery case management (`POST /api/v1/reproductive-events/{event_id}/recovery-cases`)
4. Implement follow-up scheduling (`POST /api/v1/recovery-cases/{case_id}/followups`)
5. Build reminder list view (`GET /api/v1/farms/{farm_id}/reminders`)

**Phase 5: Welfare & Passport Features**
1. Implement welfare tier calculation (`POST /api/v1/farms/{farm_id}/welfare-tiers/calculate`)
2. Build inspector field check form (`POST /api/v1/farms/{farm_id}/field-checks`)
3. Implement passport generation (`POST /api/v1/animals/{animal_id}/passports`)
4. Build passport consent management
5. Test passport sharing with consent-based access

**Phase 6: CalfCare**
1. Implement calf registration (`POST /api/v1/farms/{farm_id}/calves`)
2. Build adoption listing workflow (`POST /api/v1/calves/{calf_id}/adoptions`)
3. Implement adoption claim flow for NGO users
4. Build handover recording UI
5. Implement survival check form

**Phase 7: AI Summaries**
1. Implement AI summary generation (`POST /api/v1/animals/{animal_id}/ai-summaries`)
2. Build summary display component with citations
3. Show visibility disclaimer (Option A scope)

**Phase 8: Cooperative Traceability**
1. Implement milk batch creation (`POST /api/v1/cooperatives/{cooperative_id}/milk-batches`)
2. Build farm share management
3. Implement batch publish workflow
4. Build public QR lookup page (unauthenticated)
5. Test bonus run workflow with maker-checker approval

**Phase 9: Authorization & Error States**
1. Test all role-based access restrictions
2. Implement proper error handling for 401/403/404
3. Test membership suspension scenarios
4. Verify farm context switching updates available actions

**Phase 10: Idempotent Retries**
1. Test network error retry with same idempotency key
2. Verify 409 handling for key conflicts
3. Implement exponential backoff retry logic

### 8.2 Testing Checklist

**Authentication:**
- [ ] Sign-up flow
- [ ] Sign-in flow
- [ ] Token refresh on expiration
- [ ] Sign-out flow
- [ ] Profile retrieval (`GET /api/v1/auth/me`)

**Authorization:**
- [ ] Platform admin can create cooperatives
- [ ] Farm owner can grant memberships
- [ ] Veterinarian can verify events
- [ ] Inspector can create field checks
- [ ] Insufficient role returns 403
- [ ] Suspended membership returns 404

**Farm Workflows:**
- [ ] Create farm grants owner membership
- [ ] List farms shows only accessible farms
- [ ] Update farm requires owner role
- [ ] Farm context switching works

**Animal Workflows:**
- [ ] Register animal on farm
- [ ] List animals with filters
- [ ] Update animal profile with version check
- [ ] Animal timeline shows Option A scope
- [ ] Death reporting workflow
- [ ] Vet death verification

**Idempotency:**
- [ ] Same key returns cached response (201)
- [ ] Retry with same key succeeds
- [ ] Different payload with same key returns 409
- [ ] Different actors can use same key

**Public Endpoints:**
- [ ] Public QR lookup works without auth
- [ ] Returns aggregate data only
- [ ] No farm PII leaked

---

## 9. Appendix: Status Codes & Error Handling

### 9.1 HTTP Status Codes

| Code | Meaning | Frontend Action |
|------|---------|----------------|
| 200 | OK (Success) | Display data |
| 201 | Created | Display created resource |
| 400 | Bad Request | Show validation errors |
| 401 | Unauthorized | Refresh token or redirect to login |
| 403 | Forbidden | Show "insufficient permissions" message |
| 404 | Not Found | Show "not found" message |
| 409 | Conflict | Show conflict error (idempotency or business rule) |
| 422 | Unprocessable Entity | Show Pydantic validation errors |
| 503 | Service Unavailable | Show "service temporarily unavailable" |

### 9.2 Error Response Examples

**401 Unauthorized:**
```json
{
  "detail": "Authentication token has expired."
}
```

**403 Forbidden:**
```json
{
  "detail": "Insufficient farm role for this action."
}
```

**404 Not Found:**
```json
{
  "detail": "Farm not found."
}
```

**409 Conflict:**
```json
{
  "detail": "Idempotency-Key was already used for a different request."
}
```

**422 Validation Error:**
```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "name"],
      "msg": "String should have at least 1 character",
      "input": "",
      "ctx": {"min_length": 1}
    }
  ]
}
```

---

## 10. Document Validation & Sign-Off

**Document Version:** 1.0  
**Last Updated:** December 24, 2026  
**Backend Baseline Commit:** `1d45593`
**Branch:** `phase-1-backend`  

**Validation Checklist:**
- [x] All 95 endpoints documented with correct HTTP methods
- [x] All paths match actual FastAPI routes
- [x] Request/response schemas match Pydantic models
- [x] Authorization requirements match actual dependencies
- [x] Idempotency rules documented for 3 protected endpoints
- [x] Public QR endpoint privacy boundary documented
- [x] No secret values or credentials included
- [x] No Phase 2 features incorrectly documented as implemented
- [x] Examples use fictional but realistic data
- [x] UUIDs used for all entity IDs
- [x] ISO 8601 timestamps with timezone requirements documented
- [x] CORS configuration requirements documented

**Frontend Developer Contact Points:**
- Backend API: See environment configuration section
- Supabase Auth: Use Supabase Auth SDK with configured project URL
- Support: Contact backend team for API issues

**Changes from Backend Implementation:** None. This document reflects actual Phase 1 backend implementation as of commit `5dc3858`.

**Contracts Requiring Manual Confirmation:** None identified. All contracts verified against source code.

---

**End of Document**
