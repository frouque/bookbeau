import { AsyncPipe, JsonPipe } from '@angular/common';
import { HttpResponse } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { IdempotencyService } from '../core/api/idempotency.service';
import { ReservationCreate, ReservationRead } from '../core/api/models';
import { toApiDateTime } from './date-time';

@Component({
  imports: [AsyncPipe, JsonPipe, ReactiveFormsModule],
  template: `
    <div class="interior-page form-page booking-page">
      <header class="interior-hero compact-hero">
        <div><p class="eyebrow">Reservations</p><h1>Book an appointment</h1></div>
      </header>
      <section class="application-form-section">
        <form [formGroup]="form" (ngSubmit)="submitBooking()" class="application-form">
      <label>
        Stylist
        <select formControlName="stylistId" (change)="selectStylist()">
          <option [ngValue]="0">Choose a stylist</option>
          @if (stylists$ | async; as stylists) {
            @for (stylist of stylists; track stylist.id) {
              @if (stylist.role === 'stylist') {
                <option [ngValue]="stylist.id">{{ stylist.displayName }}</option>
              }
            }
          }
        </select>
      </label>
      <label>
        Service
        <select formControlName="serviceId">
          <option [ngValue]="0">Choose a service</option>
          @if (services$ | async; as services) {
            @for (service of services; track service.id) {
              <option [ngValue]="service.id">{{ service.name }} · {{ service.price }}</option>
            }
          }
        </select>
      </label>
      <label>Customer name <input formControlName="customerName" required maxlength="100"></label>
      <label>
        Contact type
        <select disabled><option>Phone (the API currently supports SMS only)</option></select>
      </label>
      <label>Phone number (E.164) <input formControlName="phone" type="tel" required placeholder="+15145550123"></label>
      <label>Start time <input formControlName="startTime" type="datetime-local" required></label>
      <button type="submit" [disabled]="form.invalid || busy()">Submit booking</button>
      @if (busy()) { <p>Submitting booking…</p> }
        </form>
      </section>

    @if (result(); as reservation) {
      <section class="application-form-section">
        <h2>Booking response</h2>
        <pre>{{ reservation | json }}</pre>
        <p>Returned status: {{ reservation.status }}</p>
        <div class="actions">
          <button type="button" [disabled]="busy()" (click)="resubmitSame()">Submit again with the same Idempotency-Key</button>
          <button type="button" [disabled]="busy()" (click)="submitNewKey()">Submit with a new key</button>
        </div>
        <p>Idempotency-Key: {{ lastKey() }}</p>
      </section>
      <section>
        <h2>Confirm reservation</h2>
        <form [formGroup]="confirmForm" (ngSubmit)="confirm()" class="panel">
          <label>Verification code <input formControlName="code" inputmode="numeric" maxlength="6"></label>
          <button type="submit" [disabled]="busy()">Confirm with backend</button>
        </form>
        @if (confirmed(); as confirmation) {
          <h3>Confirmation response</h3>
          <pre>{{ confirmation | json }}</pre>
        }
      </section>
    }
    </div>
  `,
})
export class BookingPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly idempotency = inject(IdempotencyService);
  protected readonly api = inject(ApiService);
  protected readonly stylists$ = this.api.getUsers();
  protected services$?: ReturnType<ApiService['getStylistServices']>;
  protected readonly busy = signal(false);
  protected readonly result = signal<ReservationRead | null>(null);
  protected readonly confirmed = signal<ReservationRead | null>(null);
  protected readonly lastKey = signal<string | null>(null);
  private lastPayload: ReservationCreate | null = null;
  protected readonly form = new FormGroup({
    stylistId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    serviceId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    customerName: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    startTime: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
  protected readonly confirmForm = new FormGroup({
    code: new FormControl('', { nonNullable: true }),
  });

  protected selectStylist(): void {
    const stylistId = this.form.controls.stylistId.value;
    this.services$ = stylistId > 0 ? this.api.getStylistServices(stylistId) : undefined;
    this.form.controls.serviceId.setValue(0);
  }

  protected submitBooking(): void {
    if (this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    this.lastPayload = {
      stylistId: value.stylistId,
      serviceId: value.serviceId,
      customerName: value.customerName,
      contact: { type: 'phone', value: value.phone },
      startTime: toApiDateTime(value.startTime),
    };
    this.sendBooking(this.lastPayload, this.idempotency.createKey());
  }

  protected resubmitSame(): void {
    const key = this.lastKey();
    if (this.lastPayload && key) {
      this.sendBooking(this.lastPayload, key);
    }
  }

  protected submitNewKey(): void {
    if (this.lastPayload) {
      this.sendBooking(this.lastPayload, this.idempotency.createKey());
    }
  }

  protected confirm(): void {
    const reservation = this.result();
    if (!reservation || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.api
      .confirmReservation(reservation.id, { code: this.confirmForm.controls.code.value || null })
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.busy.set(false)),
      )
      .subscribe((response) => this.confirmed.set(response));
  }

  private sendBooking(payload: ReservationCreate, key: string): void {
    this.lastKey.set(key);
    this.busy.set(true);
    this.api
      .createReservation(payload, key)
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.busy.set(false)),
      )
      .subscribe((response: HttpResponse<ReservationRead>) => {
        this.result.set(response.body);
        this.confirmed.set(null);
      });
  }
}
