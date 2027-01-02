### Changed — nodus-lang 6.8.0 → 6.9.0 (#1228)

- **An upstream security release (GHSA-wrxh-g24r-p8xc, high). Upgrade promptly if you run Nodus scripts you did not
  write.** Four limits on a confined program could be passed by another path.
- An import is resolved inside the calling program's import root, whatever `filename` a script passes to the
  `nodus_execute`, `nodus_check` and `nodus_dis` tools.
- The limits on commands and hosts are stricter too. They apply where subprocess or network access is granted; the
  runtime grants a script neither.
