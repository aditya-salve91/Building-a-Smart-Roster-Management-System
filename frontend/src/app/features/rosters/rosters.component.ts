import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { RosterDetail } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page"><header><div><p class="eyebrow">Scheduling</p><h1>Monthly rosters</h1></div><button (click)="generate()" [disabled]="loading">{{loading ? 'Generating...' : 'Generate roster'}}</button></header>
  <div class="filters"><label>Month<select [(ngModel)]="month"><option [ngValue]="1">January</option><option [ngValue]="2">February</option><option [ngValue]="3">March</option><option [ngValue]="4">April</option><option [ngValue]="5">May</option><option [ngValue]="6">June</option><option [ngValue]="7">July</option><option [ngValue]="8">August</option><option [ngValue]="9">September</option><option [ngValue]="10">October</option><option [ngValue]="11">November</option><option [ngValue]="12">December</option></select></label><label>Year<input type="number" [(ngModel)]="year"></label></div>
  @if (roster) {
    <section class="summary"><article><span>Status</span><strong class="badge">{{roster.status}}</strong></article><article><span>Scheduled entries</span><strong>{{roster.entries.length}}</strong></article><article><span>Conflicts</span><strong [class.critical]="roster.conflicts.length">{{roster.conflicts.length}}</strong></article></section>
    <div class="table-wrap"><table><thead><tr><th>Date</th><th>Employee</th><th>Brand</th><th>Process</th><th>Shift</th><th>Status</th></tr></thead><tbody>@for(entry of roster.entries.slice(0,100); track entry.id){<tr><td>{{entry.date}}</td><td>{{entry.employee_id}}</td><td>{{entry.brand_id}}</td><td>{{entry.process_id}}</td><td>{{entry.shift_start}}–{{entry.shift_end}}</td><td><span class="scheduled">Scheduled</span></td></tr>}</tbody></table></div>
  } @else { <div class="empty"><strong>No roster generated</strong><p>Select a month and year, then generate the schedule.</p></div> }
  </div>`,
  styles: [`
    .page{padding:28px}.page header{display:flex;justify-content:space-between}.eyebrow{color:#64748b;margin:0 0 4px;font-size:13px}.page h1{margin:0}button{border:0;background:#2563eb;color:white;border-radius:8px;padding:10px 14px}
    .filters{display:flex;gap:12px;margin:20px 0}.filters label{display:grid;color:#64748b;font-size:12px;gap:6px}.filters select,.filters input{height:42px;border:1px solid #cbd5e1;border-radius:8px;padding:0 10px}.summary{display:grid;grid-template-columns:repeat(3,160px);gap:12px;margin-bottom:16px}.summary article{background:white;border:1px solid #e2e8f0;border-radius:10px;padding:14px;display:grid}.summary span{color:#64748b;font-size:12px}.summary strong{font-size:22px;margin-top:6px}.badge{background:#dbeafe;color:#1d4ed8;padding:4px 8px;border-radius:20px;font-size:13px;text-transform:capitalize}.critical{color:#dc2626}.table-wrap{overflow:auto;background:white;border:1px solid #e2e8f0;border-radius:12px}table{width:100%;border-collapse:collapse}th,td{padding:12px;border-bottom:1px solid #eef2f7;text-align:left}.scheduled{background:#dbeafe;color:#1d4ed8;border-radius:20px;padding:5px 8px}.empty{background:white;border:1px dashed #cbd5e1;border-radius:12px;text-align:center;padding:60px;color:#64748b}
  `],
})
export class RostersComponent {
  private api = inject(ApiService);
  year = 2026;
  month = 12;
  loading = false;
  roster?: RosterDetail;
  generate() {
    this.loading = true;
    this.api.generateRoster(this.year, this.month).subscribe({
      next: roster => { this.roster = roster; this.loading = false; },
      error: () => this.loading = false,
    });
  }
}
