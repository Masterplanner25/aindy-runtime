### Changed — memory expansion returns similar nodes by default (DEC-150, #1098)

- **Read before upgrading:** `AINDY_MEMORY_EXPAND_SIMILAR` now defaults **on**. `POST /memory/nodes/expand` and recall with `expand_results: true` return semantically similar nodes at or above `AINDY_MEMORY_EXPAND_MIN_SIMILARITY` (default 0.75, on the `1 - cosine_distance / 2` scale, where an unrelated node scores 0.5). Before this release their `similar` lists were empty: in every release before 2.33.0 because the code never worked (MEM-EXPAND-DEAD-1), and from 2.33.0 because the switch was off (DEC-122).
- Each expanded node adds one vector query (1 + n in all). To keep the old answers, set `AINDY_MEMORY_EXPAND_SIMILAR=false`; only `0`, `false`, `no` and `off` turn it off.
- The 0.75 floor has not been measured on a production embedding model. If similar nodes look unrelated, raise the floor.
