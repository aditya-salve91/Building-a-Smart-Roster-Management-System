import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Brand, Employee, EmployeeAssignment, ProcessItem } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Workforce Mapping</p>
        <h1>Employee Assignments</h1>
        <p class="subtitle">Many-to-many mapping of employees to brands, processes, allocation %, and effective dates.</p>
      </div>
      @if (auth.isManager) {
        <button class="btn" (click)="openCreate()">+ New Assignment</button>
      }
    </header>

    <div class="toolbar">
      <select [(ngModel)]="empFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All employees</option>
        @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }} ({{ e.employee_code }})</option> }
      </select>
      <select [(ngModel)]="brandFilter" (ngModelChange)="onBrandFilterChange()">
        <option [ngValue]="null">All brands</option>
        @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
      </select>
      <select [(ngModel)]="procFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All processes</option>
        @for (p of filteredProcesses; track p.id) { <option [ngValue]="p.id">{{ p.name }} ({{ p.brand_name }})</option> }
      </select>
    </div>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading assignments...</div>
    } @else if (!assignments.length) {
      <div class="empty-state"><strong>No assignments found</strong>Assign an employee to a brand and process.</div>
    } @else {
      <div class="table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Brand</th><th>Process</th><th>Allocation</th><th>Priority</th><th>Effective Dates</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            @for (a of assignments; track a.id) {
              <tr>
                <td><strong>{{ a.employee_name || ('#' + a.employee_id) }}</strong><small>{{ a.employee_code || '' }}</small></td>
                <td>{{ a.brand_name || ('#' + a.brand_id) }}</td>
                <td>{{ a.process_name || ('#' + a.process_id) }}</td>
                <td>{{ a.allocation_percentage }}%</td>
                <td><span class="badge badge-info">P{{ a.priority }} {{ a.priority === 1 ? '(Primary)' : '(Backup)' }}</span></td>
                <td>{{ a.start_date }} → {{ a.end_date || 'Open' }}</td>
                <td><span class="badge" [class.badge-success]="a.is_active" [class.badge-muted]="!a.is_active">{{ a.is_active ? 'Active' : 'Inactive' }}</span></td>
                <td>
                  <div class="row-actions">
                    @if (auth.isManager) {
                      <button class="btn btn-secondary btn-sm" (click)="openEdit(a)">Edit</button>
                      <button class="btn btn-danger btn-sm" (click)="remove(a)">Delete</button>
                    }
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }

    @if (showModal) {
      <div class="modal-backdrop" (click)="showModal = false">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ editing ? 'Edit Assignment' : 'New Assignment' }}</h2>
            <button class="btn btn-ghost" (click)="showModal = false">✕</button>
          </div>
          <form (ngSubmit)="save()">
            <div class="form-grid">
              <label class="field full"><span>Employee *</span>
                <select [(ngModel)]="form.employee_id" name="emp" required>
                  @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }} ({{ e.employee_code }})</option> }
                </select>
              </label>
              <label class="field"><span>Brand *</span>
                <select [(ngModel)]="form.brand_id" name="brand" (ngModelChange)="onFormBrandChange()" required>
                  @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Process *</span>
                <select [(ngModel)]="form.process_id" name="proc" required>
                  @for (p of formProcesses; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Start Date *</span><input type="date" [(ngModel)]="form.start_date" name="start" required></label>
              <label class="field"><span>End Date (optional)</span><input type="date" [(ngModel)]="form.end_date" name="end"></label>
              <label class="field"><span>Allocation %</span><input type="number" min="1" max="100" [(ngModel)]="form.allocation_percentage" name="alloc"></label>
              <label class="field"><span>Priority (1=Primary, 2+=Backup)</span><input type="number" min="1" max="5" [(ngModel)]="form.priority" name="prio"></label>
              <label class="field"><span>Active</span>
                <select [(ngModel)]="form.is_active" name="active">
                  <option [ngValue]="true">Active</option>
                  <option [ngValue]="false">Inactive</option>
                </select>
              </label>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="showModal = false">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Assignment' }}</button>
            </div>
          </form>
        </div>
      </div>
    }
  </div>`,
})
export class AssignmentsComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  assignments: EmployeeAssignment[] = [];
  employees: Employee[] = [];
  brands: Brand[] = [];
  allProcesses: ProcessItem[] = [];

  empFilter: number | null = null;
  brandFilter: number | null = null;
  procFilter: number | null = null;
  loading = false;

  showModal = false;
  editing = false;
  editingId?: number;
  saving = false;
  form: Partial<EmployeeAssignment> = {};

  get filteredProcesses(): ProcessItem[] {
    return this.brandFilter ? this.allProcesses.filter(p => p.brand_id === this.brandFilter) : this.allProcesses;
  }

  get formProcesses(): ProcessItem[] {
    return this.form.brand_id ? this.allProcesses.filter(p => p.brand_id === this.form.brand_id) : this.allProcesses;
  }

  ngOnInit(): void {
    this.api.employees({ page_size: 200 }).subscribe({ next: r => this.employees = r.items });
    this.api.brands().subscribe({ next: b => this.brands = b });
    this.api.processes().subscribe({ next: p => this.allProcesses = p });
    this.load();
  }

  onBrandFilterChange(): void {
    this.procFilter = null;
    this.load();
  }

  onFormBrandChange(): void {
    const first = this.formProcesses[0];
    this.form.process_id = first ? first.id : undefined;
  }

  load(): void {
    this.loading = true;
    this.api.assignments({
      employee_id: this.empFilter,
      brand_id: this.brandFilter,
      process_id: this.procFilter,
    }).subscribe({
      next: list => { this.assignments = list; this.loading = false; },
      error: () => { this.loading = false; },
    });
  }

  openCreate(): void {
    this.editing = false;
    this.editingId = undefined;
    const firstBrand = this.brands[0]?.id;
    const firstProc = this.allProcesses.find(p => p.brand_id === firstBrand)?.id;
    this.form = {
      employee_id: this.employees[0]?.id,
      brand_id: firstBrand,
      process_id: firstProc,
      start_date: new Date().toISOString().slice(0, 10),
      end_date: null,
      allocation_percentage: 100,
      priority: 1,
      is_active: true,
    };
    this.showModal = true;
  }

  openEdit(a: EmployeeAssignment): void {
    this.editing = true;
    this.editingId = a.id;
    this.form = { ...a };
    this.showModal = true;
  }

  save(): void {
    this.saving = true;
    const payload = { ...this.form, end_date: this.form.end_date || null };
    const req = this.editing && this.editingId
      ? this.api.updateAssignment(this.editingId, payload)
      : this.api.createAssignment(payload);
    req.subscribe({
      next: () => {
        this.toast.success(this.editing ? 'Assignment updated.' : 'Assignment created.');
        this.saving = false;
        this.showModal = false;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  remove(a: EmployeeAssignment): void {
    if (!confirm(`Delete assignment for ${a.employee_name || a.employee_id}?`)) return;
    this.api.deleteAssignment(a.id).subscribe({
      next: () => { this.toast.success('Assignment deleted.'); this.load(); },
    });
  }
}
