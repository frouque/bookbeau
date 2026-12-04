import { JsonPipe } from '@angular/common';
import { HttpErrorResponse, HttpResponse } from '@angular/common/http';
import { Component, computed, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { finalize, forkJoin, map, switchMap } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { IdempotencyService } from '../core/api/idempotency.service';
import { StylistAvailabilityService, StylistSchedule } from '../core/api/stylist-availability.service';
import { ReservationCreate, ReservationRead, SalonRead, ServiceRead, UserPublic } from '../core/api/models';
import { DepositPaymentComponent } from '../shared/deposit-payment.component';
import { SalonDatePipe } from '../shared/salon-date.pipe';
import { AvailableAppointment, getAvailableAppointments } from './availability';

@Component({
  imports: [DepositPaymentComponent, FormsModule, JsonPipe, ReactiveFormsModule, SalonDatePipe],
  template: `
    <div class="interior-page form-page booking-page">
      <header class="interior-hero compact-hero">
        <div><p class="eyebrow">Reservations</p><h1>Book an appointment</h1></div>
      </header>
      @if (confirmed(); as confirmation) {
        <section class="application-form-section booking-confirmed">
          <h2>Your appointment is confirmed</h2>
          <p class="selected-appointment">
            {{ confirmation.startTime | salonDate: salon()?.timezone }} · Reservation {{ confirmation.id }}
          </p>
          @if (confirmation.payment) {
            <app-deposit-payment [reservationId]="confirmation.id" />
          }
          <details>
            <summary>Confirmation response</summary>
            <pre>{{ confirmation | json }}</pre>
          </details>
          <button type="button" (click)="bookAnother()">Book another appointment</button>
        </section>
      } @else {
        <section class="application-form-section">
          <form [formGroup]="form" (ngSubmit)="submitBooking()" class="application-form">
            <p class="booking-timezone">
              Available times are shown in {{ salon()?.timezone || 'salon local time' }}.
            </p>
            <label>
              Stylist
              <select
                [ngModel]="stylistFilter()"
                [ngModelOptions]="{ standalone: true }"
                (ngModelChange)="changeStylistFilter($event)">
                <option [ngValue]="0">Choose any stylist</option>
                @for (stylist of stylists(); track stylist.id) {
                  <option [ngValue]="stylist.id">{{ stylist.displayName }}</option>
                }
              </select>
            </label>
            <label>
              Service
              <select
                [ngModel]="serviceFilter()"
                [ngModelOptions]="{ standalone: true }"
                (ngModelChange)="changeServiceFilter($event)">
                <option [ngValue]="0">All services</option>
                @for (service of services(); track service.id) {
                  <option [ngValue]="service.id">{{ service.name }} · &#36;{{ service.price }}</option>
                }
              </select>
            </label>

            @if (loadingAvailability()) {
              <p class="booking-status">Loading available appointments…</p>
            } @else if (availabilityError(); as message) {
              <p class="login-error" role="alert">{{ message }}</p>
            } @else if (availableAppointments().length) {
              <label class="available-slot-field">
                Available date &amp; time
                <select [value]="selectedSlot()?.key || ''" (change)="selectSlot($event)">
                  <option value="">Choose an available appointment</option>
                  @for (slot of availableAppointments(); track slot.key) {
                    <option [value]="slot.key">
                      {{ slot.dateTimeLabel }} · {{ slot.stylistName }} · {{ slot.serviceName }} · &#36;{{ slot.price }}
                    </option>
                  }
                </select>
              </label>
            } @else {
              <p class="booking-status" role="status">
                No appointments are available for this selection. Try another stylist or service.
              </p>
            }

            @if (selectedSlot(); as slot) {
              <p class="selected-appointment">
                {{ slot.dateTimeLabel }} with {{ slot.stylistName }} · {{ slot.serviceName }}
              </p>
            }
            <label>Your name <input formControlName="customerName" required maxlength="100"></label>
            <label>Phone number (E.164) <input formControlName="phone" type="tel" required placeholder="+15145550123"></label>
            @if (salon()?.depositPercent; as percent) {
              <p class="booking-status">
                A {{ percent }}% deposit is due online once you confirm your booking.
              </p>
            }
            @if (bookingError(); as message) {
              <p class="login-error" role="alert">{{ message }}</p>
            }
            <button type="submit" [disabled]="form.invalid || !selectedSlot() || busy()">
              {{ busy() ? 'Submitting…' : 'Submit booking' }}
            </button>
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
          <section class="application-form-section">
            <h2>Confirm reservation</h2>
            @if (reservation.payment) {
              <p class="booking-status">Enter the code we texted you. You can then pay your deposit.</p>
            }
            <form [formGroup]="confirmForm" (ngSubmit)="confirm()" class="panel">
              <label>Verification code <input formControlName="code" inputmode="numeric" maxlength="6"></label>
              @if (confirmError(); as message) {
                <p class="login-error" role="alert">{{ message }}</p>
              }
              <button type="submit" [disabled]="busy()">Confirm appointment</button>
            </form>
          </section>
        }
      }
    </div>
  `,
})
export class BookingPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly idempotency = inject(IdempotencyService);
  private readonly availabilityApi = inject(StylistAvailabilityService);
  private readonly route = inject(ActivatedRoute);
  protected readonly api = inject(ApiService);
  protected readonly loadingAvailability = signal(true);
  protected readonly availabilityError = signal<string | null>(null);
  protected readonly bookingError = signal<string | null>(null);
  protected readonly confirmError = signal<string | null>(null);
  protected readonly salon = signal<SalonRead | null>(null);
  protected readonly schedules = signal<StylistSchedule[]>([]);
  protected readonly stylistFilter = signal(
    Number(this.route.snapshot.queryParamMap.get('stylistId')) || 0,
  );
  protected readonly serviceFilter = signal(
    Number(this.route.snapshot.queryParamMap.get('serviceId')) || 0,
  );
  protected readonly selectedSlot = signal<AvailableAppointment | null>(null);
  protected readonly stylists = computed(() => this.schedules().map((schedule) => schedule.stylist));
  protected readonly services = computed(() => {
    const services = new Map<number, ServiceRead>();
    for (const schedule of this.schedules()) {
      for (const service of schedule.services) {
        services.set(service.id, service);
      }
    }
    return [...services.values()].sort((left, right) => left.name.localeCompare(right.name));
  });
  protected readonly availableAppointments = computed(() => {
    const salon = this.salon();
    return salon
      ? getAvailableAppointments(
          this.schedules(),
          salon.timezone,
          this.stylistFilter(),
          this.serviceFilter(),
        )
      : [];
  });
  protected readonly busy = signal(false);
  protected readonly result = signal<ReservationRead | null>(null);
  protected readonly confirmed = signal<ReservationRead | null>(null);
  protected readonly lastKey = signal<string | null>(null);
  private lastPayload: ReservationCreate | null = null;
  protected readonly form = new FormGroup({
    customerName: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
  protected readonly confirmForm = new FormGroup({
    code: new FormControl('', { nonNullable: true }),
  });

  constructor() {
    this.refreshAvailability();
  }

  protected changeStylistFilter(stylistId: number): void {
    this.stylistFilter.set(stylistId);
    this.selectedSlot.set(null);
    this.bookingError.set(null);
  }

  protected changeServiceFilter(serviceId: number): void {
    this.serviceFilter.set(serviceId);
    this.selectedSlot.set(null);
    this.bookingError.set(null);
  }

  protected selectSlot(event: Event): void {
    const key = (event.target as HTMLSelectElement).value;
    this.selectedSlot.set(
      this.availableAppointments().find((appointment) => appointment.key === key) ?? null,
    );
    this.bookingError.set(null);
  }

  protected submitBooking(): void {
    const slot = this.selectedSlot();
    if (this.form.invalid || !slot) {
      return;
    }
    if (Date.parse(slot.startTime) <= Date.now()) {
      this.selectedSlot.set(null);
      this.bookingError.set('That available time has passed. Please choose another appointment.');
      this.refreshAvailability();
      return;
    }
    const value = this.form.getRawValue();
    this.lastPayload = {
      stylistId: slot.stylistId,
      serviceId: slot.serviceId,
      startTime: slot.startTime,
      customerName: value.customerName,
      contact: { type: 'phone', value: value.phone },
    };
    this.bookingError.set(null);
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
    this.confirmError.set(null);
    this.busy.set(true);
    this.api
      .confirmReservation(reservation.id, { code: this.confirmForm.controls.code.value || null })
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.busy.set(false)),
      )
      .subscribe({
        next: (response) => {
          this.confirmed.set(response);
          // Once rendered, bring the confirmation and the deposit into view.
          setTimeout(() => document.querySelector('.booking-confirmed')?.scrollIntoView());
        },
        error: (error: unknown) =>
          this.confirmError.set(
            this.errorMessage(error, 'The appointment could not be confirmed. Please try again.'),
          ),
      });
  }

  protected bookAnother(): void {
    this.result.set(null);
    this.confirmed.set(null);
    this.selectedSlot.set(null);
    this.confirmError.set(null);
    this.confirmForm.reset();
    this.refreshAvailability();
  }

  private refreshAvailability(): void {
    this.loadingAvailability.set(true);
    this.availabilityError.set(null);
    forkJoin({ salon: this.api.getSalon(), stylists: this.api.getUsers() })
      .pipe(
        switchMap(({ salon, stylists }) =>
          this.availabilityApi
            .getSchedules(stylists)
            .pipe(
              map((schedules) => ({
                salon,
                // The owner is listed too if they take appointments.
                schedules: schedules.filter(
                  ({ stylist, services }) => stylist.role === 'stylist' || services.length,
                ),
              })),
            ),
        ),
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.loadingAvailability.set(false)),
      )
      .subscribe({
        next: ({ salon, schedules }) => {
          this.salon.set(salon);
          this.schedules.set(schedules);
          const requestedStart = this.route.snapshot.queryParamMap.get('startTime');
          if (requestedStart) {
            this.selectedSlot.set(
              this.availableAppointments().find((slot) => slot.startTime === requestedStart) ?? null,
            );
          }
        },
        error: () => {
          this.availabilityError.set('Unable to load available appointments. Please try again later.');
        },
      });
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
      .subscribe({
        next: (response: HttpResponse<ReservationRead>) => {
          this.result.set(response.body);
          this.confirmError.set(null);
          this.confirmed.set(null);
        },
        error: (error: unknown) => {
          this.bookingError.set(
            this.errorMessage(
              error,
              'The appointment could not be booked. Please choose another available time and try again.',
            ),
          );
          this.selectedSlot.set(null);
          this.refreshAvailability();
        },
      });
  }

  private errorMessage(error: unknown, fallback: string): string {
    if (error instanceof HttpErrorResponse) {
      const body: unknown = error.error;
      if (body && typeof body === 'object') {
        if ('message' in body && typeof body.message === 'string') {
          return body.message;
        }
        if ('detail' in body && typeof body.detail === 'string') {
          return body.detail;
        }
      }
    }
    return fallback;
  }
}
