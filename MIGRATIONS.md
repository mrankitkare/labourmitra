# Database migration notes

Do not run every script in sequence against an unknown database. This project
does not include a tracked baseline schema or migration ledger, and
`database.sql` is absent from this workspace. First compare the live schema with
the columns each migration expects, take a restorable backup, and rehearse on a
local copy. None of the steps below were executed as part of this review.

All guarded scripts are dry-run by default. Mutations require `--apply`, and
data-changing or potentially lossy scripts also require
`--confirm-destructive`. The shared guard in `migration_safety.py` rejects
non-loopback database hosts. The payment-ledger script's no-apply preflight is
read-only but does connect to a loopback database to inspect the schema.

## Recommended dependency order

This order assumes the database already has compatible `users` and `bookings`
base tables. It is a starting sequence to validate against a schema snapshot,
not a substitute for checking each migration's preconditions.

1. For a genuinely empty database only, restore and review `database.sql`, then
   run `init_db.py --apply --confirm-destructive`. The bootstrap file is not
   present here, so initialization is currently blocked.
2. If migrating the legacy pricing schema, run `backfill_pricing.py` before
   `migrate_hourly.py` and before `migrate_new_flow.py`; it reads the old
   `skill` and `base_rate` columns. Then run `migrate_hourly.py`, followed by
   `backfill_hourly_pricing.py`, `migrate_pricing.py`, and
   `migrate_tier_pricing.py` as applicable to the source schema. These scripts
   overlap on some columns and are not interchangeable with a fresh-schema
   bootstrap.
3. Run `migrate_zone_verification.py`, `migrate_verification.py`, and
   `migrate_admin.py` / `migrate_admin_features.py` after confirming the
   `users` table shape. Run `migrate_otp.py` before
   `migrate_otp_rate_limits.py` so both OTP storage and rate-limit state are
   present before enabling OTP flows.
4. Run `migrate_new_flow.py` only after any needed legacy pricing backfills. It
   renames `users.skill` to `users.category` and `bookings.status` to
   `bookings.booking_status`, prepares the current booking columns, copies
   `bookings.applied_hourly_rate` into `bookings.applied_rate` when the new rate
   is blank, then drops only `bookings.applied_hourly_rate`. It preserves
   `booking_type`, `selected_hours`, `pricing_tier`, `advance_amount`, and the
   legacy worker-rate fields. Do not add the app-required booking columns to its
   drop list. MySQL DDL can commit each change independently; a failed run can
   leave a partially migrated schema and must be reconciled manually.
5. Run `migrate_matching.py` after the booking status/category transition. It
   changes the `labour_id` relationship and creates `labour_requests`, which
   the matching and acceptance routes require. Run `migrate_reviews.py` after
   both `users` and `bookings` are ready.
6. Run `migrate_payment.py`, then `migrate_wallet.py`. The latter creates the
   InnoDB transaction tables and user balance/earnings columns. Run
   `migrate_payment_ledger.py --apply` only after its preflight confirms all
   accounting tables are InnoDB and its required columns and key types match.
   Its read-only preflight without `--apply` is available only against a local
   database.
7. After `users` and `bookings` are in their application-compatible shape, run
   `migrate_sos.py` as a dry run, then review the target before any explicit
   `--apply`. It creates `emergency_alerts` and
   `emergency_alert_status_history`, and adds
   `users.location_sharing_enabled` with a default of `0`. Existing saved labour
   coordinates therefore stop being used for nearby matching until that worker
   explicitly opts in. The SOS migration is schema-only and must be rehearsed on
   `labourmitra_fresh_review`; it was not run as part of this implementation.

`update_enum_v2.py` is for the old `bookings.status` enum and must not be run
after `migrate_new_flow.py` renames that column. Use it only when a schema
review establishes that the old enum needs those values; the current flow
migration changes the status column to `booking_status` instead.

## Destructive and data-changing steps

- `init_db.py` applies a whole bootstrap SQL file and is intended only for an
  empty database.
- `backfill_pricing.py` and `backfill_hourly_pricing.py` update existing labour
  rates. Review affected rows before confirming.
- `migrate_hourly.py` renames rate columns; confirm the source and destination
  columns before applying.
- `migrate_matching.py` may drop and recreate a booking foreign key. Check
  existing constraints and orphan rows first.
- `migrate_new_flow.py` changes column names and values, and removes the
  redundant `applied_hourly_rate` column after copying its values. The
  confirmation flag does not make MySQL DDL transactional.
- `migrate_verification.py`, `migrate_pricing.py`, and `update_enum_v2.py`
  include bulk data/schema changes and require `--confirm-destructive`.
- `migrate_sos.py` only adds tables and a default-off location-sharing flag. It
  requires `users` and `bookings` to exist and uses the shared loopback-host
  guard. Its default run is a dry run with no database connection.

Do not apply these steps to production until the actual schema, backup, and
resulting application column requirements have been reviewed together.

## Complaints and language preference

8. After the reviewed base `users` and `bookings` schema exists, run
   `migrate_business_features.py` without options to confirm the dry-run path.
   Only after verifying the intended local database, explicitly run
   `migrate_business_features.py --apply`. It adds nullable
   `users.language_preference` and creates `complaints` and
   `complaint_status_history`. It refuses non-loopback hosts and checks the
   referenced key types before creating foreign keys.
9. `fresh_install_schema_additions.sql` is the proposal to append to the
   reviewed fresh-install schema after `users` and `bookings`. It includes the
   SOS and complaint tables plus the language/location user columns. It is not
   an executable migration or a replacement for reviewing the base schema.

`migrate_verification.py` requires both `--apply` and
`--confirm-destructive`. New workers remain `pending`; legacy labour rows marked
`verified` by the old default are moved back to `pending` for an explicit admin
review. The invoice pages do not add a table or write payment records: the
invoice number is stable per booking and amounts are read from existing booking
and debit/payment-order records.
