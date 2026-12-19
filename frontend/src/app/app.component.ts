import { Component, DestroyRef, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/services/auth.service';
import { ToastService } from './core/services/toast.service';
import { ApiService } from './core/services/api.service';
import { NotificationItem } from './core/models';
import { EMPTY, switchMap, timer } from 'rxjs';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit {
  readonly auth = inject(AuthService);
  readonly toast = inject(ToastService);
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private router = inject(Router);
  sidebarOpen = false;
  notificationPanelOpen = false;
  unreadNotifications = 0;
  recentNotifications: NotificationItem[] = [];

  ngOnInit(): void {
    if (this.auth.isAuthenticated) {
      this.auth.refreshUser().subscribe({ error: () => {} });
    }
    this.auth.session$.pipe(
      switchMap(session => session
        ? timer(0, 30000).pipe(switchMap(() => this.api.unreadNotificationCount()))
        : EMPTY),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: result => this.unreadNotifications = result.unread_count,
      error: () => this.toast.error('Unable to refresh notification count.'),
    });
  }

  get isLogin(): boolean {
    return this.router.url.startsWith('/login');
  }

  get roleLabel(): string {
    const role = this.auth.role;
    if (role === 'admin') return 'Admin';
    if (role === 'operations_manager') return 'Manager';
    if (role === 'pod_lead') return 'Pod Lead';
    return 'Employee';
  }

  get initials(): string {
    const name = this.auth.fullName.trim();
    return name ? name.split(/\s+/).map(p => p[0]).slice(0, 2).join('').toUpperCase() : 'U';
  }

  closeNav(): void {
    this.sidebarOpen = false;
  }

  toggleNotifications(): void {
    this.notificationPanelOpen = !this.notificationPanelOpen;
    if (this.notificationPanelOpen) {
      this.api.notifications(false, 5).subscribe({
        next: items => this.recentNotifications = items,
        error: () => this.toast.error('Unable to load notifications.'),
      });
    }
  }

  markNotificationRead(item: NotificationItem): void {
    if (!item.is_read) {
      this.api.markNotificationRead(item.id).subscribe({
        next: updated => {
          this.recentNotifications = this.recentNotifications.map(row => row.id === updated.id ? updated : row);
          this.unreadNotifications = Math.max(0, this.unreadNotifications - 1);
        },
      });
    }
  }

  markAllNotificationsRead(): void {
    this.api.markAllNotificationsRead().subscribe({
      next: () => {
        this.recentNotifications = this.recentNotifications.map(item => ({ ...item, is_read: true }));
        this.unreadNotifications = 0;
      },
    });
  }

  logout(): void {
    this.sidebarOpen = false;
    this.auth.logout(true);
  }
}
