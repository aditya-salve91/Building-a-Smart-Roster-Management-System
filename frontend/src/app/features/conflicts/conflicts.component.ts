import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Brand, ProcessItem, RosterConflict, RosterSummary } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Coverage &amp; Quality</p>
        <h1>Conflict Detection Center</h1>
        <p class="subtitle">Review insufficient staffing, leave/weekly-off clashes, overlaps, and holiday violations.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-secondary" (click)="revalidateLatest()" [disabled]="validating">
          {{ validating ? 'Validating...' : '↻ Revalidate Latest Roster' }}
        </button>
      </div>
    </header>

    <div class="toolbar">
      <select [(ngModel)]="rosterFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All rosters</option>
        @for (r of rosters; track r.id) {
          <option [ngValue]="r.id">Roster #{{ r.id }} ({{ r.year }}-{{ r.month < 10 ? '0' + r.month : r.month }} · {{ r.status }})</option>
        }
      </select>
      <select [(ngModel)]="severityFilter" (ngModelChange)="load()">
        <option value="">All severities</option>
        <option value="critical">Critical</option>
        <option value="warning">Warning</option>
        <option value="info">Info</option>
      </select>
      <select [(ngModel)]="statusFilter" (ngModelChange)="load()">
        <option value="">All statuses</option>
        <option value="unresolved">Unresolved</option>
        <option value="resolved">Resolved</option>
      </select>
      <select [(ngModel)]="brandFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All brands</option>
        @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
      </select>
      <select [(ngModel)]="processFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All processes</option>
        @for (p of processes; track p.id) { <option [ngValue]="p.id">{{ p.name }} ({{ p.brand_name }})</option> }
      </select>
    </div>

    <section class="stats-grid" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr))">
      <article class="stat-card"><span>Matching Conflicts</span><strong>{{ total }}</strong></article>
      <article class="stat-card danger"><span>Critical (shown)</span><strong>{{ criticalCount }}</strong></article>
      <article class="stat-card warning"><span>Warnings (shown)</span><strong>{{ warningCount }}</strong></article>
      <article class="stat-card success"><span>Resolved (shown)</span><strong>{{ resolvedCount }}</strong></article>
    </section>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading conflicts...</div>
    } @else if (!conflicts.length) {
      <div class="empty-state"><strong>No conflicts matching filters</strong>Generate or validate a roster to inspect staffing constraints.</div>
    } @else {
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th><th>Severity</th><th>Type</th><th>Brand / Process</th>
              <th>Employee</th><th>Staffing</th><th>Description &amp; Resolution</th><th>Status</th><th>Action</th>
            </tr>
          </thead>
          <tbody>
            @for (c of conflicts; track c.id) {
              <tr>
                <td style="white-space:nowrap"><strong>{{ c.date }}</strong><small>Roster #{{ c.roster_id }}</small></td>
                <td>
                  <span class="badge"
                    [class.badge-danger]="c.severity.toLowerCase() === 'critical'"
                    [class.badge-warning]="c.severity.toLowerCase() === 'warning'"
                    [class.badge-info]="c.severity.toLowerCase() === 'info'">
                    {{ c.severity }}
                  </span>
                </td>
                <td>{{ c.conflict_type.replaceAll('_', ' ') }}</td>
                <td>
                  <strong>{{ c.brand_name || (c.brand_id ? '#' + c.brand_id : '—') }}</strong>
                  <small>{{ c.process_name || '' }}</small>
                </td>
                <td>{{ c.employee_name || (c.employee_id ? '#' + c.employee_id : 'Unassigned gap') }}</td>
                <td>{{ c.actual_staffing }} / {{ c.required_staffing }}<small>Avail: {{ c.available_staffing }}</small></td>
                <td style="max-width:300px">
                  <div>{{ c.explanation }}</div>
                  @if (c.suggested_resolution) {
                    <small style="color:var(--primary)">Tip: {{ c.suggested_resolution }}</small>
                  }
                </td>
                <td>
                  <span class="badge" [class.badge-success]="c.resolution_status === 'resolved'" [class.badge-danger]="c.resolution_status !== 'resolved'">
                    {{ c.resolution_status }}
                  </span>
                </td>
                <td>
                  <div class="row-actions">
                    @if (auth.isLeadOrAbove && c.resolution_status !== 'resolved') {
                      <button class="btn btn-success btn-sm" (click)="resolve(c)">Resolve</button>
                    }
                    <a class="btn btn-secondary btn-sm" [routerLink]="['/rosters']" [queryParams]="{ rosterId: c.roster_id }">Open</a>
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  </div>`,
})
export class ConflictsComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  conflicts: RosterConflict[] = [];
  total = 0;
  rosters: RosterSummary[] = [];
  brands: Brand[] = [];
  processes: ProcessItem[] = [];

  rosterFilter: number | null = null;
  severityFilter = '';
  statusFilter = 'unresolved';
  brandFilter: number | null = null;
  processFilter: number | null = null;
  loading = false;
  validating = false;

  get criticalCount(): number { return this.conflicts.filter(c => c.severity.toLowerCase() === 'critical').length; }
  get warningCount(): number { return this.conflicts.filter(c => c.severity.toLowerCase() === 'warning').length; }
  get resolvedCount(): number { return this.conflicts.filter(c => c.resolution_status === 'resolved').length; }

  ngOnInit(): void {
    this.api.listRosters().subscribe({ next: r => this.rosters = r });
    this.api.brands().subscribe({ next: b => this.brands = b });
    this.api.processes().subscribe({ next: p => this.processes = p });
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.conflicts({
      roster_id: this.rosterFilter,
      severity: this.severityFilter,
      resolution_status: this.statusFilter,
      brand_id: this.brandFilter,
      process_id: this.processFilter,
      page_size: 200,
    }).subscribe({
      next: res => {
        this.conflicts = res.items;
        this.total = res.total;
        this.loading = false;
      },
      error: () => { this.loading = false; },
    });
  }

  revalidateLatest(): void {
    this.validating = true;
    this.api.validateRoster(this.rosterFilter ?? undefined).subscribe({
      next: res => {
        this.toast.show(`Validation complete: ${res.conflict_count} conflict(s), ${res.coverage_percentage}% coverage.`, res.conflict_count ? 'warning' : 'success');
        this.validating = false;
        this.load();
      },
      error: () => { this.validating = false; },
    });
  }

  resolve(c: RosterConflict): void {
    this.api.resolveConflict(c.id).subscribe({
      next: () => {
        this.toast.success('Conflict marked resolved.');
        this.load();
      },
    });
  }
}
