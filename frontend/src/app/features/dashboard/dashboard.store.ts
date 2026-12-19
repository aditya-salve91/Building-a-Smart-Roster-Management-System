import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, filter, forkJoin, interval, map, of, Subject, switchMap } from 'rxjs';
import { ApiService } from '../../core/services/api.service';
import { AnalyticsDashboard, AnalyticsFilters, Holiday, RecentActivity } from '../../core/models';

const REFRESH_INTERVAL_MS = 30_000;

interface DashboardState {
  filters: AnalyticsFilters;
  loadedFilters: AnalyticsFilters | null;
  analytics: AnalyticsDashboard | null;
  options: AnalyticsDashboard['options'] | null;
  activities: RecentActivity[];
  upcomingHolidays: Holiday[];
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  lastUpdated: Date | null;
}

type DashboardLoadResult =
  | {
      kind: 'success';
      filters: AnalyticsFilters;
      analytics: AnalyticsDashboard;
      activities: RecentActivity[];
      holidays: Holiday[];
    }
  | { kind: 'failure' };

function initialFilters(): AnalyticsFilters {
  const now = new Date();
  return {
    year: now.getFullYear(),
    month: now.getMonth() + 1,
    pod_id: null,
    brand_id: null,
    process_id: null,
    employee_id: null,
    conflict_type: null,
    resolution_status: null,
  };
}

function filtersEqual(left: AnalyticsFilters, right: AnalyticsFilters): boolean {
  return left.year === right.year
    && left.month === right.month
    && left.pod_id === right.pod_id
    && left.brand_id === right.brand_id
    && left.process_id === right.process_id
    && left.employee_id === right.employee_id
    && left.conflict_type === right.conflict_type
    && left.resolution_status === right.resolution_status;
}

@Injectable()
export class DashboardStore {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly refreshRequests = new Subject<void>();
  private readonly stateValue = signal<DashboardState>({
    filters: initialFilters(),
    loadedFilters: null,
    analytics: null,
    options: null,
    activities: [],
    upcomingHolidays: [],
    loading: true,
    refreshing: false,
    error: null,
    lastUpdated: null,
  });

  readonly state = this.stateValue.asReadonly();
  readonly hasCurrentAnalytics = computed(() => {
    const state = this.stateValue();
    return state.analytics !== null
      && state.loadedFilters !== null
      && filtersEqual(state.filters, state.loadedFilters);
  });

  constructor() {
    this.refreshRequests.pipe(
      switchMap(() => {
        const filters = { ...this.stateValue().filters };
        this.stateValue.update(state => ({
          ...state,
          loading: !this.hasCurrentAnalytics(),
          refreshing: true,
          error: null,
        }));
        return forkJoin({
          analytics: this.api.analyticsDashboard(filters),
          holidays: this.api.holidays(),
          activities: this.api.recentActivities(),
        }).pipe(
          map(result => ({ kind: 'success' as const, filters, ...result })),
          catchError(() => of({ kind: 'failure' as const })),
        );
      }),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe(result => {
      if (result.kind === 'failure') {
        this.stateValue.update(state => ({
          ...state,
          loading: false,
          refreshing: false,
          error: 'Unable to refresh dashboard data. Check your connection and try again.',
        }));
        return;
      }

      const today = this.localDate();
      const sortedHolidays = [...result.holidays].sort((a, b) => a.date.localeCompare(b.date));
      const upcomingHolidays = sortedHolidays.filter(holiday => holiday.date >= today).slice(0, 5);
      this.stateValue.update(state => ({
        ...state,
        analytics: result.analytics,
        options: result.analytics.options,
        activities: result.activities,
        upcomingHolidays: upcomingHolidays.length ? upcomingHolidays : sortedHolidays.slice(0, 5),
        loadedFilters: result.filters,
        loading: false,
        refreshing: false,
        error: null,
        lastUpdated: new Date(),
      }));
    });

    interval(REFRESH_INTERVAL_MS).pipe(
      filter(() => !this.stateValue().refreshing),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe(() => this.refresh());

    this.refresh();
  }

  setFilters(filters: AnalyticsFilters): void {
    const current = this.stateValue().filters;
    if (filtersEqual(current, filters)) return;
    this.stateValue.update(state => ({ ...state, filters: { ...filters }, error: null }));
    this.refresh();
  }

  resetFilters(): void {
    const current = this.stateValue().filters;
    this.setFilters({
      ...current,
      pod_id: null,
      brand_id: null,
      process_id: null,
      employee_id: null,
      conflict_type: null,
      resolution_status: null,
    });
  }

  refresh(): void {
    this.refreshRequests.next();
  }

  private localDate(): string {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    return now.toISOString().slice(0, 10);
  }
}
