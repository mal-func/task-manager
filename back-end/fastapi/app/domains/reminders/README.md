# Reminders domain

## Ownership and invariants

This domain owns reminder definitions, due evaluation, delivery attempts, and persisted in-app notifications. It consumes existing `PlanningSchedule`, `TaskOccurrence`, and `RecurrenceRule` records. It never generates recurrence occurrences.

A reminder references exactly one owner-scoped schedule or occurrence. One-off `time_block` and `deadline` schedules use `scheduleId`; recurring task instances use `occurrenceId`. References are validated against the authenticated owner and target state. Missing/cross-owner references are rejected. Closed, cancelled, skipped, dismissed, completed, or superseded targets cannot receive new reminders.

All stored instants are UTC. API `fireAt` and `snoozeUntil` values must include an explicit UTC offset; responses serialize UTC as RFC 3339 with a `Z` suffix. `offsetSeconds` is subtracted from the schedule/occurrence instant. For date-only generated occurrences, the recurrence domain's `local_wall_time` resolver applies the recurrence rule's IANA timezone. Its DST policy chooses the earlier fold and shifts nonexistent spring-forward wall times to the first valid minute.

Generated occurrence reminders are materialized only from existing occurrences whose recurrence rule declares `reminderOffsetSeconds`. Materialization is idempotent by owner/occurrence identity. If a generated occurrence is rescheduled, the worker recalculates its fire instant, increments the delivery revision, and defers delivery to the next pass. Terminal or deleted targets are cancelled (or removed by their FK cascade).

## Persistence required from the integration migration

Register `app.domains.reminders.models` with shared SQLAlchemy metadata and create:

- `reminders`: owner, exactly one of occurrence/schedule, UTC fire instant, lifecycle status, snooze time, channel, internal occurrence idempotency key, delivery revision.
- `reminder_requests`: owner-scoped `Idempotency-Key`, operation, normalized request hash, and reminder reference. Enforce unique `(ownerId, idempotencyKey)`; cascade request records when the reminder is deleted.
- `reminder_deliveries`: unique delivery key, channel, attempt count, retry-after instant, last attempt, delivery result/error, and payload snapshot.
- `in_app_notifications`: durable user notification with unique delivery key, title/body/context, read and dismissed timestamps.

Foreign keys target `users`, `task_occurrences`, and `planning_schedules`. Preserve the unique constraints and indexes declared in `models.py`. No Alembic migration is included in this workstream. The integration migration must include all four reminder-owned tables, including `reminder_requests`.

## API contract

Mount `app.domains.reminders.router.router` under `/api/v1`. All routes use the application's authenticated user; mutation routes also require CSRF validation. Responses use the application's `success: true, data: ...` envelope.

| Method and path | Contract |
|---|---|
| `GET /reminders?status=` | List the caller's reminders; optional status filter |
| `POST /reminders` | Requires `Idempotency-Key` header (8–128 chars). Create with exactly one `occurrenceId` / `scheduleId` and exactly one `fireAt` / `offsetSeconds`; optional `timezone`, `deliveryChannel=in_app` |
| `PATCH /reminders/{id}` | Edit `fireAt` or set status to `scheduled` / `cancelled`; changing fire time increments the delivery revision |
| `DELETE /reminders/{id}` | Permanently delete the reminder and its delivery/notification history |
| `POST /reminders/{id}/snooze` | Requires `Idempotency-Key` header (8–128 chars). Provide exactly one `snoozeUntil` or `durationSeconds`; creates a new delivery revision |
| `POST /reminders/{id}/dismiss` | Terminally dismiss the reminder and its persisted notifications |
| `GET /reminders/notifications?unreadOnly=&limit=` | List persisted notifications; limit is 1–200 |
| `POST /reminders/notifications/{id}/read` | Mark a caller-owned notification as read |

Creation validation rejects naive timestamps, invalid IANA timezone names, multiple/missing targets, and multiple/missing fire-time strategies. The HTTP create and snooze endpoints require an `Idempotency-Key` header (8–128 characters); the key is not accepted in the JSON body. The normalized request hash is stored with the owner, operation, and reminder reference in `reminder_requests`. Snooze hashes include the reminder path ID as well as the normalized body, so a key cannot be replayed against a different reminder. Repeating the same key with the same operation and normalized payload replays the same reminder and does not create a new row or advance the snooze revision. Reusing a key with a different operation or payload returns `409 IDEMPOTENCY_KEY_REUSED`. A new key represents a new snooze command and advances the delivery revision once. Request records are written in the same transaction as the reminder mutation, and a unique owner/key constraint resolves concurrent duplicate requests. Deleting the reminder also deletes its request-idempotency records. Editing, snoozing, and dismissal are serialized with a row lock.

Lifecycle states are `scheduled`, `due`, `snoozed`, `delivered`, `dismissed`, `cancelled`, and terminal `failed`. A dismissed or cancelled reminder cannot be reopened. A delivered reminder can only be scheduled again by supplying a new `fireAt`, which advances the revision. Deletion is distinct from cancellation and removes history.

## Delivery, retries, and idempotency

HTTP request idempotency and worker delivery idempotency are separate layers. Create/snooze request keys protect client retries; they do not replace the worker delivery key. A delivery cycle key is `reminder:{reminderId}:revision:{deliveryRevision}`. Delivery attempts are persisted before commit, and in-app notification rows have a unique constraint on that key. Repeated worker passes therefore do not create duplicate in-app notifications. A successful new snooze request increments the revision once and creates a new delivery cycle; replaying that request key does not increment it again.

Provider failures are recorded with the exception class, attempt count, and retry time. Exponential backoff starts at 2 seconds and is capped at 1 hour. There are at most 8 attempts per delivery revision; after the eighth failure the delivery and reminder enter terminal `failed` state and are no longer polled. A user must create a new reminder to start over. The provider protocol is `ReminderProvider.deliver(db, reminder, delivery_key, payload, now)`.

The in-app provider persists notification and delivery state in the same database transaction. For external push providers, a worker can crash after the provider accepts a request but before the DB transaction commits. Such providers **must** honor `delivery_key` as an idempotency token; without provider-side idempotency, exactly-once external delivery cannot be guaranteed.

## Worker deployment and operation

Run `python -m app.workers.reminder_worker` as a dedicated process. The standalone loop polls every 30 seconds by default. Alternatively, a scheduler can call `app.workers.reminder_worker.run_once(session_factory=..., provider=..., batch_size=...)`. Use a fresh async SQLAlchemy session per pass. The default batch size is 100 and the service clamps it to 1–500.

The worker sequence is:

1. Synchronize reminder definitions from already-materialized recurrence occurrences.
2. Commit newly materialized definitions.
3. Select due reminders in fire-time order with `SELECT ... FOR UPDATE SKIP LOCKED`.
4. Persist delivery attempts/results and notifications; commit the selected batch once so its row locks remain held while the batch is processed.

Multiple workers are supported on MySQL 8.0+ with InnoDB row-level locking and `SKIP LOCKED`. The database's unique delivery-key constraints provide a second duplicate guard. SQLite ignores `FOR UPDATE` and is suitable for unit tests, not concurrent production workers. Keep provider calls bounded by network timeouts because row locks are held for the batch transaction. Configure process supervision/restarts, database connectivity and pool limits, and alert on terminal failures, growing retry queues, worker exceptions, and unusually old due reminders. A worker restart is safe: committed work is skipped by its delivery key; an interrupted DB transaction rolls back and makes the due row eligible again.

## Integration requirements

1. Integrate planning/recurrence before this domain; it owns the schedule and occurrence contracts.
2. Add a migration for the four tables, indexes, unique constraints, and foreign keys; this workstream intentionally does not edit Alembic files.
3. Import planning, recurrence, reminder, and user models before Alembic metadata discovery.
4. Mount the router in `app/main.py` under `/api/v1`; main.py is outside this workstream.
5. Deploy and monitor a dedicated worker process. Do not run the polling loop in every API process.
6. CI runs `tests/test_reminders_mysql_integration.py` against MySQL 8/InnoDB after migrations. It covers concurrent duplicate create requests, concurrent snooze retries, key/payload mismatch, and two independent worker sessions contending for one due reminder. The contention test holds the first worker's row lock during provider delivery and verifies the second worker skips it, with one provider call, one delivery attempt, one notification, and a delivered final state. This validates database-level session contention; before enabling multiple production worker processes with an external provider, run a deployment-level process contention smoke test and verify that the provider honors the delivery key.

## Request-idempotency retry semantics

The request ledger is distinct from delivery attempts:

| Request | Same key + same normalized payload | Same key + different payload or operation |
|---|---|---|
| Create | Return the original reminder identity; do not insert another reminder | `409 IDEMPOTENCY_KEY_REUSED` |
| Snooze | Return the reminder without changing `fireAt` or `deliveryRevision` again | `409 IDEMPOTENCY_KEY_REUSED` |

Use a new key for a deliberate second snooze, even if its target time matches a prior snooze. Snooze idempotency scope includes the target reminder ID; reusing a key on another reminder returns `409 IDEMPOTENCY_KEY_REUSED`. The request ledger and reminder mutation commit atomically. Concurrent requests serialize through the reminder row lock for snooze and the owner/key unique constraint for create. A retry after a successful commit is replayed; a retry after a transaction rollback can execute normally because no request record was committed.

The MySQL integration tests require `MYSQL_TEST_DATABASE_URL` pointing at an isolated MySQL 8 database. CI runs them after the normal migrations. They use independent sessions to exercise duplicate create and snooze requests concurrently; the regular SQLite unit suite continues to test deterministic service semantics.