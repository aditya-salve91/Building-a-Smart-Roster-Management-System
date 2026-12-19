import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { AuthService } from '../services/auth.service';
import { ToastService } from '../services/toast.service';

export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const toast = inject(ToastService);

  return next(req).pipe(
    catchError((err: unknown) => {
      if (err instanceof HttpErrorResponse) {
        const detail = typeof err.error?.detail === 'string'
          ? err.error.detail
          : Array.isArray(err.error?.detail)
            ? err.error.detail.map((d: any) => d.msg || String(d)).join(', ')
            : null;

        if (err.status === 0) {
          toast.error('Cannot reach the backend server. Ensure FastAPI is running on port 8000.');
        } else if (err.status === 401 && !req.url.includes('/auth/login')) {
          toast.warning('Your session has expired. Please sign in again.');
          auth.logout(true);
        } else if (err.status === 403) {
          toast.error(detail || 'You do not have permission to perform this action.');
        } else if (err.status >= 400 && !req.url.includes('/auth/login')) {
          toast.error(detail || `Request failed (${err.status}).`);
        }
      } else {
        toast.error('Request timed out or failed unexpectedly.');
      }
      return throwError(() => err);
    }),
  );
};
