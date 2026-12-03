import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { ApiService } from '../core/api/api.service';
import { FeedbackCarouselComponent } from '../shared/feedback-carousel.component';
import { SalonDatePipe } from '../shared/salon-date.pipe';

@Component({
  imports: [AsyncPipe, RouterLink, SalonDatePipe, FeedbackCarouselComponent],
  template: `
    @if (stylist$ | async; as stylist) {
      <div class="interior-page stylist-detail-page">
        <header class="interior-hero team-hero">
          <div>
            <p class="eyebrow">Salon stylist</p>
            <h1>{{ stylist.displayName }}</h1>
            <p class="interior-lede">Thoughtful consultation, precise technique and a look designed to work beyond the chair.</p>
          </div>
          <a class="button button-light" routerLink="/book">Book this stylist</a>
        </header>
        <section class="detail-services">
          <div class="catalog-heading">
            <p class="eyebrow dark">The menu</p>
            <h2>Services</h2>
          </div>
          @if (services$ | async; as services) {
            <div class="catalog-list compact">
              @for (service of services; track service.id) {
                <article>
                  <div><h3>{{ service.name }}</h3></div>
                  <p class="catalog-duration">{{ service.durationMinutes }} min</p>
                  <strong>{{ service.price }}</strong>
                </article>
              } @empty {
                <p>No services are listed.</p>
              }
            </div>
          } @else {
            <p>Loading services…</p>
          }
        </section>
        <section class="gallery-section detail-gallery">
          <div class="section-heading">
            <div><p class="eyebrow dark">In the chair</p><h2>Recent work</h2></div>
          </div>
        @if (media$ | async; as media) {
          <div class="gallery-grid">
            @for (post of media; track post.id) {
              <figure><img [src]="post.url" [alt]="post.caption || 'Stylist work'"><figcaption>{{ post.caption }}</figcaption></figure>
            } @empty {
              <p>No gallery posts.</p>
            }
          </div>
        } @else {
          <p>Loading gallery…</p>
        }
        </section>
        <section class="feedback-section detail-feedback">
          <p class="eyebrow dark">Kind words</p>
        @if (feedback$ | async; as feedback) {
          @if (feedback.length) {
            <app-feedback-carousel
              [entries]="feedback"
              [fallbackStylistName]="stylist.displayName" />
          } @else {
            <p>No feedback has been shared.</p>
          }
        } @else {
          <p>Loading feedback…</p>
        }
        </section>
        <section class="detail-reservations">
          <div class="catalog-heading"><p class="eyebrow dark">Availability</p><h2>Current reservations</h2></div>
        @if (reservations$ | async; as reservations) {
          @if (salon$ | async; as salon) {
            @for (reservation of reservations; track reservation.id) {
              <p class="reservation-row">{{ reservation.startTime | salonDate: salon.timezone }} · {{ reservation.status }}</p>
            } @empty {
              <p>No reservations are listed.</p>
            }
          }
        } @else {
          <p>Loading reservations…</p>
        }
        </section>
        <section class="booking-band">
          <p class="eyebrow">Ready when you are</p>
          <h2>Book with {{ stylist.displayName }}.</h2>
          <a class="button button-light" routerLink="/book">Book now</a>
        </section>
      </div>
    } @else {
      <p>Loading stylist…</p>
    }
  `,
})
export class StylistDetailPageComponent {
  protected readonly api = inject(ApiService);
  protected readonly stylistId = Number(inject(ActivatedRoute).snapshot.paramMap.get('id'));
  protected readonly stylist$ = this.api.getUser(this.stylistId);
  protected readonly services$ = this.api.getStylistServices(this.stylistId);
  protected readonly media$ = this.api.getStylistMedia(this.stylistId);
  protected readonly feedback$ = this.api.getStylistFeedback(this.stylistId);
  protected readonly reservations$ = this.api.getStylistReservations(this.stylistId);
  protected readonly salon$ = this.api.getSalon();
}
