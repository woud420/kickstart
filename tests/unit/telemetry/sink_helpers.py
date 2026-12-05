from dataclasses import dataclass, field

from src.model.dto.telemetry import TelemetryEnvelope


@dataclass
class InMemoryTelemetrySink:
    envelopes: list[TelemetryEnvelope] = field(default_factory=list)

    def record(self, envelope: TelemetryEnvelope) -> None:
        self.envelopes.append(envelope)
