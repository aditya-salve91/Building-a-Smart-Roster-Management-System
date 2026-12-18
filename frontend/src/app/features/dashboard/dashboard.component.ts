import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ApiService } from '../../core/api.service';
import { DashboardStats } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule],
  template: `
  <div class="page">
    <header><div><p class="eyebrow">Operations overview</p><h1>Dashboard</h1></div><span class="live">Live data</span></header>
    @if (stats) {
      <section class="metrics">
        <article><span>Total employees</span><strong>{{ stats.total_employees }}</strong><small>{{ stats.active_employees }} active</small></article>
        <article><span>Brands</span><strong>{{ stats.total_brands }}</strong><small>Across {{ stats.total_pods }} pods</small></article>
        <article><span>Processes</span><strong>{{ stats.total_processes }}</strong><small>Operational coverage</small></article>
        <article><span>Working today</span><strong>{{ stats.employees_working_today }}</strong><small>{{ stats.employees_on_leave }} on leave</small></article>
        <article><span>Monthly coverage</span><strong>{{ stats.monthly_coverage_percentage }}%</strong><small>Required staffing</small></article>
        <article class="danger"><span>Unresolved conflicts</span><strong>{{ stats.unresolved_conflicts }}</strong><small>Needs review</small></article>
      </section>
      <section class="grid">
        <article class="panel"><h2>Coverage summary</h2><div class="coverage"><span [style.width.%]="stats.monthly_coverage_percentage"></span></div><p>{{ stats.monthly_coverage_percentage }}% of scheduled coverage is satisfied</p></article>
        <article class="panel"><h2>Critical alerts</h2><p class="alert">ⓘ {{ stats.unresolved_conflicts ? stats.unresolved_conflicts + ' unresolved scheduling conflict(s)' : 'No unresolved coverage gaps' }}</p></article>
      </section>
    } @else { <div class="loading">Loading dashboard...</div> }
  </div>`,
  styles: [`
    .page{padding:28px}.page header{display:flex;justify-content:space-between;align-items:center;margin-bottom:24px}
    h1,h2{margin:0}.eyebrow{color:#64748b;margin:0 0 4px;font-size:13px}.live{background:#dcfce7;color:#166534;padding:7px 10px;border-radius:20px;font-size:12px;font-weight:700}
    .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.metrics article{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:18px;display:grid;gap:6px}.metrics span{color:#64748b;font-size:13px}.metrics strong{font-size:28px}.metrics small{color:#94a3b8}.danger strong{color:#dc2626}
    .grid{display:grid;grid-template-columns:2fr 1fr;gap:16px;margin-top:16px}.panel{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:20px}.coverage{height:10px;border-radius:20px;background:#e2e8f0;margin:20px 0}.coverage span{display:block;height:100%;background:#2563eb;border-radius:20px}.alert{color:#b45309;background:#fffbeb;border-radius:8px;padding:12px}.loading{color:#64748b}
    @media(max-width:800px){.metrics{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}.page{padding:18px}}
  `],
})
export class DashboardComponent implements OnInit {
  private api = inject(ApiService);
  stats?: DashboardStats;
  ngOnInit() { this.api.dashboard().subscribe({ next: value => this.stats = value }); }
}
