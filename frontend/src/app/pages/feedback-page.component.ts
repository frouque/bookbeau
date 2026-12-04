import { AsyncPipe } from '@angular/common';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize, shareReplay } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { FeedbackCreate, FeedbackRead } from '../core/api/models';
import { FeedbackCarouselComponent } from '../shared/feedback-carousel.component';

@Component({
  imports: [AsyncPipe, ReactiveFormsModule, FeedbackCarouselComponent],
  template: `
    <div class="interior-page feedback-page">
      <header class="feedback-hero">
        <p class="eyebrow">Guest experience</p>
        <h1>We value your opinion.</h1>
      </header>
      <section class="feedback-form-wrap">
        <form [formGroup]="form" (ngSubmit)="submit()" class="feedback-card">
          <label class="rating-label">
            How would you rate your overall experience?
            <span class="star-rating" aria-label="Choose a rating">
              @for (star of [1, 2, 3, 4, 5]; track star) {
                <button
                  type="button"
                  class="star"
                  [class.selected]="form.controls.rating.value >= star"
                  [attr.aria-label]="star + ' stars'"
                  (click)="setRating(star)">★</button>
              }
            </span>
          </label>
          <label class="comment-field">
            Kindly take a moment to tell us what you think.
            <textarea formControlName="comment" maxlength="2000"></textarea>
          </label>
          <div class="feedback-details">
            <label>Author name <input formControlName="authorName" maxlength="100" placeholder="Optional"></label>
            <label>
              About
              <select formControlName="stylistId">
                <option [ngValue]="null">The salon</option>
                @if (stylists$ | async; as stylists) {
                  @for (stylist of stylists; track stylist.id) {
                    @if (stylist.role === 'stylist') {
                      <option [ngValue]="stylist.id">{{ stylist.displayName }}</option>
                    }
                  }
                }
              </select>
            </label>
          </div>
          <button class="feedback-submit" type="submit" [disabled]="form.invalid || busy()">
            {{ busy() ? 'Sending…' : 'Share my feedback' }}
          </button>
        </form>
        @if (result()) {
          <p class="feedback-success" role="status">Thank you — your feedback has been shared.</p>
        }
      </section>
      <section class="feedback-section recent-feedback">
        <p class="eyebrow dark">Kind words</p>
        @if (feedback$ | async; as feedback) {
          @if (feedback.length) {
            @if (stylists$ | async; as stylists) {
              <app-feedback-carousel [entries]="feedback" [stylists]="stylists" />
            }
          } @else {
            <p>No feedback has been shared.</p>
          }
        } @else {
          <p>Loading feedback…</p>
        }
      </section>
    </div>
  `,
})
export class FeedbackPageComponent {
  private readonly destroyRef = inject(DestroyRef);
  protected readonly api = inject(ApiService);
  protected readonly stylists$ = this.api.getUsers().pipe(
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  protected feedback$ = this.api.getFeedback();
  protected readonly busy = signal(false);
  protected readonly result = signal<FeedbackRead | null>(null);
  protected readonly form = new FormGroup({
    authorName: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(100)] }),
    rating: new FormControl(5, { nonNullable: true, validators: [Validators.required, Validators.min(1), Validators.max(5)] }),
    comment: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(2000)] }),
    stylistId: new FormControl<number | null>(null),
  });

  protected setRating(rating: number): void {
    this.form.controls.rating.setValue(rating);
  }

  protected submit(): void {
    if (this.form.invalid) {
      return;
    }
    const value = this.form.getRawValue();
    const body: FeedbackCreate = {
      authorName: value.authorName || null,
      rating: value.rating,
      comment: value.comment || null,
      stylistId: value.stylistId,
    };
    this.result.set(null);
    this.busy.set(true);
    this.api
      .createFeedback(body)
      .pipe(
        takeUntilDestroyed(this.destroyRef),
        finalize(() => this.busy.set(false)),
      )
      .subscribe((response) => {
        this.result.set(response);
        // Cleared so that a second click can't post the same feedback twice.
        this.form.reset();
        this.feedback$ = this.api.getFeedback();
      });
  }
}
