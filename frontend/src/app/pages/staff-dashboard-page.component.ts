import { Component, inject } from '@angular/core';
import { AuthService } from '../core/auth/auth.service';
import { DepositAdminComponent } from './staff/deposit-admin.component';
import { FeedbackAdminComponent } from './staff/feedback-admin.component';
import { MediaAdminComponent } from './staff/media-admin.component';
import { ReservationsAdminComponent } from './staff/reservations-admin.component';
import { ServicesAdminComponent } from './staff/services-admin.component';

@Component({
  imports: [
    DepositAdminComponent,
    ReservationsAdminComponent,
    ServicesAdminComponent,
    MediaAdminComponent,
    FeedbackAdminComponent,
  ],
  template: `
    <div class="interior-page staff-page">
      <header class="interior-hero compact-hero">
        <div>
          <p class="eyebrow">Administration</p>
          <h1>Staff dashboard</h1>
          @if (auth.isLoggedIn()) {
            <p class="interior-lede">Signed in as {{ auth.user()?.displayName }}.</p>
          } @else {
            <p class="interior-lede">No token is present.</p>
          }
        </div>
      </header>
      <div class="staff-admin-grid">
        @if (auth.user()?.role === 'owner') {
          <app-deposit-admin />
        }
        <app-reservations-admin />
        <app-services-admin />
        <app-media-admin />
        <app-feedback-admin />
      </div>
    </div>
  `,
})
export class StaffDashboardPageComponent {
  protected readonly auth = inject(AuthService);
}
