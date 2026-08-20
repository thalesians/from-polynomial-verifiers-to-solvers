from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ComplexityCertificate:
    backend: str
    measure: str
    bound: str
    argument: str
    exactness: str

    def pretty(self) -> str:
        return (
            f"backend: {self.backend}\n"
            f"size measure: {self.measure}\n"
            f"time bound: {self.bound}\n"
            f"why polynomial: {self.argument}\n"
            f"exactness: {self.exactness}"
        )


@dataclass(frozen=True)
class CompileReport:
    selected_backend: str
    discovered_properties: tuple[str, ...]
    candidate_backends: tuple[str, ...]
    certificate: ComplexityCertificate
