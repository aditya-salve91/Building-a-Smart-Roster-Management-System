import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { map } from 'rxjs';
import { UserRole } from './models';
import { AuthService } from './services/auth.service';
import { ToastService } from './services/toast.service';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.ensureSession().pipe(
    map(isAuthenticated => isAuthenticated ? true : router.createUrlTree(['/login'])),
  );
};

export function roleGuard(...allowedRoles: UserRole[]): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    const router = inject(Router);
    const toast = inject(ToastService);
    return auth.ensureSession().pipe(
      map(isAuthenticated => {
        if (!isAuthenticated) return router.createUrlTree(['/login']);
        if (auth.hasRole(...allowedRoles)) return true;
        toast.warning('You do not have access to that page.');
        return router.createUrlTree(['/dashboard']);
      }),
    );
  };
}
