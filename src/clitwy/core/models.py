# this_file: src/clitwy/core/models.py
"""Validated records shared by provider catalogs, services and frontends."""

import re
from typing import Annotated, Literal, Self
from uuid import uuid4

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, JsonValue, model_validator

Text = Annotated[str, Field(pattern=r"\S")]
PROFILE = r"\w([\w .-]*[\w-])?"
ProfileName = Annotated[str, Field(pattern=rf"^{PROFILE}$")]
EnvName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]
ProviderId = Annotated[str, Field(pattern=r"^[a-z]+:[a-zA-Z0-9_][a-zA-Z0-9._-]*$")]
NAME = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
NPM = rf"(@{NAME}/)?{NAME}"
BREW = rf"({NAME}/{NAME}/)?{NAME}"
BackendId = Literal["mcp", "openapi", "graphql", "opencli", "navidm", "clianything", "local"]
Options = dict[str, JsonValue]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Record):
    origin: Text
    commit: Text | None = None
    version: Text | None = None
    generated_at: AwareDatetime

    @model_validator(mode="after")
    def check_pin(self) -> Self:
        if not (self.commit or self.version):
            raise ValueError("Source needs a commit or version")
        return self


class AuthMethod(Record):
    kind: Literal["none", "api_key", "oauth", "browser_session", "custom"]
    env: EnvName | None = None
    flow: Literal["mcp2cli", "loopback-tool"] | None = None

    @model_validator(mode="after")
    def check_method(self) -> Self:
        if self.kind == "api_key" and not self.env:
            raise ValueError("API key needs an environment variable")
        if self.kind == "oauth" and not self.flow:
            raise ValueError("OAuth needs a flow")
        return self


class Setting(Record):
    name: EnvName
    description: str = ""
    secret: bool = False
    required: bool = False
    default: JsonValue = None


class Requirement(Record):
    kind: Literal["runtime", "app", "platform"]
    name: Text
    version: Text | None = None


class SkillSource(Record):
    kind: Literal["path", "url", "command", "generated"]
    value: Text | None = None

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if (self.kind == "generated") != (self.value is None):
            raise ValueError("Only generated skills omit the source value")
        return self


class LocalInstall(Record):
    backend: Literal["local"]
    command: Text
    args: list[str] = []


def _validate_url(value: str) -> str:
    # Preserve the original spelling, including absent trailing slashes.
    HttpUrl(value)
    return value


Endpoint = Annotated[str, AfterValidator(_validate_url)]


class MCPInstall(Record):
    backend: Literal["mcp"]
    url: Endpoint | None = None
    auth_mode: Literal["key", "oauth", "anonymous"] | None = None
    auth_env: EnvName | None = None
    auth_style: Text | None = None
    auth_headers: dict[Text, EnvName] = {}
    oauth: Options = {}
    read: list[str] = []
    protocol: Text | None = None
    command: Text | None = None
    args: list[str] = []

    @model_validator(mode="after")
    def check_transport(self) -> Self:
        if bool(self.url) == bool(self.command) or (self.url and self.args):
            raise ValueError("Specify a URL or a stdio command with optional arguments")
        return self


class OpenAPIInstall(Record):
    backend: Literal["openapi"]
    spec: Text
    base: str = ""
    auth: str = ""
    probe: Options = {}


class GraphQLInstall(Record):
    backend: Literal["graphql"]
    url: Endpoint


class OpenCLIInstall(Record):
    backend: Literal["opencli"]
    site: Text | None = None
    plugin: Text | None = None
    commands: list[Options] = []

    @model_validator(mode="after")
    def check_target(self) -> Self:
        if bool(self.site) == bool(self.plugin):
            raise ValueError("Specify one site or plugin")
        return self


class NpmInstall(Record):
    backend: Literal["navidm"]
    runtime: Literal["npm"]
    package: Annotated[str, Field(pattern=rf"^{NPM}$")]
    version: Text
    mode: Literal["npx", "global"] = "npx"


class ConnectorInstall(Record):
    backend: Literal["navidm"]
    runtime: Literal["go", "python"]
    repo: Text


class HarnessInstall(Record):
    backend: Literal["clianything"]
    kind: Literal["harness"]
    subdirectory: Annotated[str, Field(pattern=r"^[\w-]+(/[\w-]+)*$")]


class PackageInstall(Record):
    backend: Literal["clianything"]
    kind: Literal["package"]
    manager: Literal["npm", "uv", "pipx", "brew", "cargo"]
    package: Text

    @model_validator(mode="after")
    def check_package(self) -> Self:
        pattern = {"npm": NPM, "brew": BREW}.get(self.manager, NAME)
        if not re.fullmatch(pattern, self.package):
            raise ValueError(f"Invalid {self.manager} package name")
        return self


class ManualInstall(Record):
    backend: Literal["clianything"]
    kind: Literal["manual"]
    reason: Text


class BundleInstall(Record):
    backend: Literal["clianything"]
    kind: Literal["bundle"]
    members: list[ProviderId] = Field(min_length=1)


NavidmInstall = Annotated[NpmInstall | ConnectorInstall, Field(discriminator="runtime")]
CLIAnythingInstall = Annotated[
    HarnessInstall | PackageInstall | ManualInstall | BundleInstall, Field(discriminator="kind")
]
InstallSpec = Annotated[
    MCPInstall | OpenAPIInstall | GraphQLInstall | OpenCLIInstall | NavidmInstall | CLIAnythingInstall | LocalInstall,
    Field(discriminator="backend"),
]


class Provider(Record):
    id: ProviderId
    name: Text
    backend: BackendId
    kind: set[Literal["cli", "mcp"]] = Field(min_length=1)
    description: str = ""
    homepage: Text | None = None
    docs: Text | None = None
    tags: list[Text] = []
    category: Text | None = None
    license: Text | None = None
    source: Source
    auth: list[AuthMethod] = []
    settings: list[Setting] = []
    requires: list[Requirement] = []
    access: Literal["read", "write", "mixed"] | None = None
    install: InstallSpec
    skills: list[SkillSource] = []
    launchers: list[Text] = []
    legacy_names: list[Text] = []
    pricing: Options = {}
    health: Options = {}

    @model_validator(mode="after")
    def check_backend(self) -> Self:
        if self.install.backend != self.backend:
            raise ValueError("Install spec must match provider backend")
        if self.backend in {"opencli", "navidm", "clianything"} and not self.license:
            raise ValueError("Third-party catalogs require license metadata")
        return self


class SecretRef(Record):
    model_config = ConfigDict(frozen=True)
    path: Annotated[str, Field(pattern=rf"^clitwy/[a-z]+:[\w][\w.-]*/{PROFILE}/[A-Za-z_][A-Za-z0-9_]*$")]


class Profile(Record):
    provider_id: ProviderId
    name: ProfileName = "default"
    env: dict[EnvName, SecretRef | str] = {}
    oauth_dir: Text | None = None
    opencli_profile: Text | None = None
    options: Options = {}


class Exposure(Record):
    provider_id: ProviderId
    agent: Text
    profile: ProfileName = "default"
    mode: Literal["mcp", "skill", "both", "none"]


class RuntimeReport(Record):
    available: bool
    missing: list[Requirement] = []
    details: Options = {}


class AuthState(Record):
    state: Literal["authenticated", "unauthenticated", "expired", "unconfigured", "unknown", "none"]
    message: str = ""


class InstallState(Record):
    installed: bool
    version: Text | None = None
    auth: AuthState | None = None
    health: Options = {}


class RunResult(Record):
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    data: JsonValue = None


class ServeSpec(Record):
    command: Text
    args: list[str] = []
    env: dict[EnvName, str] = {}


class SkillDoc(Record):
    name: Text
    markdown: Text


class JobEvent(Record):
    model_config = ConfigDict(allow_inf_nan=False)

    kind: Literal["log", "progress", "prompt", "result"]
    message: str = ""
    data: JsonValue = None


class Job(Record):
    id: Text = Field(default_factory=lambda: uuid4().hex)
    kind: Text
    provider_id: ProviderId | None = None
    state: Literal["pending", "running", "succeeded", "failed", "cancelled"] = "pending"
    started: AwareDatetime | None = None
    finished: AwareDatetime | None = None
    events: list[JobEvent] = []
