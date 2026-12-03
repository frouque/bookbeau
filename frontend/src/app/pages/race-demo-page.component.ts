import { AsyncPipe, JsonPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { catchError, forkJoin, finalize, map, of } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { IdempotencyService } from '../core/api/idempotency.service';
import { RaceResult, ReservationCreate } from '../core/api/models';
import { toApiDateTime } from './date-time';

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
        <select formControlName="serviceId">
          <option [ngValue]="0">Choose a service</option>
          @if (services$ | async; as services) {
            @for (service of services; track service.id) {
              <option [ngValue]="service.id">{{ service.name }}</option>
            }
          }
        </select>
      </label>
      <label>Start time <input type="datetime-local" formControlName="startTime" required></label>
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
  protected readonly api = inject(ApiService);
  protected readonly stylists$ = this.api.getUsers();
  protected services$?: ReturnType<ApiService['getStylistServices']>;
  protected readonly results = signal<RaceResult[]>([]);
  protected readonly busy = signal(false);
  protected readonly form = new FormGroup({
    stylistId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    serviceId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    startTime: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    customerName: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    count: new FormControl(5, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
  });

  protected selectStylist(): void {
    const stylistId = this.form.controls.stylistId.value;
    this.services$ = stylistId > 0 ? this.api.getStylistServices(stylistId) : undefined;
    this.form.controls.serviceId.setValue(0);
  }

  protected fire(): void {
    if (this.form.invalid) {
      return;
    }
    const values = this.form.getRawValue();
    const body: ReservationCreate = {
      stylistId: values.stylistId,
      serviceId: values.serviceId,
      startTime: toApiDateTime(values.startTime),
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
      .subscribe((responses) => this.results.set(responses));
  }
}
