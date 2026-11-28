import { Routes } from '@angular/router';
import { authGuard } from './core/auth.guard';

export const routes: Routes = [
  { path: 'login', loadComponent: () => import('./features/login/login.component').then((m) => m.LoginComponent) },
  {
    path: 'incidents',
    canActivate: [authGuard],
    children: [
      { path: '', loadComponent: () => import('./features/incidents/list.component').then((m) => m.ListComponent) },
      { path: ':id', loadComponent: () => import('./features/incidents/detail.component').then((m) => m.DetailComponent) },
    ],
  },
  { path: '**', redirectTo: 'incidents' },
];
