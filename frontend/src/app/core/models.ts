export type UserRole = 'admin' | 'operations_manager' | 'pod_lead' | 'employee';

export interface AuthToken {
  access_token: string;
  token_type: string;
  role: UserRole;
  full_name: string;
  email?: string | null;
  employee_id?: number | null;
}

export interface UserProfile {
  id: number;
  email: string;
  role: UserRole;
  is_active: boolean;
  full_name?: string | null;
  employee_id?: number | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Holiday {
  id: number;
  name: string;
  date: string;
  recurring: boolean;
}

export interface DashboardStats {
  total_employees: number;
  active_employees: number;
  total_brands: number;
  total_processes: number;
  total_pods: number;
  total_pod_leads: number;
  assigned_employees: number;
  employees_working_today: number;
  employees_on_leave: number;
  employees_on_weekly_off: number;
  monthly_coverage_percentage: number;
  monthly_roster_completion: number;
  unresolved_conflicts: number;
  total_conflicts: number;
  critical_conflicts: number;
  pending_leave_requests: number;
  upcoming_holidays: Holiday[];
}

export interface AnalyticsFilters {
  year: number;
  month: number;
  pod_id: number | null;
  brand_id: number | null;
  process_id: number | null;
  employee_id: number | null;
  conflict_type: string | null;
  resolution_status: string | null;
}

export interface AnalyticsOption {
  id: number;
  name: string;
  pod_id?: number | null;
  brand_id?: number;
}

export interface AnalyticsDashboard {
  filters: AnalyticsFilters;
  options: {
    pods: AnalyticsOption[];
    brands: AnalyticsOption[];
    processes: AnalyticsOption[];
    employees: AnalyticsOption[];
    conflict_types: string[];
    resolution_statuses: string[];
  };
  summary: {
    total_employees: number;
    active_employees: number;
    assigned_employees: number;
    total_brands: number;
    total_processes: number;
    total_pods: number;
    scheduled_employees: number;
    monthly_coverage_percentage: number | null;
    required_slots: number;
    filled_slots: number;
    total_conflicts: number;
    unresolved_conflicts: number;
  };
  employees: {
    by_pod: Array<{ pod_id: number | null; pod_name: string; lead_name: string | null; employee_count: number }>;
    statuses: Array<{ status: string; count: number }>;
    workload: Array<{
      employee_id: number;
      employee_name: string;
      pod_id: number | null;
      assigned_brands: number;
      assigned_processes: number;
      scheduled_days: number;
    }>;
  };
  brands: {
    allocation: Array<{
      brand_id: number;
      brand_name: string;
      employee_count: number;
      staffing_pattern: 'unassigned' | 'single_employee' | 'multiple_employees';
    }>;
    coverage: Array<{
      brand_id: number;
      brand_name: string;
      required_slots: number;
      filled_slots: number;
      coverage_percentage: number | null;
      assigned_employees: number;
    }>;
  };
  processes: {
    distribution: Array<{
      process_id: number;
      process_name: string;
      brand_id: number;
      brand_name: string;
      employee_count: number;
    }>;
    coverage: Array<{
      process_id: number;
      process_name: string;
      brand_name: string;
      required_slots: number;
      filled_slots: number;
      unfilled_slots: number;
    }>;
  };
  roster: {
    roster_id: number | null;
    active_employee_count: number;
    daily_status: Array<{
      date: string;
      working: number;
      approved_leave: number;
      weekly_off: number;
      comp_off: number;
      public_holiday: number;
      unavailable: number;
      unassigned: number;
    }>;
    coverage_trend: Array<{
      date: string;
      required_slots: number;
      filled_slots: number;
      unfilled_slots: number;
      coverage_percentage: number | null;
      working_employees: number;
    }>;
    weekly_comparison: Array<{
      week: number;
      required_slots: number;
      filled_slots: number;
      unfilled_slots: number;
    }>;
  };
  leaves: {
    monthly_trend: Array<{
      month: number;
      month_name: string;
      approved_requests: number;
      approved_leave_days: number;
    }>;
    by_type: Array<{ leave_type: string; requests: number; leave_days: number }>;
    by_pod: Array<{
      pod_id: number | null;
      pod_name: string;
      requests: number;
      leave_days: number;
    }>;
  };
  conflicts: {
    distribution: Array<{ conflict_type: string; count: number }>;
    severity: Array<{ severity: string; count: number }>;
    by_brand: Array<{ brand_id: number; brand_name: string; unresolved_conflicts: number }>;
    monthly_trend: Array<{ month: number; month_name: string; conflicts: number }>;
  };
}

export interface BrandCoverageStat {
  brand_id: number;
  brand_name: string;
  process_count: number;
  assigned_employees: number;
  conflict_count: number;
}

export interface PodDistributionStat {
  pod_id: number;
  pod_name: string;
  employee_count: number;
}

export interface ProcessStat {
  process_id: number;
  process_name: string;
  brand_id: number;
  brand_name?: string | null;
  minimum_staffing: number;
  conflict_count: number;
}

export interface RecentActivity {
  type: string;
  roster_id: number;
  status: string;
  month: number;
  year: number;
  created_at: string;
}

export interface Employee {
  id: number;
  employee_code: string;
  full_name: string;
  email: string;
  phone: string;
  pod_id: number | null;
  pod_lead_id?: number | null;
  joining_date: string;
  employment_status: 'active' | 'inactive';
  designation: string;
  weekly_off_preference: number;
  max_working_days: number;
  max_daily_hours: number;
  skills: string | null;
  pod_name?: string | null;
}

export interface Pod {
  id: number;
  name: string;
  description: string | null;
  lead_employee_id: number | null;
  is_active: boolean;
  lead_name?: string | null;
  employee_count: number;
}

export interface Brand {
  id: number;
  name: string;
  description: string | null;
  status: string;
  process_count?: number;
  operating_mode?: string | null;
  default_minimum_staffing?: number | null;
  custom_days?: string | null;
}

export interface BrandRule {
  id: number;
  brand_id: number;
  operating_mode: '365' | 'except_holidays' | 'weekends_holidays_off' | 'custom';
  custom_days: string | null;
  default_minimum_staffing: number;
}

export interface ProcessItem {
  id: number;
  name: string;
  description: string | null;
  brand_id: number;
  minimum_staffing: number;
  maximum_staffing: number | null;
  required_hours: number;
  priority: number;
  status: string;
  brand_name?: string | null;
  operating_mode?: string | null;
  custom_days?: string | null;
}

export interface ProcessRule {
  id: number;
  process_id: number;
  operating_mode: '365' | 'except_holidays' | 'weekends_holidays_off' | 'custom';
  custom_days: string | null;
}

export interface EmployeeAssignment {
  id: number;
  employee_id: number;
  brand_id: number;
  process_id: number;
  start_date: string;
  end_date: string | null;
  allocation_percentage: number;
  priority: number;
  is_active: boolean;
  employee_name?: string | null;
  employee_code?: string | null;
  brand_name?: string | null;
  process_name?: string | null;
}

export interface AvailabilityOverride {
  id: number;
  employee_id: number;
  date: string;
  is_available: boolean;
  reason: string | null;
  employee_name?: string | null;
}

export interface WeeklyOffItem {
  id: number;
  employee_id: number;
  year: number;
  month: number;
  weekday: number;
  employee_name?: string | null;
}

export interface LeaveRequest {
  id: number;
  employee_id: number;
  leave_type: string;
  start_date: string;
  end_date: string;
  reason: string | null;
  status: 'pending' | 'approved' | 'rejected';
  approved_by?: number | null;
  employee_name?: string | null;
}

export interface CompOffItem {
  id: number;
  employee_id: number;
  date: string;
  expires_at: string | null;
  reason: string | null;
  is_used: boolean;
  employee_name?: string | null;
}

export interface RosterSummary {
  id: number;
  year: number;
  month: number;
  pod_id: number | null;
  brand_id: number | null;
  status: 'draft' | 'published' | 'archived';
  generated_at: string;
  published_at?: string | null;
}

export interface RosterEntry {
  id: number;
  roster_id: number;
  date: string;
  employee_id: number;
  brand_id: number;
  process_id: number;
  shift_start: string;
  shift_end: string;
  status: string;
  employee_name?: string | null;
  brand_name?: string | null;
  process_name?: string | null;
  pod_id?: number | null;
  pod_name?: string | null;
}

export interface RosterConflict {
  id: number;
  roster_id: number;
  date: string;
  employee_id: number | null;
  brand_id: number | null;
  process_id: number | null;
  conflict_type: string;
  severity: 'critical' | 'warning' | 'info' | string;
  required_staffing: number;
  available_staffing: number;
  actual_staffing: number;
  explanation: string;
  suggested_resolution: string | null;
  resolution_status: string;
  employee_name?: string | null;
  brand_name?: string | null;
  process_name?: string | null;
}

export interface RosterDetail extends RosterSummary {
  entries: RosterEntry[];
  conflicts: RosterConflict[];
  required_slots: number;
  satisfied_slots: number;
  coverage_percentage: number;
}

export interface CoverageItem {
  date: string;
  brand_id: number;
  brand_name: string;
  process_id: number;
  process_name: string;
  required_staffing: number;
  actual_staffing: number;
  coverage_status: 'SATISFIED' | 'PARTIAL' | 'UNSATISFIED' | 'NOT_REQUIRED';
}

export interface BackupCandidate {
  employee_id: number;
  employee_code: string;
  full_name: string;
  designation: string;
  pod_id: number | null;
  is_assigned_backup: boolean;
  skill_match: boolean;
  current_month_days: number;
  max_working_days: number;
  match_reason: string;
}

export interface RosterVersion {
  id: number;
  roster_id: number;
  version_number: number;
  snapshot_json: string;
  created_by: number | null;
  created_at: string;
}

export interface ApprovalRequestItem {
  id: number;
  roster_id: number;
  requested_by: number;
  change_type: string;
  payload_json: string;
  status: string;
  reviewed_by: number | null;
  reviewed_at: string | null;
}

export interface ValidateResult {
  roster_id: number;
  conflict_count: number;
  coverage_percentage: number;
  required_slots: number;
  satisfied_slots: number;
  conflicts: RosterConflict[];
}

export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export const MONTHS = [
  { value: 1, label: 'January' },
  { value: 2, label: 'February' },
  { value: 3, label: 'March' },
  { value: 4, label: 'April' },
  { value: 5, label: 'May' },
  { value: 6, label: 'June' },
  { value: 7, label: 'July' },
  { value: 8, label: 'August' },
  { value: 9, label: 'September' },
  { value: 10, label: 'October' },
  { value: 11, label: 'November' },
  { value: 12, label: 'December' },
];
