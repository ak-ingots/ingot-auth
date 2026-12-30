# Profiles

A profile is its uid, what the rest of an application knows the user by,
and the time of its sign-up; and the values of its attributes.

## Attributes

An attribute of a profile is code, a unit in a slot of the profiles of the
application, its full name its domain and the key of its value:
the name to show, `AuthDisplayNameAttrUnit`, of the catalogue, or one of the
application. Its value is a scalar of the kind of the parameter of its
class, `bool`, `int`, `decimal`, `datetime`, `date` or `str`, checked by
its check, then by its policies, `policies`, operations that refuse it by
`AuthPolicyViolationError`; its change is the event `ev_changed`, the value
before and after, once committed, recorded in the activity log, the callers
of the profile forgotten:

```python
class NoBadWords(BaseOperation[AuthAttrProposed[str], None]):
    ...


class AppDisplayNameAttrUnit(AuthDisplayNameAttrUnit):
    policies = Factories[BaseOperation[AuthAttrProposed[str], t.Any]](
        *AuthDisplayNameAttrUnit.policies.classes, NoBadWords
    )


class AppLevelAttrUnit(BaseAuthProfileAttrUnit[int]):
    PURPOSE = AuthAttrPurpose.FUNCTIONAL
    policies = Factories[BaseOperation[AuthAttrProposed[int], t.Any]]()
    ev_changed = Factories[BaseOperation[AuthAttrChanged[int], None]]()

    @t.override
    def _get_signed_in_permissions(self) -> Permissions:
        # read by its user, set by the game alone: by set_value() in its code
        return self.permissions(self.permissions.flags.CAN_READ_OWN)


class AppProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AppDisplayNameAttrUnit)
    level = Slot(AppLevelAttrUnit)
```

Each has the flags of its domain: `CAN_READ_OWN` and `CAN_SET_OWN`, which
every signed-in user has unless the attribute tells otherwise, and
`CAN_SET`, of any profile, for the support, which a group of the
application grants. Over gRPC `SetOwnAttr` and `SetAttr` of the service
`Attrs` of `ingot_auth.api.profiles.attrs.v1`, an attribute by its full name,
a value of no variant unsetting it; the metadata lists those a signed-in
user reads its own, with their kinds and purposes. A search over the users
by a value is not the auth's: a subscriber of `ev_changed` keeps the read
model of the application.

## The profile of the caller

A client builds its interface from the profile of its user: the values of
the attributes it reads its own, its permissions and its step-up,
`auth.profiles.op_get_own`,
over gRPC `GetOwnProfile` of the service `Profiles`, with its hash.
`auth.grp_signed_in` grants the flag, `CAN_READ_OWN` of `auth.profiles`.
The server stays the truth; the profile a client holds is an aid to its
interface.

The hash is computed once, when the caller is formed, and carried by
`AuthCaller`, `profile_hash`: a change of the values, of the memberships,
of what the groups grant, of the step-up forms the caller again, a new
hash. Every reply to a
signed-in caller, unless refused, tells it in its trailing metadata,
`ingot-auth-user-profile-hash`: `BaseAuthGrpcServicer` puts it there, which
every servicer of a signed-in caller extends, those of the application too.
The client compares it with its own and asks for the profile again when it
differs, so that a button the server would refuse hides before a refusal; a
refusal, `PERMISSION_DENIED`, stays the safety net.

```python
profile = await profiles.GetOwnProfile(GetOwnProfileRequest(), metadata=auth)
call = shop.Buy(request, metadata=auth)
reply = await call
if dict(await call.trailing_metadata())["ingot-auth-user-profile-hash"] != profile.hash:
    profile = await profiles.GetOwnProfile(GetOwnProfileRequest(), metadata=auth)
```
