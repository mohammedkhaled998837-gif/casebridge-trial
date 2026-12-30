"""Typed errors with stable codes.

Exit-code contract (documented in README and pinned by tests):
  0  answered / succeeded
  1  negative answer: a domain rule refused the operation, or the
     requested record does not exist
  2  unusable input or environment: malformed values, unknown fields,
     missing actor, unreadable database path
"""


class CasebridgeError(Exception):
    """Base class carrying a stable machine-readable code."""

    code = "casebridge_error"
    exit_code = 1

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def as_dict(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


class ValidationError(CasebridgeError):
    """Input that cannot be interpreted or violates a value constraint."""

    code = "validation_error"
    exit_code = 2


class SetupRequiredError(ValidationError):
    """Setup has not been done yet; the message names the first step.

    Exit 2 like other unusable-environment input, with its own
    stable code so a first-run user (or a script) can tell "not
    set up yet" apart from a malformed value. Documented in
    docs/operations.md.
    """

    code = "setup_required"


class NotFoundError(CasebridgeError):
    code = "not_found"
    exit_code = 1


class RuleError(CasebridgeError):
    """A well-formed request refused by a cross-entity domain rule."""

    code = "rule_violation"
    exit_code = 1


class ConflictError(RuleError):
    """Scheduling or conflict-of-interest refusal."""

    code = "conflict"


class StateError(RuleError):
    """Illegal state transition for the record's current status."""

    code = "invalid_state"
