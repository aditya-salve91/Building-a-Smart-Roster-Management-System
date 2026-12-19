import { CommonModule } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { ApiService } from '../../core/services/api.service';
import { ToastService } from '../../core/services/toast.service';
import { NotificationItem } from '../../core/models';

@Component({
  selector: 'app-notifications',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="page">
      <header class="page-header">
        <div>
          <p class="eyebrow">Updates</p>
          <h1>Notifications</h1>
          <p class="subtitle">In-app history for roster publications and approved roster changes.</p>
        </div>
        <button class="btn btn-secondary" (click)="markAllRead()" [disabled]="!unreadCount">Mark all read</button>
      </header>

      @if (loading) {
        <div class="loading-bar"><span class="spinner"></span> Loading notifications...</div>
      } @else {
        <section class="card notification-list">
          @for (item of items; track item.id) {
            <article class="notification-row" [class.unread]="!item.is_read">
              <span class="notification-dot" [class.hidden]="item.is_read"></span>
              <div class="notification-content">
                <strong>{{ item.message }}</strong>
                <small>{{ item.event_type.replaceAll('_', ' ') }} · {{ item.created_at | date:'medium' }}</small>
                @if (details(item)) { <code>{{ details(item) }}</code> }
              </div>
              @if (!item.is_read) { <button class="btn btn-ghost btn-sm" (click)="markRead(item)">Mark read</button> }
            </article>
          } @empty {
            <div class="empty-state">No notifications yet.</div>
          }
        </section>
      }
    </div>
  `,
  styles: [`
    .notification-list { padding: 0 18px; }
    .notification-row { display: flex; align-items: flex-start; gap: 12px; padding: 16px 0; border-bottom: 1px solid var(--border); }
    .notification-row:last-child { border-bottom: 0; }
    .notification-row.unread { background: linear-gradient(90deg, var(--primary-soft), transparent 70%); }
    .notification-dot { width: 8px; height: 8px; margin-top: 6px; border-radius: 50%; background: var(--primary); flex: 0 0 auto; }
    .notification-dot.hidden { visibility: hidden; }
    .notification-content { flex: 1; min-width: 0; }
    .notification-content strong, .notification-content small, .notification-content code { display: block; }
    .notification-content small { margin-top: 4px; color: var(--muted); }
    .notification-content code { margin-top: 8px; color: var(--muted); white-space: pre-wrap; overflow-wrap: anywhere; }
  `],
})
export class NotificationsComponent implements OnInit {
  private readonly api = inject(ApiService);
  private readonly toast = inject(ToastService);
  items: NotificationItem[] = [];
  unreadCount = 0;
  loading = false;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.notifications(false, 200).subscribe({
      next: items => {
        this.items = items;
        this.unreadCount = items.filter(item => !item.is_read).length;
        this.loading = false;
      },
      error: () => {
        this.loading = false;
        this.toast.error('Unable to load notifications.');
      },
    });
  }

  markRead(item: NotificationItem): void {
    this.api.markNotificationRead(item.id).subscribe({
      next: () => this.load(),
    });
  }

  markAllRead(): void {
    this.api.markAllNotificationsRead().subscribe({
      next: () => this.load(),
    });
  }

  details(item: NotificationItem): string {
    try {
      const metadata = JSON.parse(item.metadata_json) as Record<string, unknown>;
      return JSON.stringify(metadata, null, 2);
    } catch {
      return '';
    }
  }
}
