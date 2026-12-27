### Fixed — the scheduled-job listing reports each job's next run (SCHEDULE-NEXT-RUN-1, #1192)

- `GET /platform/nodus/schedule` returned `next_run_at: None` for every job, including one that
  fires every minute. Only the create response computed it. The listing now computes it per job
  from the stored cron, the same way. A stored cron that no longer parses reads `None`, and the
  rest of the list is unaffected.
