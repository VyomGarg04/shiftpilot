from enum import Enum


class RoleName(str, Enum):
    OUTGOING_SUPERVISOR = "outgoing_supervisor"
    INCOMING_SUPERVISOR = "incoming_supervisor"
    ADMIN = "admin"


class HandoverStatus(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"


class FileType(str, Enum):
    AUDIO = "audio"
    LOGBOOK_IMAGE = "logbook_image"
    MACHINE_SCREEN = "machine_screen"
    CSV = "csv"
    TEXT_NOTE = "text_note"


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class IssueCategory(str, Enum):
    SAFETY = "Safety"
    QUALITY_HOLD = "Quality Hold"
    BREAKDOWN = "Breakdown"
    MAINTENANCE = "Maintenance"
    PRODUCTION_DELAY = "Production Delay"
    SCHEDULE_CHANGE = "Schedule Change"
    OTHER = "Other"


class IssuePriority(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class IssueStatus(str, Enum):
    OPEN = "Open"
    ACKNOWLEDGED = "Acknowledged"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"


class DuplicateStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class AcknowledgementStatus(str, Enum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
