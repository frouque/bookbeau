import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { FeedbackRead, UserPublic } from '../core/api/models';

@Component({
  selector: 'app-feedback-carousel',
  template: `
    <div class="feedback-carousel" aria-live="polite">
      @if (currentEntry; as entry) {
        @if (entries.length > 1) {
          <button type="button" class="feedback-arrow" aria-label="Previous feedback" (click)="previous()">←</button>
        }
        <blockquote>
          <p>“{{ entry.comment || 'An exceptional salon experience.' }}”</p>
          <cite>{{ entry.authorName || 'Guest' }} · {{ entry.rating }}★</cite>
          <span class="feedback-for">For {{ targetName }}</span>
        </blockquote>
        @if (entries.length > 1) {
          <button type="button" class="feedback-arrow" aria-label="Next feedback" (click)="next()">→</button>
        }
        @if (canDelete(entry)) {
          <button
            type="button"
            class="feedback-delete"
            [disabled]="deleteDisabled"
            (click)="deleteEntry.emit(entry.id)">Delete feedback</button>
        }
      }
    </div>
    @if (entries.length > 1) {
      <p class="feedback-position">{{ index + 1 }} / {{ entries.length }}</p>
    }
  `,
})
export class FeedbackCarouselComponent implements OnChanges {
  @Input() entries: FeedbackRead[] = [];
  @Input() stylists: UserPublic[] = [];
  @Input() fallbackStylistName: string | null = null;
  @Input() canDelete: (entry: FeedbackRead) => boolean = () => false;
  @Input() deleteDisabled = false;
  @Output() readonly deleteEntry = new EventEmitter<number>();

  protected index = 0;

  protected get currentEntry(): FeedbackRead | undefined {
    return this.entries[this.index];
  }

  protected get targetName(): string {
    const stylistId = this.currentEntry?.stylistId;
    if (stylistId == null) {
      return 'the salon';
    }
    return (
      this.stylists.find((stylist) => stylist.id === stylistId)?.displayName ??
      this.fallbackStylistName ??
      'a stylist'
    );
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['entries'] && this.index >= this.entries.length) {
      this.index = Math.max(0, this.entries.length - 1);
    }
  }

  protected previous(): void {
    this.index = (this.index - 1 + this.entries.length) % this.entries.length;
  }

  protected next(): void {
    this.index = (this.index + 1) % this.entries.length;
  }
}
