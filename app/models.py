from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Step:
    step_id: str
    name: str
    role: str
    action_type: str
    processing_min: float
    waiting_min: float
    automation_policy: str
    next_steps: tuple[str, ...]
    error_rate: Optional[float] = None
    description: Optional[str] = None
    technology: Optional[str] = None
    rationale: Optional[str] = None
    processing_assumption: Optional[str] = None
    waiting_assumption: Optional[str] = None
    human_control: Optional[str] = None

    def to_dict(self) -> dict:
        data = {
            "step_id": self.step_id,
            "name": self.name,
            "role": self.role,
            "action_type": self.action_type,
            "processing_min": self.processing_min,
            "waiting_min": self.waiting_min,
            "automation_policy": self.automation_policy,
            "next_steps": list(self.next_steps),
        }
        if self.error_rate is not None:
            data["error_rate"] = self.error_rate
        if self.description is not None:
            data["description"] = self.description
        if self.technology is not None:
            data["technology"] = self.technology
        if self.rationale is not None:
            data["rationale"] = self.rationale
        if self.processing_assumption is not None:
            data["processing_assumption"] = self.processing_assumption
        if self.waiting_assumption is not None:
            data["waiting_assumption"] = self.waiting_assumption
        if self.human_control is not None:
            data["human_control"] = self.human_control
        return data


@dataclass(frozen=True)
class Process:
    process_id: str
    name: str
    monthly_volume: int
    hourly_cost_rub: float
    steps: tuple[Step, ...]
    description: Optional[str] = None

    def get_step(self, step_id: str) -> Optional[Step]:
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None

    def to_dict(self) -> dict:
        data = {
            "process_id": self.process_id,
            "name": self.name,
            "monthly_volume": self.monthly_volume,
            "hourly_cost_rub": self.hourly_cost_rub,
            "steps": [step.to_dict() for step in self.steps],
        }
        if self.description is not None:
            data["description"] = self.description
        return data


@dataclass(frozen=True)
class ComparisonContext:
    monthly_volume: Optional[int] = None
    hourly_cost_rub: Optional[float] = None

    def to_dict(self) -> dict:
        data = {}
        if self.monthly_volume is not None:
            data["monthly_volume"] = self.monthly_volume
        if self.hourly_cost_rub is not None:
            data["hourly_cost_rub"] = self.hourly_cost_rub
        return data


@dataclass(frozen=True)
class StepOverride:
    step_id: str
    technology: str
    rationale: str
    processing_min: Optional[float] = None
    processing_factor: Optional[float] = None
    waiting_min: Optional[float] = None
    waiting_factor: Optional[float] = None
    processing_assumption: Optional[str] = None
    waiting_assumption: Optional[str] = None
    human_control: Optional[str] = None


@dataclass(frozen=True)
class ToBeScenario:
    scenario_id: str
    process_id: str
    name: str
    step_overrides: tuple[StepOverride, ...]
    note: Optional[str] = None
    comparison_context: Optional[ComparisonContext] = None


@dataclass(frozen=True)
class ValidationErrorItem:
    field: str
    message: str
    code: str

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "message": self.message,
            "code": self.code,
        }


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    errors: tuple[ValidationErrorItem, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_dict() for error in self.errors],
        }


@dataclass(frozen=True)
class KpiMetrics:
    active_minutes: float
    waiting_minutes: float
    cycle_minutes: float
    monthly_labor_hours: float
    monthly_labor_cost_rub: float
    monthly_volume: int
    hourly_cost_rub: float

    def indicators(self) -> dict:
        return {
            "active_minutes": self.active_minutes,
            "waiting_minutes": self.waiting_minutes,
            "cycle_minutes": self.cycle_minutes,
            "monthly_labor_hours": self.monthly_labor_hours,
            "monthly_labor_cost_rub": self.monthly_labor_cost_rub,
        }

    def to_dict(self) -> dict:
        return {
            **self.indicators(),
            "monthly_volume": self.monthly_volume,
            "hourly_cost_rub": self.hourly_cost_rub,
        }


@dataclass(frozen=True)
class KpiDelta:
    active_saved_per_case_min: float
    waiting_saved_per_case_min: float
    cycle_saved_per_case_min: float
    monthly_labor_hours_saved: float
    gross_labor_saving_rub_per_month: float
    active_reduction_percent: Optional[float]
    cycle_reduction_percent: Optional[float]

    def to_dict(self) -> dict:
        return {
            "active_saved_per_case_min": self.active_saved_per_case_min,
            "waiting_saved_per_case_min": self.waiting_saved_per_case_min,
            "cycle_saved_per_case_min": self.cycle_saved_per_case_min,
            "monthly_labor_hours_saved": self.monthly_labor_hours_saved,
            "gross_labor_saving_rub_per_month": self.gross_labor_saving_rub_per_month,
            "active_reduction_percent": self.active_reduction_percent,
            "cycle_reduction_percent": self.cycle_reduction_percent,
        }


@dataclass(frozen=True)
class KpiComparison:
    as_is: KpiMetrics
    to_be: KpiMetrics
    delta: KpiDelta
    is_custom_context: bool

    def to_dict(self) -> dict:
        return {
            "as_is": self.as_is.to_dict(),
            "to_be": self.to_be.to_dict(),
            "delta": self.delta.to_dict(),
            "is_custom_context": self.is_custom_context,
        }
