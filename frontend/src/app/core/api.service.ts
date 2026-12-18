import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable } from 'rxjs';
import { DashboardStats, Employee, RosterDetail } from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  readonly baseUrl = 'http://127.0.0.1:8000';

  private headers(): HttpHeaders {
    const token = localStorage.getItem('datastraw_token');
    return new HttpHeaders(token ? { Authorization: `Bearer ${token}` } : {});
  }

  login(email: string, password: string): Observable<any> {
    return this.http.post(`${this.baseUrl}/api/auth/login`, { email, password });
  }

  dashboard(): Observable<DashboardStats> {
    return this.http.get<DashboardStats>(`${this.baseUrl}/api/dashboard/stats`, { headers: this.headers() });
  }

  employees(search = '', page = 1): Observable<{ items: Employee[]; total: number }> {
    return this.http.get<{ items: Employee[]; total: number }>(
      `${this.baseUrl}/api/employees?page=${page}&page_size=20&search=${encodeURIComponent(search)}`,
      { headers: this.headers() },
    );
  }

  generateRoster(year: number, month: number): Observable<RosterDetail> {
    return this.http.post<RosterDetail>(`${this.baseUrl}/api/rosters/generate`, { year, month }, { headers: this.headers() });
  }

  getRoster(id: number): Observable<RosterDetail> {
    return this.http.get<RosterDetail>(`${this.baseUrl}/api/rosters/${id}`, { headers: this.headers() });
  }

  brands(): Observable<any[]> {
    return this.http.get<any[]>(`${this.baseUrl}/api/brands`, { headers: this.headers() });
  }

  pods(): Observable<any[]> {
    return this.http.get<any[]>(`${this.baseUrl}/api/pods`, { headers: this.headers() });
  }

  leaves(): Observable<any[]> {
    return this.http.get<any[]>(`${this.baseUrl}/api/leaves`, { headers: this.headers() });
  }

  holidays(): Observable<any[]> {
    return this.http.get<any[]>(`${this.baseUrl}/api/holidays`, { headers: this.headers() });
  }
}
