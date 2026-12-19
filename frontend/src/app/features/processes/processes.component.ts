import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Brand, ProcessItem, ProcessRule } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Operations Catalog</p>
        <h1>Processes</h1>
        <p class="subtitle">Configure CS, ACC, Retention, NDR, and custom processes with staffing rules.</p>
      </div>
      @if (auth.isManager) {
        <button class="btn" (click)="openCreate()">+ Add Process</button>
      }
    </header>

    <div class="toolbar">
      <select [(ngModel)]="brandFilter" (ngModelChange)="load()">
        <option [ngValue]="null">All brands</option>
        @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
      </select>
    </div>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading processes...</div>
    } @else if (!processes.length) {
      <div class="empty-state"><strong>No processes found</strong>Add a process for a brand.</div>
    } @else {
      <div class="table-wrap">
        <table>
          <thead><tr><th>Process</th><th>Brand</th><th>Staffing (Min / Max)</th><th>Hours</th><th>Priority</th><th>Operating Rule</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            @for (p of processes; track p.id) {
              <tr>
                <td><strong>{{ p.name }}</strong><small>{{ p.description || '—' }}</small></td>
                <td>{{ p.brand_name || ('#' + p.brand_id) }}</td>
                <td>{{ p.minimum_staffing }} / {{ p.maximum_staffing ?? '—' }}</td>
                <td>{{ p.required_hours }}h</td>
                <td><span class="badge badge-info">P{{ p.priority }}</span></td>
                <td>{{ p.operating_mode || 'Inherit brand' }}</td>
                <td><span class="badge" [class.badge-success]="p.status === 'active'" [class.badge-muted]="p.status !== 'active'">{{ p.status }}</span></td>
                <td>
                  <div class="row-actions">
                    @if (auth.isManager) {
                      <button class="btn btn-secondary btn-sm" (click)="openRules(p)">Rules</button>
                      <button class="btn btn-secondary btn-sm" (click)="openEdit(p)">Edit</button>
                      @if (p.status === 'active') {
                        <button class="btn btn-danger btn-sm" (click)="deactivate(p)">Deactivate</button>
                      }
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
            <h2>{{ editing ? 'Edit Process' : 'Add Process' }}</h2>
            <button class="btn btn-ghost" (click)="showModal = false">✕</button>
          </div>
          <form (ngSubmit)="save()">
            <div class="form-grid">
              <label class="field"><span>Process Name *</span>
                <input [(ngModel)]="form.name" name="name" list="process-presets" required placeholder="Customer Support">
                <datalist id="process-presets">
                  <option value="Customer Support"></option>
                  <option value="Abandoned Cart"></option>
                  <option value="Retention"></option>
                  <option value="NDR"></option>
                </datalist>
              </label>
              <label class="field"><span>Brand *</span>
                <select [(ngModel)]="form.brand_id" name="brand" required>
                  @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Minimum Staffing</span><input type="number" min="0" [(ngModel)]="form.minimum_staffing" name="min"></label>
              <label class="field"><span>Maximum Staffing</span><input type="number" min="1" [(ngModel)]="form.maximum_staffing" name="max"></label>
              <label class="field"><span>Required Hours</span><input type="number" min="1" max="24" [(ngModel)]="form.required_hours" name="hrs"></label>
              <label class="field"><span>Priority (1=Highest)</span><input type="number" min="1" max="5" [(ngModel)]="form.priority" name="prio"></label>
              <label class="field full"><span>Description</span><textarea [(ngModel)]="form.description" name="desc"></textarea></label>
              <label class="field"><span>Status</span>
                <select [(ngModel)]="form.status" name="status">
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </label>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="showModal = false">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Process' }}</button>
            </div>
          </form>
        </div>
      </div>
    }

    @if (ruleProcess) {
      <div class="modal-backdrop" (click)="ruleProcess = undefined">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>Process Rules — {{ ruleProcess.name }}</h2>
            <button class="btn btn-ghost" (click)="ruleProcess = undefined">✕</button>
          </div>
          <form (ngSubmit)="saveRules()">
            <div class="form-grid">
              <label class="field full"><span>Operating Mode</span>
                <select [(ngModel)]="ruleForm.operating_mode" name="mode">
                  <option value="365">365 days</option>
                  <option value="except_holidays">Except Public Holidays</option>
                  <option value="weekends_holidays_off">Weekends &amp; Public Holidays Off</option>
                  <option value="custom">Custom Days of Week</option>
                </select>
              </label>
              @if (ruleForm.operating_mode === 'custom') {
                <label class="field full"><span>Custom Weekdays (0=Mon … 6=Sun)</span>
                  <input [(ngModel)]="ruleForm.custom_days" name="cdays" placeholder="0,1,2,3,4">
                </label>
              }
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="ruleProcess = undefined">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Rules' }}</button>
            </div>
          </form>
        </div>
      </div>
    }
  </div>`,
})
export class ProcessesComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  processes: ProcessItem[] = [];
  brands: Brand[] = [];
  brandFilter: number | null = null;
  loading = false;

  showModal = false;
  editing = false;
  editingId?: number;
  saving = false;
  form: Partial<ProcessItem> = this.blankForm();

  ruleProcess?: ProcessItem;
  ruleForm: Partial<ProcessRule> = { operating_mode: '365', custom_days: '' };

  ngOnInit(): void {
    this.api.brands().subscribe({
      next: b => {
        this.brands = b;
        if (b.length && !this.form.brand_id) this.form.brand_id = b[0].id;
      },
    });
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.processes(this.brandFilter).subscribe({
      next: list => { this.processes = list; this.loading = false; },
      error: () => { this.loading = false; },
    });
  }

  openCreate(): void {
    this.editing = false;
    this.editingId = undefined;
    this.form = this.blankForm();
    if (this.brands.length) this.form.brand_id = this.brandFilter ?? this.brands[0].id;
    this.showModal = true;
  }

  openEdit(p: ProcessItem): void {
    this.editing = true;
    this.editingId = p.id;
    this.form = { ...p };
    this.showModal = true;
  }

  save(): void {
    this.saving = true;
    const req = this.editing && this.editingId
      ? this.api.updateProcess(this.editingId, this.form)
      : this.api.createProcess(this.form);
    req.subscribe({
      next: () => {
        this.toast.success(this.editing ? 'Process updated.' : 'Process created.');
        this.saving = false;
        this.showModal = false;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  deactivate(p: ProcessItem): void {
    if (!confirm(`Deactivate process ${p.name}?`)) return;
    this.api.deleteProcess(p.id).subscribe({
      next: () => { this.toast.success(`Process ${p.name} deactivated.`); this.load(); },
    });
  }

  openRules(p: ProcessItem): void {
    this.ruleProcess = p;
    this.api.getProcessRule(p.id).subscribe({
      next: rule => this.ruleForm = { ...rule },
    });
  }

  saveRules(): void {
    if (!this.ruleProcess) return;
    this.saving = true;
    this.api.updateProcessRule(this.ruleProcess.id, this.ruleForm).subscribe({
      next: () => {
        this.toast.success('Process operating rule saved.');
        this.saving = false;
        this.ruleProcess = undefined;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  private blankForm(): Partial<ProcessItem> {
    return {
      name: 'Customer Support',
      description: '',
      brand_id: this.brands[0]?.id,
      minimum_staffing: 1,
      maximum_staffing: 3,
      required_hours: 8,
      priority: 2,
      status: 'active',
    };
  }
}
