import math
from typing import Optional

from app.models import ComparisonContext, KpiMetrics, Process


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
        raise ValueError("Числа выходят за допустимые пределы расчёта")

    return KpiMetrics(
        active_minutes=active_minutes,
        waiting_minutes=waiting_minutes,
        cycle_minutes=cycle_minutes,
        monthly_labor_hours=monthly_labor_hours,
        monthly_labor_cost_rub=monthly_labor_cost_rub,
        monthly_volume=volume,
        hourly_cost_rub=rate,
    )
