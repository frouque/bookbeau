import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin, map } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { StylistAvailabilityService } from '../core/api/stylist-availability.service';
import { FeedbackCarouselComponent } from '../shared/feedback-carousel.component';
import { AvailableAppointment, getAvailableAppointments, getServiceAppointments } from './availability';

@Component({
  imports: [AsyncPipe, RouterLink, FeedbackCarouselComponent],
  template: `
    @if (pageData$ | async; as pageData) {
      <div class="interior-page stylist-detail-page">
        <header class="interior-hero team-hero">
          <div>
            <p class="eyebrow">Salon stylist</p>
            <h1>{{ pageData.schedule.stylist.displayName }}</h1>
            <p class="interior-lede">Thoughtful consultation, precise technique and a look designed to work beyond the chair.</p>
          </div>
            <a
              class="button button-light"
              routerLink="/book"
              [queryParams]="{ stylistId: pageData.schedule.stylist.id }">Book this stylist</a>
        </header>
        <section class="detail-services">
          <div class="catalog-heading">
            <p class="eyebrow dark">The menu</p>
            <h2>Services</h2>
            <p>Upcoming times shown in {{ pageData.salon.timezone }}.</p>
            <p class="availability-note">Showing the next available appointments for each service.</p>
          </div>
            <div class="catalog-list compact">
              @for (service of pageData.schedule.services; track service.id) {
                <article class="service-availability-row">
                  <div>
                    <h3>{{ service.name }}</h3>
                    <p>{{ service.durationMinutes }} min · &#36;{{ service.price }}</p>
                    @if (getServiceAppointments(pageData.appointments, service.id); as slots) {
                      @if (slots.length) {
                        <ul class="service-slot-list">
                          @for (slot of slots; track slot.key) {
                            <li>
                              <span>{{ slot.dateTimeLabel }}</span>
                              <a
                                routerLink="/book"
                                [queryParams]="{ stylistId: slot.stylistId, serviceId: slot.serviceId, startTime: slot.startTime }">
                                Book this time
                              </a>
                            </li>
                          }
                        </ul>
                      } @else {
                        <p class="no-service-slots">No available times in the next 30 days.</p>
                      }
                    }
                  </div>
                </article>
              } @empty {
                <p>No services are listed.</p>
              }
            </div>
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
              [fallbackStylistName]="pageData.schedule.stylist.displayName" />
          } @else {
            <p>No feedback has been shared.</p>
          }
        } @else {
          <p>Loading feedback…</p>
        }
        </section>
        <section class="booking-band">
          <p class="eyebrow">Ready when you are</p>
          <h2>Book with {{ pageData.schedule.stylist.displayName }}.</h2>
          <a class="button button-light" routerLink="/book" [queryParams]="{ stylistId: pageData.schedule.stylist.id }">Book now</a>
        </section>
      </div>
    } @else {
      <p>Loading stylist availability…</p>
    }
  `,
})
export class StylistDetailPageComponent {
  protected readonly api = inject(ApiService);
  private readonly availabilityApi = inject(StylistAvailabilityService);
  protected readonly stylistId = Number(inject(ActivatedRoute).snapshot.paramMap.get('id'));
  protected readonly pageData$ = forkJoin({
    salon: this.api.getSalon(),
    schedule: this.availabilityApi.getScheduleById(this.stylistId),
  }).pipe(
    map(({ salon, schedule }) => ({
      salon,
      schedule,
      appointments: getAvailableAppointments([schedule], salon.timezone),
    })),
  );
  protected readonly media$ = this.api.getStylistMedia(this.stylistId);
  protected readonly feedback$ = this.api.getStylistFeedback(this.stylistId);

  protected getServiceAppointments(
    appointments: AvailableAppointment[],
    serviceId: number,
  ): AvailableAppointment[] {
    return getServiceAppointments(appointments, serviceId);
  }
}
