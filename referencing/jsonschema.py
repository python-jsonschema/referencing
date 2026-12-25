"""
Referencing implementations for JSON Schema specs (historic & current).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence, Set
from typing import Any, TypeVar

from attrs import evolve

from referencing import Anchor, Registry, Resource, Specification, exceptions
from referencing._attrs import frozen
from referencing._core import (
    _UNSET,  # type: ignore[reportPrivateUsage]
    Resolved as _Resolved,
    Resolver as _Resolver,
    _Unset,  # type: ignore[reportPrivateUsage]
)
from referencing.typing import URI, Anchor as AnchorType, Mapping

#: A JSON Schema which is a JSON object
ObjectSchema = Mapping[str, Any]

#: A JSON Schema of any kind
Schema = bool | ObjectSchema

#: A Resource whose contents are JSON Schemas
SchemaResource = Resource[Schema]

#: A JSON Schema Registry
SchemaRegistry = Registry[Schema]

#: The empty JSON Schema Registry
EMPTY_REGISTRY: SchemaRegistry = Registry()


@frozen
class UnknownDialect(Exception):
    """
    A dialect identifier was found for a dialect unknown by this library.

    If it's a custom ("unofficial") dialect, be sure you've registered it.
    """

    uri: URI


def _dollar_id(contents: Schema) -> URI | None:
    if isinstance(contents, bool):
        return
    return contents.get("$id")


def _legacy_dollar_id(contents: Schema) -> URI | None:
    if isinstance(contents, bool):
        return
    id = contents.get("$id")
    if id is not None and not id.startswith("#"):
        return id


def _legacy_id(contents: ObjectSchema) -> URI | None:
    id = contents.get("id")
    if id is not None and not id.startswith("#"):
        return id


def _anchor(
    specification: Specification[Schema],
    contents: Schema,
) -> Iterable[AnchorType[Schema]]:
    if isinstance(contents, bool):
        return
    anchor = contents.get("$anchor")
    if anchor is not None:
        yield Anchor(
            name=anchor,
            resource=specification.create_resource(contents),
        )

    dynamic_anchor = contents.get("$dynamicAnchor")
    if dynamic_anchor is not None:
        yield DynamicAnchor(
            name=dynamic_anchor,
            resource=specification.create_resource(contents),
        )


def _anchor_2019(
    specification: Specification[Schema],
    contents: Schema,
) -> Iterable[Anchor[Schema]]:
    if isinstance(contents, bool):
        return []
    anchor = contents.get("$anchor")
    if anchor is None:
        return []
    return [
        Anchor(
            name=anchor,
            resource=specification.create_resource(contents),
        ),
    ]


def _legacy_anchor_in_dollar_id(
    specification: Specification[Schema],
    contents: Schema,
) -> Iterable[Anchor[Schema]]:
    if isinstance(contents, bool):
        return []
    id = contents.get("$id", "")
    if not id.startswith("#"):
        return []
    return [
        Anchor(
            name=id[1:],
            resource=specification.create_resource(contents),
        ),
    ]


def _legacy_anchor_in_id(
    specification: Specification[ObjectSchema],
    contents: ObjectSchema,
) -> Iterable[Anchor[ObjectSchema]]:
    id = contents.get("id", "")
    if not id.startswith("#"):
        return []
    return [
        Anchor(
            name=id[1:],
            resource=specification.create_resource(contents),
        ),
    ]


def _subresources_of(
    in_value: Set[str] = frozenset(),
    in_subvalues: Set[str] = frozenset(),
    in_subarray: Set[str] = frozenset(),
    in_value_or_array: Set[str] = frozenset(),
    subschema: type[Any] | tuple[type[Any], ...] = (Mapping, bool),
) -> Callable[[Any], Iterable[Any]]:
    """
    Create a callable returning JSON Schema specification-style subschemas.

    Relies on specifying the set of keywords containing subschemas in their
    values, in a subobject's values, in a subarray, or in either a value or a
    subarray.
    """

    def subresources_of(contents: Schema) -> Iterable[Any]:
        if isinstance(contents, bool):
            return
        for each in in_value:
            if each in contents:
                value = contents[each]
                if isinstance(value, subschema):
                    yield value
        for each in in_subarray:
            if each in contents:
                value = contents[each]
                if isinstance(value, Sequence) and not isinstance(value, str):
                    for item in value:  # type: ignore[reportUnknownVariableType]
                        if isinstance(item, subschema):
                            yield item
        for each in in_subvalues:
            if each in contents:
                for value in contents[each].values():
                    if isinstance(value, subschema):
                        yield value
        for each in in_value_or_array:
            if each in contents:
                value = contents[each]
                if isinstance(value, Sequence):
                    yield from value
                else:
                    yield value

    return subresources_of


def _maybe_in_subresource(
    in_value: Set[str] = frozenset(),
    in_subvalues: Set[str] = frozenset(),
    in_subarray: Set[str] = frozenset(),
    in_value_or_array: Set[str] = frozenset(),
):
    in_child = in_subvalues | in_subarray

    def maybe_in_subresource(
        segments: Sequence[int | str],
        resolver: _Resolver[Any],
        subresource: Resource[Any],
    ) -> _Resolver[Any]:
        if not isinstance(subresource.contents, Mapping):
            return resolver

        index = 0
        while index < len(segments):
            segment = segments[index]
            if segment in in_value:
                index += 1
            elif segment in in_value_or_array:
                index += 1
                if index < len(segments) and isinstance(segments[index], int):
                    index += 1
            elif segment in in_child and index + 1 < len(segments):
                index += 2
            else:
                return resolver
        return resolver.in_subresource(subresource)

    return maybe_in_subresource


_S = TypeVar("_S", bound=Schema)


def _specification(
    *,
    name: str,
    id_of: Callable[[_S], URI | None],
    anchors_in: Callable[[Specification[_S], _S], Iterable[AnchorType[_S]]],
    in_value: Set[str] = frozenset(),
    in_subvalues: Set[str] = frozenset(),
    in_subarray: Set[str] = frozenset(),
    in_value_or_array: Set[str] = frozenset(),
    subschema: type[Any] | tuple[type[Any], ...] = (Mapping, bool),
) -> Specification[_S]:
    return Specification(
        name=name,
        id_of=id_of,
        anchors_in=anchors_in,
        subresources_of=_subresources_of(
            in_value=in_value,
            in_subvalues=in_subvalues,
            in_subarray=in_subarray,
            in_value_or_array=in_value_or_array,
            subschema=subschema,
        ),
        maybe_in_subresource=_maybe_in_subresource(
            in_value=in_value,
            in_subvalues=in_subvalues,
            in_subarray=in_subarray,
            in_value_or_array=in_value_or_array,
        ),
    )


def _without_ref_siblings(
    specification: Specification[_S],
) -> Specification[_S]:
    """
    Wrap a specification so keywords alongside ``$ref`` are ignored.
    """

    def id_of(contents: _S) -> URI | None:
        if not isinstance(contents, bool) and "$ref" in contents:
            return None
        return specification.id_of(contents)

    def anchors_in(
        spec: Specification[_S],
        contents: _S,
    ) -> Iterable[AnchorType[_S]]:
        if not isinstance(contents, bool) and "$ref" in contents:
            return ()
        return specification._anchors_in(spec, contents)  # type: ignore[reportPrivateUsage]

    def subresources_of(contents: _S) -> Iterable[_S]:
        if not isinstance(contents, bool) and "$ref" in contents:
            return ()
        return specification.subresources_of(contents)

    return evolve(
        specification,
        id_of=id_of,
        anchors_in=anchors_in,
        subresources_of=subresources_of,
    )


#: JSON Schema draft 2020-12
DRAFT202012 = _specification(
    name="draft2020-12",
    id_of=_dollar_id,
    anchors_in=_anchor,
    in_value={
        "additionalProperties",
        "contains",
        "contentSchema",
        "else",
        "if",
        "items",
        "not",
        "propertyNames",
        "then",
        "unevaluatedItems",
        "unevaluatedProperties",
    },
    in_subarray={"allOf", "anyOf", "oneOf", "prefixItems"},
    in_subvalues={
        "$defs",
        "definitions",
        "dependentSchemas",
        "patternProperties",
        "properties",
    },
)
#: JSON Schema draft 2019-09
DRAFT201909 = _specification(
    name="draft2019-09",
    id_of=_dollar_id,
    anchors_in=_anchor_2019,
    in_value={
        "additionalItems",
        "additionalProperties",
        "contains",
        "contentSchema",
        "else",
        "if",
        "not",
        "propertyNames",
        "then",
        "unevaluatedItems",
        "unevaluatedProperties",
    },
    in_subarray={"allOf", "anyOf", "oneOf"},
    in_subvalues={
        "$defs",
        "definitions",
        "dependentSchemas",
        "patternProperties",
        "properties",
    },
    in_value_or_array={"items"},
)
#: JSON Schema draft 7
DRAFT7 = _without_ref_siblings(
    _specification(
        name="draft-07",
        id_of=_legacy_dollar_id,
        anchors_in=_legacy_anchor_in_dollar_id,
        in_value={
            "additionalItems",
            "additionalProperties",
            "contains",
            "else",
            "if",
            "not",
            "propertyNames",
            "then",
        },
        in_subarray={"allOf", "anyOf", "oneOf"},
        in_subvalues={
            "definitions",
            "dependencies",
            "patternProperties",
            "properties",
        },
        in_value_or_array={"items"},
    ),
)
#: JSON Schema draft 6
DRAFT6 = _without_ref_siblings(
    _specification(
        name="draft-06",
        id_of=_legacy_dollar_id,
        anchors_in=_legacy_anchor_in_dollar_id,
        in_value={
            "additionalItems",
            "additionalProperties",
            "contains",
            "not",
            "propertyNames",
        },
        in_subarray={"allOf", "anyOf", "oneOf"},
        in_subvalues={
            "definitions",
            "dependencies",
            "patternProperties",
            "properties",
        },
        in_value_or_array={"items"},
    ),
)
#: JSON Schema draft 4
DRAFT4 = _without_ref_siblings(
    _specification(
        name="draft-04",
        id_of=_legacy_id,
        anchors_in=_legacy_anchor_in_id,
        in_value={"additionalItems", "additionalProperties", "not"},
        in_subarray={"allOf", "anyOf", "oneOf"},
        in_subvalues={
            "definitions",
            "dependencies",
            "patternProperties",
            "properties",
        },
        in_value_or_array={"items"},
        subschema=Mapping,
    ),
)
#: JSON Schema draft 3
DRAFT3 = _without_ref_siblings(
    _specification(
        name="draft-03",
        id_of=_legacy_id,
        anchors_in=_legacy_anchor_in_id,
        in_value={"additionalItems", "additionalProperties"},
        in_subarray={"disallow", "type"},
        in_subvalues={"dependencies", "patternProperties", "properties"},
        in_value_or_array={"extends", "items"},
        subschema=Mapping,
    ),
)


_SPECIFICATIONS: Registry[Specification[Schema]] = Registry(
    {
        dialect_id: Resource.opaque(specification)
        for dialect_id, specification in [
            ("https://json-schema.org/draft/2020-12/schema", DRAFT202012),
            ("https://json-schema.org/draft/2019-09/schema", DRAFT201909),
            ("http://json-schema.org/draft-07/schema", DRAFT7),
            ("http://json-schema.org/draft-06/schema", DRAFT6),
            ("http://json-schema.org/draft-04/schema", DRAFT4),
            ("http://json-schema.org/draft-03/schema", DRAFT3),
        ]
    },
)


def specification_with(
    dialect_id: URI,
    default: Specification[Any] | _Unset = _UNSET,
) -> Specification[Any]:
    """
    Retrieve the `Specification` with the given dialect identifier.

    Raises:

        `UnknownDialect`

            if the given ``dialect_id`` isn't known

    """
    resource = _SPECIFICATIONS.get(dialect_id.rstrip("#"))
    if resource is not None:
        return resource.contents
    if default is _UNSET:
        raise UnknownDialect(dialect_id)
    return default


@frozen
class DynamicAnchor:
    """
    Dynamic anchors, introduced in draft 2020.
    """

    name: str
    resource: SchemaResource

    def resolve(self, resolver: _Resolver[Schema]) -> _Resolved[Schema]:
        """
        Resolve this anchor dynamically.
        """
        last = self.resource
        last_uri: URI | None = None
        for uri, registry in resolver.dynamic_scope():
            try:
                anchor = registry.anchor(uri, self.name).value
            except exceptions.NoSuchAnchor:
                continue
            if isinstance(anchor, DynamicAnchor):
                last = anchor.resource
                last_uri = uri
        if last_uri is not None:
            resolver = evolve(resolver, base_uri=last_uri)
        return _Resolved(
            contents=last.contents,
            resolver=resolver,
        )


def lookup_recursive_ref(resolver: _Resolver[Schema]) -> _Resolved[Schema]:
    """
    Recursive references (via recursive anchors), present only in draft 2019.

    As per the 2019 specification (§ 8.2.4.2.1), only the ``#`` recursive
    reference is supported (and is therefore assumed to be the relevant
    reference).
    """
    resolved = resolver.lookup("#")
    if isinstance(resolved.contents, Mapping) and resolved.contents.get(
        "$recursiveAnchor",
    ):
        for uri, _ in resolver.dynamic_scope():
            next_resolved = resolver.lookup(uri)
            if not isinstance(
                next_resolved.contents,
                Mapping,
            ) or not next_resolved.contents.get("$recursiveAnchor"):
                break
            resolved = next_resolved
    return resolved
