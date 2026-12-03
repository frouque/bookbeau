import { AsyncPipe, JsonPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { ReservationRead, ReservationStatus } from '../../core/api/models';
import { SalonDatePipe } from '../../shared/salon-date.pipe';
import { toApiDateTime, toDateTimeLocal } from '../date-time';

@Component({
  imports: [AsyncPipe, JsonPipe, FormsModule, ReactiveFormsModule, SalonDatePipe],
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
            <thead><tr><th>ID</th><th>Customer</th><th>Start</th><th>Status</th><th>Version</th><th>Actions</th></tr></thead>
            <tbody>
              @for (reservation of reservations; track reservation.id) {
                <tr>
                  <td>{{ reservation.id }}</td>
                  <td>{{ reservation.customerName }}</td>
                  <td>{{ reservation.startTime | salonDate: salon.timezone }}</td>
                  <td>{{ reservation.status }}</td>
                  <td>{{ reservation.version }}</td>
                  <td class="actions">
                    <button type="button" (click)="edit(reservation)">Edit</button>
                    <button type="button" [disabled]="busy()" (click)="remove(reservation)">Delete</button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!reservations.length) { <p>No reservations were returned.</p> }
        } @else {
          <p>Loading salon time zone…</p>
        }
      } @else {
        <p>Loading reservations…</p>
      }
      @if (selected(); as reservation) {
        <form [formGroup]="form" (ngSubmit)="save()" class="panel">
          <h3>Edit reservation {{ reservation.id }}</h3>
          <label>Stylist ID <input type="number" formControlName="stylistId" required min="1"></label>
          <label>Service ID <input type="number" formControlName="serviceId" required min="1"></label>
          <label>Start time <input type="datetime-local" formControlName="startTime" required></label>
          <div class="actions">
            <button type="submit" [disabled]="form.invalid || busy()">Save</button>
            <button type="button" (click)="selected.set(null)">Cancel edit</button>
          </div>
        </form>
      }
      @if (busy()) { <p>Saving reservation…</p> }
      @if (result(); as response) { <pre>{{ response | json }}</pre> }
    </section>
  `,
})
export class ReservationsAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected reservations$: Observable<ReservationRead[]> = this.api.getReservations();
  protected readonly salon$ = this.api.getSalon();
  protected readonly busy = signal(false);
  protected readonly result = signal<unknown>(null);
  protected readonly selected = signal<ReservationRead | null>(null);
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

  protected edit(reservation: ReservationRead): void {
    this.selected.set(reservation);
    this.form.setValue({
      stylistId: reservation.stylistId,
      serviceId: reservation.serviceId ?? 0,
      startTime: toDateTimeLocal(reservation.startTime),
    });
  }

  protected save(): void {
    const reservation = this.selected();
    if (!reservation || this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    this.run(
      this.api.updateReservation(reservation.id, {
        stylistId: value.stylistId,
        serviceId: value.serviceId,
        startTime: toApiDateTime(value.startTime),
      }, reservation.version),
      () => {
        this.selected.set(null);
        this.reload();
      },
    );
  }

  protected remove(reservation: ReservationRead): void {
    this.run(this.api.deleteReservation(reservation.id, reservation.version), () => this.reload());
  }

  private reload(): void {
    this.reservations$ = this.api.getReservations(this.status || undefined);
  }

  private run<T>(request: Observable<T>, onSuccess: (response: T) => void): void {
    this.busy.set(true);
    request
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe((response) => {
        this.result.set(response ?? 'Request completed.');
        onSuccess(response);
      });
  }
}
