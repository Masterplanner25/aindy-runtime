### Changed — `allowed_operations` is enforced while a script runs, and a simulation only reads (DEC-162, #1227)

- `POST /memory/nodus/execute` holds the script to its `allowed_operations` in the worker. The default is reads only,
  and that now covers `sys("sys.v1.memory.write")` and any script it starts. To write, declare a write operation with a
  capability token, as `remember` already needed. It was a search of the script's text for function names.
- In a simulated agent run, `sys()` runs only syscalls declared `read_only`, and the memory write functions are refused.
  Only tools were simulated. Compiled agent plans use tools alone, so existing simulations are unchanged.
