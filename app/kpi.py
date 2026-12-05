import math
from typing import Optional

from app.models import (
    ComparisonContext,
    KpiComparison,
    KpiDelta,
    KpiMetrics,
    Process,
    ToBeScenario,
)
from app.scenario import apply_scenario


class KpiRangeError(ValueError):
    """The projected times or costs exceed the supported numeric range."""


def resolve_context(
    process: Process,
    comparison_context: Optional[ComparisonContext] = None,
) -> tuple[int, float, bool]:
    monthly_volume = process.monthly_volume
    hourly_cost_rub = process.hourly_cost_rub
    is_custom = False

    if comparison_context is not None:
        if comparison_context.monthly_volume is not None:
            monthly_volume = comparison_context.monthly_volume
            if monthly_volume != process.monthly_volume:
                is_custom = True
        if comparison_context.hourly_cost_rub is not None:
            hourly_cost_rub = comparison_context.hourly_cost_rub
            if hourly_cost_rub != process.hourly_cost_rub:
                is_custom = True

    return monthly_volume, hourly_cost_rub, is_custom


def calculate_kpi(
    process: Process,
    monthly_volume: Optional[int] = None,
    hourly_cost_rub: Optional[float] = None,
) -> KpiMetrics:
    volume = process.monthly_volume if monthly_volume is None else monthly_volume
    rate = process.hourly_cost_rub if hourly_cost_rub is None else hourly_cost_rub

    active_minutes = math.fsum(step.processing_min for step in process.steps)
    waiting_minutes = math.fsum(step.waiting_min for step in process.steps)
    return kpi_from_totals(active_minutes, waiting_minutes, volume, rate)


def kpi_from_totals(
    active_minutes: float,
    waiting_minutes: float,
    volume: int,
    rate: float,
) -> KpiMetrics:
    cycle_minutes = active_minutes + waiting_minutes
    monthly_labor_hours = volume * active_minutes / 60.0
    monthly_labor_cost_rub = monthly_labor_hours * rate

    values = (
        active_minutes,
        waiting_minutes,
        cycle_minutes,
        monthly_labor_hours,
        monthly_labor_cost_rub,
    )
    if not all(math.isfinite(value) for value in values):
        raise KpiRangeError("Числа выходят за допустимые пределы расчёта")

    return KpiMetrics(
        active_minutes=active_minutes,
        waiting_minutes=waiting_minutes,
        cycle_minutes=cycle_minutes,
        monthly_labor_hours=monthly_labor_hours,
        monthly_labor_cost_rub=monthly_labor_cost_rub,
        monthly_volume=volume,
        hourly_cost_rub=rate,
    )


def compare_kpi(
    as_is_process: Process,
    to_be_process: Process,
    comparison_context: Optional[ComparisonContext] = None,
) -> KpiComparison:
    volume, rate, is_custom = resolve_context(as_is_process, comparison_context)
    as_is_metrics = calculate_kpi(as_is_process, volume, rate)
    to_be_metrics = calculate_kpi(to_be_process, volume, rate)

    return KpiComparison(
        as_is=as_is_metrics,
        to_be=to_be_metrics,
        delta=metric_delta(as_is_metrics, to_be_metrics),
        is_custom_context=is_custom,
    )


def metric_delta(as_is_metrics: KpiMetrics, to_be_metrics: KpiMetrics) -> KpiDelta:
    active_saved = as_is_metrics.active_minutes - to_be_metrics.active_minutes
    waiting_saved = as_is_metrics.waiting_minutes - to_be_metrics.waiting_minutes
    cycle_saved = as_is_metrics.cycle_minutes - to_be_metrics.cycle_minutes
    hours_saved = as_is_metrics.monthly_labor_hours - to_be_metrics.monthly_labor_hours
    cost_saved = as_is_metrics.monthly_labor_cost_rub - to_be_metrics.monthly_labor_cost_rub

    active_reduction_percent = (
        active_saved / as_is_metrics.active_minutes * 100.0
        if as_is_metrics.active_minutes > 0
        else None
    )
    cycle_reduction_percent = (
        cycle_saved / as_is_metrics.cycle_minutes * 100.0
        if as_is_metrics.cycle_minutes > 0
        else None
    )

    if any(value is not None and not math.isfinite(value)
           for value in (active_reduction_percent, cycle_reduction_percent)):
        raise KpiRangeError("Числа выходят за допустимые пределы расчёта")

    return KpiDelta(
        active_saved_per_case_min=active_saved,
        waiting_saved_per_case_min=waiting_saved,
        cycle_saved_per_case_min=cycle_saved,
        monthly_labor_hours_saved=hours_saved,
        gross_labor_saving_rub_per_month=cost_saved,
        active_reduction_percent=active_reduction_percent,
        cycle_reduction_percent=cycle_reduction_percent,
    )


def evaluate_scenario(
    as_is_process: Process,
    scenario: Optional[ToBeScenario] = None,
    comparison_context: Optional[ComparisonContext] = None,
) -> KpiComparison:
    context = comparison_context
    if context is None and scenario is not None:
        context = scenario.comparison_context
    to_be_process = apply_scenario(as_is_process, scenario)
    return compare_kpi(as_is_process, to_be_process, context)
