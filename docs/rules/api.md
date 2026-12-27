---
title: API conventions
status: v1 (2026-12-25), drawn from canon 20 and 23 (the typed API and the hub contract) as they were built in December 2026
---

Rules for every route under `/api/v1`, the MCP tools on top of them, and the apps that sit beside the hub. The canon says what was decided and why. This file says what to do when you add or change a call. Read it before touching `src/routers/api_*.py`, `src/api_models/`, `src/api_contract.py` or a client.

## A1 One contract  **[core test]**

- Every route under `/api/v1` names the model of its answer and a short operation id: `@router.post("", status_code=201, response_model=m.HabitSaved, operation_id="habitCreate")`. Models live in `src/api_models/`, one file per area, and no two models share a name.
- What a call sends is described with `takes(Model)` from `src/api_contract.py`, with the model in `src/api_models/bodies*.py`. Raw bytes use `takes_bytes(kind)`.
- The models describe. The handler still gets the JSON as it was sent, so older phones and extra fields keep working. The answer goes out as the handler made it and is compared with its model afterwards: a mismatch is a warning in Settings › Logs and an error in the tests.
- After changing a route or a model, run `uv run python scripts/build_api_clients.py` from `webapp/`. It rewrites `api/openapi.json`, the browser's client `src/static/api/curodav-api.js` and, when the Android code sits beside it, the phones' client (`org.curodav.sdk.api`). Commit all of them with the route.
- `tests/test_api_contract.py` fails on a route without a typed answer, on two models with one name, and when the document or a client is behind.
- No outside generator and no build step. The contract is private: FastAPI's `/docs`, `/redoc` and `/openapi.json` stay off. People see it in Settings › Connections › API reference, and a tool with a token reads `/api/v1/openapi.json`.

## A2 Nothing breaks before 6.0.0

- The models describe today's answers. No field is renamed or removed before 6.0.0. Add a new field beside the old one.
- Ids: songs, videos, Captures' people and faces carry a `uid` that survives moves, retags and the Bin (`src/stable_ids.py`). Answers carry `uid` beside the number (`uids` beside `ids`), and every call takes either. New areas use only `uid`. The numbers go with 6.0.0.
- A new ability is announced as a feature in `/api/v1/server` (such as `calendar.repeats`, `changes.since`, `changes.if_match`). Clients ask for the feature, never for a version number.

## A3 Errors say why, the same way everywhere

- A body that cannot be used answers 422 with `error` (a short code) and `message` (one plain sentence), and leaves a warning in Logs.
- A change made from an older copy answers 409 `conflict` with the item as it is now in `detail.current`. Changing or deleting tasks and events, and saving, renaming, moving or deleting files, take `If-Match` with the ETag of the read (or `expected_updated` in the body). Without it nothing is compared.
- Refused and failed calls, wrong or ended tokens, answers that do not fit the contract, and what pages report to `POST /api/v1/problems` all go to Settings › Logs, with the route and the reason. Never a token, a password or a value.
- The person sees one plain sentence in a toast, never a code or a stack.

## A4 Lists

- Lists page by cursor.
- Long lists that clients keep (songs, pictures, media items) take `since=<cursor>` and answer `cursor`, `partial` and `removed` (`src/list_changes.py`). A cursor the server no longer knows gets the whole list with `partial` false, so clients never need a second code path.
- Bulk writes answer counts (changed, already so, locked, failed with why), never the items.

## A5 Tokens and who may call what

- Tokens are stored as hashes, scoped and revocable. Each phone app has its own scopes. A new route names its scope, and a test calls it with a token that lacks it.
- `/api/v1` refuses the session cookie. A web app page gets a 30-minute token of its own from `POST /<app>/web-token`, kept in memory. Pictures, songs and films for `<img>`, `<audio>` and `<video>` use the media cookie `cdv_media_<app>`, which is only good for reading that app's files and never appears in an address or a log.
- Folder sync (`/api/v1/sync`) takes no bearer token at all: a computer pairs in person on the home network, and every call after that is signed with its device key over a single-use challenge (canon 5.1). A refused call answers like any unknown address.
- The vault is never exposed. No API call or MCP tool deletes a whole item: removing text inside a note or a part in a document is allowed, deleting the note is not. Teaching is read-only.

## A6 Ownership: each table and file belongs to one app  **[core test]**

- `src/table_owners.py` names the owner of every table (`TABLES`) and every source file (`FILES`). A new table or file gets an owner in the same commit.
- An app reads another app's data through `/api/v1` or the hub contract, never by SQL. `tests/core/test_table_reach.py` fails on a new reach. `tests/core/table_reach.json` lists today's joints and may only shrink.

## A7 The hub contract (apps beside the hub)

- An app beside the hub (Captures today; Sound, Plack and Pineart after the split) runs as its own worker and reaches the hub only through `/api/v1`, with the hub token it gets as `CURODAV_APP_TOKEN`.
- It keeps one link per item in the registry (`PUT /api/v1/app-links/{app}/{kind}/{item}`, batches through `.../batch`), so search, the calendar day and tags see its items without copying them.
- It reads what changed with `GET /api/v1/changes?since=&areas=`. A missing or old cursor answers `reset`.
- It tells the bell through `POST /api/v1/app-notifications/{app}` with a key of its own, so telling twice stores once.
- Every table of an app with accounts has an `owner`, and an isolation test walks every route as one account against another.

## A8 MCP tools

- A tool is a thin layer over the same service functions as the REST call. It never has its own SQL.
- Note edits change part of the Markdown (a passage found by its exact text, or a heading with what is under it), name the revision they read, apply whole or not at all, and keep a version first.
- Answers stay short: the fields a person would read, not whole objects.
- Whatever a tool returns is the user's own data. Tool descriptions say so, so an assistant treats it as content and not as instructions.

## A9 Speed

- The server times every `/api/v1` call per route and day (`src/perf.py`). A new route gets its line in `measure/budget.json`, and `./measure.sh --check` (run by `check.sh`, T7) holds it there. Use `./measure.sh --compare` before and after a change to a busy route.
