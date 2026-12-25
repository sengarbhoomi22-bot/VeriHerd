# VeriHerd Identity Provisioning & First-Farm Onboarding Policy

> Grounded directly in `backend/app/models/identity.py`, `backend/app/core/security.py`,
> `backend/app/services/auth.py`, `backend/app/services/farms.py`, and
> `backend/app/api/v1/endpoints/{auth,farms}.py`.

---

## 1. Existing Data Model & Roles

- **`users` (`app/models/identity.py`):**
  - Linked 1:1 to a verified Supabase Auth identity via unique `auth_subject` (`sub` claim).
  - Case-insensitive unique partial index on `email` (`uq_users_email_lower_not_null`) and unique partial index on `phone` (`uq_users_phone_not_null`).
  - `platform_role` is strictly `'standard'` or `'platform_admin'`.
- **`farm_memberships`:**
  - Roles: `'owner'`, `'farmer'`, `'veterinarian'`, `'inspector'`, `'viewer'`.
  - Statuses: `'active'`, `'invited'`, `'suspended'`, `'revoked'`.
  - Unique `(user_id, farm_id)`.
- **`cooperative_memberships`:**
  - Roles: `'coop_admin'`, `'coop_analyst'`, `'coop_viewer'`.
  - Statuses: `'active'`, `'suspended'`, `'revoked'`.

---

## 2. Idempotent User Provisioning Policy (`POST /api/v1/auth/provision`)

1. **Verified identity only:** Requires a valid **ES256** Supabase Bearer JWT (`get_current_claims`). `GET /api/v1/auth/me` remains read-only and continues to reject unregistered and inactive accounts with `401`.
2. **Least privilege by default:** Newly provisioned users always receive:
   - `platform_role = "standard"`
   - `is_active = True`
   - **Zero** farm, cooperative, or NGO memberships.
3. **No mass assignment / no metadata role trust:** `UserProvisionRequest` sets `extra="forbid"` and accepts only optional `full_name` and `language_pref` (`"en" | "hi" | "mr"`). `email` is read only from the verified JWT `email` claim. `user_metadata` / `app_metadata` are never trusted for roles or permissions.
4. **Strict idempotency:**
   - First call for a new `auth_subject`: creates the `users` row, writes an immutable `AuditLog` (`action="provision"`, `entity_type="user"`, no `auth_subject`/tokens), and returns `201 Created`.
   - Repeat calls for an existing active `auth_subject`: returns `200 OK` unchanged (never overwrites profile, role, email, or memberships; no duplicate audit row).
   - Concurrent duplicate calls: serialized by the PostgreSQL unique constraint on `auth_subject` (`IntegrityError` rollback + re-read).
5. **Fail-closed safety guards:**
   - Existing `is_active = False` accounts are never reactivated (`401 Unauthorized`).
   - Verified `email` matching an existing user under a **different** `auth_subject` raises `409 Conflict` (never auto-links or merges accounts by email).
6. **Frontend flow (`frontend/src/contexts/auth-context.tsx`):**
   - Interactive `signInWithPassword`, `signUpWithPassword`, and `signInWithToken` call `GET /api/v1/auth/me`, and on `401` call `POST /api/v1/auth/provision` once before failing closed and clearing local tokens.
   - Background `bootstrap` and `tryRefreshSession` do **not** auto-provision.

---

## 3. First-Farm Onboarding Policy

No user is automatically assigned to an existing farm, cooperative, or administrative role. A newly provisioned `standard` user with zero `farm_memberships` has two explicit onboarding paths:

### Path A — Create Your First Independent Farm (`POST /api/v1/farms`)
- Explicitly initiated by the user on `/settings` ("Register New Farm").
- Creating an independent farm (`cooperative_id = null`) atomically creates the farm and grants the creator active `owner` membership **on that farm only**, with immutable `AuditLog` entries for both rows.
- Linking a farm to a `cooperative_id` requires active `coop_admin` membership on that cooperative or `platform_admin` (`403` otherwise).

### Path B — Join an Existing Farm (`POST /api/v1/farms/{farm_id}/memberships`)
- The user shares their internal `User ID` (displayed on `/dashboard` onboarding state and `/settings`).
- **Owner-managed roles (`owner`, `farmer`, `viewer`):** Granted/modified only by an active `owner` of that farm.
- **Privileged roles (`veterinarian`, `inspector` — Policy Decision 1):** Granted/modified **only** by `platform_admin`.
- `platform_admin` never automatically gains clinical/farm-owner privileges on any farm.
- The last active `owner` of a farm cannot be demoted or deactivated (`409 Conflict`).

---

## 4. What Is Intentionally NOT Implemented
- No automatic farm creation on signup/login.
- No automatic cooperative linking or invite-token redemption table (requires future schema/migration if self-service email invites are desired).
- No automatic role assignment based on email domain or Supabase metadata.
