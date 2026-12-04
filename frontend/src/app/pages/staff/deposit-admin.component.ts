import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { SalonRead } from '../../core/api/models';

@Component({
  imports: [ReactiveFormsModule],
  selector: 'app-deposit-admin',
  template: `
    <section>
      <h2>Booking deposit</h2>
      @if (salon(); as current) {
        <p>
          @if (current.depositPercent) {
            Clients pay {{ current.depositPercent }}% of the service price once they confirm their booking.
          } @else {
            Clients do not pay a deposit.
          }
        </p>
        <form [formGroup]="form" (ngSubmit)="save(current)" class="panel">
          <label>
            Deposit (% of the service price, 0 for none)
            <input type="number" formControlName="depositPercent" required min="0" max="100" step="1">
          </label>
          <p class="muted">Applies to new bookings only.</p>
          <div class="actions">
            <button type="submit" [disabled]="form.invalid || busy()">Save deposit</button>
          </div>
          @if (saved()) { <p role="status">Deposit saved.</p> }
        </form>
      } @else {
        <p>Loading deposit…</p>
      }
    </section>
  `,
})
export class DepositAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly salon = signal<SalonRead | null>(null);
  protected readonly busy = signal(false);
  protected readonly saved = signal(false);
  protected readonly form = new FormGroup({
    depositPercent: new FormControl(0, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(100), Validators.pattern(/^\d+$/)],
    }),
  });

  constructor() {
    this.api
      .getSalon()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((salon) => this.show(salon));
  }

  protected save(salon: SalonRead): void {
    if (this.form.invalid) {
      return;
    }
    this.busy.set(true);
    this.saved.set(false);
    this.api
      .updateSalon({
        name: salon.name,
        timezone: salon.timezone,
        depositPercent: this.form.getRawValue().depositPercent,
      })
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe((updated) => {
        this.show(updated);
        this.saved.set(true);
      });
  }

  private show(salon: SalonRead): void {
    this.salon.set(salon);
    this.form.setValue({ depositPercent: salon.depositPercent });
  }
}
