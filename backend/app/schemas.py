from datetime import date, datetime
from typing import Generic, Literal, TypeVar
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str
    email: str | None = None
    employee_id: int | None = None
    refresh_token: str | None = None
    expires_in: int | None = None


class RefreshRequest(BaseModel):
    refresh_token: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4)
    role: Literal["admin", "operations_manager", "pod_lead", "employee"] = "employee"


T = TypeVar("T")


class Paginated(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserOut(ORMModel):
    id: int
    email: str
    role: str
    is_active: bool
    full_name: str | None = None
    employee_id: int | None = None


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    phone: str = ""
    pod_id: int | None = None
    pod_lead_id: int | None = None
    joining_date: date
    employment_status: Literal["active", "inactive"] = "active"
    designation: str = "Operations Executive"
    weekly_off_preference: int = Field(default=6, ge=0, le=6)
    max_working_days: int = Field(default=26, ge=1, le=31)
    max_daily_hours: float = Field(default=8, ge=1, le=24)
    skills: str | None = None


class EmployeeUpdate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=1, max_length=30)
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    pod_id: int | None = None
    pod_lead_id: int | None = None
    joining_date: date | None = None
    employment_status: Literal["active", "inactive"] | None = None
    designation: str | None = None
    weekly_off_preference: int | None = Field(default=None, ge=0, le=6)
    max_working_days: int | None = Field(default=None, ge=1, le=31)
    max_daily_hours: float | None = Field(default=None, ge=1, le=24)
    skills: str | None = None


class EmployeeOut(ORMModel):
    id: int
    employee_code: str
    full_name: str
    email: str
    phone: str
    pod_id: int | None
    pod_lead_id: int | None
    joining_date: date
    employment_status: str
    designation: str
    weekly_off_preference: int
    max_working_days: int
    max_daily_hours: float
    skills: str | None
    pod_name: str | None = None


class PodCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    lead_employee_id: int | None = None
    is_active: bool = True


class PodUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    lead_employee_id: int | None = None
    is_active: bool | None = None


class PodOut(ORMModel):
    id: int
    name: str
    description: str | None
    lead_employee_id: int | None
    is_active: bool
    lead_name: str | None = None
    employee_count: int = 0


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    status: str = "active"


class BrandUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    status: str | None = None


class BrandRulePayload(BaseModel):
    operating_mode: Literal["365", "except_holidays", "weekends_holidays_off", "custom"] = "365"
    custom_days: str | None = None
    default_minimum_staffing: int = Field(default=1, ge=0)


class BrandRuleOut(ORMModel):
    id: int
    brand_id: int
    operating_mode: str
    custom_days: str | None
    default_minimum_staffing: int


class BrandOut(ORMModel):
    id: int
    name: str
    description: str | None
    status: str
    process_count: int = 0
    operating_mode: str | None = None
    default_minimum_staffing: int | None = None
    custom_days: str | None = None


class ProcessCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    brand_id: int
    minimum_staffing: int = Field(default=1, ge=0)
    maximum_staffing: int | None = Field(default=None, ge=1)
    required_hours: float = Field(default=8, ge=1, le=24)
    priority: int = Field(default=2, ge=1, le=5)
    status: str = "active"


class ProcessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    brand_id: int | None = None
    minimum_staffing: int | None = Field(default=None, ge=0)
    maximum_staffing: int | None = Field(default=None, ge=1)
    required_hours: float | None = Field(default=None, ge=1, le=24)
    priority: int | None = Field(default=None, ge=1, le=5)
    status: str | None = None


class ProcessRulePayload(BaseModel):
    operating_mode: Literal["365", "except_holidays", "weekends_holidays_off", "custom"] = "365"
    custom_days: str | None = None


class ProcessRuleOut(ORMModel):
    id: int
    process_id: int
    operating_mode: str
    custom_days: str | None


class ProcessOut(ORMModel):
    id: int
    name: str
    description: str | None
    brand_id: int
    minimum_staffing: int
    maximum_staffing: int | None
    required_hours: float
    priority: int
    status: str
    brand_name: str | None = None
    operating_mode: str | None = None
    custom_days: str | None = None


class AssignmentCreate(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    start_date: date
    end_date: date | None = None
    allocation_percentage: int = Field(default=100, ge=1, le=100)
    priority: int = Field(default=2, ge=1, le=5)
    is_active: bool = True


class AssignmentUpdate(BaseModel):
    employee_id: int | None = None
    brand_id: int | None = None
    process_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    allocation_percentage: int | None = Field(default=None, ge=1, le=100)
    priority: int | None = Field(default=None, ge=1, le=5)
    is_active: bool | None = None


class AssignmentOut(ORMModel):
    id: int
    employee_id: int
    brand_id: int
    process_id: int
    start_date: date
    end_date: date | None
    allocation_percentage: int
    priority: int
    is_active: bool
    employee_name: str | None = None
    employee_code: str | None = None
    brand_name: str | None = None
    process_name: str | None = None


class AvailabilityCreate(BaseModel):
    employee_id: int
    date: date
    is_available: bool = False
    reason: str | None = None


class AvailabilityOut(ORMModel):
    id: int
    employee_id: int
    date: date
    is_available: bool
    reason: str | None
    employee_name: str | None = None


class WeeklyOffCreate(BaseModel):
    employee_id: int
    year: int = Field(ge=2024, le=2100)
    month: int = Field(ge=1, le=12)
    weekday: int = Field(ge=0, le=6)


class WeeklyOffOut(ORMModel):
    id: int
    employee_id: int
    year: int
    month: int
    weekday: int
    employee_name: str | None = None


class EmployeePreferenceCreate(BaseModel):
    employee_id: int | None = None
    preference_type: Literal["weekly_off_day", "working_day", "shift", "unavailable", "leave_date"]
    start_date: date
    end_date: date
    weekday: int | None = Field(default=None, ge=0, le=6)
    shift_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    shift_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    priority: int = Field(default=1, ge=1, le=5)
    note: str | None = None


class EmployeePreferenceUpdate(BaseModel):
    priority: int | None = Field(default=None, ge=1, le=5)
    rejection_reason: str | None = None


class PreferenceDecision(BaseModel):
    rejection_reason: str | None = None


class EmployeePreferenceOut(ORMModel):
    id: int
    employee_id: int
    preference_type: str
    start_date: date
    end_date: date
    weekday: int | None
    shift_start: str | None
    shift_end: str | None
    priority: int
    status: str
    note: str | None
    rejection_reason: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    created_at: datetime
    employee_name: str | None = None


class LeaveCreate(BaseModel):
    employee_id: int
    leave_type: str = "planned"
    start_date: date
    end_date: date
    reason: str | None = None


class LeaveOut(ORMModel):
    id: int
    employee_id: int
    leave_type: str
    start_date: date
    end_date: date
    reason: str | None
    status: str
    approved_by: int | None = None
    employee_name: str | None = None


class HolidayCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    date: date
    recurring: bool = False


class HolidayOut(ORMModel):
    id: int
    name: str
    date: date
    recurring: bool


class CompOffCreate(BaseModel):
    employee_id: int
    date: date
    expires_at: date | None = None
    reason: str | None = None
    is_used: bool = False


class CompOffOut(ORMModel):
    id: int
    employee_id: int
    date: date
    expires_at: date | None
    reason: str | None
    is_used: bool
    employee_name: str | None = None


class RosterGenerate(BaseModel):
    year: int = Field(ge=2024, le=2100)
    month: int = Field(ge=1, le=12)
    pod_id: int | None = None
    brand_id: int | None = None


class RosterValidateRequest(BaseModel):
    roster_id: int | None = None
    year: int | None = None
    month: int | None = None


class RosterEntryCreate(BaseModel):
    date: date
    employee_id: int
    brand_id: int
    process_id: int
    shift_start: str = "09:00"
    shift_end: str = "17:00"
    status: str = "WORKING"


class RosterEntryUpdate(BaseModel):
    employee_id: int | None = None
    brand_id: int | None = None
    process_id: int | None = None
    shift_start: str | None = None
    shift_end: str | None = None
    status: str | None = None


class RosterEntryOut(ORMModel):
    id: int
    roster_id: int
    date: date
    employee_id: int
    brand_id: int
    process_id: int
    shift_start: str
    shift_end: str
    status: str
    employee_name: str | None = None
    brand_name: str | None = None
    process_name: str | None = None
    pod_id: int | None = None
    pod_name: str | None = None


class ConflictOut(ORMModel):
    id: int
    roster_id: int
    date: date
    employee_id: int | None
    brand_id: int | None
    process_id: int | None
    conflict_type: str
    severity: str
    required_staffing: int
    available_staffing: int
    actual_staffing: int
    explanation: str
    suggested_resolution: str | None
    resolution_status: str
    employee_name: str | None = None
    brand_name: str | None = None
    process_name: str | None = None


class RosterOut(ORMModel):
    id: int
    year: int
    month: int
    pod_id: int | None
    brand_id: int | None
    status: str
    approval_status: str = "draft"
    generated_at: datetime
    published_at: datetime | None = None


class RosterDetail(RosterOut):
    entries: list[RosterEntryOut] = []
    conflicts: list[ConflictOut] = []
    required_slots: int = 0
    satisfied_slots: int = 0
    coverage_percentage: float = 100.0


class RosterVersionOut(ORMModel):
    id: int
    roster_id: int
    version_number: int
    snapshot_json: str
    created_by: int | None
    created_at: datetime


class ApprovalRequestCreate(BaseModel):
    change_type: str = "entry_change"
    payload: dict


class ApprovalRequestOut(ORMModel):
    id: int
    roster_id: int
    requested_by: int
    change_type: str
    payload_json: str
    status: str
    reviewed_by: int | None
    reviewed_at: datetime | None


class RosterApprovalAction(BaseModel):
    action: Literal["approve", "reject", "request_changes"]
    comments: str | None = None


class RosterApprovalHistoryOut(ORMModel):
    id: int
    roster_id: int
    stage: str
    action: str
    reviewer_id: int
    pod_id: int | None
    comments: str | None
    created_at: datetime


class NotificationOut(ORMModel):
    id: int
    event_type: str
    message: str
    metadata_json: str
    is_read: bool
    created_at: datetime


class RosterAlternativeOut(ORMModel):
    id: int
    roster_id: int
    strategy: str
    status: str
    metrics_json: str
    snapshot_json: str
    created_by: int
    created_at: datetime


class AffectedRegenerationRequest(BaseModel):
    roster_id: int
    employee_id: int
    start_date: date
    end_date: date


class DashboardOut(BaseModel):
    total_employees: int
    active_employees: int
    total_brands: int
    total_processes: int
    total_pods: int
    total_pod_leads: int
    assigned_employees: int = 0
    employees_working_today: int
    employees_on_leave: int
    employees_on_weekly_off: int
    monthly_coverage_percentage: float
    monthly_roster_completion: float = 0.0
    unresolved_conflicts: int
    total_conflicts: int = 0
    critical_conflicts: int = 0
    pending_leave_requests: int = 0
    upcoming_holidays: list[HolidayOut] = []
