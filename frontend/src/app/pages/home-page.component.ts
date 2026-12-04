import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { shareReplay } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { FeedbackCarouselComponent } from '../shared/feedback-carousel.component';

@Component({
  imports: [AsyncPipe, RouterLink, FeedbackCarouselComponent],
  template: `
    @if (salon$ | async; as salon) {
      <div class="home-page">
        @if (media$ | async; as media) {
          <section class="hero" [style.background-image]="media.length ? 'linear-gradient(90deg, rgba(35,20,27,.78) 0%, rgba(35,20,27,.42) 58%, rgba(35,20,27,.12) 100%), url(' + media[0].url + ')' : 'linear-gradient(120deg, #754255, #532c3b)'">
            <div class="hero-copy">
              <p class="eyebrow">Salon &amp; Studio · Established 2026</p>
              <h1>{{ salon.name }}</h1>
              <p class="hero-lede">Considered cuts, dimensional color and finishing work, shaped around you.</p>
              <p class="hero-meta">Appointments shown in {{ salon.timezone }} time.</p>
              <div class="hero-actions">
                <a class="button button-light" routerLink="/book">Book an appointment</a>
                <a class="text-link" routerLink="/services">Explore services</a>
              </div>
            </div>
          </section>

          <section class="editorial-section">
            @if (media.length > 1) {
              <img class="editorial-image" [src]="media[1].url" [alt]="media[1].caption || 'Inside the salon'">
            } @else {
              <div class="editorial-placeholder"></div>
            }
            <div class="editorial-copy">
              <p class="eyebrow dark">The experience</p>
              <h2>Personal attention, from consultation to finish.</h2>
              <p>Our stylists pair technical precision with a warm, unrushed approach. Every appointment begins with listening and ends with a look that feels entirely your own.</p>
              <a class="text-link dark-link" routerLink="/stylists">Meet the team</a>
            </div>
          </section>

          <section class="craft-section">
            <div class="craft-heading">
              <p class="eyebrow">The craft</p>
              <h2>Signature services</h2>
              @if (services$ | async; as services) {
                <p>Curated appointments by our experienced salon team.</p>
              }
            </div>
            @if (services$ | async; as services) {
              <div class="service-list">
                @for (service of services.slice(0, 4); track service.id) {
                  <article>
                    <h3>{{ service.name }}</h3>
                    <p>{{ service.description || 'Tailored service from our salon team.' }}</p>
                    <a routerLink="/services">View <span aria-hidden="true">→</span></a>
                    <strong>&#36;{{ service.price }}</strong>
                  </article>
                } @empty {
                  <p>No services are listed.</p>
                }
              </div>
            }
            <a class="button button-outline" routerLink="/services">Full menu &amp; pricing</a>
          </section>

          <section class="gallery-section">
            <div class="section-heading">
              <div>
                <p class="eyebrow dark">In the chair</p>
                <h2>From the salon floor</h2>
              </div>
              <a class="text-link dark-link" routerLink="/feedback">Guest feedback</a>
            </div>
            <div class="gallery-grid">
              @for (post of media; track post.id) {
                <figure [class.gallery-wide]="post.id === media[0].id">
                  <img [src]="post.url" [alt]="post.caption || 'Salon gallery image'" loading="lazy">
                  @if (post.caption) {
                    <figcaption>{{ post.caption }}</figcaption>
                  }
                </figure>
              } @empty {
                <p>No media has been shared.</p>
              }
            </div>
          </section>

          <section class="team-section">
            <div class="team-heading">
              <p class="eyebrow dark">The house</p>
              <h2>Meet the team</h2>
            </div>
            @if (users$ | async; as users) {
              <div class="team-grid">
                @for (user of users; track user.id) {
                  @if (user.role === 'stylist') {
                    <article>
                      <div class="team-monogram">{{ user.displayName.charAt(0) }}</div>
                      <h3>{{ user.displayName }}</h3>
                      <p>Stylist</p>
                      <a [routerLink]="['/stylists', user.id]">View profile</a>
                    </article>
                  }
                }
              </div>
            }
          </section>

          @if (feedback$ | async; as feedback) {
            @if (feedback.length) {
              <section class="feedback-section">
                <p class="eyebrow dark">Kind words</p>
                @if (users$ | async; as stylists) {
                  <app-feedback-carousel [entries]="feedback" [stylists]="stylists" />
                }
              </section>
            }
          }

          <section class="booking-band">
            <p class="eyebrow">Ready when you are</p>
            <h2>Make your next appointment.</h2>
            <a class="button button-light" routerLink="/book">Book now</a>
          </section>
        }
      </div>
    } @else {
      <p>Loading salon information…</p>
    }
  `,
})
export class HomePageComponent {
  protected readonly api = inject(ApiService);
  protected readonly salon$ = this.api.getSalon();
  protected readonly media$ = this.api.getMedia();
  protected readonly feedback$ = this.api.getFeedback();
  protected readonly services$ = this.api.getServices();
  protected readonly users$ = this.api.getUsers().pipe(
    shareReplay({ bufferSize: 1, refCount: true }),
  );
}
