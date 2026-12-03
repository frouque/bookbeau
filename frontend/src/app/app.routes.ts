import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    loadComponent: () =>
      import('./pages/home-page.component').then((module) => module.HomePageComponent),
  },
  {
    path: 'services',
    loadComponent: () =>
      import('./pages/services-page.component').then((module) => module.ServicesPageComponent),
  },
  {
    path: 'stylists',
    loadComponent: () =>
      import('./pages/stylists-page.component').then((module) => module.StylistsPageComponent),
  },
  {
    path: 'stylists/:id',
    loadComponent: () =>
      import('./pages/stylist-detail-page.component').then(
        (module) => module.StylistDetailPageComponent,
      ),
  },
  {
    path: 'book',
    loadComponent: () =>
      import('./pages/booking-page.component').then((module) => module.BookingPageComponent),
  },
  {
    path: 'reservations/:id',
    loadComponent: () =>
      import('./pages/reservation-payment-page.component').then(
        (module) => module.ReservationPaymentPageComponent,
      ),
  },
  {
    path: 'feedback',
    loadComponent: () =>
      import('./pages/feedback-page.component').then((module) => module.FeedbackPageComponent),
  },
  {
    path: 'login',
    loadComponent: () =>
      import('./pages/login-page.component').then((module) => module.LoginPageComponent),
  },
  {
    path: 'staff',
    loadComponent: () =>
      import('./pages/staff-dashboard-page.component').then(
        (module) => module.StaffDashboardPageComponent,
      ),
  },
  {
    path: 'race',
    loadComponent: () =>
      import('./pages/race-demo-page.component').then((module) => module.RaceDemoPageComponent),
  },
  { path: '**', redirectTo: '' },
];
