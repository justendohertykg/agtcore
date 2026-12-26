"""Discover deployable agents under src/agents/ for AgentCore Runtime provisioning.

Runs at CDK synth time (including pipeline Synth) — parses each agent's
optional agent.yaml to decide which AgentCore features to create.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

MEMORY_STRATEGIES = frozenset(
    {"semantic", "user_preference", "summarization", "episodic"}
)
NETWORK_MODES = frozenset({"public", "sandbox"})
DEFAULT_MEMORY_STRATEGIES = ("semantic", "user_preference", "summarization")
DEFAULT_EXPIRATION_DAYS = 90


@dataclass(frozen=True)
class MemorySpec:
    expiration_days: int = DEFAULT_EXPIRATION_DAYS
    strategies: tuple[str, ...] = DEFAULT_MEMORY_STRATEGIES


@dataclass(frozen=True)
class CodeInterpreterSpec:
    network: str = "public"


@dataclass(frozen=True)
class BrowserSpec:
    network: str = "public"


@dataclass(frozen=True)
class AgentSpec:
    folder: str
    path: Path
    runtime_name: str
    construct_id: str
    sub_agents: list[str] = field(default_factory=list)
    memory: MemorySpec | None = None
    code_interpreter: CodeInterpreterSpec | None = None
    browser: BrowserSpec | None = None
    gateway: bool = False

    def subagent_env_key(self, dep_folder: str) -> str:
        """Env var name for a sibling Runtime ARN, e.g. researcher → SUBAGENT_RESEARCHER_ARN."""
        slug = re.sub(r"[^A-Za-z0-9]", "_", dep_folder).upper()
        return f"SUBAGENT_{slug}_ARN"


def _runtime_name(folder: str) -> str:
    """AgentCore runtime names: letters/digits only, prefixed."""
    body = re.sub(r"[^A-Za-z0-9]", "", folder)
    if not body:
        body = "agent"
    if body[0].isdigit():
        body = f"a{body}"
    name = f"agtcore{body}"
    return name[:48]


def _construct_id(folder: str) -> str:
    parts = re.split(r"[^A-Za-z0-9]+", folder)
    pascal = "".join(p[:1].upper() + p[1:] for p in parts if p)
    if not pascal:
        pascal = "Agent"
    if pascal[0].isdigit():
        pascal = f"A{pascal}"
    return pascal


def _feature_resource_name(runtime_name: str, suffix: str) -> str:
    """Build a ≤48-char AgentCore resource name from the runtime name + suffix."""
    # Names must start with a letter: [a-zA-Z][a-zA-Z0-9_]{0,47}
    base = re.sub(r"[^a-zA-Z0-9_]", "", runtime_name)
    if not base or not base[0].isalpha():
        base = f"a{base}" if base else "agent"
    name = f"{base}{suffix}"
    return name[:48]


def memory_resource_name(runtime_name: str) -> str:
    return _feature_resource_name(runtime_name, "Mem")


def code_interpreter_resource_name(runtime_name: str) -> str:
    return _feature_resource_name(runtime_name, "CI")


def browser_resource_name(runtime_name: str) -> str:
    return _feature_resource_name(runtime_name, "Br")


def _as_bool_enabled(raw: Any, *, key: str, folder: str) -> bool:
    if raw is True:
        return True
    if raw is False or raw is None:
        return False
    if isinstance(raw, dict):
        enabled = raw.get("enabled", True)
        if isinstance(enabled, bool):
            return enabled
        raise ValueError(
            f"agent {folder!r} agent.yaml {key}.enabled must be a boolean"
        )
    raise ValueError(
        f"agent {folder!r} agent.yaml {key} must be true/false or an object"
    )


def _parse_memory(raw: Any, *, folder: str) -> MemorySpec | None:
    if not _as_bool_enabled(raw, key="memory", folder=folder):
        return None
    if raw is True:
        return MemorySpec()
    assert isinstance(raw, dict)
    expiration = raw.get("expiration_days", DEFAULT_EXPIRATION_DAYS)
    if not isinstance(expiration, int) or expiration < 3 or expiration > 365:
        raise ValueError(
            f"agent {folder!r} agent.yaml memory.expiration_days "
            f"must be an int between 3 and 365"
        )
    strategies_raw = raw.get("strategies", list(DEFAULT_MEMORY_STRATEGIES))
    if not isinstance(strategies_raw, list) or not strategies_raw:
        raise ValueError(
            f"agent {folder!r} agent.yaml memory.strategies must be a non-empty list"
        )
    strategies: list[str] = []
    for item in strategies_raw:
        if not isinstance(item, str) or item not in MEMORY_STRATEGIES:
            raise ValueError(
                f"agent {folder!r} agent.yaml memory.strategies item {item!r} "
                f"must be one of {sorted(MEMORY_STRATEGIES)}"
            )
        if item not in strategies:
            strategies.append(item)
    return MemorySpec(expiration_days=expiration, strategies=tuple(strategies))


def _parse_network_feature(
    raw: Any,
    *,
    key: str,
    folder: str,
    allow_sandbox: bool,
) -> str | None:
    """Return network mode if enabled, else None."""
    if not _as_bool_enabled(raw, key=key, folder=folder):
        return None
    network = "public"
    if isinstance(raw, dict):
        network = raw.get("network", "public")
    if not isinstance(network, str):
        raise ValueError(
            f"agent {folder!r} agent.yaml {key}.network must be a string"
        )
    allowed = NETWORK_MODES if allow_sandbox else frozenset({"public"})
    if network not in allowed:
        raise ValueError(
            f"agent {folder!r} agent.yaml {key}.network {network!r} "
            f"must be one of {sorted(allowed)}"
        )
    return network


def _parse_code_interpreter(raw: Any, *, folder: str) -> CodeInterpreterSpec | None:
    network = _parse_network_feature(
        raw, key="code_interpreter", folder=folder, allow_sandbox=True
    )
    if network is None:
        return None
    return CodeInterpreterSpec(network=network)


def _parse_browser(raw: Any, *, folder: str) -> BrowserSpec | None:
    # Browser L2 supports public (VPC out of scope for v1).
    network = _parse_network_feature(
        raw, key="browser", folder=folder, allow_sandbox=False
    )
    if network is None:
        return None
    return BrowserSpec(network=network)


def _parse_gateway(raw: Any, *, folder: str) -> bool:
    return _as_bool_enabled(raw, key="gateway", folder=folder)


def _parse_sub_agents(data: dict[str, Any], *, folder: str) -> list[str]:
    raw = data.get("sub_agents", [])
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(
            f"agent {folder!r} agent.yaml sub_agents must be a list of folder names"
        )
    out: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(
                f"agent {folder!r} agent.yaml sub_agents entries must be non-empty strings"
            )
        name = item.strip()
        if name not in out:
            out.append(name)
    return out


def parse_agent_yaml(agent_yaml: Path, *, folder: str) -> dict[str, Any]:
    """Parse agent.yaml into feature fields. Missing file → empty defaults."""
    if not agent_yaml.is_file():
        return {
            "sub_agents": [],
            "memory": None,
            "code_interpreter": None,
            "browser": None,
            "gateway": False,
        }
    try:
        loaded = yaml.safe_load(agent_yaml.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"agent {folder!r} agent.yaml is invalid YAML: {exc}") from exc
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise ValueError(f"agent {folder!r} agent.yaml must be a mapping at the top level")

    unknown = set(loaded) - {
        "sub_agents",
        "memory",
        "code_interpreter",
        "browser",
        "gateway",
    }
    if unknown:
        raise ValueError(
            f"agent {folder!r} agent.yaml has unknown keys: {sorted(unknown)}"
        )

    return {
        "sub_agents": _parse_sub_agents(loaded, folder=folder),
        "memory": _parse_memory(loaded.get("memory"), folder=folder),
        "code_interpreter": _parse_code_interpreter(
            loaded.get("code_interpreter"), folder=folder
        ),
        "browser": _parse_browser(loaded.get("browser"), folder=folder),
        "gateway": _parse_gateway(loaded.get("gateway"), folder=folder),
    }


def discover_agents(repo_root: Path) -> list[AgentSpec]:
    """Return top-level src/agents/<name>/ folders that map to one Runtime each.

    Only immediate children of src/agents/ are considered. Nested packages
    (e.g. orchestrator/sub_agents/) are packaged into that Runtime's image —
    they are not separate AgentCore Runtimes.
    """
    agents_root = repo_root / "src" / "agents"
    if not agents_root.is_dir():
        return []

    specs: list[AgentSpec] = []
    for path in sorted(agents_root.iterdir()):
        if not path.is_dir() or path.name.startswith((".", "_")):
            continue
        if not (path / "Dockerfile").is_file() or not (path / "agent.py").is_file():
            continue
        folder = path.name
        features = parse_agent_yaml(path / "agent.yaml", folder=folder)
        specs.append(
            AgentSpec(
                folder=folder,
                path=path.resolve(),
                runtime_name=_runtime_name(folder),
                construct_id=_construct_id(folder),
                sub_agents=features["sub_agents"],
                memory=features["memory"],
                code_interpreter=features["code_interpreter"],
                browser=features["browser"],
                gateway=features["gateway"],
            )
        )

    by_folder = {s.folder: s for s in specs}
    for spec in specs:
        for dep in spec.sub_agents:
            if dep not in by_folder:
                raise ValueError(
                    f"agent {spec.folder!r} agent.yaml lists unknown sub_agent {dep!r}"
                )
            if dep == spec.folder:
                raise ValueError(
                    f"agent {spec.folder!r} cannot list itself as sub_agent"
                )
    return specs
