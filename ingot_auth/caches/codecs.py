"""
The codecs of the items of the registries: an item as plain values, for a
backend of the cache that keeps text, a codec a type of item.
"""

__all__ = (
    "AuthAttrCodec",
    "AuthSessionAttrCodec",
    "AuthSessionPresetBindingCodec",
    "AuthSessionPresetCodec",
    "AuthTagCodec",
    "BaseAuthItemCodec",
)

import abc
import typing as t

from ingot_auth.storages import (
    AuthAttr,
    AuthAttrType,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    AuthTag,
)


class BaseAuthItemCodec[ItemType](abc.ABC):
    """
    An item of a registry as plain values, for a backend that keeps text: a
    codec a type of item, so that a key of it is never a computed name;
    stateless, passed as its class.
    """

    @classmethod
    @abc.abstractmethod
    def encode(cls, item: ItemType) -> dict[str, object]:
        raise NotImplementedError(f"{cls.__qualname__}.encode")

    @classmethod
    @abc.abstractmethod
    def decode(cls, value: dict[str, t.Any]) -> ItemType:
        raise NotImplementedError(f"{cls.__qualname__}.decode")


class AuthTagCodec(BaseAuthItemCodec[AuthTag]):
    @t.override
    @classmethod
    def encode(cls, item: AuthTag) -> dict[str, object]:
        return {"uid": item.uid, "name": item.name}

    @t.override
    @classmethod
    def decode(cls, value: dict[str, t.Any]) -> AuthTag:
        return AuthTag(uid=value["uid"], name=value["name"])


class AuthAttrCodec(BaseAuthItemCodec[AuthAttr]):
    @t.override
    @classmethod
    def encode(cls, item: AuthAttr) -> dict[str, object]:
        return {"uid": item.uid, "name": item.name, "type": item.type.value}

    @t.override
    @classmethod
    def decode(cls, value: dict[str, t.Any]) -> AuthAttr:
        return AuthAttr(
            uid=value["uid"], name=value["name"], type=AuthAttrType(value["type"])
        )


class AuthSessionAttrCodec(BaseAuthItemCodec[AuthSessionAttr]):
    @t.override
    @classmethod
    def encode(cls, item: AuthSessionAttr) -> dict[str, object]:
        return {
            "uid": item.uid,
            "name": item.name,
            "type": item.type.value,
            "source": item.source.value,
        }

    @t.override
    @classmethod
    def decode(cls, value: dict[str, t.Any]) -> AuthSessionAttr:
        return AuthSessionAttr(
            uid=value["uid"],
            name=value["name"],
            type=AuthAttrType(value["type"]),
            source=AuthSessionAttrSource(value["source"]),
        )


class AuthSessionPresetCodec(BaseAuthItemCodec[AuthSessionPreset]):
    @t.override
    @classmethod
    def encode(cls, item: AuthSessionPreset) -> dict[str, object]:
        return {"uid": item.uid, "name": item.name}

    @t.override
    @classmethod
    def decode(cls, value: dict[str, t.Any]) -> AuthSessionPreset:
        return AuthSessionPreset(uid=value["uid"], name=value["name"])


class AuthSessionPresetBindingCodec(BaseAuthItemCodec[AuthSessionPresetBinding]):
    @t.override
    @classmethod
    def encode(cls, item: AuthSessionPresetBinding) -> dict[str, object]:
        return {
            "preset_uid": item.preset_uid,
            "attr_uid": item.attr_uid,
            "required": item.required,
        }

    @t.override
    @classmethod
    def decode(cls, value: dict[str, t.Any]) -> AuthSessionPresetBinding:
        return AuthSessionPresetBinding(
            preset_uid=value["preset_uid"],
            attr_uid=value["attr_uid"],
            required=value["required"],
        )
