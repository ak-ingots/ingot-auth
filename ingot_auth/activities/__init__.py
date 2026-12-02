"""
The activity log of the auth, by ADR 0015: a record a change of state of an
entity, written by its operation in its transaction, read by the auditors.
An operation records its change, an action, with a context if it needs one::

    await self.project.auth.activities.record(
        self.parent, str(tag.id), AuthActivityAction.CREATE, metadata
    )

The actor is the caller of the metadata and its session; the server doing a
thing by itself acts as ``auth.system``, the caller of
:meth:`~ingot_auth.operations.AuthCallersProvider.get_auth_system`, in a run
of its own.
"""

__all__ = (
    "AuthActivitiesAuditorsGroup",
    "AuthActivitiesUnit",
    "AuthActivityContext",
    "AuthActivitySlicesUnit",
    "AuthListActivitiesOperation",
    "AuthListActivitiesParameters",
    "AuthStrictActivityFailure",
    "AuthSwallowActivityFailure",
    "BaseAuthActivityFailure",
)

import dataclasses
import datetime
import typing as t

from ingots.defaults.operations import (
    OperationMetadata,
    OperationsOwner,
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Entity, Factory, Slot, Unit

from ingot_auth.access.groups import AuthGroupsOwner
from ingot_auth.caches import AuthCaller
from ingot_auth.storages import AuthActivityAction, AuthActivityRecord

from .failures import (
    AuthStrictActivityFailure,
    AuthSwallowActivityFailure,
    BaseAuthActivityFailure,
)
from .groups import AuthActivitiesAuditorsGroup
from .slices import AuthActivitySlicesUnit
from .data import AuthActivityContext
from .operations import AuthListActivitiesOperation, AuthListActivitiesParameters

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthActivitiesUnit(AuthGroupsOwner, OperationsOwner, Unit):
    """
    The activity log: :meth:`record`, which the operations of the auth call,
    the strategy of a failure to write it in the slot ``failure``, none by
    default, which the project declares, its slices, ``slices``, and the
    read of it by the auditors, ``auth.activities.grp_auditors``, a slice at
    a time; the slicing is of its storage.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of the log, the full name of its unit,
        ``auth.activities``: each kept for good. ``auth.activities.grp_auditors``
        grants the reading of it.
        """

        CAN_READ = 1 << 0

    project: "AuthProject"

    grp_auditors = Slot(AuthActivitiesAuditorsGroup)

    permissions = PermissionsSlot(Flags)

    failure = Slot(BaseAuthActivityFailure)  # type: ignore[type-abstract]

    slices = Slot(AuthActivitySlicesUnit)

    op_list = Factory(AuthListActivitiesOperation)

    @t.final
    async def record(
        self,
        owner: Entity,
        entity_uid: str,
        action: AuthActivityAction,
        metadata: OperationMetadata,
        *,
        context: AuthActivityContext | None = None,
    ) -> None:
        """
        Records a change of state of an entity of a unit, ``owner``, whose full
        name is the type of the entity, by the caller of the metadata, in its
        run, in the transaction open if one is. A failure to write it is for
        the strategy in the slot ``failure``.
        """
        caller = metadata.caller
        record = AuthActivityRecord(
            who=caller.uid,
            session_uid=caller.session_uid if isinstance(caller, AuthCaller) else None,
            action=action,
            entity_type=owner.full_name,
            entity_uid=entity_uid,
            context=_build_context(context),
            run_uid=metadata.run_uid,
            when=self._get_now(),
        )
        try:
            await self.slices.get_archive().append(record.when, record)
        except Exception as error:
            self.failure.handle(error, record)

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)


def _build_context(context: AuthActivityContext | None) -> dict[str, object]:
    if context is None:
        return {}
    return t.cast("dict[str, object]", _build_value(dataclasses.asdict(context)))


def _build_value(value: object) -> object:
    # the plain values a storage keeps: a key a text, a tuple a list, a set a
    # sorted one
    if isinstance(value, dict):
        return {str(key): _build_value(item) for key, item in value.items()}
    if isinstance(value, (frozenset, set)):
        return [_build_value(item) for item in sorted(value)]
    if isinstance(value, (list, tuple)):
        return [_build_value(item) for item in value]
    return value
