import { CommonModule } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { Employee, EmployeePreference, WEEKDAYS } from '../../core/models';

@Component({
  selector: 'app-preferences',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">Employee Scheduling</p>
          <h1>Scheduling Preferences</h1>
          <p class="subtitle">Preferences influence eligible roster choices only after approval; leave and availability rules remain hard constraints.</p>
        </div>
      </header>

      <section class="card">
        <h2>Submit a preference</h2>
        <form class="form-grid" (ngSubmit)="submit()">
          @if (auth.isManager) {
            <label class="field"><span>Employee</span>
              <select [(ngModel)]="form.employee_id" name="employee" required>
                @for (employee of employees; track employee.id) { <option [ngValue]="employee.id">{{ employee.full_name }}</option> }
              </select>
            </label>
          }
          <label class="field"><span>Preference</span>
            <select [(ngModel)]="form.preference_type" name="type">
              <option value="weekly_off_day">Preferred weekly-off day</option>
              <option value="working_day">Preferred working day</option>
              <option value="shift">Preferred shift</option>
              <option value="unavailable">Unavailable dates (approval required)</option>
              <option value="leave_date">Preferred leave dates (not a leave request)</option>
            </select>
          </label>
          @if (form.preference_type === 'weekly_off_day' || form.preference_type === 'working_day') {
            <label class="field"><span>Weekday</span>
              <select [(ngModel)]="form.weekday" name="weekday">
                @for (day of weekdays; track $index) { <option [ngValue]="$index">{{ day }}</option> }
              </select>
            </label>
          }
          <label class="field"><span>Start date</span><input type="date" [(ngModel)]="form.start_date" name="start" required></label>
          <label class="field"><span>End date</span><input type="date" [(ngModel)]="form.end_date" name="end" required></label>
          @if (form.preference_type === 'shift') {
            <label class="field"><span>Shift start</span><input type="time" [(ngModel)]="form.shift_start" name="shiftStart" required></label>
            <label class="field"><span>Shift end</span><input type="time" [(ngModel)]="form.shift_end" name="shiftEnd"></label>
          }
          <label class="field"><span>Priority (1–5)</span><input type="number" min="1" max="5" [(ngModel)]="form.priority" name="priority"></label>
          <label class="field field-wide"><span>Note</span><input [(ngModel)]="form.note" name="note" maxlength="500" placeholder="Optional context for the reviewer"></label>
          <div class="field-wide"><button class="btn" type="submit" [disabled]="saving">{{ saving ? 'Submitting...' : 'Submit for review' }}</button></div>
        </form>
      </section>

      <section class="card">
        <div class="toolbar">
          <div><h2>Submitted preferences</h2><p class="subtitle">Managers can approve or reject requests and configure their priority.</p></div>
          <label class="field"><span>Status</span>
            <select [(ngModel)]="statusFilter" (ngModelChange)="load()">
              <option value="">All</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option>
            </select>
          </label>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Employee</th><th>Preference</th><th>Period</th><th>Priority</th><th>Status</th><th>Rejection reason</th><th>Actions</th></tr></thead>
            <tbody>
              @for (item of preferences; track item.id) {
                <tr>
                  <td>{{ item.employee_name || ('#' + item.employee_id) }}</td>
                  <td>{{ describe(item) }}</td>
                  <td>{{ item.start_date }} – {{ item.end_date }}</td>
                  <td>
                    @if (auth.isManager) {
                      <select [ngModel]="item.priority" (ngModelChange)="setPriority(item, $event)">
                        @for (priority of priorities; track priority) { <option [ngValue]="priority">{{ priority }}</option> }
                      </select>
                    } @else { {{ item.priority }} }
                  </td>
                  <td><span class="badge" [class.badge-success]="item.status === 'approved'" [class.badge-warning]="item.status === 'pending'" [class.badge-danger]="item.status === 'rejected'">{{ item.status }}</span></td>
                  <td>{{ item.rejection_reason || '—' }}</td>
                  <td>
                    @if (auth.isLeadOrAbove && item.status === 'pending') {
                      <div class="row-actions">
                        <button class="btn btn-success btn-sm" (click)="decide(item, true)">Approve</button>
                        <button class="btn btn-danger btn-sm" (click)="decide(item, false)">Reject</button>
                      </div>
                    } @else if (item.status === 'pending') {
                      <button class="btn btn-danger btn-sm" (click)="remove(item)">Withdraw</button>
                    } @else { <span class="subtitle">—</span> }
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="7" class="empty-cell">No preferences found.</td></tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    </div>
  `,
  styles: [`
    .field-wide { grid-column: 1 / -1; }
    .empty-cell { text-align: center; color: var(--muted); padding: 28px; }
    h2 { margin: 0 0 6px; }
  `],
})
export class PreferencesComponent implements OnInit {
  private readonly api = inject(ApiService);
  private readonly toast = inject(ToastService);
  readonly auth = inject(AuthService);
  readonly weekdays = WEEKDAYS;
  readonly priorities = [1, 2, 3, 4, 5];
  employees: Employee[] = [];
  preferences: EmployeePreference[] = [];
  statusFilter = '';
  saving = false;
  form: {
    employee_id: number | null;
    preference_type: EmployeePreference['preference_type'];
    start_date: string;
    end_date: string;
    weekday: number;
    shift_start: string;
    shift_end: string;
    priority: number;
    note: string;
  } = {
    employee_id: null,
    preference_type: 'weekly_off_day',
    start_date: new Date().toISOString().slice(0, 10),
    end_date: new Date().toISOString().slice(0, 10),
    weekday: 0,
    shift_start: '09:00',
    shift_end: '17:00',
    priority: 1,
    note: '',
  };

  ngOnInit(): void {
    if (this.auth.isManager) {
      this.api.employees({ page_size: 200, status: 'active' }).subscribe({
        next: result => {
          this.employees = result.items;
          this.form.employee_id = result.items[0]?.id ?? null;
        },
      });
    } else {
      this.form.employee_id = this.auth.employeeId;
    }
    this.load();
  }

  load(): void {
    this.api.preferences({ status: this.statusFilter || undefined }).subscribe({
      next: rows => this.preferences = rows,
      error: () => this.toast.error('Unable to load employee preferences.'),
    });
  }

  submit(): void {
    if (this.form.end_date < this.form.start_date) {
      this.toast.warning('End date cannot be before start date.');
      return;
    }
    this.saving = true;
    const payload: Partial<EmployeePreference> = {
      employee_id: this.form.employee_id ?? undefined,
      preference_type: this.form.preference_type,
      start_date: this.form.start_date,
      end_date: this.form.end_date,
      weekday: this.form.preference_type === 'weekly_off_day' || this.form.preference_type === 'working_day'
        ? this.form.weekday
        : null,
      shift_start: this.form.preference_type === 'shift' ? this.form.shift_start : null,
      shift_end: this.form.preference_type === 'shift' ? this.form.shift_end : null,
      priority: this.form.priority,
      note: this.form.note.trim() || null,
    };
    this.api.createPreference(payload).subscribe({
      next: () => {
        this.saving = false;
        this.toast.success('Preference submitted for review.');
        this.load();
      },
      error: () => this.saving = false,
    });
  }

  describe(item: EmployeePreference): string {
    if ((item.preference_type === 'weekly_off_day' || item.preference_type === 'working_day') && item.weekday != null) {
      return `${item.preference_type.replaceAll('_', ' ')} · ${this.weekdays[item.weekday]}`;
    }
    if (item.preference_type === 'shift') return `Shift · ${item.shift_start || '—'}–${item.shift_end || '—'}`;
    return item.preference_type.replaceAll('_', ' ');
  }

  setPriority(item: EmployeePreference, priority: number): void {
    this.api.updatePreference(item.id, { priority }).subscribe({
      next: updated => item.priority = updated.priority,
      error: () => this.load(),
    });
  }

  decide(item: EmployeePreference, approved: boolean): void {
    const request = approved
      ? this.api.approvePreference(item.id)
      : this.api.rejectPreference(item.id, window.prompt('Reason for rejection') || 'No reason provided');
    request.subscribe({ next: () => this.load() });
  }

  remove(item: EmployeePreference): void {
    if (!confirm('Withdraw this pending preference?')) return;
    this.api.deletePreference(item.id).subscribe({ next: () => this.load() });
  }
}
