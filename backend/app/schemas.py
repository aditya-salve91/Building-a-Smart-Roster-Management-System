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


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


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


class EmployeeCreate(BaseModel):
    employee_code: str
    full_name: str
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


class PodCreate(BaseModel):
    name: str
    description: str | None = None
    lead_employee_id: int | None = None
    is_active: bool = True


class PodOut(ORMModel):
    id: int
    name: str
    description: str | None
    lead_employee_id: int | None
    is_active: bool


class BrandCreate(BaseModel):
    name: str
    description: str | None = None
    status: str = "active"


class BrandOut(ORMModel):
    id: int
    name: str
    description: str | None
    status: str


class ProcessCreate(BaseModel):
    name: str
    description: str | None = None
    brand_id: int
    minimum_staffing: int = Field(default=1, ge=0)
    maximum_staffing: int | None = Field(default=None, ge=1)
    required_hours: float = Field(default=8, ge=1)
    priority: int = Field(default=2, ge=1, le=5)
    status: str = "active"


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


class AssignmentCreate(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    start_date: date
    end_date: date | None = None
    allocation_percentage: int = Field(default=100, ge=1, le=100)
    priority: int = Field(default=2, ge=1, le=5)
    is_active: bool = True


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


class HolidayCreate(BaseModel):
    name: str
    date: date
    recurring: bool = False


class HolidayOut(ORMModel):
    id: int
    name: str
    date: date
    recurring: bool


class RosterGenerate(BaseModel):
    year: int = Field(ge=2024, le=2100)
    month: int = Field(ge=1, le=12)
    pod_id: int | None = None
    brand_id: int | None = None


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


class RosterOut(ORMModel):
    id: int
    year: int
    month: int
    pod_id: int | None
    brand_id: int | None
    status: str
    generated_at: datetime


class RosterDetail(RosterOut):
    entries: list[RosterEntryOut] = []
    conflicts: list["ConflictOut"] = []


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


class DashboardOut(BaseModel):
    total_employees: int
    active_employees: int
    total_brands: int
    total_processes: int
    total_pods: int
    total_pod_leads: int
    employees_working_today: int
    employees_on_leave: int
    employees_on_weekly_off: int
    monthly_coverage_percentage: float
    unresolved_conflicts: int
