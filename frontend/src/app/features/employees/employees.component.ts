import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { Employee } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page"><header><div><p class="eyebrow">People</p><h1>Employees</h1></div><button>+ Add employee</button></header>
  <div class="toolbar"><input [(ngModel)]="search" (ngModelChange)="load()" placeholder="Search employee or ID"><select><option>All pods</option></select><select><option>All statuses</option></select></div>
  <div class="table-wrap"><table><thead><tr><th>Employee</th><th>ID</th><th>Designation</th><th>Pod</th><th>Status</th><th>Weekly off</th></tr></thead>
  <tbody>@for (employee of employees; track employee.id) { <tr><td><strong>{{employee.full_name}}</strong><small>{{employee.email}}</small></td><td>{{employee.employee_code}}</td><td>{{employee.designation}}</td><td>{{employee.pod_id ?? 'Unassigned'}}</td><td><span [class.inactive]="employee.employment_status === 'inactive'" class="badge">{{employee.employment_status}}</span></td><td>Day {{employee.weekly_off_preference}}</td></tr> }</tbody></table></div></div>`,
  styles: [`
    .page{padding:28px}.page header{display:flex;justify-content:space-between;align-items:center}.eyebrow{color:#64748b;margin:0 0 4px;font-size:13px}.page h1{margin:0}button{border:0;background:#2563eb;color:white;border-radius:8px;padding:10px 14px}
    .toolbar{display:flex;gap:10px;margin:20px 0}    .toolbar input,.toolbar select{border:1px solid #cbd5e1;border-radius:8px;height:42px;padding:0 12px}.toolbar input{width:260px}.table-wrap{overflow:auto;background:white;border:1px solid #e2e8f0;border-radius:12px}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:14px;border-bottom:1px solid #eef2f7}td small{display:block;color:#64748b;margin-top:3px}.badge{background:#dcfce7;color:#166534;border-radius:20px;padding:5px 9px;text-transform:capitalize}.badge.inactive{background:#fee2e2;color:#991b1b}
  `],
})
export class EmployeesComponent implements OnInit {
  private api = inject(ApiService);
  employees: Employee[] = [];
  search = '';
  ngOnInit() { this.load(); }
  load() { this.api.employees(this.search).subscribe(result => this.employees = result.items); }
}
