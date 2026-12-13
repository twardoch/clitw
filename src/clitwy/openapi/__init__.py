# this_file: src/clitwy/openapi/__init__.py
"""Install OpenAPI command wrappers and run read-only integration checks."""

from ._catalog import catalog

__all__ = ["catalog", "cli_install", "cli_try"]


def cli_install(argv: list[str]) -> int:
    from clitwy.backends.openapi import OpenAPIBackend

    return OpenAPIBackend.cli_install(argv)


def cli_try(argv: list[str]) -> int:
    from clitwy.backends.openapi import OpenAPIBackend

    return OpenAPIBackend.cli_try(argv)
