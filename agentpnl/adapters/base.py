"""Abstract base adapter interface for data source integrations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


class AdapterError(Exception):
    """A data source answered, but in a way the user has to act on."""


@dataclass
class NormalizedAgent:
    """Standardized agent record from any source."""

    agent_id: str
    agent_name: str
    agent_type: str = "default"
    cost_center: str = "general"
    source_platform: str = ""
    first_seen: str = ""
    last_seen: str = ""
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class NormalizedRun:
    """Standardized run record from any source."""

    run_id: str
    agent_id: str
    started_at: str
    ended_at: str | None = None
    status: str = "success"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    latency_ms: int = 0
    error_type: str | None = None
    source_trace_id: str = ""
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
        if self.total_tokens == 0 and (self.prompt_tokens or self.completion_tokens):
            self.total_tokens = self.prompt_tokens + self.completion_tokens


class BaseAdapter(ABC):
    """Abstract adapter that all data source integrations must implement."""

    source_platform: str = "unknown"

    @abstractmethod
    def test_connection(self) -> bool:
        """Verify that the data source is reachable and credentials are valid."""
        ...

    @abstractmethod
    def fetch_agents(self) -> list[NormalizedAgent]:
        """Retrieve all known agents from the source."""
        ...

    @abstractmethod
    def fetch_runs(
        self,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[NormalizedRun]:
        """Retrieve agent runs within the given time range."""
        ...
