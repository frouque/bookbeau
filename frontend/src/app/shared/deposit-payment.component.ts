import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, DestroyRef, inject, input, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { exhaustMap, takeWhile, timer } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { PaymentRead } from '../core/api/models';

const POLL_INTERVAL_MS = 2000;

/** The deposit of a confirmed reservation: its amount, and the link to pay it. */
@Component({
  selector: 'app-deposit-payment',
  template: `
    <div class="deposit-card" aria-live="polite">
      @if (error(); as message) {
        <p class="login-error" role="alert">{{ message }}</p>
      } @else if (payment(); as deposit) {
        <p class="eyebrow dark">Deposit</p>
        <p class="deposit-amount">{{ amount() }}</p>
        @switch (deposit.status) {
          @case ('pending') {
            <p>Preparing your secure payment page…</p>
          }
          @case ('awaiting_payment') {
            @if (justPaid()) {
              <p>Confirming your payment…</p>
            } @else {
              <p>Please pay your deposit now. The link works for 30 minutes.</p>
              <a class="button deposit-button" [href]="deposit.checkoutUrl">Pay {{ amount() }} deposit</a>
              <p class="deposit-note">You will be taken to Stripe’s secure payment page.</p>
            }
          }
          @case ('paid') {
            <p class="deposit-paid">✓ Deposit paid. Thank you, see you soon!</p>
          }
          @case ('waived') {
            <p>The salon has waived your deposit. There is nothing to pay.</p>
          }
          @case ('failed') {
            <p>This deposit can no longer be paid online. Please contact the salon.</p>
          }
          @case ('cancelled') {
            <p>This reservation is no longer active. There is nothing to pay.</p>
          }
          @case ('refunded') {
            <p>Your deposit has been refunded.</p>
          }
          @default {
            <p>This reservation is no longer active. The salon is refunding your deposit.</p>
          }
        }
      } @else {
        <p>Loading your deposit…</p>
      }
    </div>
  `,
})
export class DepositPaymentComponent implements OnInit {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  readonly reservationId = input.required<number>();
  /** The client is back from paying: wait for Stripe to report it instead of asking again. */
  readonly justPaid = input(false);
  protected readonly payment = signal<PaymentRead | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly amount = computed(() => {
    const payment = this.payment();
    return payment
      ? new Intl.NumberFormat(undefined, { style: 'currency', currency: payment.currency }).format(
          payment.amountCents / 100,
        )
      : '';
  });

  ngOnInit(): void {
    timer(0, POLL_INTERVAL_MS)
      .pipe(
        exhaustMap(() => this.api.getPayment(this.reservationId())),
        takeWhile((payment) => this.isChanging(payment), true),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe({
        next: (payment) => this.payment.set(payment),
        error: (error: unknown) =>
          this.error.set(
            error instanceof HttpErrorResponse && error.status === 404
              ? 'There is no deposit for this reservation.'
              : 'Unable to load your deposit. Please refresh the page.',
          ),
      });
  }

  private isChanging(payment: PaymentRead): boolean {
    return (
      payment.status === 'pending' || (payment.status === 'awaiting_payment' && this.justPaid())
    );
  }
}
