import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Brand, BrandRule } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Operations Catalog</p>
        <h1>Brands</h1>
        <p class="subtitle">Manage brands and their holiday / weekend operating rules.</p>
      </div>
      @if (auth.isManager) {
        <button class="btn" (click)="openCreate()">+ Add Brand</button>
      }
    </header>

    <div class="toolbar">
      <input [(ngModel)]="search" (ngModelChange)="load()" placeholder="Search brands..." style="min-width:260px">
    </div>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading brands...</div>
    } @else if (!brands.length) {
      <div class="empty-state"><strong>No brands found</strong>Create a brand to get started.</div>
    } @else {
      <div class="table-wrap">
        <table>
          <thead><tr><th>Brand</th><th>Processes</th><th>Operating Rule</th><th>Default Min Staff</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            @for (b of brands; track b.id) {
              <tr>
                <td><strong>{{ b.name }}</strong><small>{{ b.description || '—' }}</small></td>
                <td>{{ b.process_count ?? 0 }}</td>
                <td><span class="badge badge-info">{{ formatMode(b.operating_mode) }}</span></td>
                <td>{{ b.default_minimum_staffing ?? 1 }}</td>
                <td><span class="badge" [class.badge-success]="b.status === 'active'" [class.badge-muted]="b.status !== 'active'">{{ b.status }}</span></td>
                <td>
                  <div class="row-actions">
                    @if (auth.isManager) {
                      <button class="btn btn-secondary btn-sm" (click)="openRules(b)">Rules</button>
                      <button class="btn btn-secondary btn-sm" (click)="openEdit(b)">Edit</button>
                      @if (b.status === 'active') {
                        <button class="btn btn-danger btn-sm" (click)="deactivate(b)">Deactivate</button>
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
            <h2>{{ editing ? 'Edit Brand' : 'Add Brand' }}</h2>
            <button class="btn btn-ghost" (click)="showModal = false">✕</button>
          </div>
          <form (ngSubmit)="save()">
            <div class="form-grid">
              <label class="field full"><span>Brand Name *</span><input [(ngModel)]="form.name" name="name" required></label>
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
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Brand' }}</button>
            </div>
          </form>
        </div>
      </div>
    }

    @if (ruleBrand) {
      <div class="modal-backdrop" (click)="ruleBrand = undefined">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>Operating Rules — {{ ruleBrand.name }}</h2>
            <button class="btn btn-ghost" (click)="ruleBrand = undefined">✕</button>
          </div>
          <form (ngSubmit)="saveRules()">
            <div class="form-grid">
              <label class="field full"><span>Operating Mode</span>
                <select [(ngModel)]="ruleForm.operating_mode" name="mode">
                  <option value="365">365 days (operates on weekends &amp; holidays)</option>
                  <option value="except_holidays">Except Public Holidays</option>
                  <option value="weekends_holidays_off">Weekends &amp; Public Holidays Off</option>
                  <option value="custom">Custom Days of Week</option>
                </select>
              </label>
              @if (ruleForm.operating_mode === 'custom') {
                <label class="field full"><span>Custom Weekdays (0=Mon … 6=Sun, comma-separated)</span>
                  <input [(ngModel)]="ruleForm.custom_days" name="cdays" placeholder="0,1,2,3,4">
                </label>
              }
              <label class="field"><span>Default Minimum Staffing</span>
                <input type="number" min="0" [(ngModel)]="ruleForm.default_minimum_staffing" name="minstaff">
              </label>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="ruleBrand = undefined">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Rules' }}</button>
            </div>
          </form>
        </div>
      </div>
    }
  </div>`,
})
export class BrandsComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  brands: Brand[] = [];
  search = '';
  loading = false;
  showModal = false;
  editing = false;
  editingId?: number;
  saving = false;
  form: Partial<Brand> = { name: '', description: '', status: 'active' };

  ruleBrand?: Brand;
  ruleForm: Partial<BrandRule> = { operating_mode: '365', default_minimum_staffing: 1, custom_days: '' };

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.brands(this.search).subscribe({
      next: list => { this.brands = list; this.loading = false; },
      error: () => { this.loading = false; },
    });
  }

  formatMode(mode?: string | null): string {
    switch (mode) {
      case '365': return '365 Days';
      case 'except_holidays': return 'Except Holidays';
      case 'weekends_holidays_off': return 'Mon–Fri (No Holidays)';
      case 'custom': return 'Custom Days';
      default: return '365 Days';
    }
  }

  openCreate(): void {
    this.editing = false;
    this.editingId = undefined;
    this.form = { name: '', description: '', status: 'active' };
    this.showModal = true;
  }

  openEdit(b: Brand): void {
    this.editing = true;
    this.editingId = b.id;
    this.form = { name: b.name, description: b.description ?? '', status: b.status };
    this.showModal = true;
  }

  save(): void {
    this.saving = true;
    const req = this.editing && this.editingId
      ? this.api.updateBrand(this.editingId, this.form)
      : this.api.createBrand(this.form);
    req.subscribe({
      next: () => {
        this.toast.success(this.editing ? 'Brand updated.' : 'Brand created.');
        this.saving = false;
        this.showModal = false;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  deactivate(b: Brand): void {
    if (!confirm(`Deactivate brand ${b.name}?`)) return;
    this.api.deleteBrand(b.id).subscribe({
      next: () => { this.toast.success(`Brand ${b.name} deactivated.`); this.load(); },
    });
  }

  openRules(b: Brand): void {
    this.ruleBrand = b;
    this.api.getBrandRule(b.id).subscribe({
      next: rule => this.ruleForm = { ...rule },
    });
  }

  saveRules(): void {
    if (!this.ruleBrand) return;
    this.saving = true;
    this.api.updateBrandRule(this.ruleBrand.id, this.ruleForm).subscribe({
      next: () => {
        this.toast.success(`Operating rules saved for ${this.ruleBrand?.name}.`);
        this.saving = false;
        this.ruleBrand = undefined;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }
}
