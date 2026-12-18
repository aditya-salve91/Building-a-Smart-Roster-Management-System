import { Component, inject } from '@angular/core';
import { ReactiveFormsModule, FormBuilder, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { ApiService } from '../../core/api.service';

@Component({
  standalone: true,
  imports: [ReactiveFormsModule],
  template: `
  <main class="login-page">
    <section class="login-card">
      <div class="brand-mark">DS</div>
      <h1>DataStraw</h1>
      <p>Smart Roster Management</p>
      <form [formGroup]="form" (ngSubmit)="submit()">
        <label>Email</label>
        <input type="email" formControlName="email" placeholder="admin@datastraw.com">
        <label>Password</label>
        <input type="password" formControlName="password" placeholder="Enter password">
        @if (error) { <div class="form-error">{{ error }}</div> }
        <button type="submit" [disabled]="form.invalid || loading">{{ loading ? 'Signing in...' : 'Sign in' }}</button>
      </form>
      <small>Demo: admin&#64;datastraw.com / admin</small>
    </section>
  </main>`,
  styles: [`
    .login-page { min-height:100vh; display:grid; place-items:center; background:linear-gradient(135deg,#eef4ff,#f8fafc); }
    .login-card { width:min(390px,calc(100% - 40px)); background:white; border:1px solid #e2e8f0; border-radius:18px; padding:38px; box-shadow:0 20px 50px rgba(15,23,42,.10); text-align:center; }
    .brand-mark { width:52px;height:52px;margin:auto;border-radius:14px;background:#2563eb;color:white;display:grid;place-items:center;font-weight:800;font-size:20px; }
    h1{margin:14px 0 2px}.login-card p{color:#64748b;margin:0 0 26px}
    form{display:grid;text-align:left;gap:8px}input{height:44px;border:1px solid #cbd5e1;border-radius:9px;padding:0 12px;margin-bottom:8px}
    button{height:46px;border:0;border-radius:9px;background:#2563eb;color:white;font-weight:700;cursor:pointer}button:disabled{opacity:.6}
    .form-error{color:#dc2626;font-size:13px}.login-card small{display:block;color:#64748b;margin-top:18px}
  `],
})
export class LoginComponent {
  private fb = inject(FormBuilder);
  private api = inject(ApiService);
  private router = inject(Router);
  form = this.fb.nonNullable.group({
    email: ['admin@datastraw.com', Validators.required],
    password: ['admin', Validators.required],
  });
  loading = false;
  error = '';

  submit() {
    this.loading = true;
    this.error = '';
    const value = this.form.getRawValue();
    this.api.login(value.email, value.password).subscribe({
      next: (result) => {
        localStorage.setItem('datastraw_token', result.access_token);
        localStorage.setItem('datastraw_role', result.role);
        localStorage.setItem('datastraw_name', result.full_name);
        this.router.navigate(['/dashboard']);
      },
      error: () => { this.error = 'Invalid credentials'; this.loading = false; },
    });
  }
}
