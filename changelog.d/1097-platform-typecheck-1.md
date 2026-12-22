### Fixed — the platform UI now type-checks, and `Platform UI Build` checks it (PLATFORM-TYPECHECK-1, #1097)

- `Platform UI Build` ran only `vite build`, which strips types without checking them, so a green check never meant the UI type-checked. `tsc --noEmit` reported 11 errors. It now runs `npm run typecheck` before the build, at 0 errors.
- 10 of the errors came from `@aindy/ui-kit` 2.1.1, which published `useAuth(): never` and `useSystem(): never`. `never` accepts any property access, so a misspelt field compiled. `platform/` now uses ui-kit 2.1.2, which types both hooks. The last error was the `.css` import, which now has `src/vite-env.d.ts`.
- The `.jsx` components are still unchecked (`checkJs: false`, `strict: false`). The UI reaches containers only with a release.
