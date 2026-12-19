import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import {
  AvailabilityOverride, CompOffItem, Employee, Holiday, LeaveRequest,
  MONTHS, WEEKDAYS, WeeklyOffItem,
} from '../../core/models';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Workforce Calendars</p>
        <h1>Availability &amp; Leave Management</h1>
        <p class="subtitle">Leaves, availability overrides, weekly offs, public holidays, and comp-offs.</p>
      </div>
    </header>

    <div class="tabs">
      <button class="tab" [class.active]="tab === 'leaves'" (click)="tab = 'leaves'">Leave Requests ({{ leaves.length }})</button>
      <button class="tab" [class.active]="tab === 'availability'" (click)="tab = 'availability'">Availability Overrides ({{ overrides.length }})</button>
      <button class="tab" [class.active]="tab === 'weekly'" (click)="tab = 'weekly'">Weekly Offs ({{ weeklyOffs.length }})</button>
      <button class="tab" [class.active]="tab === 'holidays'" (click)="tab = 'holidays'">Public Holidays ({{ holidays.length }})</button>
      <button class="tab" [class.active]="tab === 'compoffs'" (click)="tab = 'compoffs'">Comp-Offs ({{ compOffs.length }})</button>
    </div>

    <!-- LEAVES TAB -->
    @if (tab === 'leaves') {
      <div class="card" style="margin-bottom:16px">
        <h2 style="margin-bottom:12px">Submit Leave Request</h2>
        <form class="inline-form" (ngSubmit)="submitLeave()">
          @if (auth.isLeadOrAbove) {
            <label class="field"><span>Employee</span>
              <select [(ngModel)]="leaveForm.employee_id" name="lemp" required>
                @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }}</option> }
              </select>
            </label>
          }
          <label class="field"><span>Type</span>
            <select [(ngModel)]="leaveForm.leave_type" name="ltype">
              <option value="planned">Planned</option>
              <option value="sick">Sick</option>
              <option value="emergency">Emergency</option>
              <option value="casual">Casual</option>
            </select>
          </label>
          <label class="field"><span>Start Date</span><input type="date" [(ngModel)]="leaveForm.start_date" name="ls" required></label>
          <label class="field"><span>End Date</span><input type="date" [(ngModel)]="leaveForm.end_date" name="le" required></label>
          <label class="field"><span>Reason</span><input [(ngModel)]="leaveForm.reason" name="lr" placeholder="Optional reason"></label>
          <button class="btn" type="submit">Submit Request</button>
        </form>
      </div>

      <div class="table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            @for (l of leaves; track l.id) {
              <tr>
                <td><strong>{{ l.employee_name || ('#' + l.employee_id) }}</strong></td>
                <td style="text-transform:capitalize">{{ l.leave_type }}</td>
                <td>{{ l.start_date }} → {{ l.end_date }}</td>
                <td>{{ l.reason || '—' }}</td>
                <td>
                  <span class="badge"
                    [class.badge-success]="l.status === 'approved'"
                    [class.badge-warning]="l.status === 'pending'"
                    [class.badge-danger]="l.status === 'rejected'">{{ l.status }}</span>
                </td>
                <td>
                  @if (auth.isLeadOrAbove && l.status === 'pending') {
                    <div class="row-actions">
                      <button class="btn btn-success btn-sm" (click)="approveLeave(l)">Approve</button>
                      <button class="btn btn-danger btn-sm" (click)="rejectLeave(l)">Reject</button>
                    </div>
                  } @else { <span class="subtitle">—</span> }
                </td>
              </tr>
            } @empty {
              <tr><td colspan="6" style="text-align:center;color:var(--muted);padding:28px">No leave requests yet.</td></tr>
            }
          </tbody>
        </table>
      </div>
      <p class="subtitle" style="margin-top:8px">Note: Only <strong>approved</strong> leave affects roster generation and validation. Approving leave automatically revalidates affected draft/published rosters.</p>
    }

    <!-- AVAILABILITY OVERRIDES TAB -->
    @if (tab === 'availability') {
      @if (auth.isLeadOrAbove) {
        <div class="card" style="margin-bottom:16px">
          <h2 style="margin-bottom:12px">Update Employee Availability</h2>
          <form class="inline-form" (ngSubmit)="submitAvailability()">
            <label class="field"><span>Employee</span>
              <select [(ngModel)]="availForm.employee_id" name="aemp" required>
                @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }}</option> }
              </select>
            </label>
            <label class="field"><span>Date</span><input type="date" [(ngModel)]="availForm.date" name="adate" required></label>
            <label class="field"><span>Availability</span>
              <select [(ngModel)]="availForm.is_available" name="aok">
                <option [ngValue]="false">Unavailable</option>
                <option [ngValue]="true">Available</option>
              </select>
            </label>
            <label class="field"><span>Reason</span><input [(ngModel)]="availForm.reason" name="ar" placeholder="Sick, urgent personal, etc."></label>
            <button class="btn" type="submit">Save &amp; Revalidate</button>
          </form>
        </div>
      }

      <div class="table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Date</th><th>Status</th><th>Reason</th><th>Actions</th></tr></thead>
          <tbody>
            @for (a of overrides; track a.id) {
              <tr>
                <td><strong>{{ a.employee_name || ('#' + a.employee_id) }}</strong></td>
                <td>{{ a.date }}</td>
                <td><span class="badge" [class.badge-success]="a.is_available" [class.badge-danger]="!a.is_available">{{ a.is_available ? 'Available' : 'Unavailable' }}</span></td>
                <td>{{ a.reason || '—' }}</td>
                <td>
                  @if (auth.isLeadOrAbove) {
                    <button class="btn btn-danger btn-sm" (click)="deleteAvailability(a)">Remove</button>
                  }
                </td>
              </tr>
            } @empty {
              <tr><td colspan="5" style="text-align:center;color:var(--muted);padding:28px">No availability overrides set.</td></tr>
            }
          </tbody>
        </table>
      </div>
    }

    <!-- WEEKLY OFFS TAB -->
    @if (tab === 'weekly') {
      @if (auth.isLeadOrAbove) {
        <div class="card" style="margin-bottom:16px">
          <h2 style="margin-bottom:12px">Configure Monthly Weekly Off</h2>
          <form class="inline-form" (ngSubmit)="submitWeeklyOff()">
            <label class="field"><span>Employee</span>
              <select [(ngModel)]="woForm.employee_id" name="wemp" required>
                @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }}</option> }
              </select>
            </label>
            <label class="field"><span>Month</span>
              <select [(ngModel)]="woForm.month" name="wmo">
                @for (m of months; track m.value) { <option [ngValue]="m.value">{{ m.label }}</option> }
              </select>
            </label>
            <label class="field"><span>Year</span><input type="number" [(ngModel)]="woForm.year" name="wyr" style="width:95px"></label>
            <label class="field"><span>Day of Week</span>
              <select [(ngModel)]="woForm.weekday" name="wday">
                @for (d of weekdays; track d; let i = $index) { <option [ngValue]="i">{{ d }}</option> }
              </select>
            </label>
            <button class="btn" type="submit">Add Weekly Off</button>
          </form>
        </div>
      }

      <div class="table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Month / Year</th><th>Weekly Off Day</th><th>Actions</th></tr></thead>
          <tbody>
            @for (w of weeklyOffs; track w.id) {
              <tr>
                <td><strong>{{ w.employee_name || ('#' + w.employee_id) }}</strong></td>
                <td>{{ w.year }}-{{ w.month < 10 ? '0' + w.month : w.month }}</td>
                <td><span class="badge badge-info">{{ weekdays[w.weekday] }}</span></td>
                <td>
                  @if (auth.isLeadOrAbove) {
                    <button class="btn btn-danger btn-sm" (click)="deleteWeeklyOff(w)">Remove</button>
                  }
                </td>
              </tr>
            } @empty {
              <tr><td colspan="4" style="text-align:center;color:var(--muted);padding:28px">No weekly offs configured.</td></tr>
            }
          </tbody>
        </table>
      </div>
    }

    <!-- HOLIDAYS TAB -->
    @if (tab === 'holidays') {
      @if (auth.isManager) {
        <div class="card" style="margin-bottom:16px">
          <h2 style="margin-bottom:12px">Add Public Holiday</h2>
          <form class="inline-form" (ngSubmit)="submitHoliday()">
            <label class="field"><span>Holiday Name</span><input [(ngModel)]="holidayForm.name" name="hn" required placeholder="Diwali / Christmas"></label>
            <label class="field"><span>Date</span><input type="date" [(ngModel)]="holidayForm.date" name="hd" required></label>
            <label class="field"><span>Recurring Annual</span>
              <select [(ngModel)]="holidayForm.recurring" name="hr">
                <option [ngValue]="true">Yes (every year)</option>
                <option [ngValue]="false">No (one-time)</option>
              </select>
            </label>
            <button class="btn" type="submit">Add Holiday</button>
          </form>
        </div>
      }

      <div class="table-wrap">
        <table>
          <thead><tr><th>Holiday</th><th>Date</th><th>Recurring</th><th>Actions</th></tr></thead>
          <tbody>
            @for (h of holidays; track h.id) {
              <tr>
                <td><strong>{{ h.name }}</strong></td>
                <td>{{ h.date }}</td>
                <td><span class="badge" [class.badge-info]="h.recurring" [class.badge-muted]="!h.recurring">{{ h.recurring ? 'Annual' : 'One-time' }}</span></td>
                <td>
                  @if (auth.isManager) {
                    <button class="btn btn-danger btn-sm" (click)="deleteHoliday(h)">Delete</button>
                  }
                </td>
              </tr>
            } @empty {
              <tr><td colspan="4" style="text-align:center;color:var(--muted);padding:28px">No public holidays configured.</td></tr>
            }
          </tbody>
        </table>
      </div>
    }

    <!-- COMP-OFFS TAB -->
    @if (tab === 'compoffs') {
      <div class="card" style="margin-bottom:16px">
        <h2 style="margin-bottom:12px">Add Comp-Off Day</h2>
        <form class="inline-form" (ngSubmit)="submitCompOff()">
          @if (auth.isLeadOrAbove) {
            <label class="field"><span>Employee</span>
              <select [(ngModel)]="compForm.employee_id" name="cemp" required>
                @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }}</option> }
              </select>
            </label>
          }
          <label class="field"><span>Date</span><input type="date" [(ngModel)]="compForm.date" name="cd" required></label>
          <label class="field"><span>Expires</span><input type="date" [(ngModel)]="compForm.expires_at" name="ce"></label>
          <label class="field"><span>Reason</span><input [(ngModel)]="compForm.reason" name="cr" placeholder="Weekend shift compensation"></label>
          <button class="btn" type="submit">Add Comp-Off</button>
        </form>
      </div>

      <div class="table-wrap">
        <table>
          <thead><tr><th>Employee</th><th>Date</th><th>Expires</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            @for (c of compOffs; track c.id) {
              <tr>
                <td><strong>{{ c.employee_name || ('#' + c.employee_id) }}</strong></td>
                <td>{{ c.date }}</td>
                <td>{{ c.expires_at || '—' }}</td>
                <td>{{ c.reason || '—' }}</td>
                <td><span class="badge" [class.badge-success]="!c.is_used" [class.badge-muted]="c.is_used">{{ c.is_used ? 'Used' : 'Active' }}</span></td>
                <td>
                  <div class="row-actions">
                    @if (auth.isLeadOrAbove) {
                      <button class="btn btn-secondary btn-sm" (click)="toggleCompOff(c)">{{ c.is_used ? 'Mark Active' : 'Mark Used' }}</button>
                    }
                    @if (auth.isManager) {
                      <button class="btn btn-danger btn-sm" (click)="deleteCompOff(c)">Delete</button>
                    }
                  </div>
                </td>
              </tr>
            } @empty {
              <tr><td colspan="6" style="text-align:center;color:var(--muted);padding:28px">No comp-off records yet.</td></tr>
            }
          </tbody>
        </table>
      </div>
    }
  </div>`,
  styles: [`
    .inline-form { display: flex; gap: 10px; flex-wrap: wrap; align-items: flex-end; }
    .inline-form .field { min-width: 150px; flex: 1; }
  `],
})
export class AvailabilityComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);

  readonly weekdays = WEEKDAYS;
  readonly months = MONTHS;

  tab: 'leaves' | 'availability' | 'weekly' | 'holidays' | 'compoffs' = 'leaves';
  employees: Employee[] = [];
  leaves: LeaveRequest[] = [];
  overrides: AvailabilityOverride[] = [];
  weeklyOffs: WeeklyOffItem[] = [];
  holidays: Holiday[] = [];
  compOffs: CompOffItem[] = [];

  leaveForm: Partial<LeaveRequest> = { leave_type: 'planned', start_date: '2026-12-15', end_date: '2026-12-16', reason: '' };
  availForm: Partial<AvailabilityOverride> = { date: '2026-12-15', is_available: false, reason: '' };
  woForm: Partial<WeeklyOffItem> = { year: 2026, month: 12, weekday: 6 };
  holidayForm: Partial<Holiday> = { name: '', date: '2026-12-25', recurring: true };
  compForm: Partial<CompOffItem> = { date: '2026-12-18', expires_at: null, reason: '' };

  ngOnInit(): void {
    if (this.auth.isLeadOrAbove) {
      this.api.employees({ page_size: 200 }).subscribe({
        next: res => {
          this.employees = res.items;
          const firstId = res.items[0]?.id;
          this.leaveForm.employee_id = firstId;
          this.availForm.employee_id = firstId;
          this.woForm.employee_id = firstId;
          this.compForm.employee_id = firstId;
        },
      });
    } else if (this.auth.employeeId) {
      this.leaveForm.employee_id = this.auth.employeeId;
      this.compForm.employee_id = this.auth.employeeId;
    }
    this.loadAll();
  }

  loadAll(): void {
    this.api.leaves().subscribe({ next: r => this.leaves = r });
    this.api.availability().subscribe({ next: r => this.overrides = r });
    this.api.weeklyOffs().subscribe({ next: r => this.weeklyOffs = r });
    this.api.holidays().subscribe({ next: r => this.holidays = r });
    this.api.compOffs().subscribe({ next: r => this.compOffs = r });
  }

  submitLeave(): void {
    const empId = this.leaveForm.employee_id ?? this.auth.employeeId;
    if (!empId) {
      this.toast.error('No employee profile linked to your account.');
      return;
    }
    this.api.createLeave({ ...this.leaveForm, employee_id: empId }).subscribe({
      next: () => {
        this.toast.success('Leave request submitted (pending approval).');
        this.leaveForm.reason = '';
        this.api.leaves().subscribe({ next: r => this.leaves = r });
      },
    });
  }

  approveLeave(l: LeaveRequest): void {
    this.api.approveLeave(l.id).subscribe({
      next: () => {
        this.toast.success('Leave approved and affected rosters revalidated.');
        this.api.leaves().subscribe({ next: r => this.leaves = r });
      },
    });
  }

  rejectLeave(l: LeaveRequest): void {
    this.api.rejectLeave(l.id).subscribe({
      next: () => {
        this.toast.warning('Leave rejected.');
        this.api.leaves().subscribe({ next: r => this.leaves = r });
      },
    });
  }

  submitAvailability(): void {
    this.api.setAvailability(this.availForm).subscribe({
      next: () => {
        this.toast.success('Availability updated and affected rosters revalidated.');
        this.availForm.reason = '';
        this.api.availability().subscribe({ next: r => this.overrides = r });
      },
    });
  }

  deleteAvailability(a: AvailabilityOverride): void {
    this.api.deleteAvailability(a.id).subscribe({
      next: () => {
        this.toast.success('Availability override removed.');
        this.api.availability().subscribe({ next: r => this.overrides = r });
      },
    });
  }

  submitWeeklyOff(): void {
    this.api.createWeeklyOff(this.woForm).subscribe({
      next: () => {
        this.toast.success('Weekly off added.');
        this.api.weeklyOffs().subscribe({ next: r => this.weeklyOffs = r });
      },
    });
  }

  deleteWeeklyOff(w: WeeklyOffItem): void {
    this.api.deleteWeeklyOff(w.id).subscribe({
      next: () => {
        this.toast.success('Weekly off removed.');
        this.api.weeklyOffs().subscribe({ next: r => this.weeklyOffs = r });
      },
    });
  }

  submitHoliday(): void {
    this.api.createHoliday(this.holidayForm).subscribe({
      next: () => {
        this.toast.success('Public holiday added.');
        this.holidayForm.name = '';
        this.api.holidays().subscribe({ next: r => this.holidays = r });
      },
    });
  }

  deleteHoliday(h: Holiday): void {
    if (!confirm(`Delete holiday ${h.name}?`)) return;
    this.api.deleteHoliday(h.id).subscribe({
      next: () => {
        this.toast.success('Holiday deleted.');
        this.api.holidays().subscribe({ next: r => this.holidays = r });
      },
    });
  }

  submitCompOff(): void {
    const empId = this.compForm.employee_id ?? this.auth.employeeId;
    if (!empId) {
      this.toast.error('No employee profile linked to your account.');
      return;
    }
    this.api.createCompOff({ ...this.compForm, employee_id: empId, expires_at: this.compForm.expires_at || null }).subscribe({
      next: () => {
        this.toast.success('Comp-off added and affected rosters revalidated.');
        this.compForm.reason = '';
        this.api.compOffs().subscribe({ next: r => this.compOffs = r });
      },
    });
  }

  toggleCompOff(c: CompOffItem): void {
    this.api.toggleCompOff(c.id).subscribe({
      next: () => {
        this.toast.success('Comp-off updated.');
        this.api.compOffs().subscribe({ next: r => this.compOffs = r });
      },
    });
  }

  deleteCompOff(c: CompOffItem): void {
    this.api.deleteCompOff(c.id).subscribe({
      next: () => {
        this.toast.success('Comp-off removed.');
        this.api.compOffs().subscribe({ next: r => this.compOffs = r });
      },
    });
  }
}
