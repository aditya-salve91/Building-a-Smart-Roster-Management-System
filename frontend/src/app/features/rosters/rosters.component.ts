import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { ApiService } from '../../core/services/api.service';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import {
  ApprovalRequestItem, BackupCandidate, Brand, ConflictExplanation,
  CoverageItem, Employee, Holiday, LeaveRequest, MONTHS, Pod, ProcessItem,
  RosterAlternative, RosterApprovalHistory, RosterConflict, RosterDetail,
  RosterEntry, RosterSummary, RosterVersion,
} from '../../core/models';

type ViewMode = 'company' | 'pod' | 'brand' | 'process' | 'employee';
type SubTab = 'entries' | 'coverage' | 'conflicts' | 'calendar' | 'history';

@Component({
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">Scheduling Engine</p>
        <h1>Monthly Rosters</h1>
        <p class="subtitle">Generate, view, validate, edit with eligible backups, and publish rosters backed by FastAPI.</p>
      </div>
      <div class="header-actions">
        @if (roster) {
          <button class="btn btn-secondary" (click)="validate()" [disabled]="validating">
            {{ validating ? 'Validating...' : '✓ Validate' }}
          </button>
          @if (auth.isManager) {
            <button class="btn btn-secondary" (click)="downloadRoster('csv')">Export CSV</button>
            <button class="btn btn-secondary" (click)="downloadRoster('excel')">Export Excel</button>
            <button class="btn btn-secondary" (click)="generateAlternatives()" [disabled]="generatingAlternatives">
              {{ generatingAlternatives ? 'Comparing...' : 'Compare plans' }}
            </button>
          }
          @if (auth.role === 'admin' && roster.approval_status !== 'published' && roster.approval_status !== 'pending_pod_approval' && roster.approval_status !== 'pending_manager_approval' && roster.approval_status !== 'approved') {
            <button class="btn" (click)="submitForApproval()">Submit for approval</button>
          }
          @if (auth.role === 'pod_lead' && roster.approval_status === 'pending_pod_approval') {
            <button class="btn btn-success" (click)="reviewAsPodLead('approve')">Approve pod</button>
            <button class="btn btn-secondary" (click)="reviewAsPodLead('request_changes')">Request changes</button>
            <button class="btn btn-danger" (click)="reviewAsPodLead('reject')">Reject</button>
          }
          @if (auth.isManager && roster.approval_status === 'pending_manager_approval') {
            <button class="btn btn-success" (click)="reviewAsManager('approve')">Approve roster</button>
            <button class="btn btn-secondary" (click)="reviewAsManager('request_changes')">Request changes</button>
            <button class="btn btn-danger" (click)="reviewAsManager('reject')">Reject</button>
          }
          @if (auth.isManager && roster.approval_status === 'approved' && roster.status === 'draft') {
            <button class="btn btn-success" (click)="publish()" [disabled]="publishing">
              {{ publishing ? 'Publishing...' : 'Publish Roster' }}
            </button>
          }
        }
      </div>
    </header>

    <!-- Generation & Selection Panel -->
    <section class="card" style="margin-bottom:16px">
      <div class="toolbar" style="margin-bottom:0">
        <label class="field"><span>Month</span>
          <select [(ngModel)]="month">
            @for (m of months; track m.value) { <option [ngValue]="m.value">{{ m.label }}</option> }
          </select>
        </label>
        <label class="field"><span>Year</span>
          <input type="number" [(ngModel)]="year" style="width:92px">
        </label>
        @if (auth.isManager) {
          <label class="field"><span>Scope Pod (optional)</span>
            <select [(ngModel)]="genPodId">
              <option [ngValue]="null">All pods</option>
              @for (p of pods; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
            </select>
          </label>
          <label class="field"><span>Scope Brand (optional)</span>
            <select [(ngModel)]="genBrandId">
              <option [ngValue]="null">All brands</option>
              @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
            </select>
          </label>
          <button class="btn" (click)="generate()" [disabled]="generating">
            {{ generating ? 'Generating...' : '⚡ Generate Roster' }}
          </button>
        }
        @if (savedRosters.length) {
          <label class="field" style="margin-left:auto"><span>Saved Rosters</span>
            <select [ngModel]="roster?.id" (ngModelChange)="selectRoster($event)">
              @for (r of savedRosters; track r.id) {
                <option [ngValue]="r.id">
                  #{{ r.id }} · {{ r.year }}-{{ r.month < 10 ? '0' + r.month : r.month }} ({{ r.status }})
                </option>
              }
            </select>
          </label>
        }
      </div>
    </section>

    @if (loading) {
      <div class="loading-bar"><span class="spinner"></span> Loading roster data...</div>
    } @else if (roster) {
      <!-- Summary KPIs -->
      <section class="stats-grid" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr))">
        <article class="stat-card">
          <span>Status</span>
          <strong style="font-size:18px">
            <span class="badge" [class.badge-success]="roster.status === 'published'" [class.badge-info]="roster.status === 'draft'">
              {{ roster.status }}
            </span>
          </strong>
          <small>Approval: {{ roster.approval_status || 'draft' }} · Roster #{{ roster.id }} · {{ roster.year }}-{{ roster.month < 10 ? '0' + roster.month : roster.month }}</small>
        </article>
        <article class="stat-card">
          <span>Scheduled Entries</span>
          <strong>{{ roster.entries.length }}</strong>
          <small>Across active brands</small>
        </article>
        <article class="stat-card" [class.success]="roster.coverage_percentage >= 95" [class.warning]="roster.coverage_percentage < 95 && roster.coverage_percentage >= 75" [class.danger]="roster.coverage_percentage < 75">
          <span>Coverage</span>
          <strong>{{ roster.coverage_percentage }}%</strong>
          <small>{{ roster.satisfied_slots }} / {{ roster.required_slots }} slots</small>
        </article>
        <article class="stat-card" [class.danger]="unresolvedCount > 0">
          <span>Unresolved Conflicts</span>
          <strong>{{ unresolvedCount }}</strong>
          <small>{{ criticalCount }} critical</small>
        </article>
      </section>

      @if (alternatives.length) {
        <section class="card plan-comparison">
          <div class="toolbar">
            <div><h2>Alternative roster plans</h2><p class="subtitle">Hard-constraint violations mark a plan invalid and prevent selection.</p></div>
            <button class="btn btn-ghost btn-sm" (click)="alternatives = []">Hide</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Strategy</th><th>Coverage</th><th>Unfilled slots</th><th>Hard violations</th><th>Preference satisfaction</th><th>Fairness</th><th>Action</th></tr></thead>
              <tbody>
                @for (plan of alternatives; track plan.id) {
                  @let metrics = parseMetrics(plan.metrics_json);
                  <tr>
                    <td><strong>{{ plan.strategy.replaceAll('_', ' ') }}</strong></td>
                    <td>{{ metrics.coverage_percentage }}%</td>
                    <td>{{ metrics.unfilled_slots }}</td>
                    <td>{{ metrics.hard_constraint_violations }}</td>
                    <td>{{ metrics.employee_preference_satisfaction }}%</td>
                    <td>{{ metrics.weekly_off_fairness_score }}</td>
                    <td>
                      <button class="btn btn-sm" [disabled]="plan.status !== 'available'" (click)="selectAlternative(plan)">
                        {{ plan.status === 'available' ? 'Select plan' : plan.status.replaceAll('_', ' ') }}
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }

      @if (criticalCount > 0) {
        <div class="alert alert-danger">
          ⚠ This roster has <strong>{{ criticalCount }} critical unresolved conflict(s)</strong>. It is incomplete and cannot be published until resolved or staffed with eligible backups.
        </div>
      }

      <!-- Roster Sub-Tabs -->
      <div class="tabs">
        <button class="tab" [class.active]="subTab === 'entries'" (click)="subTab = 'entries'">Roster Views ({{ displayedEntries.length }})</button>
        <button class="tab" [class.active]="subTab === 'coverage'" (click)="openCoverage()">Coverage Matrix</button>
        <button class="tab" [class.active]="subTab === 'conflicts'" (click)="subTab = 'conflicts'">Conflicts ({{ roster.conflicts.length }})</button>
        <button class="tab" [class.active]="subTab === 'calendar'" (click)="openCalendar()">Monthly Calendar</button>
        @if (auth.isLeadOrAbove) {
          <button class="tab" [class.active]="subTab === 'history'" (click)="openHistory()">Versions &amp; Approvals</button>
        }
      </div>

      <!-- TAB 1: ENTRIES & 5 VIEWS -->
      @if (subTab === 'entries') {
        <div class="card" style="margin-bottom:14px">
          <div class="toolbar" style="margin-bottom:0">
            <label class="field"><span>View Mode</span>
              <select [(ngModel)]="viewMode" (ngModelChange)="applyView()">
                @if (auth.isLeadOrAbove) {
                  <option value="company">Company-wide</option>
                  <option value="pod">Pod-wise</option>
                  <option value="brand">Brand-wise</option>
                  <option value="process">Process-wise</option>
                }
                <option value="employee">Employee-wise</option>
              </select>
            </label>
            @if (viewMode === 'pod') {
              <label class="field"><span>Select Pod</span>
                <select [(ngModel)]="viewPodId" (ngModelChange)="applyView()">
                  @for (p of pods; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
                </select>
              </label>
            }
            @if (viewMode === 'brand') {
              <label class="field"><span>Select Brand</span>
                <select [(ngModel)]="viewBrandId" (ngModelChange)="applyView()">
                  @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
                </select>
              </label>
            }
            @if (viewMode === 'process') {
              <label class="field"><span>Select Process</span>
                <select [(ngModel)]="viewProcessId" (ngModelChange)="applyView()">
                  @for (p of processes; track p.id) { <option [ngValue]="p.id">{{ p.name }} ({{ p.brand_name }})</option> }
                </select>
              </label>
            }
            @if (viewMode === 'employee' && auth.isLeadOrAbove) {
              <label class="field"><span>Select Employee</span>
                <select [(ngModel)]="viewEmployeeId" (ngModelChange)="applyView()">
                  @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }}</option> }
                </select>
              </label>
            }
            <label class="field"><span>Filter Date</span><input type="date" [(ngModel)]="filterDate"></label>
            <label class="field"><span>Status</span>
              <select [(ngModel)]="filterStatus">
                <option value="">All</option>
                <option value="WORKING">WORKING</option>
                <option value="WEEKLY_OFF">WEEKLY_OFF</option>
                <option value="LEAVE">LEAVE</option>
                <option value="COMP_OFF">COMP_OFF</option>
                <option value="PUBLIC_HOLIDAY">PUBLIC_HOLIDAY</option>
              </select>
            </label>
            @if (auth.isManager && roster.status === 'draft') {
              <button class="btn btn-sm" style="margin-left:auto" (click)="openAddEntry()">+ Add Shift</button>
            }
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Date</th><th>Employee</th><th>Pod</th><th>Brand</th><th>Process</th><th>Shift</th><th>Status</th><th>Actions</th></tr>
            </thead>
            <tbody>
              @for (entry of displayedEntries.slice(0, 200); track entry.id) {
                <tr>
                  <td style="white-space:nowrap"><strong>{{ entry.date }}</strong></td>
                  <td>{{ entry.employee_name || ('#' + entry.employee_id) }}</td>
                  <td>{{ entry.pod_name || '—' }}</td>
                  <td>{{ entry.brand_name || ('#' + entry.brand_id) }}</td>
                  <td>{{ entry.process_name || ('#' + entry.process_id) }}</td>
                  <td>{{ entry.shift_start }}–{{ entry.shift_end }}</td>
                  <td><span class="badge">{{ entry.status }}</span></td>
                  <td>
                    @if (auth.isManager) {
                      <div class="row-actions">
                        <button class="btn btn-secondary btn-sm" (click)="openEditEntry(entry)">Edit / Backup</button>
                        @if (roster.status === 'draft') {
                          <button class="btn btn-danger btn-sm" (click)="removeEntry(entry)">Remove</button>
                        }
                      </div>
                    } @else { <span class="subtitle">—</span> }
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="8" style="text-align:center;color:var(--muted);padding:32px">No entries match the selected view/filter.</td></tr>
              }
            </tbody>
          </table>
          @if (displayedEntries.length > 200) {
            <div class="pagination"><span>Showing first 200 of {{ displayedEntries.length }} entries. Use view filters or date filter to narrow down.</span></div>
          }
        </div>
      }

      <!-- TAB 2: COVERAGE MATRIX -->
      @if (subTab === 'coverage') {
        <div class="toolbar">
          <select [(ngModel)]="covStatusFilter" (ngModelChange)="loadCoverage()">
            <option value="">All coverage states</option>
            <option value="UNSATISFIED">UNSATISFIED</option>
            <option value="PARTIAL">PARTIAL</option>
            <option value="SATISFIED">SATISFIED</option>
            <option value="NOT_REQUIRED">NOT_REQUIRED</option>
          </select>
          <select [(ngModel)]="covBrandFilter" (ngModelChange)="loadCoverage()">
            <option [ngValue]="null">All brands</option>
            @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
          </select>
        </div>

        <div class="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Brand</th><th>Process</th><th>Required</th><th>Actual</th><th>Coverage State</th><th>Action</th></tr></thead>
            <tbody>
              @for (m of coverageItems.slice(0, 200); track m.date + '-' + m.brand_id + '-' + m.process_id) {
                <tr>
                  <td>{{ m.date }}</td>
                  <td><strong>{{ m.brand_name }}</strong></td>
                  <td>{{ m.process_name }}</td>
                  <td>{{ m.required_staffing }}</td>
                  <td>{{ m.actual_staffing }}</td>
                  <td>
                    <span class="badge"
                      [class.badge-success]="m.coverage_status === 'SATISFIED'"
                      [class.badge-warning]="m.coverage_status === 'PARTIAL'"
                      [class.badge-danger]="m.coverage_status === 'UNSATISFIED'"
                      [class.badge-muted]="m.coverage_status === 'NOT_REQUIRED'">
                      {{ m.coverage_status }}
                    </span>
                  </td>
                  <td>
                    @if (auth.isManager && roster.status === 'draft' && (m.coverage_status === 'UNSATISFIED' || m.coverage_status === 'PARTIAL')) {
                      <button class="btn btn-sm" (click)="openFillGap(m)">Assign Backup</button>
                    }
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="7" style="text-align:center;color:var(--muted);padding:28px">No coverage rows match the filter.</td></tr>
              }
            </tbody>
          </table>
        </div>
      }

      <!-- TAB 3: CONFLICTS -->
      @if (subTab === 'conflicts') {
        <div class="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Severity</th><th>Type</th><th>Brand / Process</th><th>Employee</th><th>Description</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              @for (c of roster.conflicts; track c.id) {
                <tr>
                  <td>{{ c.date }}</td>
                  <td>
                    <span class="badge" [class.badge-danger]="c.severity.toLowerCase() === 'critical'" [class.badge-warning]="c.severity.toLowerCase() === 'warning'">
                      {{ c.severity }}
                    </span>
                  </td>
                  <td>{{ c.conflict_type.replaceAll('_', ' ') }}</td>
                  <td><strong>{{ c.brand_name || '—' }}</strong><small>{{ c.process_name || '' }}</small></td>
                  <td>{{ c.employee_name || 'Unassigned gap' }}</td>
                  <td>
                    {{ c.explanation }}<small style="color:var(--primary)">{{ c.suggested_resolution || '' }}</small>
                    <button class="btn btn-ghost btn-sm" (click)="explainConflict(c)">Explain</button>
                    @if (explanations[c.id]; as explanation) {
                      <div class="explanation-box">
                        <strong>Cause</strong><p>{{ explanation.cause }}</p>
                        <strong>Impact</strong><p>{{ explanation.impact }}</p>
                        <strong>Valid options</strong>
                        <ul>
                          @for (option of explanation.eligible_resolution_options; track $index) {
                            <li>{{ option.employee_name || option.action }} — {{ option.reason }}</li>
                          }
                        </ul>
                        <small>Rule-based explanation · no external AI service used</small>
                      </div>
                    }
                  </td>
                  <td><span class="badge" [class.badge-success]="c.resolution_status === 'resolved'" [class.badge-danger]="c.resolution_status !== 'resolved'">{{ c.resolution_status }}</span></td>
                  <td>
                    @if (auth.isLeadOrAbove && c.resolution_status !== 'resolved') {
                      <button class="btn btn-success btn-sm" (click)="resolveConflict(c)">Resolve</button>
                    }
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="8" style="text-align:center;color:var(--muted);padding:28px">✓ No conflicts on this roster.</td></tr>
              }
            </tbody>
          </table>
        </div>
      }

      <!-- TAB 4: MONTHLY CALENDAR -->
      @if (subTab === 'calendar') {
        <div class="calendar-grid">
          @for (d of calendarDays; track d.date) {
            <article class="cal-cell" [class.cal-holiday]="d.holiday" [class.cal-gap]="d.gaps > 0">
              <div class="cal-head">
                <strong>{{ d.day }}</strong>
                <small>{{ d.weekday }}</small>
              </div>
              @if (d.holiday) { <div class="cal-tag tag-holiday">🎉 {{ d.holiday }}</div> }
              <div class="cal-tag tag-work">{{ d.working }} WORKING</div>
              @if (d.leaves > 0) { <div class="cal-tag tag-leave">{{ d.leaves }} LEAVE</div> }
              @if (d.gaps > 0) { <div class="cal-tag tag-gap">{{ d.gaps }} UNASSIGNED</div> }
            </article>
          }
        </div>
      }

      <!-- TAB 5: VERSIONS & APPROVAL REQUESTS -->
      @if (subTab === 'history') {
        <div class="two-col">
          <div class="card">
            <h2 style="margin-bottom:12px">Version Snapshots</h2>
            @for (v of versions; track v.id) {
              <div class="hist-row">
                <div><strong>Version {{ v.version_number }}</strong><small>{{ v.created_at | date:'medium' }}</small></div>
                <span class="badge badge-muted">{{ countSnapshot(v.snapshot_json) }} shifts</span>
              </div>
            } @empty { <p class="subtitle">No version snapshots yet.</p> }
          </div>

          <div class="card">
            <h2 style="margin-bottom:12px">Change Approval Requests</h2>
            @for (req of approvals; track req.id) {
              <div class="hist-row">
                <div>
                  <strong>#{{ req.id }} · {{ req.change_type }}</strong>
                  <small>{{ req.payload_json }}</small>
                </div>
                <div class="row-actions">
                  <span class="badge" [class.badge-warning]="req.status === 'pending'" [class.badge-success]="req.status === 'approved'" [class.badge-danger]="req.status === 'rejected'">{{ req.status }}</span>
                  @if (auth.isManager && req.status === 'pending') {
                    <button class="btn btn-success btn-sm" (click)="approveReq(req)">Approve</button>
                    <button class="btn btn-danger btn-sm" (click)="rejectReq(req)">Reject</button>
                  }
                </div>
              </div>
            } @empty { <p class="subtitle">No change requests submitted for this roster.</p> }
          </div>
        </div>
        <div class="card" style="margin-top:16px">
          <h2 style="margin-bottom:12px">Roster Approval History</h2>
          @for (item of approvalHistory; track item.id) {
            <div class="hist-row">
              <div><strong>{{ item.stage }} · {{ item.action }}</strong><small>{{ item.created_at | date:'medium' }} · Reviewer #{{ item.reviewer_id }}{{ item.pod_id ? ' · Pod #' + item.pod_id : '' }}</small></div>
              @if (item.comments) { <span>{{ item.comments }}</span> }
            </div>
          } @empty { <p class="subtitle">No workflow approvals recorded yet.</p> }
        </div>
      }
    } @else {
      <div class="empty-state">
        <strong>No roster selected</strong>
        Select a month and year, then click <b>Generate Roster</b> to execute the scheduling algorithm.
      </div>
    }

    <!-- EDIT / BACKUP / ADD ENTRY MODAL -->
    @if (showEntryModal) {
      <div class="modal-backdrop" (click)="showEntryModal = false">
        <div class="modal modal-lg" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h2>{{ editingEntry ? (roster?.status === 'published' ? 'Request Change (Published Roster)' : 'Edit Roster Assignment') : 'Assign Employee / Fill Gap' }}</h2>
            <button class="btn btn-ghost" (click)="showEntryModal = false">✕</button>
          </div>
          <form (ngSubmit)="saveEntry()">
            <div class="form-grid">
              <label class="field"><span>Date</span><input type="date" [(ngModel)]="entryForm.date" name="edate" [disabled]="!!editingEntry" required></label>
              <label class="field"><span>Brand</span>
                <select [(ngModel)]="entryForm.brand_id" name="ebrand" [disabled]="!!editingEntry" (ngModelChange)="refreshBackups()" required>
                  @for (b of brands; track b.id) { <option [ngValue]="b.id">{{ b.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Process</span>
                <select [(ngModel)]="entryForm.process_id" name="eproc" [disabled]="!!editingEntry" (ngModelChange)="refreshBackups()" required>
                  @for (p of entryProcesses; track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }
                </select>
              </label>
              <label class="field"><span>Employee</span>
                <select [(ngModel)]="entryForm.employee_id" name="eemp" required>
                  @for (e of employees; track e.id) { <option [ngValue]="e.id">{{ e.full_name }} ({{ e.employee_code }})</option> }
                </select>
              </label>
              <label class="field"><span>Shift Start</span><input [(ngModel)]="entryForm.shift_start" name="es"></label>
              <label class="field"><span>Shift End</span><input [(ngModel)]="entryForm.shift_end" name="ee"></label>
            </div>

            <div style="margin-top:16px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <h3>Eligible Backup Suggestions (from FastAPI)</h3>
                <button type="button" class="btn btn-secondary btn-sm" (click)="refreshBackups()">↻ Check Backups</button>
              </div>
              @if (backups.length) {
                <div class="table-wrap" style="box-shadow:none;max-height:220px;overflow-y:auto">
                  <table>
                    <thead><tr><th>Employee</th><th>Reason</th><th>Workload</th><th></th></tr></thead>
                    <tbody>
                      @for (b of backups; track b.employee_id) {
                        <tr>
                          <td><strong>{{ b.full_name }}</strong><small>{{ b.employee_code }} · {{ b.designation }}</small></td>
                          <td><span class="badge" [class.badge-success]="b.is_assigned_backup" [class.badge-info]="!b.is_assigned_backup">{{ b.match_reason }}</span></td>
                          <td>{{ b.current_month_days }} / {{ b.max_working_days }} days</td>
                          <td><button type="button" class="btn btn-secondary btn-sm" (click)="entryForm.employee_id = b.employee_id">Select</button></td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else {
                <p class="subtitle">Click "Check Backups" to load eligible available employees.</p>
              }
            </div>

            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" (click)="showEntryModal = false">Cancel</button>
              <button type="submit" class="btn" [disabled]="savingEntry">
                {{ savingEntry ? 'Saving...' : (editingEntry && roster?.status === 'published' ? 'Submit Change Request' : 'Save & Revalidate') }}
              </button>
            </div>
          </form>
        </div>
      </div>
    }
  </div>`,
  styles: [`
    .calendar-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 8px; }
    .cal-cell { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 8px; min-height: 92px; display: flex; flex-direction: column; gap: 4px; }
    .cal-holiday { border-color: #93c5fd; background: #eff6ff; }
    .cal-gap { border-color: #fca5a5; background: #fef2f2; }
    .cal-head { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 2px; }
    .cal-head small { color: var(--muted); }
    .cal-tag { font-size: 10.5px; font-weight: 700; padding: 2px 6px; border-radius: 5px; }
    .tag-work { background: #dbeafe; color: #1d4ed8; }
    .tag-leave { background: #fef3c7; color: #92400e; }
    .tag-gap { background: #fee2e2; color: #991b1b; }
    .tag-holiday { background: #e0e7ff; color: #3730a3; }
    .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .hist-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 0; border-bottom: 1px solid #f1f5f9; }
    .hist-row:last-child { border-bottom: 0; }
    .hist-row small { display: block; color: var(--muted); font-size: 11px; word-break: break-word; }
    .plan-comparison { margin: 14px 0; }
    .explanation-box { margin-top: 8px; padding: 10px; border-radius: 9px; background: var(--surface-alt); font-size: 12px; }
    .explanation-box p { margin: 3px 0 8px; }
    .explanation-box ul { margin: 4px 0 8px; padding-left: 18px; }
    @media (max-width: 900px) { .calendar-grid { grid-template-columns: repeat(2, 1fr); } .two-col { grid-template-columns: 1fr; } }
  `],
})
export class RostersComponent implements OnInit {
  private api = inject(ApiService);
  readonly auth = inject(AuthService);
  private toast = inject(ToastService);
  private route = inject(ActivatedRoute);

  readonly months = MONTHS;
  year = 2026;
  month = 12;
  genPodId: number | null = null;
  genBrandId: number | null = null;

  loading = false;
  generating = false;
  validating = false;
  publishing = false;

  savedRosters: RosterSummary[] = [];
  roster?: RosterDetail;
  viewEntries: RosterEntry[] = [];

  pods: Pod[] = [];
  brands: Brand[] = [];
  processes: ProcessItem[] = [];
  employees: Employee[] = [];
  holidays: Holiday[] = [];
  leaves: LeaveRequest[] = [];

  viewMode: ViewMode = 'company';
  viewPodId: number | null = null;
  viewBrandId: number | null = null;
  viewProcessId: number | null = null;
  viewEmployeeId: number | null = null;
  filterDate = '';
  filterStatus = '';
  subTab: SubTab = 'entries';

  coverageItems: CoverageItem[] = [];
  covStatusFilter = '';
  covBrandFilter: number | null = null;

  versions: RosterVersion[] = [];
  approvals: ApprovalRequestItem[] = [];
  approvalHistory: RosterApprovalHistory[] = [];
  alternatives: RosterAlternative[] = [];
  explanations: Record<number, ConflictExplanation> = {};
  generatingAlternatives = false;

  calendarDays: Array<{ day: number; date: string; weekday: string; working: number; leaves: number; gaps: number; holiday: string | null }> = [];

  showEntryModal = false;
  editingEntry?: RosterEntry;
  savingEntry = false;
  entryForm: Partial<RosterEntry> = {};
  backups: BackupCandidate[] = [];

  get unresolvedCount(): number {
    return this.roster?.conflicts.filter(c => c.resolution_status === 'unresolved').length ?? 0;
  }

  get criticalCount(): number {
    return this.roster?.conflicts.filter(c => c.resolution_status === 'unresolved' && c.severity.toLowerCase() === 'critical').length ?? 0;
  }

  get displayedEntries(): RosterEntry[] {
    let rows = this.viewEntries;
    if (this.filterDate) rows = rows.filter(r => r.date === this.filterDate);
    if (this.filterStatus) rows = rows.filter(r => r.status.toUpperCase() === this.filterStatus.toUpperCase());
    return rows;
  }

  get entryProcesses(): ProcessItem[] {
    return this.entryForm.brand_id ? this.processes.filter(p => p.brand_id === this.entryForm.brand_id) : this.processes;
  }

  ngOnInit(): void {
    if (!this.auth.isLeadOrAbove) {
      this.viewMode = 'employee';
      this.viewEmployeeId = this.auth.employeeId;
    }

    this.api.pods().subscribe({ next: p => { this.pods = p; this.viewPodId = this.viewPodId ?? p[0]?.id ?? null; } });
    this.api.brands().subscribe({ next: b => { this.brands = b; this.viewBrandId = this.viewBrandId ?? b[0]?.id ?? null; } });
    this.api.processes().subscribe({ next: p => { this.processes = p; this.viewProcessId = this.viewProcessId ?? p[0]?.id ?? null; } });
    this.api.holidays().subscribe({ next: h => this.holidays = h });
    this.api.leaves({ status: 'approved' }).subscribe({ next: l => this.leaves = l });
    if (this.auth.isLeadOrAbove) {
      this.api.employees({ page_size: 200 }).subscribe({
        next: res => {
          this.employees = res.items;
          if (!this.viewEmployeeId) this.viewEmployeeId = res.items[0]?.id ?? null;
        },
      });
    }

    this.route.queryParams.subscribe(qp => {
      if (qp['view'] === 'pod' && qp['podId']) {
        this.viewMode = 'pod';
        this.viewPodId = Number(qp['podId']);
      }
      const rosterIdParam = qp['rosterId'] ? Number(qp['rosterId']) : null;
      this.loadSavedRosters(rosterIdParam);
    });
  }

  loadSavedRosters(preferredId: number | null = null): void {
    this.loading = true;
    this.api.listRosters().subscribe({
      next: list => {
        this.savedRosters = list;
        const target = preferredId ? list.find(r => r.id === preferredId) : list[0];
        if (target) {
          this.selectRoster(target.id);
        } else {
          this.loading = false;
        }
      },
      error: () => { this.loading = false; },
    });
  }

  selectRoster(id: number): void {
    this.loading = true;
    this.api.getRoster(id).subscribe({
      next: detail => {
        this.roster = detail;
        this.year = detail.year;
        this.month = detail.month;
        this.viewEntries = detail.entries;
        this.loading = false;
        this.applyView();
        if (this.subTab === 'coverage') this.loadCoverage();
        if (this.subTab === 'calendar') this.buildCalendar();
        if (this.subTab === 'history') this.loadHistory();
      },
      error: () => { this.loading = false; },
    });
  }

  generate(): void {
    this.generating = true;
    this.api.generateRoster(this.year, this.month, this.genPodId, this.genBrandId).subscribe({
      next: detail => {
        this.roster = detail;
        this.viewEntries = detail.entries;
        this.generating = false;
        this.toast.success(`Roster generated: ${detail.entries.length} shifts, ${detail.coverage_percentage}% coverage.`);
        this.api.listRosters().subscribe({ next: r => this.savedRosters = r });
        this.applyView();
      },
      error: () => { this.generating = false; },
    });
  }

  validate(): void {
    if (!this.roster) return;
    this.validating = true;
    this.api.validateRoster(this.roster.id).subscribe({
      next: res => {
        this.validating = false;
        this.toast.show(`Validated: ${res.conflict_count} conflict(s), ${res.coverage_percentage}% coverage.`, res.conflict_count ? 'warning' : 'success');
        this.selectRoster(this.roster!.id);
      },
      error: () => { this.validating = false; },
    });
  }

  publish(): void {
    if (!this.roster) return;
    if (!confirm(`Publish roster ${this.roster.year}-${this.roster.month}? Published rosters are protected from direct edits.`)) return;
    this.publishing = true;
    this.api.publishRoster(this.roster.id).subscribe({
      next: () => {
        this.publishing = false;
        this.toast.success('Roster published successfully.');
        this.selectRoster(this.roster!.id);
      },
      error: () => { this.publishing = false; },
    });
  }

  applyView(): void {
    if (!this.roster) return;
    if (this.viewMode === 'company') {
      this.viewEntries = this.roster.entries;
      return;
    }
    if (this.viewMode === 'pod' && this.viewPodId) {
      this.api.podRosterView(this.viewPodId, this.roster.year, this.roster.month).subscribe({
        next: res => this.viewEntries = res.entries,
      });
    } else if (this.viewMode === 'brand' && this.viewBrandId) {
      this.api.brandRosterView(this.viewBrandId, this.roster.year, this.roster.month).subscribe({
        next: res => this.viewEntries = res.entries,
      });
    } else if (this.viewMode === 'process' && this.viewProcessId) {
      this.api.processRosterView(this.viewProcessId, this.roster.year, this.roster.month).subscribe({
        next: res => this.viewEntries = res.entries,
      });
    } else if (this.viewMode === 'employee' && this.viewEmployeeId) {
      this.api.employeeRosterView(this.viewEmployeeId, this.roster.year, this.roster.month).subscribe({
        next: entries => this.viewEntries = entries,
      });
    }
  }

  openCoverage(): void {
    this.subTab = 'coverage';
    this.loadCoverage();
  }

  loadCoverage(): void {
    if (!this.roster) return;
    this.api.rosterCoverage(this.roster.id, {
      brand_id: this.covBrandFilter,
      status: this.covStatusFilter,
    }).subscribe({ next: res => this.coverageItems = res.items });
  }

  openCalendar(): void {
    this.subTab = 'calendar';
    this.buildCalendar();
  }

  buildCalendar(): void {
    if (!this.roster) return;
    const daysInMonth = new Date(this.roster.year, this.roster.month, 0).getDate();
    const wdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const rows = [];
    for (let d = 1; d <= daysInMonth; d++) {
      const mm = this.roster.month < 10 ? `0${this.roster.month}` : `${this.roster.month}`;
      const dd = d < 10 ? `0${d}` : `${d}`;
      const iso = `${this.roster.year}-${mm}-${dd}`;
      const dt = new Date(this.roster.year, this.roster.month - 1, d);
      const working = this.roster.entries.filter(e => e.date === iso).length;
      const gaps = this.roster.conflicts.filter(c => c.date === iso && c.conflict_type === 'insufficient_staffing').length;
      const leaveCnt = this.leaves.filter(l => l.start_date <= iso && l.end_date >= iso).length;
      const hol = this.holidays.find(h => h.date === iso || (h.recurring && h.date.slice(5) === iso.slice(5)));
      rows.push({ day: d, date: iso, weekday: wdays[dt.getDay()], working, leaves: leaveCnt, gaps, holiday: hol ? hol.name : null });
    }
    this.calendarDays = rows;
  }

  openHistory(): void {
    this.subTab = 'history';
    this.loadHistory();
  }

  loadHistory(): void {
    if (!this.roster) return;
    this.api.rosterVersions(this.roster.id).subscribe({ next: v => this.versions = v });
    this.api.approvalRequests(this.roster.id).subscribe({ next: a => this.approvals = a });
    this.api.rosterApprovalHistory(this.roster.id).subscribe({ next: items => this.approvalHistory = items });
  }

  countSnapshot(json: string): number {
    try { return JSON.parse(json).length; } catch { return 0; }
  }

  resolveConflict(c: RosterConflict): void {
    this.api.resolveConflict(c.id).subscribe({
      next: () => {
        this.toast.success('Conflict marked resolved.');
        if (this.roster) this.selectRoster(this.roster.id);
      },
    });
  }

  openAddEntry(): void {
    if (!this.roster) return;
    const mm = this.roster.month < 10 ? `0${this.roster.month}` : `${this.roster.month}`;
    const firstBrand = this.brands[0]?.id;
    const firstProc = this.processes.find(p => p.brand_id === firstBrand)?.id;
    this.editingEntry = undefined;
    this.entryForm = {
      date: `${this.roster.year}-${mm}-01`,
      brand_id: firstBrand,
      process_id: firstProc,
      employee_id: this.employees[0]?.id,
      shift_start: '09:00',
      shift_end: '17:00',
      status: 'WORKING',
    };
    this.backups = [];
    this.showEntryModal = true;
    this.refreshBackups();
  }

  openFillGap(m: CoverageItem): void {
    this.editingEntry = undefined;
    this.entryForm = {
      date: m.date,
      brand_id: m.brand_id,
      process_id: m.process_id,
      employee_id: this.employees[0]?.id,
      shift_start: '09:00',
      shift_end: '17:00',
      status: 'WORKING',
    };
    this.backups = [];
    this.showEntryModal = true;
    this.refreshBackups();
  }

  openEditEntry(entry: RosterEntry): void {
    this.editingEntry = entry;
    this.entryForm = { ...entry };
    this.backups = [];
    this.showEntryModal = true;
    this.refreshBackups();
  }

  refreshBackups(): void {
    if (!this.roster || !this.entryForm.date || !this.entryForm.brand_id || !this.entryForm.process_id) return;
    this.api.eligibleBackups(
      this.roster.id,
      this.entryForm.date,
      this.entryForm.brand_id,
      this.entryForm.process_id,
      this.editingEntry?.employee_id,
    ).subscribe({ next: list => this.backups = list });
  }

  saveEntry(): void {
    if (!this.roster) return;
    this.savingEntry = true;
    if (this.editingEntry && this.roster.status === 'published') {
      this.api.createApprovalRequest(this.roster.id, 'entry_replace', {
        entry_id: this.editingEntry.id,
        employee_id: this.entryForm.employee_id,
        date: this.entryForm.date,
      }).subscribe({
        next: () => {
          this.toast.success('Change request submitted for manager approval.');
          this.savingEntry = false;
          this.showEntryModal = false;
          this.loadHistory();
        },
        error: () => { this.savingEntry = false; },
      });
      return;
    }

    const req = this.editingEntry
      ? this.api.editRosterEntry(this.editingEntry.id, {
          employee_id: this.entryForm.employee_id,
          shift_start: this.entryForm.shift_start,
          shift_end: this.entryForm.shift_end,
        })
      : this.api.addRosterEntry(this.roster.id, this.entryForm);

    req.subscribe({
      next: () => {
        this.toast.success('Roster updated and revalidated.');
        this.savingEntry = false;
        this.showEntryModal = false;
        this.selectRoster(this.roster!.id);
      },
      error: () => { this.savingEntry = false; },
    });
  }

  removeEntry(entry: RosterEntry): void {
    if (!confirm(`Remove ${entry.employee_name || entry.employee_id} from ${entry.date}?`)) return;
    this.api.deleteRosterEntry(entry.id).subscribe({
      next: () => {
        this.toast.success('Shift removed and roster revalidated.');
        if (this.roster) this.selectRoster(this.roster.id);
      },
    });
  }

  approveReq(req: ApprovalRequestItem): void {
    this.api.approveChangeRequest(req.id).subscribe({
      next: () => {
        this.toast.success('Change request approved and roster revalidated.');
        if (this.roster) this.selectRoster(this.roster.id);
      },
    });
  }

  rejectReq(req: ApprovalRequestItem): void {
    this.api.rejectChangeRequest(req.id).subscribe({
      next: () => {
        this.toast.warning('Change request rejected.');
        this.loadHistory();
      },
    });
  }

  submitForApproval(): void {
    if (!this.roster) return;
    this.api.submitRosterForApproval(this.roster.id).subscribe({
      next: () => {
        this.toast.success('Roster submitted for pod review.');
        this.selectRoster(this.roster!.id);
      },
    });
  }

  reviewAsPodLead(action: 'approve' | 'reject' | 'request_changes'): void {
    if (!this.roster) return;
    const comments = action === 'approve' ? undefined : window.prompt('Add a review comment');
    if (action !== 'approve' && !comments?.trim()) return;
    this.api.reviewRosterAsPodLead(this.roster.id, action, comments || undefined).subscribe({
      next: () => {
        this.toast.success(action === 'approve' ? 'Pod approval recorded.' : 'Review feedback submitted.');
        this.selectRoster(this.roster!.id);
      },
    });
  }

  reviewAsManager(action: 'approve' | 'reject' | 'request_changes'): void {
    if (!this.roster) return;
    const comments = action === 'approve' ? undefined : window.prompt('Add a review comment');
    if (action !== 'approve' && !comments?.trim()) return;
    this.api.reviewRosterAsManager(this.roster.id, action, comments || undefined).subscribe({
      next: () => {
        this.toast.success(action === 'approve' ? 'Manager approval recorded.' : 'Review feedback submitted.');
        this.selectRoster(this.roster!.id);
      },
    });
  }

  generateAlternatives(): void {
    if (!this.roster) return;
    this.generatingAlternatives = true;
    this.api.generateRosterAlternatives({
      year: this.roster.year,
      month: this.roster.month,
      pod_id: this.roster.pod_id,
      brand_id: this.roster.brand_id,
    }).subscribe({
      next: result => {
        this.alternatives = result.alternatives;
        this.generatingAlternatives = false;
        this.toast.success('Three roster strategies generated and compared.');
      },
      error: () => this.generatingAlternatives = false,
    });
  }

  parseMetrics(json: string): {
    coverage_percentage: number;
    unfilled_slots: number;
    hard_constraint_violations: number;
    employee_preference_satisfaction: number;
    weekly_off_fairness_score: number;
  } {
    try {
      return JSON.parse(json);
    } catch {
      return {
        coverage_percentage: 0,
        unfilled_slots: 0,
        hard_constraint_violations: 0,
        employee_preference_satisfaction: 0,
        weekly_off_fairness_score: 0,
      };
    }
  }

  selectAlternative(plan: RosterAlternative): void {
    this.api.selectRosterAlternative(plan.id).subscribe({
      next: result => {
        if (result.status === 'pending_approval') {
          this.toast.success('Plan submitted as a published-roster change request.');
          this.loadHistory();
        } else {
          this.toast.success('Plan selected. Validate and submit it for approval before publishing.');
          if (result.roster) {
            this.roster = result.roster;
            this.viewEntries = result.roster.entries;
          } else if (this.roster) {
            this.selectRoster(this.roster.id);
          }
          this.alternatives = this.alternatives.map(item =>
            item.id === plan.id ? { ...item, status: 'selected' } : item,
          );
        }
      },
    });
  }

  explainConflict(conflict: RosterConflict): void {
    this.api.explainConflict(conflict.id).subscribe({
      next: explanation => this.explanations = {
        ...this.explanations,
        [conflict.id]: explanation,
      },
    });
  }

  downloadRoster(format: 'csv' | 'excel'): void {
    if (!this.roster) return;
    const request = format === 'csv'
      ? this.api.exportRosterCsv(this.roster.id)
      : this.api.exportRosterExcel(this.roster.id);
    request.subscribe({
      next: blob => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `roster-${this.roster!.year}-${String(this.roster!.month).padStart(2, '0')}.${format === 'csv' ? 'csv' : 'xlsx'}`;
        link.click();
        URL.revokeObjectURL(url);
      },
    });
  }
}
