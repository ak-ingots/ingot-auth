The PIN over the transports: `PinProof`, the field `pin` of `Proof`; the
service `Pin` of `ingot_auth.api.step_up.pin.v1`, `SetOwnPin`,
`ChangeOwnPin`, `DeleteOwnPin`, `ResetPin`, bound by `AuthGrpcPinBinding`,
served over HTTP by `AuthStarletteOwnPinEndpoint`, `/v1/ownPin:set`,
`:change`, `:delete`; the lengths of the PIN in the metadata, a kind locked
in the own profile and its hash; the statuses `PROOF_LOCKED`,
`SIGN_IN_REQUIRED` and `PIN_INVALID` in both transports.
