import { Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { ToastService } from '../../core/services/toast.service';
import { environment } from '../../../environments/environment';

@Component({
  standalone: true,
  imports: [ReactiveFormsModule],
  template: `
  <main class="login-page">
    <section class="login-card">
      <div class="brand-mark">DS</div>
      <h1>DataStraw</h1>
      <p>Smart Roster Management System</p>
      <form [formGroup]="form" (ngSubmit)="submit()">
        <label class="field">
          <span>Email address</span>
          <input type="email" formControlName="email" placeholder="admin@datastraw.com" autocomplete="email">
        </label>
        <label class="field">
          <span>Password</span>
          <input type="password" formControlName="password" placeholder="Enter password" autocomplete="current-password">
        </label>
        @if (error) {
          <div class="alert alert-danger">{{ error }}</div>
        }
        <button class="btn submit-btn" type="submit" [disabled]="form.invalid || loading">
          {{ loading ? 'Signing in...' : 'Sign in' }}
        </button>
      </form>

      @if (!environment.production) {
        <div class="demo-box">
          <small>Demo accounts (click to fill):</small>
          <div class="demo-grid">
            <button type="button" (click)="fill('admin@datastraw.com','admin')">Admin</button>
            <button type="button" (click)="fill('manager@datastraw.com','manager')">Manager</button>
            <button type="button" (click)="fill('podlead@datastraw.com','lead')">Pod Lead</button>
            <button type="button" (click)="fill('employee@datastraw.com','employee')">Employee</button>
          </div>
        </div>
      }
    </section>
  </main>`,
  styles: [`
    .login-page { min-height: 100vh; display: grid; place-items: center; background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); padding: 20px; }
    .login-card { width: min(410px, 100%); background: #fff; border-radius: 18px; padding: 36px 34px; box-shadow: 0 25px 60px rgba(0,0,0,.3); text-align: center; }
    .brand-mark { width: 54px; height: 54px; margin: auto; border-radius: 14px; background: #2563eb; color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 20px; }
    h1 { margin: 14px 0 4px; font-size: 24px; }
    .login-card p { color: #64748b; margin: 0 0 24px; font-size: 13.5px; }
    form { display: grid; text-align: left; gap: 14px; }
    .submit-btn { width: 100%; height: 44px; font-size: 14px; margin-top: 4px; }
    .demo-box { margin-top: 22px; padding-top: 16px; border-top: 1px solid #e2e8f0; text-align: left; }
    .demo-box small { display: block; color: #64748b; margin-bottom: 8px; font-weight: 600; font-size: 11.5px; }
    .demo-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
    .demo-grid button { border: 1px solid #cbd5e1; background: #f8fafc; color: #334155; border-radius: 7px; padding: 6px 10px; font-size: 12px; font-weight: 600; cursor: pointer; }
    .demo-grid button:hover { background: #eff6ff; border-color: #93c5fd; color: #1d4ed8; }
  `],
})
export class LoginComponent {
  protected readonly environment = environment;
  private fb = inject(FormBuilder);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);

  form = this.fb.nonNullable.group({
    email: [environment.production ? '' : 'admin@datastraw.com', [Validators.required, Validators.email]],
    password: [environment.production ? '' : 'admin', Validators.required],
  });
  loading = false;
  error = '';

  fill(email: string, password: string): void {
    this.form.setValue({ email, password });
    this.error = '';
  }

  submit(): void {
    if (this.form.invalid) return;
    this.loading = true;
    this.error = '';
    const { email, password } = this.form.getRawValue();
    this.auth.login(email, password).subscribe({
      next: res => {
        this.toast.success(`Welcome back, ${res.full_name}!`);
        this.router.navigate(['/dashboard']);
      },
      error: err => {
        this.error = err?.error?.detail || 'Invalid email or password.';
        this.loading = false;
      },
    });
  }
}
