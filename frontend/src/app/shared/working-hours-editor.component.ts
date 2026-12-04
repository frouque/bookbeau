import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormArray, FormControl, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { UserPublic, WorkingHoursBlock } from '../core/api/models';
import { AuthService } from '../core/auth/auth.service';

/** Staff edit their own weekly hours; the owner can pick anyone in the salon. */
@Component({
  imports: [FormsModule, ReactiveFormsModule],
  selector: 'app-working-hours-editor',
  template: `
    <article class="account-card">
      <p class="eyebrow dark">Working hours</p>
      @if (auth.isOwner()) {
        <label>
          Staff member
          <select [ngModel]="userId()" (ngModelChange)="load($event)">
            @for (user of staff(); track user.id) {
              <option [ngValue]="user.id">{{ user.displayName }}</option>
            }
          </select>
        </label>
      }
      <p class="muted">
        Clients can only book within these hours, in the salon's time zone. Add two lines for the
        same day to leave a break.
      </p>
      <form [formGroup]="form" (ngSubmit)="save()">
        @for (row of blocks.controls; track row) {
          <div class="working-hours-row" [formGroup]="row">
            <select formControlName="weekday" aria-label="Day">
              @for (day of days; track day) {
                <option [ngValue]="$index">{{ day }}</option>
              }
            </select>
            <input type="time" formControlName="startTime" aria-label="From" required>
            <span>to</span>
            <input type="time" formControlName="endTime" aria-label="Until" required>
            <button type="button" (click)="remove($index)">Remove</button>
          </div>
        } @empty {
          @if (!busy()) { <p>No working hours, so clients can't book.</p> }
        }
        <div class="actions">
          <button type="button" [disabled]="busy()" (click)="add()">Add hours</button>
          <button type="submit" [disabled]="form.invalid || busy()">Save hours</button>
        </div>
        @if (saved()) { <p role="status">Working hours saved.</p> }
      </form>
    </article>
  `,
})
export class WorkingHoursEditorComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);
  protected readonly days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  protected readonly staff = signal<UserPublic[]>([]);
  protected readonly userId = signal(this.auth.user()?.id ?? 0);
  protected readonly busy = signal(false);
  protected readonly saved = signal(false);
  protected readonly blocks = new FormArray<ReturnType<typeof createRow>>([]);
  protected readonly form = new FormGroup({ blocks: this.blocks });

  constructor() {
    if (this.auth.isOwner()) {
      this.api
        .getUsers()
        .pipe(takeUntilDestroyed(this.destroyRef))
        .subscribe((staff) => this.staff.set(staff));
    }
    this.load(this.userId());
  }

  protected load(userId: number): void {
    this.userId.set(userId);
    this.saved.set(false);
    this.busy.set(true);
    this.blocks.clear();
    this.api
      .getStylistWorkingHours(userId)
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe((hours) => {
        // Ignore the answer for someone who is no longer selected.
        if (userId === this.userId()) {
          this.show(hours);
        }
      });
  }

  protected add(): void {
    const last = this.blocks.controls.at(-1)?.getRawValue();
    this.blocks.push(
      createRow({
        weekday: last ? (last.weekday + 1) % 7 : 0,
        startTime: last?.startTime ?? '09:00',
        endTime: last?.endTime ?? '17:00',
      }),
    );
    this.saved.set(false);
  }

  protected remove(index: number): void {
    this.blocks.removeAt(index);
    this.saved.set(false);
  }

  protected save(): void {
    if (this.form.invalid) {
      return;
    }
    this.busy.set(true);
    this.saved.set(false);
    this.api
      .setStylistWorkingHours(this.userId(), this.blocks.getRawValue())
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe((hours) => {
        this.show(hours);
        this.saved.set(true);
      });
  }

  private show(hours: WorkingHoursBlock[]): void {
    this.blocks.clear();
    for (const block of hours) {
      this.blocks.push(createRow(block));
    }
  }
}

function createRow(block: WorkingHoursBlock) {
  return new FormGroup({
    weekday: new FormControl(block.weekday, { nonNullable: true }),
    // The API answers 09:00:00, the time input wants 09:00.
    startTime: new FormControl(block.startTime.slice(0, 5), { nonNullable: true, validators: [Validators.required] }),
    endTime: new FormControl(block.endTime.slice(0, 5), { nonNullable: true, validators: [Validators.required] }),
  });
}
