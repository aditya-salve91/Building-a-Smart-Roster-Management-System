import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Employee, Pod } from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Team Structure</p>
        <h1>Pods</h1>
        <p class="subtitle">Organize employees into operational pods and assign pod leads.</p>
      </div>
      @if (auth.isManager) {
        <button class="btn" (click)="openCreate()">+ Add Pod</button>
      }
    </header>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading pods...</div>
    } @else {
      <div class="stats-grid" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr))">
        @for (p of pods; track p.id) {
          <article class="card pod-card">
            <div class="pod-top">
              <div>
                <h2>{{ p.name }}</h2>
                <small class="subtitle">{{ p.description || 'Operational pod' }}</small>
              </div>
              <span class="badge" [class.badge-success]="p.is_active" [class.badge-muted]="!p.is_active">{{ p.is_active ? 'Active' : 'Inactive' }}</span>
            </div>
            <div class="pod-meta">
              <div><span class="eyebrow">Pod Lead</span><strong>{{ p.lead_name || 'Unassigned' }}</strong></div>
              <div><span class="eyebrow">Members</span><strong>{{ p.employee_count }}</strong></div>
            </div>
            <div class="row-actions" style="margin-top:14px">
              <button class="btn btn-secondary btn-sm" (click)="viewMembers(p)">Members</button>
              <a class="btn btn-secondary btn-sm" [routerLink]="['/rosters']" [queryParams]="{ view: 'pod', podId: p.id }">Pod Roster</a>
              @if (auth.isManager) {
                <button class="btn btn-secondary btn-sm" (click)="openEdit(p)">Edit</button>
              }
            </div>
          </article>
        }
      </div>
    }

    @if (showModal) {
      <div class="modal-backdrop" (click)="showModal = false">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ editing ? 'Edit Pod' : 'Create Pod' }}</h2>
            <button class="btn btn-ghost" (click)="showModal = false">✕</button>
          </div>
          <form (ngSubmit)="save()">
            <div class="form-grid">
              <label class="field full"><span>Pod Name *</span><input [(ngModel)]="form.name" name="name" required></label>
              <label class="field full"><span>Description</span><textarea [(ngModel)]="form.description" name="desc"></textarea></label>
              <label class="field full"><span>Pod Lead</span>
                <select [(ngModel)]="form.lead_employee_id" name="lead">
                  <option [ngValue]="null">Unassigned</option>
                  @for (e of allEmployees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }} ({{ e.employee_code }})</option> }
                </select>
              </label>
              <label class="field"><span>Status</span>
                <select [(ngModel)]="form.is_active" name="active">
                  <option [ngValue]="true">Active</option>
                  <option [ngValue]="false">Inactive</option>
                </select>
              </label>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="showModal = false">Cancel</button>
              <button type="submit" class="btn" [disabled]="saving">{{ saving ? 'Saving...' : 'Save Pod' }}</button>
            </div>
          </form>
        </div>
      </div>
    }

    @if (selectedPod) {
      <div class="modal-backdrop" (click)="selectedPod = undefined">
        <div class="modal modal-lg" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ selectedPod.name }} — Members ({{ podMembers.length }})</h2>
            <button class="btn btn-ghost" (click)="selectedPod = undefined">✕</button>
          </div>
          @if (podMembers.length) {
            <div class="table-wrap" style="box-shadow:none">
              <table>
                <thead><tr><th>Employee</th><th>Code</th><th>Designation</th><th>Status</th></tr></thead>
                <tbody>
                  @for (m of podMembers; track m.id) {
                    <tr>
                      <td><strong>{{ m.full_name }}</strong><small>{{ m.email }}</small></td>
                      <td>{{ m.employee_code }}</td>
                      <td>{{ m.designation }}</td>
                      <td><span class="badge" [class.badge-success]="m.employment_status === 'active'" [class.badge-danger]="m.employment_status !== 'active'">{{ m.employment_status }}</span></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <p class="subtitle">No employees are assigned to this pod yet.</p>
          }
          <div class="modal-footer">
            <button class="btn btn-secondary" (click)="selectedPod = undefined">Close</button>
          </div>
        </div>
      </div>
    }
  </div>`,
  styles: [`
    .pod-card { display: flex; flex-direction: column; }
    .pod-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
    .pod-meta { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 14px; padding-top: 12px; border-top: 1px solid #f1f5f9; }
    .pod-meta strong { display: block; font-size: 14px; margin-top: 2px; }
  `],
})
export class PodsComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  pods: Pod[] = [];
  allEmployees: Employee[] = [];
  loading = false;

  showModal = false;
  editing = false;
  editingId?: number;
  saving = false;
  form: Partial<Pod> = { name: '', description: '', lead_employee_id: null, is_active: true };

  selectedPod?: Pod;
  podMembers: Employee[] = [];

  ngOnInit(): void {
    this.api.employees({ page_size: 200 }).subscribe({ next: res => this.allEmployees = res.items });
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.pods().subscribe({
      next: list => { this.pods = list; this.loading = false; },
      error: () => { this.loading = false; },
    });
  }

  openCreate(): void {
    this.editing = false;
    this.editingId = undefined;
    this.form = { name: '', description: '', lead_employee_id: null, is_active: true };
    this.showModal = true;
  }

  openEdit(p: Pod): void {
    this.editing = true;
    this.editingId = p.id;
    this.form = { name: p.name, description: p.description ?? '', lead_employee_id: p.lead_employee_id, is_active: p.is_active };
    this.showModal = true;
  }

  save(): void {
    this.saving = true;
    const req = this.editing && this.editingId
      ? this.api.updatePod(this.editingId, this.form)
      : this.api.createPod(this.form);
    req.subscribe({
      next: () => {
        this.toast.success(this.editing ? 'Pod updated.' : 'Pod created.');
        this.saving = false;
        this.showModal = false;
        this.load();
      },
      error: () => { this.saving = false; },
    });
  }

  viewMembers(p: Pod): void {
    this.selectedPod = p;
    this.podMembers = [];
    this.api.employees({ pod_id: p.id, page_size: 200 }).subscribe({
      next: res => this.podMembers = res.items,
    });
  }
}
