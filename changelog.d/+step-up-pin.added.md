The PIN of the step-up, `ingot_auth.step_up.pin.AuthPinUnit`, a kind of a
proof a project takes in a slot of its step-up: digits alone, 4 to 8,
hashed by scrypt, set by a fresh sign-in or a proof the profile has,
`auth.step_up.setup`, changed by the old one, deleted by itself, locked
after `AUTH_STEP_UP_PIN_MAX_FAILURES` wrong in a row, reset by an operator,
also on the command line, `auth step-up pin reset`; its storage `pins` of
the profiles, in memory and MongoDB.
