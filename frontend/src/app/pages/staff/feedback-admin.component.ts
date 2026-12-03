import { AsyncPipe, JsonPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize, Observable } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { FeedbackRead } from '../../core/api/models';
import { FeedbackCarouselComponent } from '../../shared/feedback-carousel.component';

@Component({
  imports: [AsyncPipe, JsonPipe, FeedbackCarouselComponent],
  selector: 'app-feedback-admin',
  template: `
    <section>
      <h2>Feedback</h2>
      @if (feedback$ | async; as feedback) {
        @if (feedback.length) {
          @if (stylists$ | async; as stylists) {
            <app-feedback-carousel
              [entries]="feedback"
              [stylists]="stylists"
              [canDelete]="true"
              [deleteDisabled]="busy()"
              (deleteEntry)="remove($event)" />
          }
        } @else {
          <p>No feedback was returned.</p>
        }
      } @else {
        <p>Loading feedback…</p>
      }
      @if (busy()) { <p>Removing feedback…</p> }
      @if (result(); as response) { <pre>{{ response | json }}</pre> }
    </section>
  `,
})
export class FeedbackAdminComponent {
  private readonly destroyRef = inject(DestroyRef);
  private readonly api = inject(ApiService);
  protected feedback$: Observable<FeedbackRead[]> = this.api.getFeedback();
  protected readonly stylists$ = this.api.getUsers();
  protected readonly busy = signal(false);
  protected readonly result = signal<unknown>(null);
  protected remove(feedbackId: number): void {
    this.run(this.api.deleteFeedback(feedbackId), () => {
      this.feedback$ = this.api.getFeedback();
    });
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
