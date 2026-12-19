import { CommonModule } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { ToastService } from '../../core/services/toast.service';
import { MONTHS, Pod, WeeklyOffFairnessReport, WEEKDAYS } from '../../core/models';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-weekly-off-fairness',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">Fair Scheduling</p>
          <h1>Weekly-Off Fairness</h1>
          <p class="subtitle">Compare configured weekly offs, weekend distribution, prior-period history, and roster workload.</p>
        </div>
      </header>

      <section class="card toolbar">
        <label class="field"><span>Month</span>
          <select [(ngModel)]="month" (ngModelChange)="load()">
            @for (item of months; track item.value) { <option [ngValue]="item.value">{{ item.label }}</option> }
          </select>
        </label>
        <label class="field"><span>Year</span>
          <input type="number" [(ngModel)]="year" (change)="load()" min="2024" max="2100">
        </label>
        @if (auth.isManager) {
          <label class="field"><span>Pod</span>
            <select [(ngModel)]="podId" (ngModelChange)="load()">
              <option [ngValue]="null">All pods</option>
              @for (pod of pods; track pod.id) { <option [ngValue]="pod.id">{{ pod.name }}</option> }
            </select>
          </label>
        }
        <button class="btn btn-secondary" (click)="load()" [disabled]="loading">
          {{ loading ? 'Refreshing...' : 'Refresh' }}
        </button>
      </section>

      @if (loading) {
        <div class="loading-bar"><span class="spinner"></span> Loading fairness data...</div>
      } @else if (report) {
        <section class="stats-grid">
          <article class="stat-card"><span>Employees</span><strong>{{ report.employee_count }}</strong><small>Active in selected scope</small></article>
          <article class="stat-card"><span>Average weekly offs</span><strong>{{ report.average_weekly_offs }}</strong><small>Configured dates this month</small></article>
          <article class="stat-card"><span>Average weekend offs</span><strong>{{ report.average_weekend_offs }}</strong><small>Saturday and Sunday dates</small></article>
          <article class="stat-card"><span>Balanced distribution</span><strong>{{ report.balanced_count }}</strong><small>Within one off of pod average</small></article>
        </section>

        <section class="card">
          <div class="card-heading">
            <div><h2>Employee distribution</h2><p class="subtitle">Fairness score weighs this month's offs, weekend pattern, recent history, and scheduled workload.</p></div>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Employee</th><th>Pod</th><th>Weekly offs</th><th>Weekend offs</th><th>Recent weekend offs</th><th>Scheduled days</th><th>Fairness</th><th>Status</th></tr></thead>
              <tbody>
                @for (item of report.items; track item.employee_id) {
                  <tr>
                    <td><strong>{{ item.employee_name }}</strong></td>
                    <td>{{ item.pod_name || 'Unassigned' }}</td>
                    <td>{{ item.total_weekly_offs }}</td>
                    <td>{{ item.weekend_offs }}</td>
                    <td>{{ item.historical_weekend_offs }}</td>
                    <td>{{ item.scheduled_workdays }}</td>
                    <td>
                      <div class="score-wrap">
                        <div class="score-track"><span [style.width.%]="item.fairness_score"></span></div>
                        <strong>{{ item.fairness_score }}</strong>
                      </div>
                    </td>
                    <td><span class="badge" [class.badge-success]="item.distribution_status === 'balanced'" [class.badge-warning]="item.distribution_status === 'above_average' || item.distribution_status === 'below_average'" [class.badge-muted]="item.distribution_status === 'not_configured'">{{ item.distribution_status.replaceAll('_', ' ') }}</span></td>
                  </tr>
                } @empty {
                  <tr><td colspan="8" class="empty-cell">No active employees in this scope.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </div>
  `,
  styles: [`
    .card-heading { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 14px; }
    .card-heading h2 { margin: 0 0 4px; }
    .score-wrap { display: flex; align-items: center; gap: 8px; min-width: 120px; }
    .score-track { height: 8px; width: 82px; background: var(--surface-alt); border-radius: 999px; overflow: hidden; }
    .score-track span { display: block; height: 100%; background: var(--primary); border-radius: inherit; }
    .empty-cell { text-align: center; color: var(--muted); padding: 28px; }
  `],
})
export class WeeklyOffFairnessComponent implements OnInit {
  private readonly api = inject(ApiService);
  private readonly toast = inject(ToastService);
  readonly auth = inject(AuthService);
  readonly months = MONTHS;
  readonly weekdays = WEEKDAYS;
  year = new Date().getFullYear();
  month = new Date().getMonth() + 1;
  podId: number | null = null;
  pods: Pod[] = [];
  report?: WeeklyOffFairnessReport;
  loading = false;

  ngOnInit(): void {
    if (this.auth.isManager) {
      this.api.pods().subscribe({ next: pods => this.pods = pods });
    }
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.weeklyOffFairness(this.year, this.month, this.podId).subscribe({
      next: report => {
        this.report = report;
        this.loading = false;
      },
      error: () => {
        this.loading = false;
        this.toast.error('Unable to load weekly-off fairness data.');
      },
    });
  }
}
