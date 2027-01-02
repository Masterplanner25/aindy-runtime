### Fixed — memory feedback and child links check the node's owner (#1221)

- Recording an outcome on a memory node, and linking the children named when a node is saved, now apply the owner rule the other memory writes already used. A node the caller doesn't own is skipped.
- `MemoryFeedbackEngine.record_usage` requires `user_id`. Code that calls it directly must pass the user, or `None` for trusted code with no user.
