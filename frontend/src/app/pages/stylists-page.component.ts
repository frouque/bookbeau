import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ApiService } from '../core/api/api.service';

@Component({
  imports: [AsyncPipe, RouterLink],
  template: `
    <div class="interior-page team-page">
      <header class="interior-hero team-hero">
        <div>
          <p class="eyebrow">The house</p>
          <h1>Meet the Team</h1>
          <p class="interior-lede">A different perspective for every appointment, united by thoughtful consultation and precise craft.</p>
        </div>
      </header>
      @if (users$ | async; as users) {
        <section class="team-directory">
          <div class="team-grid">
            @for (user of users; track user.id) {
              @if (user.role === 'stylist') {
                <article>
                  <div class="team-monogram">{{ user.displayName.charAt(0) }}</div>
                  <h2>{{ user.displayName }}</h2>
                  <p>Salon Stylist</p>
                  <a [routerLink]="['/stylists', user.id]">View profile &amp; work</a>
                </article>
              }
            }
          </div>
        </section>
      } @else {
        <section class="team-directory"><p>Loading stylists…</p></section>
      }
      <section class="booking-band">
        <p class="eyebrow">Find your stylist</p>
        <h2>Make it personal.</h2>
        <a class="button button-light" routerLink="/book">Book an appointment</a>
      </section>
    </div>
  `,
})
export class StylistsPageComponent {
  protected readonly api = inject(ApiService);
  protected readonly users$ = this.api.getUsers();
}
