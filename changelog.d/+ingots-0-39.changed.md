On ingots 0.39 and its addons of 0.39: the auth has one caller of its own,
`auth.system` of `AuthUnit.get_caller()`, of a call of the API bearing no
token and of what the server does by itself, with what `auth.grp_system`
grants, now the flags of the flows, the methods open and the reading of
the metadata, no longer the sweep; `auth.grp_anonymous`,
`AuthAnonymousGroup`, `AuthOperationsUnit` and `AuthCallersProvider` are
gone, an application moving its class of the anonymous group into the
slot `grp_system`. The commands run as the operator, the root, the sweep
too; the step-up lets the root alone through unproved.
