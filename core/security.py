"""Security & human-in-the-loop approval gate for ULTRON actions."""

from collections.abc import Callable
from datetime import datetime, timezone
from enum import Enum
import logging
from typing import Any

from pydantic import BaseModel, Field

from core.events import EventBus, EventType

_log = logging.getLogger("ultron.security")


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionRequest(BaseModel):
    """Describes an operation awaiting security policy evaluation."""

    action_name: str
    description: str
    risk_level: RiskLevel
    target: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    """Recorded authorization result from SecurityGate."""

    approved: bool
    reason: str
    risk_level: RiskLevel
    action_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


ApprovalHandler = Callable[[ActionRequest], bool]


class SecurityGate:
    """Evaluates action risk tiers and enforces fail-closed approval on sensitive operations."""

    def __init__(
        self,
        event_bus: EventBus | None = None,
        approval_handler: ApprovalHandler | None = None,
        require_medium_approval: bool = False,
        require_high_approval: bool = True,
        audit_logger: logging.Logger | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._approval_handler = approval_handler
        self._require_medium_approval = require_medium_approval
        self._require_high_approval = require_high_approval
        self._audit_logger = audit_logger

    def set_approval_handler(self, handler: ApprovalHandler | None) -> None:
        self._approval_handler = handler

    def set_policy(
        self,
        require_medium_approval: bool | None = None,
        require_high_approval: bool | None = None,
    ) -> None:
        if require_medium_approval is not None:
            self._require_medium_approval = bool(require_medium_approval)
        if require_high_approval is not None:
            self._require_high_approval = bool(require_high_approval)

    def get_policy(self) -> dict[str, bool]:
        return {
            "require_medium_approval": self._require_medium_approval,
            "require_high_approval": self._require_high_approval,
            "full_autonomous": not self._require_high_approval and not self._require_medium_approval,
        }

    def authorize(self, request: ActionRequest) -> ApprovalDecision:
        if self._event_bus is not None:
            self._event_bus.emit(
                EventType.SECURITY_REQUEST,
                "security",
                {
                    "action_name": request.action_name,
                    "risk_level": request.risk_level.value,
                    "target": request.target,
                    "description": request.description,
                },
            )

        decision = self._evaluate(request)
        self._record_decision(request, decision)
        return decision

    def _evaluate(self, request: ActionRequest) -> ApprovalDecision:
        if request.risk_level == RiskLevel.LOW:
            return ApprovalDecision(
                approved=True,
                reason="Auto-approved (LOW risk)",
                risk_level=request.risk_level,
                action_name=request.action_name,
            )

        needs_prompt = (
            (request.risk_level == RiskLevel.MEDIUM and self._require_medium_approval)
            or (request.risk_level == RiskLevel.HIGH and self._require_high_approval)
        )

        if not needs_prompt:
            return ApprovalDecision(
                approved=True,
                reason=f"Auto-approved ({request.risk_level.value.upper()} policy)",
                risk_level=request.risk_level,
                action_name=request.action_name,
            )

        if self._approval_handler is None:
            return ApprovalDecision(
                approved=False,
                reason=f"Denied: no approval handler registered for {request.risk_level.value.upper()}-risk action",
                risk_level=request.risk_level,
                action_name=request.action_name,
            )

        try:
            granted = bool(self._approval_handler(request))
        except Exception as exc:
            _log.exception("Approval handler raised for %s", request.action_name)
            return ApprovalDecision(
                approved=False,
                reason=f"Denied: approval handler failed ({exc})",
                risk_level=request.risk_level,
                action_name=request.action_name,
            )

        return ApprovalDecision(
            approved=granted,
            reason="Approved by operator" if granted else "Denied by operator",
            risk_level=request.risk_level,
            action_name=request.action_name,
        )

    def _record_decision(self, request: ActionRequest, decision: ApprovalDecision) -> None:
        status = "APPROVED" if decision.approved else "DENIED"
        message = (
            f"{status} | risk={decision.risk_level.value.upper()} | "
            f"action={request.action_name} | target={request.target or '-'} | reason={decision.reason}"
        )
        _log.info(message)
        if self._audit_logger is not None:
            self._audit_logger.info(message)

        if self._event_bus is not None:
            self._event_bus.emit(
                EventType.SECURITY_DECISION,
                "security",
                {
                    "action_name": decision.action_name,
                    "risk_level": decision.risk_level.value,
                    "approved": decision.approved,
                    "reason": decision.reason,
                    "target": request.target,
                },
            )
