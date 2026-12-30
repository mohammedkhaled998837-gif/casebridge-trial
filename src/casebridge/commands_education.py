"""Round-10 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import accreditation, education, journey, pathways
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (education, """
        education-module-create: create a community legal education module
        education-module-transition: activate/retire an education module
        education-module-review: record a module material review
        education-module-list: list education modules
        education-session-create: schedule a community education session | keep capacity
        | exclude series_key
        education-session-series=create_series: schedule a recurring education series
        | keep interval_days,capacity
        | extra module_id=None,topic=other,audience=general_public,language=en,mode=in_person,
          location_id=None,location_text=,facilitator_staff_id=None,partner_id=None,capacity=20,
          accessibility_notes=
        | integer duration_minutes,occurrences
        education-session-transition: confirm/deliver/cancel an education session
        | integer actual_attendance
        education-session-list: list education sessions with bookings
        education-register=register: register a person for an education session
        | integer confidence_before
        education-registration-resolve: record attendance/no-show/cancellation
        | integer confidence_after,satisfaction
        education-registration-list: list registrations for a session | optional session_id
        report-education: education reach, attendance and confidence report
        """),
    (pathways, """
        pathway-create: create a referral pathway map | keep target_days
        pathway-clone: clone a pathway with its steps
        pathway-step-add: add an ordered step to a pathway | keep expected_days | integer position
        pathway-step-remove: remove a step from a non-active pathway
        pathway-readiness: check whether a pathway can be activated
        pathway-transition: activate/pause/retire a pathway
        pathway-review: record a pathway review
        pathway-list: list referral pathways
        pathway-use-start: track a referral/intake on a pathway
        pathway-use-advance: advance/complete/abandon a pathway use | integer to_position
        pathway-use-list: list pathway uses
        report-pathways=pathway_report: pathway coverage, timeliness and deviation report
        """),
    (journey, """
        journey-map-create: create a client journey map
        journey-map-clone: clone a journey map with its stages
        journey-stage-add: add a stage to a journey map | keep target_days | integer position
        journey-map-transition: activate/retire a journey map
        journey-map-list: list journey maps
        journey-map-show: show a journey map with stages and pain points
        journey-touchpoint-record: record a client journey touchpoint | keep wait_days
        | integer friction_score
        journey-person: show one person's journey timeline
        journey-pain-create=create_pain_point: record a journey pain point | keep evidence_count
        journey-pain-transition=transition_pain_point: progress/resolve/drop a pain point
        journey-pain-list=list_pain_points: list journey pain points
        report-journey: journey friction, waits and derived durations
        """),
    (accreditation, """
        accreditation-framework-create: create an accreditation framework
        accreditation-criterion-add: add a criterion to a framework | keep weight
        accreditation-criterion-list=list_criteria: list framework criteria
        accreditation-criteria-seed=seed_default_criteria: seed starter accreditation criteria
        accreditation-framework-transition: activate/retire a framework
        accreditation-framework-list: list accreditation frameworks
        accreditation-cycle-create: start an accreditation cycle
        accreditation-cycle-readiness=cycle_readiness: weighted readiness and submission blockers
        accreditation-assess=assess_criterion: self-assess one criterion against evidence
        accreditation-verify=verify_assessment: independently verify an assessment
        accreditation-action-create: create a corrective action
        accreditation-action-transition: progress/complete/drop a corrective action
        accreditation-action-list: list corrective actions
        accreditation-visit-schedule: schedule an assessor visit
        accreditation-visit-resolve: complete/cancel an assessor visit
        accreditation-cycle-transition: progress/submit/decide an accreditation cycle
        accreditation-cycle-list: list accreditation cycles
        report-accreditation: accreditation readiness and expiry report
        """),
)
# fmt: on
