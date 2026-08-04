from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ForkagerError(Exception):
    code: str
    message: str
    status: int | None = None
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__init__(self.message)

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.status is not None:
            result["provider_status"] = self.status
        if self.details:
            result["details"] = self.details
        return result


class InputError(ForkagerError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_input", message)


class GitHubAPIError(ForkagerError):
    pass
