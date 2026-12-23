import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, timeout } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ChangeImpact,
  ApprovalRequestItem,
  AnalyticsDashboard,
  AnalyticsFilters,
  AuthToken,
  AvailabilityOverride,
  BackupCandidate,
  Brand,
  BrandCoverageStat,
  BrandRule,
  CompOffItem,
  CoverageItem,
  ConflictExplanation,
  DashboardStats,
  Employee,
  EmployeeAssignment,
  EmployeePreference,
  Holiday,
  LeaveRequest,
  PaginatedResponse,
  Pod,
  PodDistributionStat,
  ProcessItem,
  ProcessRule,
  ProcessStat,
  NotificationItem,
  RecentActivity,
  RosterConflict,
  RosterDetail,
  RosterEntry,
  RosterAlternative,
  RosterApprovalHistory,
  RosterSummary,
  RosterVersion,
  UserProfile,
  ValidateResult,
  WeeklyOffFairnessReport,
  WeeklyOffItem,
} from '../models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  readonly baseUrl = environment.apiBaseUrl;
  private readonly reqTimeout = environment.requestTimeoutMs;

  private get<T>(path: string, params?: HttpParams): Observable<T> {
    return this.http.get<T>(`${this.baseUrl}${path}`, { params }).pipe(timeout(this.reqTimeout));
  }

  private post<T>(path: string, body: unknown): Observable<T> {
    return this.http.post<T>(`${this.baseUrl}${path}`, body).pipe(timeout(this.reqTimeout));
  }

  private put<T>(path: string, body: unknown): Observable<T> {
    return this.http.put<T>(`${this.baseUrl}${path}`, body).pipe(timeout(this.reqTimeout));
  }

  private delete<T>(path: string): Observable<T> {
    return this.http.delete<T>(`${this.baseUrl}${path}`).pipe(timeout(this.reqTimeout));
  }

  // ── Auth ──────────────────────────────────────────────────────────────────
  login(email: string, password: string): Observable<AuthToken> {
    return this.post<AuthToken>('/auth/login', { email, password });
  }

  me(): Observable<UserProfile> {
    return this.get<UserProfile>('/auth/me');
  }

  refreshToken(refreshToken: string): Observable<AuthToken> {
    return this.post<AuthToken>('/auth/refresh', { refresh_token: refreshToken });
  }

  // ── Dashboard ─────────────────────────────────────────────────────────────
  dashboard(): Observable<DashboardStats> {
    return this.get<DashboardStats>('/dashboard/stats');
  }

  analyticsDashboard(filters: AnalyticsFilters): Observable<AnalyticsDashboard> {
    let params = new HttpParams()
      .set('year', String(filters.year))
      .set('month', String(filters.month));
    if (filters.pod_id !== null) params = params.set('pod_id', String(filters.pod_id));
    if (filters.brand_id !== null) params = params.set('brand_id', String(filters.brand_id));
    if (filters.process_id !== null) params = params.set('process_id', String(filters.process_id));
    if (filters.employee_id !== null) params = params.set('employee_id', String(filters.employee_id));
    if (filters.conflict_type !== null) params = params.set('conflict_type', filters.conflict_type);
    if (filters.resolution_status !== null) {
      params = params.set('resolution_status', filters.resolution_status);
    }
    return this.get<AnalyticsDashboard>('/analytics/dashboard', params);
  }

  brandCoverage(): Observable<BrandCoverageStat[]> {
    return this.get<BrandCoverageStat[]>('/dashboard/brand-coverage');
  }

  podDistribution(): Observable<PodDistributionStat[]> {
    return this.get<PodDistributionStat[]>('/dashboard/pod-distribution');
  }

  processStats(): Observable<ProcessStat[]> {
    return this.get<ProcessStat[]>('/dashboard/process-stats');
  }

  recentActivities(): Observable<RecentActivity[]> {
    return this.get<RecentActivity[]>('/dashboard/recent-activities');
  }

  // ── Employees ─────────────────────────────────────────────────────────────
  employees(paramsObj: { search?: string; page?: number; page_size?: number; pod_id?: number | null; status?: string } = {}): Observable<PaginatedResponse<Employee>> {
    let params = new HttpParams()
      .set('page', String(paramsObj.page ?? 1))
      .set('page_size', String(paramsObj.page_size ?? 20));
    if (paramsObj.search) params = params.set('search', paramsObj.search);
    if (paramsObj.pod_id) params = params.set('pod_id', String(paramsObj.pod_id));
    if (paramsObj.status) params = params.set('status', paramsObj.status);
    return this.get<PaginatedResponse<Employee>>('/employees', params);
  }

  getEmployee(id: number): Observable<Employee> {
    return this.get<Employee>(`/employees/${id}`);
  }

  createEmployee(payload: Partial<Employee>): Observable<Employee> {
    return this.post<Employee>('/employees', payload);
  }

  updateEmployee(id: number, payload: Partial<Employee>): Observable<Employee> {
    return this.put<Employee>(`/employees/${id}`, payload);
  }

  deactivateEmployee(id: number): Observable<void> {
    return this.delete<void>(`/employees/${id}`);
  }

  // ── Pods ──────────────────────────────────────────────────────────────────
  pods(): Observable<Pod[]> {
    return this.get<Pod[]>('/pods');
  }

  createPod(payload: Partial<Pod>): Observable<Pod> {
    return this.post<Pod>('/pods', payload);
  }

  updatePod(id: number, payload: Partial<Pod>): Observable<Pod> {
    return this.put<Pod>(`/pods/${id}`, payload);
  }

  deletePod(id: number): Observable<void> {
    return this.delete<void>(`/pods/${id}`);
  }

  // ── Brands ────────────────────────────────────────────────────────────────
  brands(search = ''): Observable<Brand[]> {
    const params = search ? new HttpParams().set('search', search) : undefined;
    return this.get<Brand[]>('/brands', params);
  }

  createBrand(payload: Partial<Brand>): Observable<Brand> {
    return this.post<Brand>('/brands', payload);
  }

  updateBrand(id: number, payload: Partial<Brand>): Observable<Brand> {
    return this.put<Brand>(`/brands/${id}`, payload);
  }

  deleteBrand(id: number): Observable<void> {
    return this.delete<void>(`/brands/${id}`);
  }

  getBrandRule(brandId: number): Observable<BrandRule> {
    return this.get<BrandRule>(`/brands/${brandId}/rules`);
  }

  updateBrandRule(brandId: number, payload: Partial<BrandRule>): Observable<BrandRule> {
    return this.put<BrandRule>(`/brands/${brandId}/rules`, payload);
  }

  // ── Processes ─────────────────────────────────────────────────────────────
  processes(brandId?: number | null): Observable<ProcessItem[]> {
    const params = brandId ? new HttpParams().set('brand_id', String(brandId)) : undefined;
    return this.get<ProcessItem[]>('/processes', params);
  }

  createProcess(payload: Partial<ProcessItem>): Observable<ProcessItem> {
    return this.post<ProcessItem>('/processes', payload);
  }

  updateProcess(id: number, payload: Partial<ProcessItem>): Observable<ProcessItem> {
    return this.put<ProcessItem>(`/processes/${id}`, payload);
  }

  deleteProcess(id: number): Observable<void> {
    return this.delete<void>(`/processes/${id}`);
  }

  getProcessRule(processId: number): Observable<ProcessRule> {
    return this.get<ProcessRule>(`/processes/${processId}/rules`);
  }

  updateProcessRule(processId: number, payload: Partial<ProcessRule>): Observable<ProcessRule> {
    return this.put<ProcessRule>(`/processes/${processId}/rules`, payload);
  }

  // ── Assignments ───────────────────────────────────────────────────────────
  assignments(filters: { employee_id?: number | null; brand_id?: number | null; process_id?: number | null; active_only?: boolean } = {}): Observable<EmployeeAssignment[]> {
    let params = new HttpParams();
    if (filters.employee_id) params = params.set('employee_id', String(filters.employee_id));
    if (filters.brand_id) params = params.set('brand_id', String(filters.brand_id));
    if (filters.process_id) params = params.set('process_id', String(filters.process_id));
    if (filters.active_only) params = params.set('active_only', 'true');
    return this.get<EmployeeAssignment[]>('/assignments', params);
  }

  createAssignment(payload: Partial<EmployeeAssignment>): Observable<EmployeeAssignment> {
    return this.post<EmployeeAssignment>('/assignments', payload);
  }

  updateAssignment(id: number, payload: Partial<EmployeeAssignment>): Observable<EmployeeAssignment> {
    return this.put<EmployeeAssignment>(`/assignments/${id}`, payload);
  }

  deleteAssignment(id: number): Observable<void> {
    return this.delete<void>(`/assignments/${id}`);
  }

  // ── Leaves, Holidays, Comp-Offs, Availability, Weekly Offs ────────────────
  leaves(filters: { employee_id?: number | null; status?: string } = {}): Observable<LeaveRequest[]> {
    let params = new HttpParams();
    if (filters.employee_id) params = params.set('employee_id', String(filters.employee_id));
    if (filters.status) params = params.set('status', filters.status);
    return this.get<LeaveRequest[]>('/leaves', params);
  }

  createLeave(payload: Partial<LeaveRequest>): Observable<LeaveRequest> {
    return this.post<LeaveRequest>('/leaves', payload);
  }

  approveLeave(id: number): Observable<LeaveRequest> {
    return this.post<LeaveRequest>(`/leaves/${id}/approve`, {});
  }

  rejectLeave(id: number): Observable<LeaveRequest> {
    return this.post<LeaveRequest>(`/leaves/${id}/reject`, {});
  }

  holidays(): Observable<Holiday[]> {
    return this.get<Holiday[]>('/holidays');
  }

  createHoliday(payload: Partial<Holiday>): Observable<Holiday> {
    return this.post<Holiday>('/holidays', payload);
  }

  updateHoliday(id: number, payload: Partial<Holiday>): Observable<Holiday> {
    return this.put<Holiday>(`/holidays/${id}`, payload);
  }

  deleteHoliday(id: number): Observable<void> {
    return this.delete<void>(`/holidays/${id}`);
  }

  compOffs(employeeId?: number | null): Observable<CompOffItem[]> {
    const params = employeeId ? new HttpParams().set('employee_id', String(employeeId)) : undefined;
    return this.get<CompOffItem[]>('/comp-offs', params);
  }

  createCompOff(payload: Partial<CompOffItem>): Observable<CompOffItem> {
    return this.post<CompOffItem>('/comp-offs', payload);
  }

  toggleCompOff(id: number): Observable<CompOffItem> {
    return this.post<CompOffItem>(`/comp-offs/${id}/toggle-used`, {});
  }

  deleteCompOff(id: number): Observable<void> {
    return this.delete<void>(`/comp-offs/${id}`);
  }

  availability(employeeId?: number | null): Observable<AvailabilityOverride[]> {
    const params = employeeId ? new HttpParams().set('employee_id', String(employeeId)) : undefined;
    return this.get<AvailabilityOverride[]>('/availability', params);
  }

  setAvailability(payload: Partial<AvailabilityOverride>): Observable<AvailabilityOverride> {
    return this.post<AvailabilityOverride>('/availability', payload);
  }

  deleteAvailability(id: number): Observable<void> {
    return this.delete<void>(`/availability/${id}`);
  }

  weeklyOffs(filters: { employee_id?: number | null; year?: number; month?: number } = {}): Observable<WeeklyOffItem[]> {
    let params = new HttpParams();
    if (filters.employee_id) params = params.set('employee_id', String(filters.employee_id));
    if (filters.year) params = params.set('year', String(filters.year));
    if (filters.month) params = params.set('month', String(filters.month));
    return this.get<WeeklyOffItem[]>('/weekly-offs', params);
  }

  createWeeklyOff(payload: Partial<WeeklyOffItem>): Observable<WeeklyOffItem> {
    return this.post<WeeklyOffItem>('/weekly-offs', payload);
  }

  deleteWeeklyOff(id: number): Observable<void> {
    return this.delete<void>(`/weekly-offs/${id}`);
  }

  weeklyOffFairness(year: number, month: number, podId?: number | null): Observable<WeeklyOffFairnessReport> {
    let params = new HttpParams().set('year', String(year)).set('month', String(month));
    if (podId != null) params = params.set('pod_id', String(podId));
    return this.get<WeeklyOffFairnessReport>('/weekly-offs/fairness-report', params);
  }

  preferences(filters: { employee_id?: number | null; status?: string } = {}): Observable<EmployeePreference[]> {
    let params = new HttpParams();
    if (filters.employee_id != null) params = params.set('employee_id', String(filters.employee_id));
    if (filters.status) params = params.set('status', filters.status);
    return this.get<EmployeePreference[]>('/preferences', params);
  }

  createPreference(payload: Partial<EmployeePreference>): Observable<EmployeePreference> {
    return this.post<EmployeePreference>('/preferences', payload);
  }

  updatePreference(id: number, payload: Partial<EmployeePreference>): Observable<EmployeePreference> {
    return this.put<EmployeePreference>(`/preferences/${id}`, payload);
  }

  approvePreference(id: number): Observable<EmployeePreference> {
    return this.post<EmployeePreference>(`/preferences/${id}/approve`, {});
  }

  rejectPreference(id: number, rejection_reason: string): Observable<EmployeePreference> {
    return this.post<EmployeePreference>(`/preferences/${id}/reject`, { rejection_reason });
  }

  deletePreference(id: number): Observable<void> {
    return this.delete<void>(`/preferences/${id}`);
  }

  notifications(unreadOnly = false, limit = 50): Observable<NotificationItem[]> {
    const params = new HttpParams()
      .set('unread_only', String(unreadOnly))
      .set('limit', String(limit));
    return this.get<NotificationItem[]>('/notifications', params);
  }

  unreadNotificationCount(): Observable<{ unread_count: number }> {
    return this.get<{ unread_count: number }>('/notifications/unread-count');
  }

  markNotificationRead(id: number): Observable<NotificationItem> {
    return this.put<NotificationItem>(`/notifications/${id}/read`, {});
  }

  markAllNotificationsRead(): Observable<{ updated: number }> {
    return this.put<{ updated: number }>('/notifications/read-all', {});
  }

  // ── Rosters ───────────────────────────────────────────────────────────────
  listRosters(year?: number, month?: number): Observable<RosterSummary[]> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get<RosterSummary[]>('/rosters', params);
  }

  generateRoster(year: number, month: number, pod_id: number | null = null, brand_id: number | null = null): Observable<RosterDetail> {
    return this.post<RosterDetail>('/rosters/generate', { year, month, pod_id, brand_id });
  }

  getRoster(id: number): Observable<RosterDetail> {
    return this.get<RosterDetail>(`/rosters/${id}`);
  }

  validateRoster(rosterId?: number, year?: number, month?: number): Observable<ValidateResult> {
    return this.post<ValidateResult>('/rosters/validate', { roster_id: rosterId ?? null, year: year ?? null, month: month ?? null });
  }

  publishRoster(rosterId: number): Observable<RosterSummary> {
    return this.post<RosterSummary>(`/rosters/${rosterId}/publish`, {});
  }

  submitRosterForApproval(rosterId: number): Observable<RosterSummary> {
    return this.post<RosterSummary>(`/rosters/${rosterId}/submit-approval`, {});
  }

  reviewRosterAsPodLead(
    rosterId: number,
    action: 'approve' | 'reject' | 'request_changes',
    comments?: string,
  ): Observable<RosterSummary> {
    return this.post<RosterSummary>(`/rosters/${rosterId}/pod-approve`, { action, comments });
  }

  reviewRosterAsManager(
    rosterId: number,
    action: 'approve' | 'reject' | 'request_changes',
    comments?: string,
  ): Observable<RosterSummary> {
    return this.post<RosterSummary>(`/rosters/${rosterId}/manager-approve`, { action, comments });
  }

  rosterApprovalHistory(rosterId: number): Observable<RosterApprovalHistory[]> {
    return this.get<RosterApprovalHistory[]>(`/rosters/${rosterId}/approval-history`);
  }

  generateRosterAlternatives(payload: { year: number; month: number; pod_id: number | null; brand_id: number | null }): Observable<{ roster_id: number; alternatives: RosterAlternative[] }> {
    return this.post('/rosters/generate-alternatives', payload);
  }

  selectRosterAlternative(id: number): Observable<{ status: string; approval_request_id?: number; roster?: RosterDetail }> {
    return this.post(`/rosters/alternatives/${id}/select`, {});
  }

  changeImpact(
    rosterId: number,
    employeeId: number,
    startDate: string,
    endDate: string,
  ): Observable<ChangeImpact> {
    const params = new HttpParams()
      .set('roster_id', String(rosterId))
      .set('employee_id', String(employeeId))
      .set('start_date', startDate)
      .set('end_date', endDate);
    return this.get<ChangeImpact>('/rosters/change-impact', params);
  }

  regenerateAffected(payload: { roster_id: number; employee_id: number; start_date: string; end_date: string }): Observable<ChangeImpact & { approval_request_id: number }> {
    return this.post('/rosters/regenerate-affected', payload);
  }

  explainConflict(id: number): Observable<ConflictExplanation> {
    return this.post<ConflictExplanation>(`/conflicts/${id}/explain`, {});
  }

  exportRosterCsv(rosterId: number): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/rosters/${rosterId}/export/csv`, { responseType: 'blob' }).pipe(timeout(this.reqTimeout));
  }

  exportRosterExcel(rosterId: number): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/rosters/${rosterId}/export/excel`, { responseType: 'blob' }).pipe(timeout(this.reqTimeout));
  }

  addRosterEntry(rosterId: number, payload: Partial<RosterEntry>): Observable<RosterEntry> {
    return this.post<RosterEntry>(`/rosters/${rosterId}/entries`, payload);
  }

  editRosterEntry(entryId: number, payload: Partial<RosterEntry>): Observable<RosterEntry> {
    return this.put<RosterEntry>(`/rosters/entries/${entryId}`, payload);
  }

  deleteRosterEntry(entryId: number): Observable<void> {
    return this.delete<void>(`/rosters/entries/${entryId}`);
  }

  companyRosterView(year?: number, month?: number): Observable<{ roster: RosterSummary | null; entries: RosterEntry[]; conflicts?: RosterConflict[]; coverage_percentage?: number }> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get('/rosters/company-view', params);
  }

  podRosterView(podId: number, year?: number, month?: number): Observable<{ pod_id: number; roster_id?: number; entries: RosterEntry[] }> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get(`/rosters/pod-view/${podId}`, params);
  }

  brandRosterView(brandId: number, year?: number, month?: number): Observable<{ brand_id: number; roster_id?: number; entries: RosterEntry[] }> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get(`/rosters/brand-view/${brandId}`, params);
  }

  processRosterView(processId: number, year?: number, month?: number): Observable<{ process_id: number; roster_id?: number; entries: RosterEntry[] }> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get(`/rosters/process-view/${processId}`, params);
  }

  employeeRosterView(employeeId: number, year?: number, month?: number): Observable<RosterEntry[]> {
    let params = new HttpParams();
    if (year) params = params.set('year', String(year));
    if (month) params = params.set('month', String(month));
    return this.get<RosterEntry[]>(`/rosters/employee-view/${employeeId}`, params);
  }

  rosterCoverage(rosterId: number, filters: { brand_id?: number | null; process_id?: number | null; status?: string } = {}): Observable<{ roster_id: number; items: CoverageItem[]; total: number }> {
    let params = new HttpParams();
    if (filters.brand_id) params = params.set('brand_id', String(filters.brand_id));
    if (filters.process_id) params = params.set('process_id', String(filters.process_id));
    if (filters.status) params = params.set('status', filters.status);
    return this.get(`/rosters/${rosterId}/coverage`, params);
  }

  eligibleBackups(rosterId: number, date: string, brandId: number, processId: number, excludeEmployeeId?: number | null): Observable<BackupCandidate[]> {
    let params = new HttpParams()
      .set('date', date)
      .set('brand_id', String(brandId))
      .set('process_id', String(processId));
    if (excludeEmployeeId) params = params.set('exclude_employee_id', String(excludeEmployeeId));
    return this.get<BackupCandidate[]>(`/rosters/${rosterId}/eligible-backups`, params);
  }

  rosterVersions(rosterId: number): Observable<RosterVersion[]> {
    return this.get<RosterVersion[]>(`/rosters/${rosterId}/versions`);
  }

  approvalRequests(rosterId?: number | null): Observable<ApprovalRequestItem[]> {
    const params = rosterId ? new HttpParams().set('roster_id', String(rosterId)) : undefined;
    return this.get<ApprovalRequestItem[]>('/rosters/approval-requests', params);
  }

  createApprovalRequest(rosterId: number, change_type: string, payload: Record<string, unknown>): Observable<ApprovalRequestItem> {
    return this.post<ApprovalRequestItem>(`/rosters/${rosterId}/approval-requests`, { change_type, payload });
  }

  approveChangeRequest(requestId: number): Observable<ApprovalRequestItem> {
    return this.post<ApprovalRequestItem>(`/rosters/approval-requests/${requestId}/approve`, {});
  }

  rejectChangeRequest(requestId: number): Observable<ApprovalRequestItem> {
    return this.post<ApprovalRequestItem>(`/rosters/approval-requests/${requestId}/reject`, {});
  }

  // ── Conflicts ─────────────────────────────────────────────────────────────
  conflicts(filters: {
    roster_id?: number | null;
    severity?: string;
    resolution_status?: string;
    brand_id?: number | null;
    process_id?: number | null;
    conflict_type?: string;
    page?: number;
    page_size?: number;
  } = {}): Observable<PaginatedResponse<RosterConflict>> {
    let params = new HttpParams()
      .set('page', String(filters.page ?? 1))
      .set('page_size', String(filters.page_size ?? 100));
    if (filters.roster_id) params = params.set('roster_id', String(filters.roster_id));
    if (filters.severity) params = params.set('severity', filters.severity);
    if (filters.resolution_status) params = params.set('resolution_status', filters.resolution_status);
    if (filters.brand_id) params = params.set('brand_id', String(filters.brand_id));
    if (filters.process_id) params = params.set('process_id', String(filters.process_id));
    if (filters.conflict_type) params = params.set('conflict_type', filters.conflict_type);
    return this.get<PaginatedResponse<RosterConflict>>('/conflicts', params);
  }

  resolveConflict(id: number): Observable<RosterConflict> {
    return this.post<RosterConflict>(`/conflicts/${id}/resolve`, {});
  }
}
