from datetime import date, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.audit import SystemSetting
from app.models.auth import Role, User
from app.models.enums import IssueCategory, IssuePriority, RoleName
from app.models.factory import Factory, Machine, ProductionLine, Shift

DEFAULT_PRIORITY_RULES = {
    IssueCategory.SAFETY.value: IssuePriority.CRITICAL.value,
    IssueCategory.QUALITY_HOLD.value: IssuePriority.HIGH.value,
    IssueCategory.BREAKDOWN.value: IssuePriority.HIGH.value,
    IssueCategory.MAINTENANCE.value: IssuePriority.MEDIUM.value,
    IssueCategory.PRODUCTION_DELAY.value: IssuePriority.MEDIUM.value,
    IssueCategory.SCHEDULE_CHANGE.value: IssuePriority.LOW.value,
    IssueCategory.OTHER.value: IssuePriority.LOW.value,
}

DEFAULT_DUPLICATE_CONFIG = {
    "time_window_hours": 12,
    "min_similarity_threshold": 0.45,
    "use_ai_semantic_similarity": True,
}


def seed_roles(db: Session) -> dict[str, Role]:
    """Ensure the 3 core RBAC roles exist."""
    role_defs = {
        RoleName.OUTGOING_SUPERVISOR.value: (
            "Creates handovers, uploads multimodal inputs, reviews/edits extracted issues, "
            "and submits handovers."
        ),
        RoleName.INCOMING_SUPERVISOR.value: (
            "Reviews handovers, acknowledges Critical/High issues, assigns technicians, "
            "updates statuses, and resolves issues."
        ),
        RoleName.ADMIN.value: (
            "Manages users, roles, factory assets, priority rules, and duplicate thresholds."
        ),
    }
    roles: dict[str, Role] = {}
    for name, desc in role_defs.items():
        role = db.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name, description=desc)
            db.add(role)
            db.flush()
        roles[name] = role
    return roles


def seed_initial_data(db: Session, *, create_demo_users: bool = True) -> dict[str, object]:
    """Idempotently seed roles, factory, production lines, 5 machines, 3 shifts, and settings."""
    roles = seed_roles(db)

    factory = db.scalar(select(Factory).where(Factory.code == "PLT-A"))
    if factory is None:
        factory = Factory(
            name="Plant Alpha - Precision Manufacturing",
            code="PLT-A",
            location="Detroit, MI",
            timezone="America/Detroit",
        )
        db.add(factory)
        db.flush()

    line1 = db.scalar(
        select(ProductionLine).where(
            ProductionLine.factory_id == factory.id, ProductionLine.code == "LINE-1"
        )
    )
    if line1 is None:
        line1 = ProductionLine(
            factory_id=factory.id,
            name="Line 1 - Hydraulic & Machining",
            code="LINE-1",
        )
        db.add(line1)
        db.flush()

    line2 = db.scalar(
        select(ProductionLine).where(
            ProductionLine.factory_id == factory.id, ProductionLine.code == "LINE-2"
        )
    )
    if line2 is None:
        line2 = ProductionLine(
            factory_id=factory.id,
            name="Line 2 - Mixing & Packaging",
            code="LINE-2",
        )
        db.add(line2)
        db.flush()

    machines_spec = [
        (line1.id, "P-04", "Hydraulic Pump P-04", "Hydraulic Pump"),
        (line1.id, "CNC-12", "CNC Milling Center 12", "CNC Machine"),
        (line1.id, "CONV-03", "Main Transfer Conveyor 03", "Conveyor"),
        (line2.id, "MIX-07", "High-Shear Batch Mixer 07", "Mixer"),
        (line2.id, "PACK-02", "Automated Case Packer 02", "Packaging"),
    ]
    machines: list[Machine] = []
    for line_id, asset_code, name, mtype in machines_spec:
        machine = db.scalar(select(Machine).where(Machine.asset_code == asset_code))
        if machine is None:
            machine = Machine(
                production_line_id=line_id,
                asset_code=asset_code,
                name=name,
                machine_type=mtype,
            )
            db.add(machine)
            db.flush()
        machines.append(machine)

    today = date.today()
    shifts_spec = [
        ("Morning", time(6, 0), time(14, 0)),
        ("Afternoon", time(14, 0), time(22, 0)),
        ("Night", time(22, 0), time(6, 0)),
    ]
    shifts: list[Shift] = []
    for s_name, start_t, end_t in shifts_spec:
        shift = db.scalar(
            select(Shift).where(
                Shift.factory_id == factory.id,
                Shift.name == s_name,
                Shift.shift_date == today,
            )
        )
        if shift is None:
            shift = Shift(
                factory_id=factory.id,
                name=s_name,
                shift_date=today,
                start_time=start_t,
                end_time=end_t,
            )
            db.add(shift)
            db.flush()
        shifts.append(shift)

    for key, val, desc in [
        ("priority_rules", DEFAULT_PRIORITY_RULES, "Deterministic category-to-priority mapping"),
        ("duplicate_config", DEFAULT_DUPLICATE_CONFIG, "Duplicate detection thresholds"),
    ]:
        setting = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
        if setting is None:
            db.add(SystemSetting(key=key, value=val, description=desc))

    if create_demo_users:
        demo_users = [
            ("admin@shiftpilot.io", "Plant Admin", RoleName.ADMIN.value, "AdminPass123!"),
            (
                "outgoing@shiftpilot.io",
                "Marcus Vance (Night Supervisor)",
                RoleName.OUTGOING_SUPERVISOR.value,
                "Supervisor123!",
            ),
            (
                "incoming@shiftpilot.io",
                "Elena Rostova (Morning Supervisor)",
                RoleName.INCOMING_SUPERVISOR.value,
                "Supervisor123!",
            ),
        ]
        for email, full_name, role_name, raw_pw in demo_users:
            existing_user = db.scalar(select(User).where(User.email == email))
            if existing_user is None:
                db.add(
                    User(
                        email=email,
                        full_name=full_name,
                        password_hash=hash_password(raw_pw),
                        role_id=roles[role_name].id,
                        factory_id=factory.id,
                        is_active=True,
                    )
                )

    db.commit()
    return {
        "roles": len(roles),
        "factory": factory.code,
        "machines": len(machines),
        "shifts": len(shifts),
    }


if __name__ == "__main__":
    from app.db.session import SessionLocal

    with SessionLocal() as session:
        result = seed_initial_data(session)
        print(f"Seeded SHIFT PILOT data: {result}")
