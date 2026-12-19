import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/services/auth.service';
import { ToastService } from './core/services/toast.service';
import { environment } from '../environments/environment';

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
  private router = inject(Router);
  readonly docsUrl = environment.apiDocsUrl;
  sidebarOpen = false;

  ngOnInit(): void {
    if (this.auth.isAuthenticated) {
      this.auth.refreshUser().subscribe({ error: () => {} });
    }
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

  logout(): void {
    this.sidebarOpen = false;
    this.auth.logout(true);
  }
}
