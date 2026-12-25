from pathlib import Path
import json
import os

import pytest

from referencing import Registry
from referencing.exceptions import Unresolvable
import referencing.jsonschema


class SuiteNotFound(Exception):
    def __str__(self):  # pragma: no cover
        return (
            "Cannot find the referencing suite. "
            "Set the REFERENCING_SUITE environment variable to the path to "
            "the suite, or run the test suite from alongside a full checkout "
            "of the git repository."
        )


if "REFERENCING_SUITE" in os.environ:  # pragma: no cover
    SUITE = Path(os.environ["REFERENCING_SUITE"]) / "tests"
else:
    SUITE = Path(__file__).parent.parent.parent / "suite/tests"
if not SUITE.is_dir():  # pragma: no cover
    raise SuiteNotFound()
DIALECT_IDS = json.loads(SUITE.joinpath("specifications.json").read_text())

XFAILS = {
    "rfc3986-normalization-on-insertion": (
        lambda test: (
            not test.get("error")
            and test["ref"] != "http://example.com/id/case-insensitive-scheme"
        ),
        "APIs need to change for proper URL support.",
    ),
    "rfc3986-normalization-on-retrieval": (
        lambda test: not test.get("error"),
        "APIs need to change for proper URL support.",
    ),
    "nested-absolute-id": (
        lambda test: test["ref"] == "http://example.com/a/c/d",
        "urllib.parse.urljoin does not remove dot segments on absolute URIs.",
    ),
    "relative-uri-resolution": (
        lambda test: test["ref"] == "http://example.com/a/./b/../g",
        "urllib.parse.urljoin does not remove dot segments on absolute URIs.",
    ),
    "external-absolute-uri-with-different-id": (
        lambda test: test["ref"] == "http://example.com/retrieval",
        "Canonical base URI is not yet propagated on lookup.",
    ),
    "relative-root-id": (
        lambda test: test["ref"] == "http://example.com/a/b",
        "Canonical base URI is not yet propagated on lookup.",
    ),
    "ignored-siblings": (
        lambda test: (
            test["ref"]
            in {"#ignored-anchor", "http://example.com/ignored-sub"}
        ),
        "Legacy $ref siblings are not yet ignored when crawling.",
    ),
    "keywords-dependencies-array": (
        None,
        "Mixed dependencies values are not yet crawled properly.",
    ),
    "keywords-dependencies-string": (
        None,
        "Mixed dependencies values are not yet crawled properly.",
    ),
    "bad-future-definitions": (
        None,
        "Draft 3 does not have a definitions keyword.",
    ),
    "keywords-disallow": (
        None,
        "Draft 3 disallow union subschemas are not yet crawled.",
    ),
    "keywords-extends-object": (
        None,
        "Draft 3 object-valued extends is not yet crawled.",
    ),
    "keywords-type": (
        None,
        "Draft 3 type union subschemas are not yet crawled.",
    ),
}


def _xfail_reason(test_path, test):
    entry = XFAILS.get(test_path.stem)
    if entry is None:
        return None
    matches, reason = entry
    return reason if matches is None or matches(test) else None


def _load_suite():
    for test_path in sorted(SUITE.glob("*/**/*.json")):
        relative = test_path.relative_to(SUITE)
        dialect_id = DIALECT_IDS[relative.parts[0]]
        specification = referencing.jsonschema.specification_with(dialect_id)
        loaded = json.loads(test_path.read_text())
        registry = Registry().with_resources(
            (uri, specification.create_resource(contents))
            for uri, contents in loaded["registry"].items()
        )
        file_id = "-".join(relative.with_suffix("").parts)
        for index, test in enumerate(loaded["tests"]):
            reason = _xfail_reason(test_path, test)
            yield pytest.param(
                registry,
                test,
                id=f"{file_id}-{index}:{test['ref']}",
                marks=(
                    pytest.mark.xfail(reason=reason, strict=True)
                    if reason is not None
                    else ()
                ),
            )


@pytest.mark.parametrize("registry, test", list(_load_suite()))
def test_referencing_suite(registry, test):
    resolver = registry.resolver(base_uri=test.get("base_uri", ""))
    step = test
    while step is not None:
        if step.get("error"):
            with pytest.raises(Unresolvable):
                resolver.lookup(step["ref"])
            return
        resolved = resolver.lookup(step["ref"])
        assert resolved.contents == step["target"]
        resolver = resolved.resolver
        step = step.get("then")
