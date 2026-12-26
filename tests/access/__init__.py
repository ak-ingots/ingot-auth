"""The access: an application of two addons, each granting by its groups."""

import typing as t

from ingots.defaults.operations import (
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.access.groups import AuthGroup, AuthGroupsOwner


class ShopAdminsGroup(AuthGroup):
    """In no slot: what the shop grants to a group of the application."""

    project: "AppProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        shop = self.project.shop.permissions
        return super()._get_permissions() | shop(shop.flags.CAN_REFUND)


class ShopBuyersGroup(AuthGroup):
    parent: "ShopUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        shop = self.parent.permissions
        return super()._get_permissions() | shop(shop.flags.CAN_BUY)


class ShopUnit(AuthGroupsOwner, OperationsOwner):
    class Flags(PermissionFlags):
        CAN_BUY = 1 << 0
        CAN_REFUND = 1 << 1

    permissions = PermissionsSlot(Flags)
    grp_buyers = Slot(ShopBuyersGroup)


class ArticlesAdminsGroup(AuthGroup):
    """In no slot, as that of the shop."""

    project: "AppProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        articles = self.project.articles.permissions
        return super()._get_permissions() | articles(articles.flags.CAN_READ)


class ArticlesEditorsGroup(AuthGroup):
    parent: "ArticlesUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        articles = self.parent.permissions
        return super()._get_permissions() | articles(articles.flags.CAN_PUBLISH)


class ArticlesUnit(AuthGroupsOwner, OperationsOwner):
    class Flags(PermissionFlags):
        CAN_READ = 1 << 0
        CAN_PUBLISH = 1 << 1

    permissions = PermissionsSlot(Flags)
    grp_editors = Slot(ArticlesEditorsGroup)


class AppAdminsGroup(ShopAdminsGroup, ArticlesAdminsGroup):
    """What both addons grant, and the members, of the application."""

    @t.override
    def _get_permissions(self) -> Permissions:
        members = self.project.auth.access.members.permissions
        return super()._get_permissions() | members(
            members.flags.CAN_ADD, members.flags.CAN_REMOVE
        )


class AppUnit(AuthGroupsOwner):
    grp_admins = Slot(AppAdminsGroup)


class AppProject(AuthMemoryProject):
    shop = Slot(ShopUnit)
    articles = Slot(ArticlesUnit)
    app = Slot(AppUnit)
