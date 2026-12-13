# this_file: src/clitwy/backends/graphql.py
"""Pin public GraphQL endpoints and discover their commands through mcp2cli."""

import sys

from clitwy.backends import mcp2cli_adapter as adapter
from clitwy.backends.common import PinnedBackend
from clitwy.core.models import GraphQLInstall, Provider
from clitwy.core.paths import home
from clitwy.openapi.native import blocked
from clitwy.openapi.state import valid_url


def endpoint(provider: Provider) -> str:
    if not isinstance(provider.install, GraphQLInstall) or not valid_url(provider.install.url, base=True):
        raise ValueError("Expected a public GraphQL endpoint")
    return provider.install.url


class GraphQLBackend(PinnedBackend):
    id = "graphql"

    pin = staticmethod(endpoint)

    def command(self, provider: Provider) -> list[str]:
        return [sys.executable, "-m", "clitwy.backends.graphql", endpoint(provider)]


if __name__ == "__main__":
    adapter.configure(home() / "graphql/cache", home() / "graphql/config")
    options, operation = adapter.split_args(sys.argv[2:])
    if any(blocked(arg) for arg in options) or (operation and operation[0].startswith("@")):
        sys.exit("A GraphQL provider only accepts its configured endpoint")
    adapter.invoke(["--graphql", *sys.argv[1:]], "graphql")
