# Coincidence Bench terminal protocol

Send a single UTF-8 JSON object per line, 8 MiB including newline. Blank lines are skipped. Every reply is one line. A final request can end at EOF. An invalid request replies with an error and the process resumes at the next line. Identifiers use ASCII letters, digits, dot, underscore, and hyphen with a letter or digit first and at most 48 characters.

| Request | Meaning of `id` | Additional fields |
|---|---|---|
| `capture` | New capture | `triggers`, `arrivals` |
| `offer` | New sheet | `capture`, `primary`, `secondary` |
| `adopt` | Sheet being adopted | None |
| `read` | Existing sheet | None |
| `witness` | Adopted sheet | `trigger` |
| `lags` | Existing sheet | None |
| `origins` | Capture | None |
| `origin` | Capture | `channel` (`primary` or `secondary`), `event` |
| `catalog` | Capture | `after`, `limit` |
| `audit` | Capture | None |

All records must have `op` and `id`. `triggers` contains `[id, tick, opening, closing]` and `arrivals` contains `[id, tick]`. Both accept 1–32,768 events. Event identifiers are unique per side of each capture. Distinct events can share a tick. All time values are nonnegative integers at most `9223372036854775807`. A trigger's gate need not include its own tick. The gate, `primary` and `secondary` ranges include both endpoints. The primary filter is applied to trigger ticks and the secondary filter to arrival ticks. A lag is the actual secondary tick minus the actual primary tick.

`offer` stores a proposed sheet. `adopt` has a separate reply including `replay`, and subsequent `read` preserves both the proposal and adopted value. `witness` returns a receipt strictly from the adopted part of the sheet or `null`. `origin` reads the raw side and does not require an offer. `catalog` paginates sheets in ascending ID order with a limit of 1–64. Pass `""` for the first cursor. `audit` checks that adopted receipts reference real in-window original events and looks for repeated physical use in the capture. `lags` summarizes actual adopted lags, including signed counts and exact total.

`source_page` reads one original channel using `channel`, zero-based `offset` and `limit` from 1 through 1,024. It returns `events` and the next offset, if any. `lag_bins` takes a strictly increasing array `through` of signed cutoff ticks. It counts actual lags up to and including each cutoff, excluding earlier bins, and returns larger values as `unbinned`. An unadopted sheet has no bin counts.

Run `python3 -B -m coincidence.pulse.import_csv CAPTURE primary.csv secondary.csv` to translate two instrument CSV exports. The headers are `id,tick,opening,closing` for the primary detector and `id,tick` for the secondary detector. The command produces a single normal `capture` request.

`provenance` accepts `channel` and `event` to look up the original event and every adopted receipt that cites it. `sheet_lags` reports signed lag statistics for all sheets in a capture that contain adopted pairs.
