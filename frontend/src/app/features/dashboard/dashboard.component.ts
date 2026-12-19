import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import {
  BrandCoverageStat, DashboardStats, PodDistributionStat,
  ProcessStat, RecentActivity,
} from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Operations Overview</p>
        <h1>Dashboard</h1>
        <p class="subtitle">Live metrics pulled directly from FastAPI &amp; the database.</p>
      </div>
      <div class="header-actions">
        <span class="badge badge-success">● Live DB</span>
        <button class="btn btn-secondary btn-sm" (click)="load()" [disabled]="loading">↻ Refresh</button>
        @if (auth.isManager) {
          <a class="btn btn-sm" routerLink="/rosters">Generate Roster</a>
        }
      </div>
    </header>

    @if (loading && !stats) {
      <div class="loading-bar"><span class="spinner"></span> Loading dashboard analytics...</div>
    } @else if (stats) {
      <section class="stats-grid">
        <article class="stat-card">
          <span>Total Employees</span>
          <strong>{{ stats.total_employees }}</strong>
          <small>{{ stats.active_employees }} active · {{ stats.assigned_employees }} assigned</small>
        </article>
        <article class="stat-card">
          <span>Brands &amp; Processes</span>
          <strong>{{ stats.total_brands }}</strong>
          <small>{{ stats.total_processes }} processes · {{ stats.total_pods }} pods ({{ stats.total_pod_leads }} leads)</small>
        </article>
        <article class="stat-card">
          <span>Working Today</span>
          <strong>{{ stats.employees_working_today }}</strong>
          <small>{{ stats.employees_on_leave }} on leave · {{ stats.employees_on_weekly_off }} weekly off</small>
        </article>
        <article class="stat-card" [class.success]="stats.monthly_coverage_percentage >= 95" [class.warning]="stats.monthly_coverage_percentage < 95 && stats.monthly_coverage_percentage >= 75" [class.danger]="stats.monthly_coverage_percentage < 75">
          <span>Monthly Coverage</span>
          <strong>{{ stats.monthly_coverage_percentage }}%</strong>
          <small>{{ stats.monthly_roster_completion }}% days fully satisfied</small>
        </article>
        <article class="stat-card" [class.danger]="stats.unresolved_conflicts > 0">
          <span>Unresolved Conflicts</span>
          <strong>{{ stats.unresolved_conflicts }}</strong>
          <small>{{ stats.critical_conflicts }} critical · {{ stats.total_conflicts }} total</small>
        </article>
        <article class="stat-card" [class.warning]="stats.pending_leave_requests > 0">
          <span>Pending Leaves</span>
          <strong>{{ stats.pending_leave_requests }}</strong>
          <small>Awaiting review</small>
        </article>
      </section>

      <section class="two-col">
        <article class="card">
          <div class="card-head">
            <h2>Coverage &amp; Completion</h2>
            @if (auth.isLeadOrAbove) { <a routerLink="/conflicts" class="link">Review conflicts →</a> }
          </div>
          <div class="meter-row">
            <div class="meter-label"><span>Slot coverage</span><strong>{{ stats.monthly_coverage_percentage }}%</strong></div>
            <div class="progress"><span [style.width.%]="stats.monthly_coverage_percentage"></span></div>
          </div>
          <div class="meter-row">
            <div class="meter-label"><span>Day completion</span><strong>{{ stats.monthly_roster_completion }}%</strong></div>
            <div class="progress"><span [style.width.%]="stats.monthly_roster_completion" style="background:#16a34a"></span></div>
          </div>
          @if (stats.unresolved_conflicts > 0) {
            <div class="alert alert-danger" style="margin-top:14px;margin-bottom:0">
              ⚠ {{ stats.unresolved_conflicts }} unresolved conflict(s), including {{ stats.critical_conflicts }} critical. Publishing is blocked until critical gaps are resolved.
            </div>
          } @else {
            <div class="alert alert-success" style="margin-top:14px;margin-bottom:0">
              ✓ No unresolved scheduling conflicts detected.
            </div>
          }
        </article>

        <article class="card">
          <div class="card-head">
            <h2>Upcoming Holidays</h2>
            <a routerLink="/availability" class="link">Manage →</a>
          </div>
          @if (stats.upcoming_holidays.length) {
            <ul class="clean-list">
              @for (h of stats.upcoming_holidays; track h.id) {
                <li>
                  <div>
                    <strong>{{ h.name }}</strong>
                    <small>{{ h.recurring ? 'Recurring annual' : 'One-time' }}</small>
                  </div>
                  <span class="badge badge-info">{{ h.date }}</span>
                </li>
              }
            </ul>
          } @else {
            <p class="subtitle">No holidays configured yet.</p>
          }
        </article>
      </section>

      <section class="two-col" style="margin-top:16px">
        <article class="card">
          <div class="card-head">
            <h2>Pod Distribution</h2>
            @if (auth.isLeadOrAbove) { <a routerLink="/pods" class="link">All pods →</a> }
          </div>
          @for (p of pods; track p.pod_id) {
            <div class="meter-row">
              <div class="meter-label">
                <span>{{ p.pod_name }}</span>
                <strong>{{ p.employee_count }} employees</strong>
              </div>
              <div class="progress"><span [style.width.%]="podPct(p.employee_count)" style="background:#0ea5e9"></span></div>
            </div>
          }
        </article>

        <article class="card">
          <div class="card-head">
            <h2>Recent Roster Activity</h2>
            <a routerLink="/rosters" class="link">Open rosters →</a>
          </div>
          @if (activities.length) {
            <ul class="clean-list">
              @for (a of activities.slice(0, 6); track a.roster_id) {
                <li>
                  <div>
                    <strong>Roster {{ a.year }}-{{ a.month < 10 ? '0' + a.month : a.month }}</strong>
                    <small>{{ a.created_at | date:'medium' }}</small>
                  </div>
                  <span class="badge" [class.badge-success]="a.status === 'published'">{{ a.status }}</span>
                </li>
              }
            </ul>
          } @else {
            <p class="subtitle">No rosters generated yet. Generate one from the Rosters page.</p>
          }
        </article>
      </section>

      @if (brandCov.length) {
        <section class="card" style="margin-top:16px">
          <div class="card-head">
            <h2>Brand Coverage Summary</h2>
            @if (auth.isLeadOrAbove) { <a routerLink="/brands" class="link">Manage brands →</a> }
          </div>
          <div class="table-wrap" style="box-shadow:none">
            <table>
              <thead><tr><th>Brand</th><th>Processes</th><th>Assigned Staff</th><th>Unresolved Conflicts</th></tr></thead>
              <tbody>
                @for (b of brandCov.slice(0, 12); track b.brand_id) {
                  <tr>
                    <td><strong>{{ b.brand_name }}</strong></td>
                    <td>{{ b.process_count }}</td>
                    <td>{{ b.assigned_employees }}</td>
                    <td>
                      <span class="badge" [class.badge-danger]="b.conflict_count > 0" [class.badge-success]="b.conflict_count === 0">
                        {{ b.conflict_count }}
                      </span>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    }
  </div>`,
  styles: [`
    .two-col { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; }
    .card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
    .link { color: var(--primary); font-size: 12.5px; font-weight: 600; text-decoration: none; }
    .link:hover { text-decoration: underline; }
    .meter-row { margin-bottom: 12px; }
    .meter-label { display: flex; justify-content: space-between; font-size: 12.5px; margin-bottom: 5px; color: var(--muted); }
    .meter-label strong { color: var(--text); }
    .clean-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
    .clean-list li { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding-bottom: 10px; border-bottom: 1px solid #f1f5f9; }
    .clean-list li:last-child { border-bottom: 0; padding-bottom: 0; }
    .clean-list small { display: block; color: var(--muted); font-size: 11.5px; }
    @media (max-width: 900px) { .two-col { grid-template-columns: 1fr; } }
  `],
})
export class DashboardComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);

  stats?: DashboardStats;
  brandCov: BrandCoverageStat[] = [];
  pods: PodDistributionStat[] = [];
  procStats: ProcessStat[] = [];
  activities: RecentActivity[] = [];
  loading = false;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    forkJoin({
      stats: this.api.dashboard(),
      brandCov: this.api.brandCoverage(),
      pods: this.api.podDistribution(),
      procStats: this.api.processStats(),
      activities: this.api.recentActivities(),
    }).subscribe({
      next: res => {
        this.stats = res.stats;
        this.brandCov = res.brandCov;
        this.pods = res.pods;
        this.procStats = res.procStats;
        this.activities = res.activities;
        this.loading = false;
      },
      error: () => { this.loading = false; },
    });
  }

  podPct(count: number): number {
    const max = Math.max(...this.pods.map(p => p.employee_count), 1);
    return Math.round((count / max) * 100);
  }
}
