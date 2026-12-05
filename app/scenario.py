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


def apply_scenario(process: Process, scenario: ToBeScenario | None = None) -> Process:
    active_scenario = scenario if scenario is not None else create_empty_scenario(process)
    overrides_by_id = {item.step_id: item for item in active_scenario.step_overrides}
    updated_steps: list[Step] = []

    for step in process.steps:
        override = overrides_by_id.get(step.step_id)
        if override is None:
            updated_steps.append(
                Step(
                    step_id=step.step_id,
                    name=step.name,
                    role=step.role,
                    action_type=step.action_type,
                    processing_min=step.processing_min,
                    waiting_min=step.waiting_min,
                    automation_policy=step.automation_policy,
                    next_steps=step.next_steps,
                    error_rate=step.error_rate,
                    description=step.description,
                    technology="none",
                    rationale="Сохраняются исходные условия выполнения этапа.",
                )
            )
            continue

        new_processing, new_waiting = calculate_step_times(step, override)
        updated_steps.append(
            Step(
                step_id=step.step_id,
                name=step.name,
                role=step.role,
                action_type=step.action_type,
                processing_min=new_processing,
                waiting_min=new_waiting,
                automation_policy=step.automation_policy,
                next_steps=step.next_steps,
                error_rate=step.error_rate,
                description=step.description,
                technology=override.technology,
                rationale=override.rationale,
                processing_assumption=override.processing_assumption,
                waiting_assumption=override.waiting_assumption,
                human_control=override.human_control,
            )
        )

    return Process(
        process_id=process.process_id,
        name=process.name,
        monthly_volume=process.monthly_volume,
        hourly_cost_rub=process.hourly_cost_rub,
        steps=tuple(updated_steps),
        description=process.description,
    )
