import { Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { DepositPaymentComponent } from '../shared/deposit-payment.component';

/** Where Stripe sends the client back, with ?deposit=paid or ?deposit=cancelled. */
@Component({
  imports: [DepositPaymentComponent],
  template: `
    <div class="interior-page form-page">
      <header class="interior-hero compact-hero">
        <div><p class="eyebrow">Reservation {{ reservationId }}</p><h1>Your deposit</h1></div>
      </header>
      <section class="application-form-section">
        @if (outcome === 'cancelled') {
          <p class="booking-status deposit-message">
            Your payment was not completed. You can still pay below.
          </p>
        }
        <app-deposit-payment [reservationId]="reservationId" [justPaid]="outcome === 'paid'" />
      </section>
    </div>
  `,
})
export class ReservationPaymentPageComponent {
  private readonly route = inject(ActivatedRoute).snapshot;
  protected readonly reservationId = Number(this.route.paramMap.get('id'));
  protected readonly outcome = this.route.queryParamMap.get('deposit');
}
