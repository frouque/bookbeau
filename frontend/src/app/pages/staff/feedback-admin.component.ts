import { AsyncPipe } from '@angular/common';
import { Component, DestroyRef, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { FeedbackRead, UserPublic } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';
import { FeedbackCarouselComponent } from '../../shared/feedback-carousel.component';

@Component({
  imports: [AsyncPipe, FeedbackCarouselComponent],
  selector: 'app-feedback-admin',
  template: `
    <section>
      <h2>Feedback</h2>
      @if (!auth.isOwner()) {
        <p class="muted">You can only delete feedback about you.</p>
      }
      @if (feedback$ | async; as feedback) {
        @if (feedback.length) {
          <app-feedback-carousel
            [entries]="feedback"
            [stylists]="staff()"
            [canDelete]="canDelete"
            [deleteDisabled]="busy()"
            (deleteEntry)="remove($event)" />
        } @else {
          <p>No feedback was returned.</p>
        }
      } @else {
        <p>Loading feedback…</p>
      }
      @if (busy()) { <p>Removing feedback…</p> }
      @if (message(); as text) { <p role="status">{{ text }}</p> }
    </section>
  `,
})
export class FeedbackAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);
  readonly staff = input.required<UserPublic[]>();
  protected feedback$: Observable<FeedbackRead[]> = this.api.getFeedback();
  protected readonly busy = signal(false);
  protected readonly message = signal<string | null>(null);
  protected readonly canDelete = (entry: FeedbackRead): boolean =>
    this.auth.canManage(entry.stylistId);

  protected remove(feedbackId: number): void {
    this.busy.set(true);
    this.message.set(null);
    this.api
      .deleteFeedback(feedbackId)
      .pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.busy.set(false)))
      .subscribe(() => {
        this.message.set('Feedback deleted.');
        this.feedback$ = this.api.getFeedback();
      });
  }
}
