import enum
from datetime import date as date_type, datetime
from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Role(str, enum.Enum):
    admin = "admin"
    operations_manager = "operations_manager"
    pod_lead = "pod_lead"
    employee = "employee"


class EmploymentStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"


class LeaveStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class RosterStatus(str, enum.Enum):
    draft = "draft"
    published = "published"
    archived = "archived"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", use_alter=True), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.employee)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Pod(Base):
    __tablename__ = "pods"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    lead_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", use_alter=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    employees: Mapped[list["Employee"]] = relationship(back_populates="pod", foreign_keys="Employee.pod_id")
    lead: Mapped["Employee | None"] = relationship(foreign_keys=[lead_employee_id])


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(30))
    pod_id: Mapped[int | None] = mapped_column(ForeignKey("pods.id"))
    pod_lead_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    joining_date: Mapped[date_type]
    employment_status: Mapped[EmploymentStatus] = mapped_column(Enum(EmploymentStatus), default=EmploymentStatus.active)
    designation: Mapped[str] = mapped_column(String(100))
    weekly_off_preference: Mapped[int] = mapped_column(Integer, default=6)
    max_working_days: Mapped[int] = mapped_column(Integer, default=26)
    max_daily_hours: Mapped[Numeric] = mapped_column(Numeric(4, 1), default=8)
    skills: Mapped[str | None] = mapped_column(Text)
    pod: Mapped[Pod | None] = relationship(back_populates="employees", foreign_keys=[pod_id])
    assignments: Mapped[list["EmployeeAssignment"]] = relationship(back_populates="employee")


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")


class Process(Base):
    __tablename__ = "processes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"))
    minimum_staffing: Mapped[int] = mapped_column(Integer, default=1)
    maximum_staffing: Mapped[int | None] = mapped_column(Integer)
    required_hours: Mapped[Numeric] = mapped_column(Numeric(4, 1), default=8)
    priority: Mapped[int] = mapped_column(Integer, default=2)
    status: Mapped[str] = mapped_column(String(20), default="active")


class EmployeeAssignment(Base):
    __tablename__ = "employee_assignments"
    __table_args__ = (UniqueConstraint("employee_id", "brand_id", "process_id", "start_date", name="uq_employee_assignment"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"), index=True)
    start_date: Mapped[date_type]
    end_date: Mapped[date_type | None]
    allocation_percentage: Mapped[int] = mapped_column(Integer, default=100)
    priority: Mapped[int] = mapped_column(Integer, default=2)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    employee: Mapped[Employee] = relationship(back_populates="assignments")


class BrandOperatingRule(Base):
    __tablename__ = "brand_operating_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), index=True)
    operating_mode: Mapped[str] = mapped_column(String(50), default="365")
    custom_days: Mapped[str | None] = mapped_column(String(100))
    default_minimum_staffing: Mapped[int] = mapped_column(Integer, default=1)


class ProcessOperatingRule(Base):
    __tablename__ = "process_operating_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"), index=True)
    operating_mode: Mapped[str] = mapped_column(String(50), default="365")
    custom_days: Mapped[str | None] = mapped_column(String(100))


class EmployeeAvailability(Base):
    __tablename__ = "employee_availability"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    date: Mapped[date_type]
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    reason: Mapped[str | None] = mapped_column(Text)


class WeeklyOff(Base):
    __tablename__ = "weekly_offs"
    __table_args__ = (UniqueConstraint("employee_id", "year", "month", "weekday", name="uq_weekly_off"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    year: Mapped[int]
    month: Mapped[int]
    weekday: Mapped[int]


class EmployeePreference(Base):
    __tablename__ = "employee_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    preference_type: Mapped[str] = mapped_column(String(30))
    start_date: Mapped[date_type] = mapped_column(Date)
    end_date: Mapped[date_type] = mapped_column(Date)
    weekday: Mapped[int | None] = mapped_column(Integer)
    shift_start: Mapped[str | None] = mapped_column(String(5))
    shift_end: Mapped[str | None] = mapped_column(String(5))
    priority: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    note: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(30))
    start_date: Mapped[date_type]
    end_date: Mapped[date_type]
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[LeaveStatus] = mapped_column(Enum(LeaveStatus), default=LeaveStatus.pending)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class PublicHoliday(Base):
    __tablename__ = "public_holidays"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    date: Mapped[date_type] = mapped_column(index=True)
    recurring: Mapped[bool] = mapped_column(Boolean, default=False)


class CompOff(Base):
    __tablename__ = "comp_offs"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    date: Mapped[date_type]
    expires_at: Mapped[date_type | None]
    reason: Mapped[str | None] = mapped_column(Text)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)


class Roster(Base):
    __tablename__ = "rosters"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    month: Mapped[int]
    pod_id: Mapped[int | None] = mapped_column(ForeignKey("pods.id"))
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"))
    status: Mapped[RosterStatus] = mapped_column(Enum(RosterStatus), default=RosterStatus.draft)
    approval_status: Mapped[str] = mapped_column(String(40), default="draft")
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class RosterEntry(Base):
    __tablename__ = "roster_entries"
    __table_args__ = (UniqueConstraint("roster_id", "date", "employee_id", "brand_id", "process_id", name="uq_roster_entry"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    date: Mapped[date_type]
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), index=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"), index=True)
    shift_start: Mapped[str] = mapped_column(String(5), default="09:00")
    shift_end: Mapped[str] = mapped_column(String(5), default="17:00")
    status: Mapped[str] = mapped_column(String(20), default="scheduled")


class RosterConflict(Base):
    __tablename__ = "roster_conflicts"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    date: Mapped[date_type]
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"))
    process_id: Mapped[int | None] = mapped_column(ForeignKey("processes.id"))
    conflict_type: Mapped[str] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(20), default="warning")
    required_staffing: Mapped[int] = mapped_column(Integer, default=0)
    available_staffing: Mapped[int] = mapped_column(Integer, default=0)
    actual_staffing: Mapped[int] = mapped_column(Integer, default=0)
    explanation: Mapped[str] = mapped_column(Text)
    suggested_resolution: Mapped[str | None] = mapped_column(Text)
    resolution_status: Mapped[str] = mapped_column(String(20), default="unresolved")


class RosterVersion(Base):
    __tablename__ = "roster_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    version_number: Mapped[int]
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    change_type: Mapped[str] = mapped_column(String(50))
    payload_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)


class RosterApprovalHistory(Base):
    __tablename__ = "roster_approval_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(30))
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    pod_id: Mapped[int | None] = mapped_column(ForeignKey("pods.id"))
    comments: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RosterAlternative(Base):
    __tablename__ = "roster_alternatives"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    strategy: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="available")
    metrics_json: Mapped[str] = mapped_column(Text)
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_notification_dedupe_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    dedupe_key: Mapped[str | None] = mapped_column(String(255))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExportHistory(Base):
    __tablename__ = "export_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    export_format: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="completed")
    spreadsheet_url: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None]
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
