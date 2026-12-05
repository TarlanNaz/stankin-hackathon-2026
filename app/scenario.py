from app.models import Process, Step, StepOverride, ToBeScenario


def calculate_step_times(step: Step, override: StepOverride) -> tuple[float, float]:
    if override.processing_min is not None:
        processing_min = float(override.processing_min)
    elif override.processing_factor is not None:
        processing_min = step.processing_min * float(override.processing_factor)
    else:
        processing_min = step.processing_min

    if override.waiting_min is not None:
        waiting_min = float(override.waiting_min)
    elif override.waiting_factor is not None:
        waiting_min = step.waiting_min * float(override.waiting_factor)
    else:
        waiting_min = step.waiting_min

    return processing_min, waiting_min


def create_empty_scenario(process: Process) -> ToBeScenario:
    return ToBeScenario(
        scenario_id="reset",
        process_id=process.process_id,
        name="Исходное состояние As-Is",
        step_overrides=tuple(),
    )
