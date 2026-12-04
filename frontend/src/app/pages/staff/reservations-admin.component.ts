import { AsyncPipe } from '@angular/common';
import { Component, DestroyRef, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { ReservationRead, ReservationStatus, ServiceRead, UserPublic } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';
import { SalonDatePipe } from '../../shared/salon-date.pipe';
import { toApiDateTime, toDateTimeLocal } from '../date-time';

@Component({
  imports: [AsyncPipe, FormsModule, ReactiveFormsModule, SalonDatePipe],
  selector: 'app-reservations-admin',
  template: `
    <section>
      <h2>Reservations</h2>
      <label>
        Filter by status
        <select [ngModel]="status" (ngModelChange)="filter($event)">
          <option value="">All statuses</option>
          <option value="pending_verification">pending_verification</option>
          <option value="confirmed">confirmed</option>
          <option value="completed">completed</option>
          <option value="cancelled">cancelled</option>
          <option value="expired">expired</option>
        </select>
      </label>
      @if (reservations$ | async; as reservations) {
        @if (salon$ | async; as salon) {
          <table>
            <thead><tr><th>ID</th><th>Client</th><th>Start</th><th>Status</th><th>Version</th><th>Actions</th></tr></thead>
            <tbody>
              @for (reservation of reservations; track reservation.id) {
                <tr>
                  <td>{{ reservation.id }}</td>
                  <td>{{ reservation.customerName }}</td>
                  <td>{{ reservation.startTime | salonDate: salon.timezone }}</td>
                  <td>{{ reservation.status }}</td>
                  <td>{{ reservation.version }}</td>
                  <td class="actions">
                    @if (isActive(reservation)) {
                      <button type="button" (click)="edit(reservation, salon.timezone)">Reschedule</button>
                      <button type="button" [disabled]="busy()" (click)="cancel(reservation)">Cancel</button>
                    }
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!reservations.length) { <p>No reservations were returned.</p> }
          @if (selected(); as reservation) {
            <form [formGroup]="form" (ngSubmit)="save(salon.timezone)" class="panel">
              <h3>Reschedule reservation {{ reservation.id }}</h3>
              <label>
                Stylist
                <select formControlName="stylistId" (change)="loadServices()">
                  @for (user of staff(); track user.id) {
                    @if (auth.canManage(user.id)) {
                      <option [ngValue]="user.id">{{ user.displayName }}</option>
                    }
                  }
                </select>
              </label>
              <label>
                Service
                <select formControlName="serviceId">
                  <option [ngValue]="0">Choose a service</option>
                  @for (service of services(); track service.id) {
                    <option [ngValue]="service.id">{{ service.name }} · {{ service.durationMinutes }} min</option>
                  }
                </select>
              </label>
              <label>Start time ({{ salon.timezone }}) <input type="datetime-local" formControlName="startTime" required></label>
              <div class="actions">
                <button type="submit" [disabled]="form.invalid || busy()">Save</button>
                <button type="button" (click)="selected.set(null)">Close</button>
              </div>
            </form>
          }
        } @else {
          <p>Loading salon time zone…</p>
        }
      } @else {
        <p>Loading reservations…</p>
      }
      @if (busy()) { <p>Saving reservation…</p> }
      @if (message(); as text) { <p role="status">{{ text }}</p> }
    </section>
  `,
})
export class ReservationsAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);
  readonly staff = input.required<UserPublic[]>();
  protected reservations$: Observable<ReservationRead[]> = this.api.getReservations();
  protected readonly salon$ = this.api.getSalon();
  protected readonly busy = signal(false);
  protected readonly message = signal<string | null>(null);
  protected readonly selected = signal<ReservationRead | null>(null);
  protected readonly services = signal<ServiceRead[]>([]);
  protected status: ReservationStatus | '' = '';
  protected readonly form = new FormGroup({
    stylistId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    serviceId: new FormControl(0, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    startTime: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });

  protected filter(status: ReservationStatus | ''): void {
    this.status = status;
    this.reload();
  }

  protected isActive(reservation: ReservationRead): boolean {
    return reservation.status === 'pending_verification' || reservation.status === 'confirmed';
  }

  protected edit(reservation: ReservationRead, timeZone: string): void {
    this.selected.set(reservation);
    this.form.setValue({
      stylistId: reservation.stylistId,
      serviceId: reservation.serviceId ?? 0,
      startTime: toDateTimeLocal(reservation.startTime, timeZone),
    });
    this.loadServices();
  }

  /** The services of the chosen stylist. */
  protected loadServices(): void {
    const { stylistId, serviceId } = this.form.controls;
    this.services.set([]);
    this.api
      .getStylistServices(stylistId.value)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((services) => {
        this.services.set(services);
        if (!services.some((service) => service.id === serviceId.value)) {
          serviceId.setValue(0);
        }
      });
  }

  protected save(timeZone: string): void {
    const reservation = this.selected();
    if (!reservation || this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    const startTime = toApiDateTime(value.startTime, timeZone);
    if (!startTime) {
      this.message.set('The clocks change at that time. Please choose another one.');
      return;
    }
    this.run(
      this.api.updateReservation(reservation.id, {
        stylistId: value.stylistId,
        serviceId: value.serviceId,
        startTime,
      }, reservation.version),
      `Reservation ${reservation.id} rescheduled.`,
      () => {
        this.selected.set(null);
        this.reload();
      },
    );
  }

  protected cancel(reservation: ReservationRead): void {
    this.run(
      this.api.deleteReservation(reservation.id, reservation.version),
      `Reservation ${reservation.id} cancelled.`,
      () => {
        this.selected.set(null);
        this.reload();
      },
    );
  }

  private reload(): void {
    this.reservations$ = this.api.getReservations(this.status || undefined);
  }

  private run(request: Observable<unknown>, message: string, onSuccess?: () => void): void {
    this.busy.set(true);
    this.message.set(null);
    request
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe(() => {
        this.message.set(message);
        onSuccess?.();
      });
  }
}
