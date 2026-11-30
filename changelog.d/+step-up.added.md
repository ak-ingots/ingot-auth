The step-up of a protected operation, as RFC 9470 names it:
`BaseAuthProvedOperation`, a wrapper of an operation as it is, its parameters
extended by a `proof`, proved by its guard of `auth.step_up` before the
wrapped runs; `auth.step_up` with the guards `AuthOpenGuard`, the
default, and `AuthEveryCallGuard`, and the kinds of the project, its slots
of verifiers; the password a kind, `AuthPasswordProof` and
`AuthPasswordVerifier`.
