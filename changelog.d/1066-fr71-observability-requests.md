### Fixed — `GET /platform/observability/requests` failed whenever it had a request to list (FR-71, #1066)

- The route answered 500: its flow returned a raw `datetime`, which the flow's own `execution.completed` event could not store as JSON, and the failed write rolled back the request. It now returns ISO text.
- **No system-event payload can fail the request it describes.** The event writer converted UUIDs but refused dates, decimals, enums, sets and, on PostgreSQL, NaN/Infinity. It now stores all of them, and any unknown type as text.
