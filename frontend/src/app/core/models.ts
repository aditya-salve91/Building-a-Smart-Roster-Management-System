export interface DashboardStats {
  total_employees: number;
  active_employees: number;
  total_brands: number;
  total_processes: number;
  total_pods: number;
  total_pod_leads: number;
  employees_working_today: number;
  employees_on_leave: number;
  employees_on_weekly_off: number;
  monthly_coverage_percentage: number;
  unresolved_conflicts: number;
}

export interface Employee {
  id: number;
  employee_code: string;
  full_name: string;
  email: string;
  phone: string;
  pod_id: number | null;
  employment_status: 'active' | 'inactive';
  designation: string;
  weekly_off_preference: number;
  max_working_days: number;
  max_daily_hours: number;
  skills: string | null;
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
}

export interface RosterConflict {
  id: number;
  roster_id: number;
  date: string;
  employee_id: number | null;
  brand_id: number | null;
  process_id: number | null;
  conflict_type: string;
  severity: 'critical' | 'warning';
  required_staffing: number;
  actual_staffing: number;
  explanation: string;
  resolution_status: string;
}

export interface RosterDetail {
  id: number;
  year: number;
  month: number;
  status: 'draft' | 'published';
  entries: RosterEntry[];
  conflicts: RosterConflict[];
}
