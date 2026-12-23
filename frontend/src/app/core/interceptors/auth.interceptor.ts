import { HttpInterceptorFn } from '@angular/common/http';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const isSupabaseRefresh = req.url.includes('/auth/refresh')
    && typeof req.body === 'object'
    && req.body !== null
    && 'refresh_token' in req.body;
  if (req.url.includes('/auth/login') || isSupabaseRefresh) {
    return next(req);
  }
  const token = localStorage.getItem('datastraw_token');
  if (!token) {
    return next(req);
  }
  const authReq = req.clone({
    setHeaders: { Authorization: `Bearer ${token}` },
  });
  return next(authReq);
};
