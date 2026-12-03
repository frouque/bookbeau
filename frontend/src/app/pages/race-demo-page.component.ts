import { AsyncPipe, JsonPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { catchError, forkJoin, finalize, map, of, Subscription } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { IdempotencyService } from '../core/api/idempotency.service';
import { StylistAvailabilityService, StylistSchedule } from '../core/api/stylist-availability.service';
import { RaceResult, ReservationCreate, SalonRead } from '../core/api/models';
import { AvailableAppointment, getAvailableAppointments } from './availability';

@Component({
  imports: [AsyncPipe, JsonPipe, ReactiveFormsModule],
  template: `
    <div class="interior-page form-page race-page">
      <header class="interior-hero compact-hero">
        <div><p class="eyebrow">Booking system</p><h1>Reservation demo</h1></div>
      </header>
      <section class="application-form-section">
        <p class="form-intro">Send simultaneous booking requests and compare each API response.</p>
        <form [formGroup]="form" (ngSubmit)="fire()" class="application-form">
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
            <select formControlName="serviceId" (change)="selectService()">
              <option [ngValue]="0">Choose a service</option>
              @if (schedule(); as currentSchedule) {
                @for (service of currentSchedule.services; track service.id) {
                  <option [ngValue]="service.id">{{ service.name }} · {{ service.durationMinutes }} min</option>
                }
              }
            </select>
          </label>
          @if (availabilityLoading()) {
            <p class="booking-status">Loading this stylist’s availability…</p>
          } @else if (availabilityError(); as message) {
            <p class="login-error" role="alert">{{ message }}</p>
          } @else if (schedule() && form.controls.serviceId.value > 0) {
            @if (availableAppointments().length) {
              <label class="available-slot-field">
                Available date &amp; time ({{ salon()?.timezone || 'salon local time' }})
                <select formControlName="slotKey">
                  <option value="">Choose an available appointment</option>
                  @for (slot of availableAppointments(); track slot.key) {
                    <option [value]="slot.key">{{ slot.dateTimeLabel }} · &#36;{{ slot.price }}</option>
                  }
                </select>
              </label>
            } @else {
              <p class="booking-status" role="status">
                No appointments are available for this service in the next 30 days.
              </p>
            }
          } @else {
            <p class="booking-status">Choose a stylist and service to see available times.</p>
          }
          <label>Customer name <input formControlName="customerName" required maxlength="100"></label>
          <label>Phone number (E.164) <input type="tel" formControlName="phone" required placeholder="+15145550123"></label>
          <label>Simultaneous bookings <input type="number" min="1" formControlName="count" required></label>
          <button type="submit" [disabled]="form.invalid || busy()">Fire simultaneous bookings</button>
          @if (busy()) { <p>Requests in progress…</p> }
        </form>
      </section>
      @if (results().length) {
        <section class="application-form-section">
          <h2>Responses</h2>
          <table>
            <thead><tr><th>Request</th><th>Status</th><th>Body</th></tr></thead>
            <tbody>
              @for (result of results(); track $index) {
                <tr><td>{{ $index + 1 }}</td><td>{{ result.status }}</td><td><pre>{{ result.body | json }}</pre></td></tr>
              }
            </tbody>
          </table>
        </section>
      }
    </div>
  `,
})
export class RaceDemoPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly idempotency = inject(IdempotencyService);
  private readonly availabilityApi = inject(StylistAvailabilityService);
  protected readonly api = inject(ApiService);
  protected readonly stylists$ = this.api.getUsers();
  protected readonly results = signal<RaceResult[]>([]);
  protected readonly busy = signal(false);
  protected readonly availabilityLoading = signal(false);
  protected readonly availabilityError = signal<string | null>(null);
  protected readonly salon = signal<SalonRead | null>(null);
  protected readonly schedule = signal<StylistSchedule | null>(null);
  protected readonly availableAppointments = signal<AvailableAppointment[]>([]);
  private readonly allAppointments = signal<AvailableAppointment[]>([]);
  private availabilityRequest?: Subscription;
  protected readonly form = new FormGroup({
    stylistId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    serviceId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    slotKey: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    customerName: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    count: new FormControl(5, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
  });

  protected selectStylist(): void {
    const stylistId = this.form.controls.stylistId.value;
    this.loadAvailability(stylistId, true);
  }

  protected selectService(): void {
    this.form.controls.slotKey.setValue('');
    const serviceId = this.form.controls.serviceId.value;
    this.availableAppointments.set(
      serviceId > 0
        ? this.allAppointments().filter((appointment) => appointment.serviceId === serviceId)
        : [],
    );
  }

  protected fire(): void {
    if (this.form.invalid) {
      return;
    }
    const values = this.form.getRawValue();
    const slot = this.availableAppointments().find((appointment) => appointment.key === values.slotKey);
    if (!slot) {
      return;
    }
    const body: ReservationCreate = {
      stylistId: values.stylistId,
      serviceId: values.serviceId,
      startTime: slot.startTime,
      customerName: values.customerName,
      contact: { type: 'phone', value: values.phone },
    };
    const requests = Array.from({ length: values.count }, () =>
      this.api.createReservation(body, this.idempotency.createKey()).pipe(
        map((response) => ({ status: response.status, body: response.body })),
        catchError((error: unknown) =>
          of({
            status: error instanceof HttpErrorResponse ? error.status : 0,
            body: error instanceof HttpErrorResponse ? error.error : error,
          }),
        ),
      ),
    );
    this.results.set([]);
    this.busy.set(true);
    forkJoin(requests)
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.busy.set(false)),
      )
      .subscribe((responses) => {
        this.results.set(responses);
        this.loadAvailability(values.stylistId, false);
      });
  }

  private loadAvailability(stylistId: number, resetService: boolean): void {
    this.availabilityRequest?.unsubscribe();
    this.schedule.set(null);
    this.allAppointments.set([]);
    this.availableAppointments.set([]);
    this.availabilityError.set(null);
    this.form.controls.slotKey.setValue('');
    if (resetService) {
      this.form.controls.serviceId.setValue(0);
    }
    if (stylistId <= 0) {
      this.availabilityLoading.set(false);
      return;
    }

    this.availabilityLoading.set(true);
    this.availabilityRequest = forkJoin({
      schedule: this.availabilityApi.getScheduleById(stylistId),
      salon: this.api.getSalon(),
    })
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.availabilityLoading.set(false)),
      )
      .subscribe({
        next: ({ schedule, salon }) => {
          this.schedule.set(schedule);
          this.salon.set(salon);
          this.allAppointments.set(
            getAvailableAppointments([schedule], salon.timezone, stylistId),
          );
          this.selectService();
        },
        error: () => {
          this.availabilityError.set('Unable to load this stylist’s availability. Please try again later.');
        },
      });
  }
}
