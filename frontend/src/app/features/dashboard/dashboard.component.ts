import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import type { EChartsOption } from 'echarts';
import { AuthService } from '../../core/services/auth.service';
import { AnalyticsDashboard, AnalyticsFilters, Holiday, RecentActivity } from '../../core/models';
import { AnalyticsChartComponent } from './analytics-chart.component';
import { DashboardStore } from './dashboard.store';

const CHART_COLORS = ['#2563eb', '#14b8a6', '#f59e0b', '#8b5cf6', '#ef4444', '#06b6d4', '#84cc16'];

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, AnalyticsChartComponent],
  providers: [DashboardStore],
  template: `
    <div class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">Operations Overview</p>
          <h1>Workforce Analytics</h1>
          <p class="subtitle">Interactive roster, staffing, leave, and conflict insights from live database records.</p>
        </div>
        <div class="header-actions">
          <div class="live-status" aria-live="polite">
            <span class="live-dot" [class.updating]="refreshing" [class.stale]="!!errorMessage"></span>
            <span>
              {{ refreshing ? 'Updating' : errorMessage ? 'Stale · ' + (lastUpdated ? (lastUpdated | date:'mediumTime') : 'Unavailable') : (lastUpdated ? 'Live · ' + (lastUpdated | date:'mediumTime') : 'Connecting') }}
            </span>
            <small>{{ errorMessage ? 'Refresh will retry automatically' : 'Auto-refreshes every 30 seconds' }}</small>
          </div>
          <button class="btn btn-secondary btn-sm" (click)="load()" [disabled]="refreshing">
            ↻ {{ refreshing ? 'Updating' : 'Refresh' }}
          </button>
          @if (auth.isManager) {
            <a class="btn btn-sm" routerLink="/rosters">Manage Rosters</a>
          }
        </div>
      </header>

      <section class="filter-panel card" aria-label="Analytics filters">
        <label class="field">
          Month
          <input type="month" [value]="period" (change)="setPeriod($event)">
        </label>
        <label class="field">
          Pod
          <select [value]="filters.pod_id ?? ''" (change)="setNumberFilter('pod_id', $event)">
            <option value="">All pods</option>
            @for (pod of options?.pods ?? []; track pod.id) {
              <option [value]="pod.id">{{ pod.name }}</option>
            }
          </select>
        </label>
        <label class="field">
          Brand
          <select [value]="filters.brand_id ?? ''" (change)="setNumberFilter('brand_id', $event)">
            <option value="">All brands</option>
            @for (brand of options?.brands ?? []; track brand.id) {
              <option [value]="brand.id">{{ brand.name }}</option>
            }
          </select>
        </label>
        <label class="field">
          Process
          <select [value]="filters.process_id ?? ''" (change)="setNumberFilter('process_id', $event)">
            <option value="">All processes</option>
            @for (process of filteredProcesses; track process.id) {
              <option [value]="process.id">{{ process.name }} · {{ brandName(process.brand_id) }}</option>
            }
          </select>
        </label>
        <label class="field">
          Employee
          <select [value]="filters.employee_id ?? ''" (change)="setNumberFilter('employee_id', $event)">
            <option value="">All employees</option>
            @for (employee of filteredEmployees; track employee.id) {
              <option [value]="employee.id">{{ employee.name }}</option>
            }
          </select>
        </label>
        <label class="field">
          Conflict type
          <select [value]="filters.conflict_type ?? ''" (change)="setStringFilter('conflict_type', $event)">
            <option value="">All conflict types</option>
            @for (kind of options?.conflict_types ?? []; track kind) {
              <option [value]="kind">{{ kind.replaceAll('_', ' ') }}</option>
            }
          </select>
        </label>
        <label class="field">
          Resolution
          <select [value]="filters.resolution_status ?? ''" (change)="setStringFilter('resolution_status', $event)">
            <option value="">All statuses</option>
            @for (status of options?.resolution_statuses ?? []; track status) {
              <option [value]="status">{{ status }}</option>
            }
          </select>
        </label>
        <button class="btn btn-ghost btn-sm reset-btn" (click)="resetFilters()">Reset filters</button>
      </section>

      @if (errorMessage && !analytics) {
        <div class="alert alert-danger">
          {{ errorMessage }}
          <button class="btn btn-secondary btn-sm" (click)="load()">Try again</button>
        </div>
      } @else if (loading && !analytics) {
        <div class="page-loading" role="status">Loading the latest workforce data…</div>
      } @else if (analytics) {
        @if (errorMessage) {
          <div class="alert alert-warning refresh-warning" role="alert">
            {{ errorMessage }} Showing the last successful snapshot
            @if (lastUpdated) { from {{ lastUpdated | date:'mediumTime' }}. }
            <button class="btn btn-secondary btn-sm" (click)="load()">Retry</button>
          </div>
        }
        <section class="stats-grid">
          <article class="stat-card">
            <span>Total Employees</span>
            <strong>{{ analytics.summary.total_employees }}</strong>
            <small>{{ analytics.summary.active_employees }} active · {{ analytics.summary.assigned_employees }} assigned</small>
          </article>
          <article class="stat-card">
            <span>Brands</span>
            <strong>{{ analytics.summary.total_brands }}</strong>
            <small>In the selected scope</small>
          </article>
          <article class="stat-card">
            <span>Processes</span>
            <strong>{{ analytics.summary.total_processes }}</strong>
            <small>{{ analytics.summary.total_pods }} pods in scope</small>
          </article>
          <article class="stat-card" [class.success]="(analytics.summary.monthly_coverage_percentage ?? 0) >= 95" [class.warning]="(analytics.summary.monthly_coverage_percentage ?? 0) < 95 && analytics.summary.monthly_coverage_percentage !== null" [class.danger]="analytics.summary.monthly_coverage_percentage === null">
            <span>Roster Coverage</span>
            <strong>{{ analytics.summary.monthly_coverage_percentage === null ? '—' : analytics.summary.monthly_coverage_percentage + '%' }}</strong>
            <small>{{ analytics.summary.filled_slots }} / {{ analytics.summary.required_slots }} required slots</small>
          </article>
          <article class="stat-card">
            <span>Scheduled Employees</span>
            <strong>{{ analytics.summary.scheduled_employees }}</strong>
            <small>Unique employees with roster entries</small>
          </article>
          <article class="stat-card" [class.danger]="analytics.summary.unresolved_conflicts > 0">
            <span>Unresolved Conflicts</span>
            <strong>{{ analytics.summary.unresolved_conflicts }}</strong>
            <small>{{ analytics.summary.total_conflicts }} matching conflicts total</small>
          </article>
        </section>

        @if (analytics.roster.roster_id === null) {
          <div class="alert alert-info roster-notice">
            No roster exists for {{ selectedMonthLabel }} with these filters. Roster charts will populate after a roster is generated.
            @if (auth.isManager) { <a routerLink="/rosters" class="link">Generate a roster →</a> }
          </div>
        }

        <section class="analytics-grid">
          <app-analytics-chart
            title="Employees by Pod"
            subtitle="Employee counts include active and inactive records."
            [option]="podOption"
            [hasData]="analytics.employees.by_pod.length > 0"
            [loading]="loading"
            [error]="chartError"
            (chartClick)="filterByPod($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Employee Status"
            subtitle="Employment status from employee records."
            [option]="employeeStatusOption"
            [hasData]="hasEmployeeStatusData"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Brand Allocation"
            subtitle="Distinct active employees assigned to each brand."
            [option]="brandAllocationOption"
            [height]="brandAllocationHeight"
            [hasData]="analytics.brands.allocation.length > 0"
            [loading]="loading"
            [error]="chartError"
            (chartClick)="filterByBrand($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Process Distribution"
            subtitle="Distinct active employees assigned to each process."
            [option]="processDistributionOption"
            [height]="processDistributionHeight"
            [hasData]="analytics.processes.distribution.length > 0"
            [loading]="loading"
            [error]="chartError"
            (chartClick)="filterByProcess($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Employee Workload"
            subtitle="Active assignments and scheduled working days for the selected month."
            [option]="workloadOption"
            [height]="workloadChartHeight"
            [hasData]="analytics.employees.workload.length > 0"
            [loading]="loading"
            [error]="chartError"
            [height]="340">
          </app-analytics-chart>

          <app-analytics-chart
            title="Monthly Roster Status"
            subtitle="One exclusive status per active employee in the roster scope per day; roster entries take precedence."
            [option]="rosterStatusOption"
            [hasData]="hasRoster && analytics.roster.daily_status.length > 0"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError"
            [height]="340">
          </app-analytics-chart>

          <app-analytics-chart
            title="Daily Roster Coverage"
            subtitle="Filled required slots divided by required slots on operating days."
            [option]="coverageOption"
            [hasData]="hasRoster && analytics.roster.coverage_trend.length > 0"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Weekly Staffing Comparison"
            subtitle="Required slots compared with filled and unfilled slots."
            [option]="weeklyComparisonOption"
            [hasData]="hasRoster && analytics.roster.weekly_comparison.length > 0"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Approved Leave Trend"
            subtitle="Approved leave days by month in the selected year."
            [option]="leaveTrendOption"
            [hasData]="hasLeaveTrend"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Approved Leave by Type"
            subtitle="Approved leave requests only."
            [option]="leaveTypeOption"
            [hasData]="analytics.leaves.by_type.length > 0"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Approved Leave by Pod"
            subtitle="Approved leave days grouped by employee pod."
            [option]="leaveByPodOption"
            [hasData]="hasLeaveByPod"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Conflict Distribution"
            subtitle="Conflict categories for the selected month and filters."
            [option]="conflictDistributionOption"
            [hasData]="analytics.conflicts.distribution.length > 0"
            [loading]="loading"
            [error]="chartError"
            (chartClick)="filterByConflictType($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Conflicts by Severity"
            subtitle="Only severity levels present in matching conflict records."
            [option]="conflictSeverityOption"
            [hasData]="analytics.conflicts.severity.length > 0"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Unresolved Conflicts by Brand"
            subtitle="Unresolved conflict records for the selected roster."
            [option]="brandConflictOption"
            [height]="brandConflictHeight"
            [hasData]="hasBrandConflicts"
            [loading]="loading"
            [error]="chartError"
            [height]="340"
            (chartClick)="filterByBrand($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Conflict Trend"
            subtitle="Stored conflict records by roster month in the selected year."
            [option]="conflictTrendOption"
            [hasData]="hasConflictTrend"
            [loading]="loading"
            [error]="chartError">
          </app-analytics-chart>

          <app-analytics-chart
            title="Brand Coverage"
            subtitle="Required and filled staffing slots; non-operating days are excluded."
            [option]="brandCoverageOption"
            [height]="brandCoverageHeight"
            [hasData]="analytics.brands.coverage.length > 0 && hasCoverageSlots"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError"
            [height]="340"
            (chartClick)="filterByBrand($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Brand Coverage Percentage"
            subtitle="Filled required slots as a percentage of required slots."
            [option]="brandCoveragePercentageOption"
            [height]="brandCoverageHeight"
            [hasData]="hasRoster && hasCoverageSlots"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError"
            [height]="340"
            (chartClick)="filterByBrand($event)">
          </app-analytics-chart>

          <app-analytics-chart
            title="Process Coverage"
            subtitle="Required, filled, and unfilled slots for each process."
            [option]="processCoverageOption"
            [height]="processCoverageHeight"
            [hasData]="analytics.processes.coverage.length > 0 && hasCoverageSlots"
            [emptyMessage]="rosterEmptyMessage"
            [loading]="loading"
            [error]="chartError"
            [height]="340">
          </app-analytics-chart>
        </section>

        <section class="two-col">
          <article class="card">
            <div class="card-head">
              <h2>Upcoming Holidays</h2>
              <a routerLink="/availability" class="link">Manage →</a>
            </div>
            @if (upcomingHolidays.length) {
              <ul class="clean-list">
                @for (holiday of upcomingHolidays; track holiday.id) {
                  <li>
                    <div><strong>{{ holiday.name }}</strong><small>{{ holiday.recurring ? 'Recurring annual' : 'One-time' }}</small></div>
                    <span class="badge badge-info">{{ holiday.date }}</span>
                  </li>
                }
              </ul>
            } @else {
              <p class="subtitle">No holidays configured yet.</p>
            }
          </article>
          <article class="card">
            <div class="card-head">
              <h2>Recent Roster Activity</h2>
              <a routerLink="/rosters" class="link">Open rosters →</a>
            </div>
            @if (activities.length) {
              <ul class="clean-list">
                @for (activity of activities.slice(0, 6); track activity.roster_id) {
                  <li>
                    <div><strong>Roster {{ activity.year }}-{{ activity.month < 10 ? '0' + activity.month : activity.month }}</strong><small>{{ activity.created_at | date:'medium' }}</small></div>
                    <span class="badge" [class.badge-success]="activity.status === 'published'">{{ activity.status }}</span>
                  </li>
                }
              </ul>
            } @else {
              <p class="subtitle">No rosters generated yet.</p>
            }
          </article>
        </section>
      }
    </div>
  `,
  styles: [`
    .filter-panel { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; margin-bottom: 18px; }
    .field { min-width: 130px; flex: 1 1 130px; }
    .field select { width: 100%; min-width: 0; }
    .reset-btn { min-height: 38px; }
    .live-status { display: flex; align-items: center; gap: 7px; color: var(--success); font-size: 12px; font-weight: 700; }
    .live-status small { color: var(--muted); font-size: 11px; font-weight: 400; }
    .live-dot { width: 8px; height: 8px; border-radius: 50%; background: #16a34a; }
    .live-dot.updating { background: #f59e0b; animation: pulse 1s ease-in-out infinite alternate; }
    .live-dot.stale { background: #d97706; }
    .page-loading { padding: 48px 20px; color: var(--muted); text-align: center; }
    .refresh-warning { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }
    .roster-notice { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }
    .analytics-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; gap: 16px; margin-bottom: 18px; }
    .two-col { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 18px; }
    .card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
    .link { color: var(--primary); font-size: 12.5px; font-weight: 600; text-decoration: none; }
    .link:hover { text-decoration: underline; }
    .clean-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
    .clean-list li { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding-bottom: 10px; border-bottom: 1px solid #f1f5f9; }
    .clean-list li:last-child { border-bottom: 0; padding-bottom: 0; }
    .clean-list small { display: block; color: var(--muted); font-size: 11.5px; }
    @media (max-width: 900px) { .analytics-grid, .two-col { grid-template-columns: 1fr; } }
    @media (max-width: 600px) { .page { padding: 18px 14px; } .field { flex-basis: 100%; } }
    @keyframes pulse { from { opacity: 1; } to { opacity: 0.35; } }
  `],
})
export class DashboardComponent {
  private readonly store = inject(DashboardStore);
  readonly auth = inject(AuthService);

  get analytics(): AnalyticsDashboard | undefined {
    const state = this.store.state();
    return this.store.hasCurrentAnalytics() ? state.analytics ?? undefined : undefined;
  }

  get options(): AnalyticsDashboard['options'] | null {
    return this.store.state().options;
  }

  get filters(): AnalyticsFilters {
    return this.store.state().filters;
  }

  get activities(): RecentActivity[] {
    return this.store.state().activities;
  }

  get upcomingHolidays(): Holiday[] {
    return this.store.state().upcomingHolidays;
  }

  get refreshing(): boolean {
    return this.store.state().refreshing;
  }

  get loading(): boolean {
    const state = this.store.state();
    return !this.store.hasCurrentAnalytics() && !state.error;
  }

  get errorMessage(): string {
    return this.store.state().error ?? '';
  }

  get lastUpdated(): Date | null {
    return this.store.state().lastUpdated;
  }

  get period(): string {
    return `${this.filters.year}-${String(this.filters.month).padStart(2, '0')}`;
  }

  get selectedMonthLabel(): string {
    return new Date(this.filters.year, this.filters.month - 1).toLocaleDateString(undefined, {
      month: 'long',
      year: 'numeric',
    });
  }

  get filteredProcesses() {
    const processes = this.options?.processes ?? [];
    return this.filters.brand_id === null
      ? processes
      : processes.filter(process => process.brand_id === this.filters.brand_id);
  }

  get filteredEmployees() {
    const employees = this.options?.employees ?? [];
    return this.filters.pod_id === null
      ? employees
      : employees.filter(employee => employee.pod_id === this.filters.pod_id);
  }

  get hasRoster(): boolean {
    return this.analytics?.roster.roster_id !== null && this.analytics?.roster.roster_id !== undefined;
  }

  get rosterEmptyMessage(): string {
    return this.hasRoster ? 'No roster data is available for this selection.' : 'Generate a roster for this month to view coverage.';
  }

  get chartError(): string {
    return this.analytics ? '' : this.errorMessage;
  }

  get hasLeaveTrend(): boolean {
    return this.analytics?.leaves.monthly_trend.some(row => row.approved_leave_days > 0) ?? false;
  }

  get hasConflictTrend(): boolean {
    return this.analytics?.conflicts.monthly_trend.some(row => row.conflicts > 0) ?? false;
  }

  get hasCoverageSlots(): boolean {
    return (this.analytics?.summary.required_slots ?? 0) > 0;
  }

  get hasLeaveByPod(): boolean {
    return this.analytics?.leaves.by_pod.some(row => row.leave_days > 0) ?? false;
  }

  get hasBrandConflicts(): boolean {
    return this.analytics?.conflicts.by_brand.some(row => row.unresolved_conflicts > 0) ?? false;
  }

  get hasEmployeeStatusData(): boolean {
    return this.analytics?.employees.statuses.some(row => row.count > 0) ?? false;
  }

  load(): void {
    this.store.refresh();
  }

  setPeriod(event: Event): void {
    const period = (event.target as HTMLInputElement).value;
    const [year, month] = period.split('-').map(Number);
    if (!year || !month) return;
    this.store.setFilters({ ...this.filters, year, month });
  }

  setNumberFilter(field: 'pod_id' | 'brand_id' | 'process_id' | 'employee_id', event: Event): void {
    const raw = (event.target as HTMLSelectElement).value;
    const value = raw ? Number(raw) : null;
    const filters: AnalyticsFilters = { ...this.filters, [field]: value };
    if (field === 'pod_id' && value !== null && this.filters.employee_id !== null) {
      const selectedEmployee = this.options?.employees.find(employee => employee.id === this.filters.employee_id);
      if (selectedEmployee?.pod_id !== value) filters.employee_id = null;
    }
    if (field === 'brand_id' && this.filters.process_id !== null) {
      const selectedProcess = this.options?.processes.find(process => process.id === this.filters.process_id);
      if (value !== null && selectedProcess?.brand_id !== value) filters.process_id = null;
    }
    this.store.setFilters(filters);
  }

  setStringFilter(field: 'conflict_type' | 'resolution_status', event: Event): void {
    const value = (event.target as HTMLSelectElement).value || null;
    this.store.setFilters({ ...this.filters, [field]: value });
  }

  resetFilters(): void {
    this.store.resetFilters();
  }

  filterByPod(event: unknown): void {
    const name = this.chartItemName(event);
    const pod = this.options?.pods.find(option => option.name === name);
    if (pod) this.setFilterValue('pod_id', pod.id);
  }

  filterByBrand(event: unknown): void {
    const name = this.chartItemName(event);
    const brand = this.options?.brands.find(option => option.name === name);
    if (brand) {
      this.store.setFilters({ ...this.filters, brand_id: brand.id, process_id: null });
    }
  }

  filterByProcess(event: unknown): void {
    const name = this.chartItemName(event);
    const process = this.options?.processes.find(option => {
      const brandName = this.options?.brands.find(brand => brand.id === option.brand_id)?.name;
      return option.name === name || `${option.name} · ${brandName}` === name;
    });
    if (process) {
      this.store.setFilters({ ...this.filters, brand_id: process.brand_id ?? null, process_id: process.id });
    }
  }

  filterByConflictType(event: unknown): void {
    const name = this.chartItemName(event);
    if (name) this.setFilterValue('conflict_type', name);
  }

  private setFilterValue(field: 'pod_id' | 'conflict_type', value: number | string): void {
    this.store.setFilters({ ...this.filters, [field]: value });
  }

  private chartItemName(event: unknown): string | null {
    if (typeof event !== 'object' || event === null || !('name' in event)) return null;
    return typeof event.name === 'string' ? event.name : null;
  }

  brandName(brandId: number | undefined): string {
    return this.options?.brands.find(brand => brand.id === brandId)?.name ?? 'Unknown brand';
  }

  private rowChartHeight(rowCount: number): number {
    return Math.max(280, Math.min(820, rowCount * 24 + 70));
  }

  get brandAllocationHeight(): number {
    return this.rowChartHeight(this.analytics?.brands.allocation.length ?? 0);
  }

  get processDistributionHeight(): number {
    return this.rowChartHeight(this.analytics?.processes.distribution.length ?? 0);
  }

  get workloadChartHeight(): number {
    return this.rowChartHeight(Math.min(this.analytics?.employees.workload.length ?? 0, 15));
  }

  get brandConflictHeight(): number {
    return this.rowChartHeight(this.analytics?.conflicts.by_brand.length ?? 0);
  }

  get brandCoverageHeight(): number {
    return this.rowChartHeight(this.analytics?.brands.coverage.length ?? 0);
  }

  get processCoverageHeight(): number {
    return this.rowChartHeight(this.analytics?.processes.coverage.length ?? 0);
  }

  get podOption(): EChartsOption {
    const rows = this.analytics?.employees.by_pod ?? [];
    return {
      color: [CHART_COLORS[0]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 18, right: 18, top: 20, bottom: 42, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => row.pod_name), axisLabel: { interval: 0, rotate: 18 } },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ name: 'Employees', type: 'bar', data: rows.map(row => row.employee_count), itemStyle: { borderRadius: [5, 5, 0, 0] } }],
    };
  }

  get employeeStatusOption(): EChartsOption {
    const rows = this.analytics?.employees.statuses ?? [];
    return {
      color: [CHART_COLORS[1], '#94a3b8'],
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { bottom: 0 },
      series: [{
        name: 'Employees',
        type: 'pie',
        radius: ['42%', '70%'],
        center: ['50%', '45%'],
        data: rows.map(row => ({ name: row.status, value: row.count })),
        label: { formatter: '{b}: {c}' },
      }],
    };
  }

  get brandAllocationOption(): EChartsOption {
    const rows = this.analytics?.brands.allocation ?? [];
    return {
      color: [CHART_COLORS[0], CHART_COLORS[1], '#94a3b8'],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 12, right: 20, top: 16, bottom: 16, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => row.brand_name), inverse: true },
      series: [
        {
          name: 'Single-employee brands',
          type: 'bar',
          data: rows.map(row => row.staffing_pattern === 'single_employee' ? row.employee_count : 0),
        },
        {
          name: 'Multi-employee brands',
          type: 'bar',
          data: rows.map(row => row.staffing_pattern === 'multiple_employees' ? row.employee_count : 0),
        },
        {
          name: 'Unassigned brands',
          type: 'bar',
          data: rows.map(row => row.staffing_pattern === 'unassigned' ? row.employee_count : 0),
        },
      ],
    };
  }

  get processDistributionOption(): EChartsOption {
    const rows = this.analytics?.processes.distribution ?? [];
    return {
      color: [CHART_COLORS[1]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 12, right: 20, top: 16, bottom: 20, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => `${row.process_name} · ${row.brand_name}`), inverse: true },
      series: [{ name: 'Assigned employees', type: 'bar', data: rows.map(row => row.employee_count), itemStyle: { borderRadius: [0, 5, 5, 0] } }],
    };
  }

  get workloadOption(): EChartsOption {
    const rows = (this.analytics?.employees.workload ?? []).slice(0, 15).reverse();
    return {
      color: [CHART_COLORS[0], CHART_COLORS[1], CHART_COLORS[2]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0 },
      grid: { left: 12, right: 18, top: 36, bottom: 18, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => row.employee_name), inverse: true },
      series: [
        { name: 'Brands', type: 'bar', data: rows.map(row => row.assigned_brands) },
        { name: 'Processes', type: 'bar', data: rows.map(row => row.assigned_processes) },
        { name: 'Scheduled days', type: 'bar', data: rows.map(row => row.scheduled_days) },
      ],
    };
  }

  get rosterStatusOption(): EChartsOption {
    const rows = this.analytics?.roster.daily_status ?? [];
    const categories: Array<[keyof AnalyticsDashboard['roster']['daily_status'][number], string, string]> = [
      ['working', 'Working', CHART_COLORS[0]],
      ['approved_leave', 'Approved leave', CHART_COLORS[2]],
      ['weekly_off', 'Weekly off', CHART_COLORS[3]],
      ['comp_off', 'Comp-off', CHART_COLORS[4]],
      ['public_holiday', 'Public holiday', CHART_COLORS[5]],
      ['unavailable', 'Unavailable', '#64748b'],
      ['unassigned', 'Unassigned', '#cbd5e1'],
    ];
    return {
      color: categories.map(([, , color]) => color),
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0, type: 'scroll' },
      grid: { left: 18, right: 16, top: 42, bottom: 28, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => row.date.slice(-2)), name: 'Day' },
      yAxis: { type: 'value', minInterval: 1 },
      series: categories.map(([key, name]) => ({
        name,
        type: 'bar',
        stack: 'employees',
        data: rows.map(row => row[key]),
      })),
    };
  }

  get coverageOption(): EChartsOption {
    const rows = this.analytics?.roster.coverage_trend ?? [];
    return {
      color: [CHART_COLORS[1]],
      tooltip: { trigger: 'axis', valueFormatter: value => value === null ? 'No required slots' : `${value}%` },
      grid: { left: 18, right: 20, top: 20, bottom: 32, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => row.date.slice(-2)), name: 'Day' },
      yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
      series: [{
        name: 'Coverage',
        type: 'line',
        smooth: false,
        connectNulls: false,
        data: rows.map(row => row.coverage_percentage),
        showSymbol: true,
        areaStyle: { opacity: 0.12 },
      }],
    };
  }

  get weeklyComparisonOption(): EChartsOption {
    const rows = this.analytics?.roster.weekly_comparison ?? [];
    return {
      color: [CHART_COLORS[0], CHART_COLORS[1], CHART_COLORS[4]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0 },
      grid: { left: 18, right: 16, top: 34, bottom: 24, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => `Week ${row.week}`) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [
        { name: 'Required', type: 'bar', data: rows.map(row => row.required_slots) },
        { name: 'Filled', type: 'bar', data: rows.map(row => row.filled_slots) },
        { name: 'Unfilled', type: 'bar', data: rows.map(row => row.unfilled_slots) },
      ],
    };
  }

  get leaveTrendOption(): EChartsOption {
    const rows = this.analytics?.leaves.monthly_trend ?? [];
    return {
      color: [CHART_COLORS[2]],
      tooltip: { trigger: 'axis' },
      grid: { left: 18, right: 16, top: 20, bottom: 28, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => row.month_name) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ name: 'Approved leave days', type: 'bar', data: rows.map(row => row.approved_leave_days), itemStyle: { borderRadius: [5, 5, 0, 0] } }],
    };
  }

  get leaveTypeOption(): EChartsOption {
    const rows = this.analytics?.leaves.by_type ?? [];
    return {
      color: CHART_COLORS,
      tooltip: { trigger: 'item', formatter: '{b}: {c} requests ({d}%)' },
      legend: { bottom: 0 },
      series: [{
        name: 'Approved leave requests',
        type: 'pie',
        radius: ['42%', '70%'],
        center: ['50%', '45%'],
        data: rows.map(row => ({ name: row.leave_type, value: row.requests })),
      }],
    };
  }

  get leaveByPodOption(): EChartsOption {
    const rows = this.analytics?.leaves.by_pod ?? [];
    return {
      color: [CHART_COLORS[2]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 12, right: 20, top: 16, bottom: 16, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => row.pod_name), inverse: true },
      series: [{
        name: 'Approved leave days',
        type: 'bar',
        data: rows.map(row => row.leave_days),
        itemStyle: { borderRadius: [0, 5, 5, 0] },
      }],
    };
  }

  get conflictDistributionOption(): EChartsOption {
    const rows = this.analytics?.conflicts.distribution ?? [];
    return {
      color: CHART_COLORS,
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { bottom: 0, type: 'scroll' },
      series: [{
        name: 'Conflicts',
        type: 'pie',
        radius: ['40%', '68%'],
        center: ['50%', '44%'],
        data: rows.map(row => ({ name: row.conflict_type, value: row.count })),
      }],
    };
  }

  get conflictSeverityOption(): EChartsOption {
    const rows = this.analytics?.conflicts.severity ?? [];
    return {
      color: [CHART_COLORS[4], CHART_COLORS[2], CHART_COLORS[5], '#64748b'],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 14, right: 20, top: 20, bottom: 30, containLabel: true },
      xAxis: { type: 'category', data: ['Matching conflicts'] },
      yAxis: { type: 'value', minInterval: 1 },
      legend: { bottom: 0 },
      series: rows.map(row => ({
        name: row.severity,
        type: 'bar',
        stack: 'severity',
        data: [row.count],
      })),
    };
  }

  get conflictTrendOption(): EChartsOption {
    const rows = this.analytics?.conflicts.monthly_trend ?? [];
    return {
      color: [CHART_COLORS[4]],
      tooltip: { trigger: 'axis' },
      grid: { left: 18, right: 16, top: 20, bottom: 28, containLabel: true },
      xAxis: { type: 'category', data: rows.map(row => row.month_name) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ name: 'Conflicts', type: 'line', data: rows.map(row => row.conflicts), showSymbol: true }],
    };
  }

  get brandConflictOption(): EChartsOption {
    const rows = this.analytics?.conflicts.by_brand ?? [];
    return {
      color: [CHART_COLORS[4]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 12, right: 20, top: 16, bottom: 16, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => row.brand_name), inverse: true },
      series: [{
        name: 'Unresolved conflicts',
        type: 'bar',
        data: rows.map(row => row.unresolved_conflicts),
        itemStyle: { borderRadius: [0, 5, 5, 0] },
      }],
    };
  }

  get brandCoverageOption(): EChartsOption {
    const rows = this.analytics?.brands.coverage ?? [];
    return {
      color: [CHART_COLORS[0], CHART_COLORS[1]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0 },
      grid: { left: 12, right: 20, top: 38, bottom: 18, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => row.brand_name), inverse: true },
      series: [
        { name: 'Required slots', type: 'bar', data: rows.map(row => row.required_slots) },
        { name: 'Filled slots', type: 'bar', data: rows.map(row => row.filled_slots) },
      ],
    };
  }

  get brandCoveragePercentageOption(): EChartsOption {
    const rows = this.analytics?.brands.coverage ?? [];
    return {
      color: [CHART_COLORS[1]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: value => `${value ?? '—'}%` },
      grid: { left: 12, right: 24, top: 16, bottom: 18, containLabel: true },
      xAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
      yAxis: { type: 'category', data: rows.map(row => row.brand_name), inverse: true },
      series: [{
        name: 'Coverage',
        type: 'bar',
        data: rows.map(row => row.coverage_percentage),
        itemStyle: { borderRadius: [0, 5, 5, 0] },
      }],
    };
  }

  get processCoverageOption(): EChartsOption {
    const rows = this.analytics?.processes.coverage ?? [];
    return {
      color: [CHART_COLORS[0], CHART_COLORS[1], CHART_COLORS[4]],
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0 },
      grid: { left: 12, right: 18, top: 38, bottom: 20, containLabel: true },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: rows.map(row => `${row.process_name} · ${row.brand_name}`), inverse: true },
      series: [
        { name: 'Required', type: 'bar', data: rows.map(row => row.required_slots) },
        { name: 'Filled', type: 'bar', data: rows.map(row => row.filled_slots) },
        { name: 'Unfilled', type: 'bar', data: rows.map(row => row.unfilled_slots) },
      ],
    };
  }
}
