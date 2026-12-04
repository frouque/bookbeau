import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { ApiService } from '../core/api/api.service';
import { UserPublic } from '../core/api/models';
import { AuthService } from '../core/auth/auth.service';
import { ErrorBannerComponent } from '../shared/error-banner.component';
import { DepositAdminComponent } from './staff/deposit-admin.component';
import { FeedbackAdminComponent } from './staff/feedback-admin.component';
import { MediaAdminComponent } from './staff/media-admin.component';
import { ReservationsAdminComponent } from './staff/reservations-admin.component';
import { ServicesAdminComponent } from './staff/services-admin.component';
import { StylistsAdminComponent } from './staff/stylists-admin.component';

@Component({
  imports: [
    RouterLink,
    ErrorBannerComponent,
    DepositAdminComponent,
    StylistsAdminComponent,
    ReservationsAdminComponent,
    ServicesAdminComponent,
    MediaAdminComponent,
    FeedbackAdminComponent,
  ],
  template: `
    <div class="interior-page staff-page">
      <app-error-banner />
      <header class="interior-hero compact-hero">
        <div>
          <p class="eyebrow">Administration</p>
          <h1>Staff dashboard</h1>
          @if (auth.isLoggedIn()) {
            <p class="interior-lede">Signed in as {{ auth.user()?.displayName }}.</p>
          } @else {
            <p class="interior-lede">Please <a class="text-link" routerLink="/login">log in</a> first.</p>
          }
        </div>
      </header>
      @if (auth.isLoggedIn()) {
        <div class="staff-admin-grid">
          @if (auth.isOwner()) {
            <app-deposit-admin />
            <app-stylists-admin (created)="loadStaff()" />
          }
          <app-reservations-admin [staff]="staff()" />
          <app-services-admin [staff]="staff()" />
          <app-media-admin [staff]="staff()" />
          <app-feedback-admin [staff]="staff()" />
        </div>
      }
    </div>
  `,
})
export class StaffDashboardPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);
  protected readonly staff = signal<UserPublic[]>([]);

  constructor() {
    this.loadStaff();
  }

  protected loadStaff(): void {
    this.api
      .getUsers()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((staff) => this.staff.set(staff));
  }
}
