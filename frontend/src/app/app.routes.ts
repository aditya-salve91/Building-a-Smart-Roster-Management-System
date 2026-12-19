import { Routes } from '@angular/router';
import { authGuard, roleGuard } from './core/auth.guard';
import { LoginComponent } from './features/login/login.component';
import { EmployeesComponent } from './features/employees/employees.component';
import { BrandsComponent } from './features/brands/brands.component';
import { ProcessesComponent } from './features/processes/processes.component';
import { PodsComponent } from './features/pods/pods.component';
import { AssignmentsComponent } from './features/assignments/assignments.component';
import { AvailabilityComponent } from './features/availability/availability.component';
import { RostersComponent } from './features/rosters/rosters.component';
import { ConflictsComponent } from './features/conflicts/conflicts.component';
import { PreferencesComponent } from './features/preferences/preferences.component';
import { NotificationsComponent } from './features/notifications/notifications.component';
import { WeeklyOffFairnessComponent } from './features/weekly-off-fairness/weekly-off-fairness.component';

export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  {
    path: 'dashboard',
    loadComponent: () => import('./features/dashboard/dashboard.component').then(m => m.DashboardComponent),
    canActivate: [authGuard],
  },
  {
    path: 'employees',
    component: EmployeesComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  {
    path: 'brands',
    component: BrandsComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  {
    path: 'processes',
    component: ProcessesComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  {
    path: 'pods',
    component: PodsComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  {
    path: 'assignments',
    component: AssignmentsComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  { path: 'availability', component: AvailabilityComponent, canActivate: [authGuard] },
  { path: 'preferences', component: PreferencesComponent, canActivate: [authGuard] },
  { path: 'notifications', component: NotificationsComponent, canActivate: [authGuard] },
  {
    path: 'weekly-off-fairness',
    component: WeeklyOffFairnessComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  { path: 'rosters', component: RostersComponent, canActivate: [authGuard] },
  {
    path: 'conflicts',
    component: ConflictsComponent,
    canActivate: [roleGuard('admin', 'operations_manager', 'pod_lead')],
  },
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  { path: '**', redirectTo: 'dashboard' },
];
