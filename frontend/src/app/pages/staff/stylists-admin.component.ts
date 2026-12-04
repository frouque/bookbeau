import { Component, DestroyRef, inject, output, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { UserPublic } from '../../core/api/models';

@Component({
  imports: [ReactiveFormsModule],
  selector: 'app-stylists-admin',
  template: `
    <section>
      <h2>Stylists</h2>
      <form [formGroup]="form" (ngSubmit)="create()" class="panel">
        <h3>Add a stylist account</h3>
        <label>Name <input formControlName="displayName" required maxlength="100" autocomplete="off"></label>
        <label>Email <input type="email" formControlName="email" required autocomplete="off"></label>
        <label>
          Starting password (at least 8 characters)
          <input type="password" formControlName="password" required minlength="8" maxlength="128" autocomplete="new-password">
        </label>
        <div class="actions">
          <button type="submit" [disabled]="form.invalid || busy()">Create account</button>
        </div>
        @if (account(); as user) {
          <p role="status">
            {{ user.displayName }} can now log in. To take bookings, they need services (below) and
            working hours (on the Account page).
          </p>
        }
      </form>
    </section>
  `,
})
export class StylistsAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  readonly created = output<void>();
  protected readonly busy = signal(false);
  protected readonly account = signal<UserPublic | null>(null);
  protected readonly form = new FormGroup({
    displayName: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.maxLength(100)] }),
    email: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.email] }),
    password: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(8), Validators.maxLength(128)] }),
  });

  protected create(): void {
    if (this.form.invalid) {
      return;
    }
    this.busy.set(true);
    this.account.set(null);
    // The response holds a token for the new stylist; the owner stays logged in as themselves.
    this.api
      .signup(this.form.getRawValue())
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe(({ user }) => {
        this.account.set(user);
        this.form.reset();
        this.created.emit();
      });
  }
}
