from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.seed import seed_initial_data
from app.models.auth import Role, User
from app.models.enums import (
    AcknowledgementStatus,
    DuplicateStatus,
    FileType,
    HandoverStatus,
    IssueCategory,
    IssuePriority,
    IssueStatus,
    ProcessingStatus,
    RoleName,
)
from app.models.factory import Machine, Shift
from app.models.handover import Handover, UploadedFile
from app.models.issue import (
    DuplicateSuggestion,
    ExtractedIssue,
    IssueAcknowledgement,
    IssueAssignment,
    IssueComment,
    IssueSource,
    IssueStatusHistory,
)
from app.services.audit import record_audit_log


def seed_presentation_demo(db: Session) -> dict[str, object]:
    """Idempotently create a presentation demo user (demo@shiftpilot.io) and rich factory data."""
    seed_initial_data(db, create_demo_users=True)

    admin_role = db.scalar(select(Role).where(Role.name == RoleName.ADMIN.value))
    assert admin_role is not None

    demo_user = db.scalar(select(User).where(User.email == "demo@shiftpilot.io"))
    if demo_user is None:
        demo_user = User(
            email="demo@shiftpilot.io",
            full_name="Demo Plant Lead (All Access)",
            password_hash=hash_password("DemoPass123!"),
            role_id=admin_role.id,
            is_active=True,
        )
        db.add(demo_user)
        db.flush()

    outgoing = db.scalar(select(User).where(User.email == "outgoing@shiftpilot.io"))
    incoming = db.scalar(select(User).where(User.email == "incoming@shiftpilot.io"))
    out_id = outgoing.id if outgoing else demo_user.id
    in_id = incoming.id if incoming else demo_user.id

    # Skip creating duplicate demo handovers if handovers already exist
    existing_handovers = db.scalar(select(func.count(Handover.id))) or 0
    if existing_handovers > 0:
        db.commit()
        return {"status": "already_seeded", "demo_email": "demo@shiftpilot.io"}

    shifts = {s.name: s for s in db.scalars(select(Shift)).all()}
    machines = {m.asset_code: m for m in db.scalars(select(Machine)).all()}
    now = datetime.now(UTC)

    # 1. Night Shift Handover (Submitted)
    night_shift = shifts["Night"]
    h_night = Handover(
        shift_id=night_shift.id,
        outgoing_supervisor_id=out_id,
        status=HandoverStatus.SUBMITTED.value,
        notes="Night shift completed 92% target. Hydraulic leak on P-04 and Batch 77 quality hold require immediate morning follow-up.",
        submitted_at=now - timedelta(hours=2),
    )
    db.add(h_night)
    db.flush()

    # Uploaded files for Night Shift
    uf_voice = UploadedFile(
        handover_id=h_night.id,
        uploaded_by=out_id,
        file_type=FileType.AUDIO.value,
        original_filename="supervisor_voice_note.wav",
        mime_type="audio/wav",
        file_size_bytes=48044,
        storage_path="sample_data/supervisor_voice_note.wav",
        processing_status=ProcessingStatus.COMPLETED.value,
        raw_extracted_text="Pump P-04 is leaking hydraulic oil near the manifold seal. Also placed safety cones around the bay.",
        extraction_metadata={"model": "whisper-1", "duration_sec": 12.4},
    )
    uf_log_p04 = UploadedFile(
        handover_id=h_night.id,
        uploaded_by=out_id,
        file_type=FileType.LOGBOOK_IMAGE.value,
        original_filename="logbook_pump_p04.png",
        mime_type="image/png",
        file_size_bytes=24500,
        storage_path="sample_data/logbook_pump_p04.png",
        processing_status=ProcessingStatus.COMPLETED.value,
        raw_extracted_text="02:15 - Hydraulic leakage observed near pump P-04. Oil pooling under manifold seal.",
        extraction_metadata={"model": "gpt-4o", "confidence": 0.93},
    )
    uf_log_b77 = UploadedFile(
        handover_id=h_night.id,
        uploaded_by=out_id,
        file_type=FileType.LOGBOOK_IMAGE.value,
        original_filename="logbook_batch_77.png",
        mime_type="image/png",
        file_size_bytes=22100,
        storage_path="sample_data/logbook_batch_77.png",
        processing_status=ProcessingStatus.COMPLETED.value,
        raw_extracted_text="03:25 - Quality Hold placed on Batch 77 (PACK-02). Seal thickness variance 0.4mm out of spec.",
        extraction_metadata={"model": "gpt-4o", "confidence": 0.91},
    )
    uf_csv = UploadedFile(
        handover_id=h_night.id,
        uploaded_by=out_id,
        file_type=FileType.CSV.value,
        original_filename="night_shift_alerts.csv",
        mime_type="text/csv",
        file_size_bytes=512,
        storage_path="sample_data/night_shift_alerts.csv",
        processing_status=ProcessingStatus.COMPLETED.value,
        raw_extracted_text="[CSV row 2] Equipment=CNC-12 | Code=E-404 | Status=Fault | Spindle thermal overload trip",
        extraction_metadata={"row_count": 2},
    )
    db.add_all([uf_voice, uf_log_p04, uf_log_b77, uf_csv])
    db.flush()

    # 2. Morning Shift Handover (In Review - carries over unresolved issues)
    morning_shift = shifts["Morning"]
    h_morning = Handover(
        shift_id=morning_shift.id,
        outgoing_supervisor_id=demo_user.id,
        status=HandoverStatus.IN_REVIEW.value,
        notes="Morning shift intake active. Reviewing carried-over Batch 77 hold and CNC-12 spindle fault.",
    )
    db.add(h_morning)
    db.flush()

    # Issues
    # Issue 1: Safety Critical (Open, pending acknowledgement)
    iss_safety = ExtractedIssue(
        issue_code="ISS-2026-0001",
        origin_handover_id=h_night.id,
        current_handover_id=h_morning.id,
        origin_shift_id=night_shift.id,
        machine_id=machines["P-04"].id,
        machine_asset_raw="P-04",
        title="High-pressure hydraulic oil spill hazard near Pump P-04",
        description="Slip hazard and pressurized mist observed around P-04 manifold. Safety cones placed; lockout required before repair.",
        category=IssueCategory.SAFETY.value,
        priority=IssuePriority.CRITICAL.value,
        status=IssueStatus.OPEN.value,
        detection_timestamp=now - timedelta(hours=5),
        confidence_score=0.96,
        is_uncertain=False,
        is_carried_over=True,
        carried_over_count=1,
    )

    # Issue 2: Merged duplicate (Voice + Logbook sources preserved)
    iss_p04_merged = ExtractedIssue(
        issue_code="ISS-2026-0002",
        origin_handover_id=h_night.id,
        current_handover_id=h_morning.id,
        origin_shift_id=night_shift.id,
        machine_id=machines["P-04"].id,
        machine_asset_raw="P-04",
        title="Pump P-04 manifold seal hydraulic oil leak",
        description="Pump P-04 is leaking hydraulic oil near main manifold seal.\n\n[Merged from ISS-2026-0003]: Hydraulic leakage observed near pump P-04 during 02:15 logbook inspection.",
        category=IssueCategory.BREAKDOWN.value,
        priority=IssuePriority.HIGH.value,
        status=IssueStatus.ACKNOWLEDGED.value,
        detection_timestamp=now - timedelta(hours=4, minutes=30),
        confidence_score=0.94,
        is_carried_over=True,
        carried_over_count=1,
    )

    # Issue 3: Closed duplicate record (kept for audit trail)
    iss_p04_dup = ExtractedIssue(
        issue_code="ISS-2026-0003",
        origin_handover_id=h_night.id,
        current_handover_id=h_night.id,
        origin_shift_id=night_shift.id,
        machine_id=machines["P-04"].id,
        machine_asset_raw="P-04",
        title="Hydraulic leakage observed near pump P-04",
        description="Hydraulic leakage observed near pump P-04 during 02:15 logbook inspection.",
        category=IssueCategory.BREAKDOWN.value,
        priority=IssuePriority.HIGH.value,
        status=IssueStatus.CLOSED.value,
        resolution_notes="Merged as duplicate into ISS-2026-0002",
        resolved_at=now - timedelta(hours=2),
        confidence_score=0.92,
    )

    # Issue 4: Quality Hold on Batch 77 (Carried over, pending acknowledgement)
    iss_batch77 = ExtractedIssue(
        issue_code="ISS-2026-0004",
        origin_handover_id=h_night.id,
        current_handover_id=h_morning.id,
        origin_shift_id=night_shift.id,
        machine_id=machines["PACK-02"].id,
        machine_asset_raw="PACK-02",
        title="Quality Hold on Batch 77 — seal thickness variance",
        description="Quality Hold placed on Batch 77 (PACK-02). Seal thickness variance 0.4mm out of spec. QA Lab results pending.",
        category=IssueCategory.QUALITY_HOLD.value,
        priority=IssuePriority.HIGH.value,
        status=IssueStatus.OPEN.value,
        production_batch="Batch 77",
        detection_timestamp=now - timedelta(hours=3, minutes=30),
        confidence_score=0.93,
        is_carried_over=True,
        carried_over_count=1,
    )

    # Issue 5 & 6: Pending Duplicate Pair on CNC-12 (ready to demo confirm/reject in UI!)
    iss_cnc_csv = ExtractedIssue(
        issue_code="ISS-2026-0005",
        origin_handover_id=h_morning.id,
        current_handover_id=h_morning.id,
        origin_shift_id=morning_shift.id,
        machine_id=machines["CNC-12"].id,
        machine_asset_raw="CNC-12",
        title="CNC-12 E-404 Spindle thermal overload trip",
        description="Spindle thermal overload trip during roughing cycle (Alert code: E-404, Status: Fault).",
        category=IssueCategory.BREAKDOWN.value,
        priority=IssuePriority.HIGH.value,
        status=IssueStatus.OPEN.value,
        detection_timestamp=now - timedelta(minutes=45),
        confidence_score=0.95,
    )
    iss_cnc_screen = ExtractedIssue(
        issue_code="ISS-2026-0006",
        origin_handover_id=h_morning.id,
        current_handover_id=h_morning.id,
        origin_shift_id=morning_shift.id,
        machine_id=machines["CNC-12"].id,
        machine_asset_raw="CNC-12",
        title="CNC-12 HMI screen alarm E-404 spindle overload",
        description="HMI alarm screen shows CNC-12 E-404 spindle thermal overload at 94.2 C (limit 80.0 C).",
        category=IssueCategory.BREAKDOWN.value,
        priority=IssuePriority.HIGH.value,
        status=IssueStatus.OPEN.value,
        detection_timestamp=now - timedelta(minutes=40),
        confidence_score=0.91,
    )

    # Issue 7: Uncertain AI extraction on MIX-07 (ready to demo Edit & Verify)
    iss_mix_uncertain = ExtractedIssue(
        issue_code="ISS-2026-0007",
        origin_handover_id=h_morning.id,
        current_handover_id=h_morning.id,
        origin_shift_id=morning_shift.id,
        machine_id=machines["MIX-07"].id,
        machine_asset_raw="MIX-07",
        title="MIX-07 agitator bearing noise [UNCERTAIN]",
        description="Logbook note partially smudged: unusual vibration on MIX-07 agitator shaft, batch [UNREADABLE].",
        category=IssueCategory.MAINTENANCE.value,
        priority=IssuePriority.MEDIUM.value,
        status=IssueStatus.OPEN.value,
        confidence_score=0.64,
        is_uncertain=True,
        uncertain_fields=["production_batch", "description"],
    )

    # Issue 8: Resolved Maintenance Issue
    iss_conv_resolved = ExtractedIssue(
        issue_code="ISS-2026-0008",
        origin_handover_id=h_night.id,
        current_handover_id=h_night.id,
        origin_shift_id=night_shift.id,
        machine_id=machines["CONV-03"].id,
        machine_asset_raw="CONV-03",
        title="CONV-03 conveyor belt tension drift (W-210)",
        description="Conveyor belt tension drift above nominal threshold.",
        category=IssueCategory.MAINTENANCE.value,
        priority=IssuePriority.MEDIUM.value,
        status=IssueStatus.RESOLVED.value,
        resolution_notes="Belt tensioner adjusted and verified within nominal torque spec.",
        resolved_at=now - timedelta(hours=1),
        confidence_score=0.95,
    )

    db.add_all(
        [
            iss_safety,
            iss_p04_merged,
            iss_p04_dup,
            iss_batch77,
            iss_cnc_csv,
            iss_cnc_screen,
            iss_mix_uncertain,
            iss_conv_resolved,
        ]
    )
    db.flush()

    # Sources (preserving both Voice + Logbook on merged ISS-2026-0002)
    db.add_all(
        [
            IssueSource(
                issue_id=iss_safety.id,
                uploaded_file_id=uf_log_p04.id,
                source_type="logbook_image",
                source_reference="Logbook line 6 (02:40)",
                raw_excerpt="Safety cones placed around P-04 floor area.",
            ),
            IssueSource(
                issue_id=iss_p04_merged.id,
                uploaded_file_id=uf_voice.id,
                source_type="audio",
                source_reference="Voice recording 00:04",
                raw_excerpt="Pump P-04 is leaking hydraulic oil near the manifold seal.",
            ),
            IssueSource(
                issue_id=iss_p04_merged.id,
                uploaded_file_id=uf_log_p04.id,
                source_type="logbook_image",
                source_reference="Logbook line 4 (02:15)",
                raw_excerpt="Hydraulic leakage observed near pump P-04.",
            ),
            IssueSource(
                issue_id=iss_batch77.id,
                uploaded_file_id=uf_log_b77.id,
                source_type="logbook_image",
                source_reference="Quality Log line 2 (03:25)",
                raw_excerpt="Quality Hold placed on Batch 77 (PACK-02).",
            ),
            IssueSource(
                issue_id=iss_cnc_csv.id,
                uploaded_file_id=uf_csv.id,
                source_type="csv",
                source_reference="CSV row 2",
                raw_excerpt="CNC-12 | E-404 | Spindle thermal overload trip",
            ),
            IssueSource(
                issue_id=iss_cnc_screen.id,
                source_type="machine_screen",
                source_reference="HMI screen capture",
                raw_excerpt="ALARM ACTIVE | ASSET: CNC-12 | CODE: E-404",
            ),
            IssueSource(
                issue_id=iss_mix_uncertain.id,
                source_type="logbook_image",
                source_reference="Logbook margin note",
                raw_excerpt="Vibration on MIX-07, batch [UNREADABLE].",
            ),
            IssueSource(
                issue_id=iss_conv_resolved.id,
                uploaded_file_id=uf_csv.id,
                source_type="csv",
                source_reference="CSV row 3",
                raw_excerpt="CONV-03 | W-210 | Conveyor belt tension drift",
            ),
        ]
    )

    # Duplicate suggestions: 1 confirmed (P-04), 1 pending (CNC-12)
    db.add_all(
        [
            DuplicateSuggestion(
                primary_issue_id=iss_p04_merged.id,
                duplicate_issue_id=iss_p04_dup.id,
                similarity_score=0.89,
                match_reasons={
                    "asset_match": True,
                    "category_match": True,
                    "text_similarity": 0.78,
                    "within_time_window": True,
                },
                status=DuplicateStatus.CONFIRMED.value,
                reviewed_by=out_id,
                reviewed_at=now - timedelta(hours=2),
            ),
            DuplicateSuggestion(
                primary_issue_id=iss_cnc_csv.id,
                duplicate_issue_id=iss_cnc_screen.id,
                similarity_score=0.84,
                match_reasons={
                    "asset_match": True,
                    "category_match": True,
                    "text_similarity": 0.68,
                    "within_time_window": True,
                },
                status=DuplicateStatus.PENDING.value,
            ),
        ]
    )

    # Pending Acknowledgements for Critical Safety & High Batch 77
    db.add_all(
        [
            IssueAcknowledgement(
                issue_id=iss_safety.id,
                handover_id=h_morning.id,
                status=AcknowledgementStatus.PENDING.value,
            ),
            IssueAcknowledgement(
                issue_id=iss_batch77.id,
                handover_id=h_morning.id,
                status=AcknowledgementStatus.PENDING.value,
            ),
            IssueAcknowledgement(
                issue_id=iss_p04_merged.id,
                handover_id=h_morning.id,
                supervisor_id=in_id,
                status=AcknowledgementStatus.ACKNOWLEDGED.value,
                comments="Maintenance tech dispatched to inspect P-04 manifold.",
                acknowledged_at=now - timedelta(minutes=50),
            ),
        ]
    )

    # Assignment & comments
    db.add(
        IssueAssignment(
            issue_id=iss_p04_merged.id,
            assigned_to_name="Tech J. Kowalski",
            assigned_by=in_id,
            is_active=True,
        )
    )
    db.add(
        IssueComment(
            issue_id=iss_batch77.id,
            user_id=out_id,
            comment="QA Lab sample #77-B submitted at 04:15; awaiting micrometer verification.",
        )
    )
    db.add(
        IssueStatusHistory(
            issue_id=iss_p04_merged.id,
            old_status=IssueStatus.OPEN.value,
            new_status=IssueStatus.ACKNOWLEDGED.value,
            changed_by=in_id,
            reason="Acknowledged at morning shift intake",
        )
    )

    # Audit logs
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=iss_safety.id,
        action="issue_carried_over",
        user_id=out_id,
        details={"issue_code": iss_safety.issue_code, "from": "Night", "to": "Morning"},
    )
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=iss_batch77.id,
        action="issue_carried_over",
        user_id=out_id,
        details={"issue_code": iss_batch77.issue_code, "from": "Night", "to": "Morning"},
    )
    record_audit_log(
        db,
        entity_type="issue",
        entity_id=iss_p04_merged.id,
        action="duplicate_confirmed",
        user_id=out_id,
        details={"merged_issue": "ISS-2026-0003", "sources_preserved": 2},
    )

    db.commit()
    return {
        "status": "seeded",
        "demo_email": "demo@shiftpilot.io",
        "handovers": 2,
        "issues": 8,
    }


if __name__ == "__main__":
    import app.models  # noqa: F401
    from app.db.base import Base
    from app.db.session import SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        print(seed_presentation_demo(session))
