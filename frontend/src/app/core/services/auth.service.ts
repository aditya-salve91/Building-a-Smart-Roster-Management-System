import { Injectable, inject } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { BehaviorSubject, Observable, catchError, map, of, tap, throwError } from 'rxjs';
import { AuthToken, UserProfile, UserRole } from '../models';
import { ApiService } from './api.service';

const TOKEN_KEY = 'datastraw_token';
const REFRESH_TOKEN_KEY = 'datastraw_refresh_token';
const ROLE_KEY = 'datastraw_role';
const NAME_KEY = 'datastraw_name';
const EMAIL_KEY = 'datastraw_email';
const EMP_ID_KEY = 'datastraw_employee_id';

export interface SessionInfo {
  token: string;
  role: UserRole;
  fullName: string;
  email: string | null;
  employeeId: number | null;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private api = inject(ApiService);
  private router = inject(Router);
  private readonly sessionSubject = new BehaviorSubject<SessionInfo | null>(this.readStoredSession());
  readonly session$ = this.sessionSubject.asObservable();
  private refreshTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.scheduleRefresh();
  }

  get token(): string | null {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) return null;
    if (this.isTokenExpired(token)) {
      return null;
    }
    return token;
  }

  get session(): SessionInfo | null {
    return this.sessionSubject.value;
  }

  get role(): UserRole | null {
    return this.session?.role ?? (localStorage.getItem(ROLE_KEY) as UserRole | null);
  }

  get fullName(): string {
    return this.session?.fullName || localStorage.getItem(NAME_KEY) || 'User';
  }

  get employeeId(): number | null {
    if (this.session?.employeeId != null) return this.session.employeeId;
    const raw = localStorage.getItem(EMP_ID_KEY);
    return raw ? Number(raw) : null;
  }

  get isAuthenticated(): boolean {
    return !!this.token;
  }

  ensureSession(): Observable<boolean> {
    const token = localStorage.getItem(TOKEN_KEY);
    if (token && !this.isTokenExpired(token, 60)) {
      this.scheduleRefresh();
      return of(true);
    }

    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!refreshToken) {
      this.clearSession();
      return of(false);
    }

    return this.api.refreshToken(refreshToken).pipe(
      tap(res => this.persistSession(res, localStorage.getItem(EMAIL_KEY) || '')),
      map(() => true),
      catchError(error => {
        if (error instanceof HttpErrorResponse && [400, 401].includes(error.status)) {
          this.clearSession();
          return of(false);
        }
        return throwError(() => error);
      }),
    );
  }

  get isManager(): boolean {
    return this.hasRole('admin', 'operations_manager');
  }

  get isLeadOrAbove(): boolean {
    return this.hasRole('admin', 'operations_manager', 'pod_lead');
  }

  hasRole(...roles: UserRole[]): boolean {
    const current = this.role;
    return !!current && roles.includes(current);
  }

  login(email: string, password: string): Observable<AuthToken> {
    return this.api.login(email, password).pipe(
      tap(res => this.persistSession(res, email)),
    );
  }

  refreshUser(): Observable<UserProfile> {
    return this.api.me().pipe(
      tap(user => {
        const token = localStorage.getItem(TOKEN_KEY);
        if (!token) return;
        const fullName = user.full_name || this.fullName;
        localStorage.setItem(ROLE_KEY, user.role);
        localStorage.setItem(NAME_KEY, fullName);
        localStorage.setItem(EMAIL_KEY, user.email);
        if (user.employee_id != null) {
          localStorage.setItem(EMP_ID_KEY, String(user.employee_id));
        }
        this.sessionSubject.next({
          token,
          role: user.role,
          fullName,
          email: user.email,
          employeeId: user.employee_id ?? null,
        });
      }),
    );
  }

  logout(redirect = true): void {
    this.clearSession();
    if (redirect) {
      this.router.navigate(['/login']);
    }
  }

  private clearSession(): void {
    if (this.refreshTimer) {
      clearTimeout(this.refreshTimer);
      this.refreshTimer = null;
    }
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(ROLE_KEY);
    localStorage.removeItem(NAME_KEY);
    localStorage.removeItem(EMAIL_KEY);
    localStorage.removeItem(EMP_ID_KEY);
    this.sessionSubject.next(null);
  }

  private persistSession(res: AuthToken, fallbackEmail: string): void {
    localStorage.setItem(TOKEN_KEY, res.access_token);
    if (res.refresh_token) {
      localStorage.setItem(REFRESH_TOKEN_KEY, res.refresh_token);
    } else {
      localStorage.removeItem(REFRESH_TOKEN_KEY);
    }
    localStorage.setItem(ROLE_KEY, res.role);
    localStorage.setItem(NAME_KEY, res.full_name);
    localStorage.setItem(EMAIL_KEY, res.email || fallbackEmail);
    if (res.employee_id != null) {
      localStorage.setItem(EMP_ID_KEY, String(res.employee_id));
    } else {
      localStorage.removeItem(EMP_ID_KEY);
    }
    this.sessionSubject.next({
      token: res.access_token,
      role: res.role,
      fullName: res.full_name,
      email: res.email || fallbackEmail,
      employeeId: res.employee_id ?? null,
    });
    this.scheduleRefresh();
  }

  private readStoredSession(): SessionInfo | null {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token || this.isTokenExpired(token)) {
      return null;
    }
    const role = (localStorage.getItem(ROLE_KEY) as UserRole) || 'employee';
    const fullName = localStorage.getItem(NAME_KEY) || 'User';
    const email = localStorage.getItem(EMAIL_KEY);
    const empRaw = localStorage.getItem(EMP_ID_KEY);
    return {
      token,
      role,
      fullName,
      email,
      employeeId: empRaw ? Number(empRaw) : null,
    };
  }

  private scheduleRefresh(): void {
    if (this.refreshTimer) {
      clearTimeout(this.refreshTimer);
      this.refreshTimer = null;
    }
    if (!localStorage.getItem(REFRESH_TOKEN_KEY)) return;

    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) return;
    const expiresAt = this.tokenExpiry(token);
    if (!expiresAt) return;

    const delay = Math.max(0, expiresAt * 1000 - Date.now() - 60_000);
    this.refreshTimer = setTimeout(() => this.refreshInBackground(), delay);
  }

  private refreshInBackground(): void {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!refreshToken) return;

    this.api.refreshToken(refreshToken).subscribe({
      next: res => this.persistSession(res, localStorage.getItem(EMAIL_KEY) || ''),
      error: (error: HttpErrorResponse) => {
        if ([400, 401].includes(error.status)) {
          this.logout();
          return;
        }
        this.refreshTimer = setTimeout(() => this.refreshInBackground(), 30_000);
      },
    });
  }

  private tokenExpiry(token: string): number | null {
    try {
      const parts = token.split('.');
      if (parts.length !== 3) return null;
      const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
      return typeof payload.exp === 'number' ? payload.exp : null;
    } catch {
      return null;
    }
  }

  private isTokenExpired(token: string, marginSeconds = 0): boolean {
    const expiresAt = this.tokenExpiry(token);
    return expiresAt === null || Date.now() >= (expiresAt - marginSeconds) * 1000;
  }
}
