import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Employee, EmployeeAssignment, Pod, WEEKDAYS } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">People Directory</p>
        <h1>Employees</h1>
        <p class="subtitle">Manage workforce profiles, pods, weekly offs, and assignments.</p>
      </div>
      @if (auth.isManager) {
        <button class="btn" (click)="openCreate()">+ Add Employee</button>
      }
    </header>

    <div class="toolbar">
      <input [(ngModel)]="search" (ngModelChange)="onFilterChange()" placeholder="Search name, code, or email..." style="min-width:240px">
      <select [(ngModel)]="podFilter" (ngModelChange)="onFilterChange()">
        <option [ngValue]="null">All pods</option>
        @for (p of pods; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
      </select>
      <select [(ngModel)]="statusFilter" (ngModelChange)="onFilterChange()">
        <option value="">All statuses</option>
        <option value="active">Active</option>
        <option value="inactive">Inactive</option>
      </select>
    </div>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading employees...</div>
    } @else if (!employees.length) {
      <div class="empty-state"><strong>No employees found</strong>Adjust filters or add a new employee.</div>
    } @else {
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Employee</th><th>Code</th><th>Designation</th><th>Pod</th>
              <th>Weekly Off</th><th>Max Days</th><th>Status</th><th>Actions</th>
            </tr>
          </thead>
          <tbody>
            @for (e of employees; track e.id) {
              <tr>
                <td><strong>{{ e.full_name }}</strong><small>{{ e.email }}</small></td>
                <td>{{ e.employee_code }}</td>
                <td>{{ e.designation }}</td>
                <td>{{ e.pod_name || 'Unassigned' }}</td>
                <td>{{ weekdays[e.weekly_off_preference] || ('Day ' + e.weekly_off_preference) }}</td>
                <td>{{ e.max_working_days }}/mo</td>
                <td><span class="badge" [class.badge-success]="e.employment_status === 'active'" [class.badge-danger]="e.employment_status !== 'active'">{{ e.employment_status }}</span></td>
                <td>
                  <div class="row-actions">
                    <button class="btn btn-secondary btn-sm" (click)="viewDetail(e)">Details</button>
                    @if (auth.isManager) {
                      <button class="btn btn-secondary btn-sm" (click)="openEdit(e)">Edit</button>
                      @if (e.employment_status === 'active') {
                        <button class="btn btn-danger btn-sm" (click)="deactivate(e)">Deactivate</button>
                      }
                    }
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
        <div class="pagination">
          <span>Showing {{ employees.length }} of {{ total }} employees (Page {{ page }} of {{ totalPages }})</span>
          <div class="row-actions">
            <button class="btn btn-secondary btn-sm" [disabled]="page <= 1" (click)="goPage(page - 1)">Prev</button>
            <button class="btn btn-secondary btn-sm" [disabled]="page >= totalPages" (click)="goPage(page + 1)">Next</button>
          </div>
        </div>
      </div>
    }

    @if (showModal) {
      <div class="modal-backdrop" (click)="showModal = false">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ editing ? 'Edit Employee' : 'Add Employee' }}</h2>
            <button class="btn btn-ghost" (click)="showModal = false">✕</button>
          </div>
          <form (ngSubmit)="save()">
            <div class="form-grid">
              <label class="field"><span>Employee Code *</span><input [(ngModel)]="form.employee_code" name="code" required></label>
              <label class="field"><span>Full Name *</span><input [(ngModel)]="form.full_name" name="name" required></label>
              <label class="field"><span>Email *</span><input type="email" [(ngModel)]="form.email" name="email" required></label>
              <label class="field"><span>Phone</span><input [(ngModel)]="form.phone" name="phone"></label>
              <label class="field"><span>Designation</span><input [(ngModel)]="form.designation" name="desig"></label>
              <label class="field"><span>Pod</span>
                <select [(ngModel)]="form.pod_id" name="pod">
                  <option [ngValue]="null">Unassigned</option>
                  @for (p of pods; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Joining Date *</span><input type="date" [(ngModel)]="form.joining_date" name="join" required></label>
              <label class="field"><span>Status</span>
                <select [(ngModel)]="form.employment_status" name="status">
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </label>
              <label class="field"><span>Weekly Off Preference</span>
                <select [(ngModel)]="form.weekly_off_preference" name="wo">
                  @for (d of weekdays; track d; let i = $index) { <option [ngValue]="i">{{ d }}</option> }
                </select>
              </label>
              <label class="field"><span>Max Working Days / Month</span><input type="number" min="1" max="31" [(ngModel)]="form.max_working_days" name="mwd"></label>
              <label class="field"><span>Max Daily Hours</span><input type="number" min="1" max="24" [(ngModel)]="form.max_daily_hours" name="mdh"></label>
              <label class="field full"><span>Skills (comma-separated)</span><input [(ngModel)]="form.skills" name="skills" placeholder="Customer Support, ACC, Retention, NDR"></label>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="showModal = false">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Employee' }}</button>
            </div>
          </form>
        </div>
      </div>
    }

    @if (selectedEmployee) {
      <div class="modal-backdrop" (click)="selectedEmployee = undefined">
        <div class="modal modal-lg" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ selectedEmployee.full_name }} ({{ selectedEmployee.employee_code }})</h2>
            <button class="btn btn-ghost" (click)="selectedEmployee = undefined">✕</button>
          </div>
          <div class="form-grid" style="margin-bottom:16px">
            <div><small class="eyebrow">Email</small><div>{{ selectedEmployee.email }}</div></div>
            <div><small class="eyebrow">Phone</small><div>{{ selectedEmployee.phone || '—' }}</div></div>
            <div><small class="eyebrow">Pod</small><div>{{ selectedEmployee.pod_name || 'Unassigned' }}</div></div>
            <div><small class="eyebrow">Designation</small><div>{{ selectedEmployee.designation }}</div></div>
            <div><small class="eyebrow">Joining Date</small><div>{{ selectedEmployee.joining_date }}</div></div>
            <div><small class="eyebrow">Skills</small><div>{{ selectedEmployee.skills || '—' }}</div></div>
          </div>
          <h3 style="margin-bottom:8px">Brand &amp; Process Assignments</h3>
          @if (selectedAssignments.length) {
            <div class="table-wrap" style="box-shadow:none">
              <table>
                <thead><tr><th>Brand</th><th>Process</th><th>Allocation</th><th>Priority</th><th>Effective</th><th>Active</th></tr></thead>
                <tbody>
                  @for (a of selectedAssignments; track a.id) {
                    <tr>
                      <td><strong>{{ a.brand_name || ('#' + a.brand_id) }}</strong></td>
                      <td>{{ a.process_name || ('#' + a.process_id) }}</td>
                      <td>{{ a.allocation_percentage }}%</td>
                      <td>P{{ a.priority }}</td>
                      <td>{{ a.start_date }} → {{ a.end_date || 'Open' }}</td>
                      <td><span class="badge" [class.badge-success]="a.is_active" [class.badge-muted]="!a.is_active">{{ a.is_active ? 'Active' : 'Inactive' }}</span></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <p class="subtitle">No brand/process assignments linked yet.</p>
          }
          <div class="modal-footer">
            <button class="btn btn-secondary" (click)="selectedEmployee = undefined">Close</button>
          </div>
        </div>
      </div>
    }
  </div>`,
})
export class EmployeesComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  readonly weekdays = WEEKDAYS;
  employees: Employee[] = [];
  pods: Pod[] = [];
  total = 0;
  page = 1;
  pageSize = 20;
  search = '';
  podFilter: number | null = null;
  statusFilter = '';
  loading = false;

  showModal = false;
  editing = false;
  editingId?: number;
  saving = false;
  form: Partial<Employee> = this.blankForm();

  selectedEmployee?: Employee;
  selectedAssignments: EmployeeAssignment[] = [];

  get totalPages(): number {
    return Math.max(1, Math.ceil(this.total / this.pageSize));
  }

  ngOnInit(): void {
    this.api.pods().subscribe({ next: pods => this.pods = pods });
    this.load();
  }

  onFilterChange(): void {
    this.page = 1;
    this.load();
  }

  goPage(p: number): void {
    this.page = p;
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.employees({
      search: this.search,
      page: this.page,
      page_size: this.pageSize,
      pod_id: this.podFilter,
      status: this.statusFilter,
    }).subscribe({
      next: res => {
        this.employees = res.items;
        this.total = res.total;
        this.loading = false;
      },
      error: () => { this.loading = false; },
    });
  }

  openCreate(): void {
    this.editing = false;
    this.editingId = undefined;
    this.form = this.blankForm();
    this.showModal = true;
  }

  openEdit(e: Employee): void {
    this.editing = true;
    this.editingId = e.id;
    this.form = { ...e };
    this.showModal = true;
  }

  save(): void {
    this.saving = true;
    const req = this.editing && this.editingId
      ? this.api.updateEmployee(this.editingId, this.form)
      : this.api.createEmployee(this.form);
    req.subscribe({
      next: () => {
        this.toast.success(this.editing ? 'Employee updated.' : 'Employee created.');
        this.saving = false;
        this.showModal = false;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  deactivate(e: Employee): void {
    if (!confirm(`Deactivate ${e.full_name}?`)) return;
    this.api.deactivateEmployee(e.id).subscribe({
      next: () => {
        this.toast.success(`${e.full_name} deactivated.`);
        this.load();
      },
    });
  }

  viewDetail(e: Employee): void {
    this.selectedEmployee = e;
    this.selectedAssignments = [];
    this.api.assignments({ employee_id: e.id }).subscribe({
      next: list => this.selectedAssignments = list,
    });
  }

  private blankForm(): Partial<Employee> {
    return {
      employee_code: '',
      full_name: '',
      email: '',
      phone: '',
      pod_id: null,
      joining_date: new Date().toISOString().slice(0, 10),
      employment_status: 'active',
      designation: 'Operations Executive',
      weekly_off_preference: 6,
      max_working_days: 26,
      max_daily_hours: 8,
      skills: '',
    };
  }
}
