import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Observable } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { ServiceRead } from '../core/api/models';

@Component({
  imports: [AsyncPipe, FormsModule, RouterLink],
  template: `
    <div class="interior-page services-page">
      <header class="interior-hero">
        <div>
          <p class="eyebrow">The menu</p>
          <h1>Services &amp; Pricing</h1>
          <p class="interior-lede">Every service begins with a consultation. Haircut prices are set by the stylist; color and grooming start at the prices shown.</p>
        </div>
        <div class="interior-hero-aside">
          <strong>4.9★</strong>
          <span>Guest-rated · {{ (salon$ | async)?.timezone || 'local' }} appointments</span>
        </div>
      </header>
      <section class="catalog-section">
        <div class="catalog-heading">
          <p class="eyebrow dark">Salon catalog</p>
          <h2>Tailored by our team</h2>
          @if (salon$ | async; as salon) {
            <p>Appointments shown in {{ salon.timezone }} time.</p>
          }
        </div>
      @if (services$ | async; as services) {
        <div class="catalog-list">
          @for (service of services; track service.id) {
            <article>
              <div>
                <h3>{{ service.name }}</h3>
                <p>{{ service.description || 'A considered service tailored to you.' }}</p>
              </div>
              <p class="catalog-duration">{{ service.durationMinutes }} min</p>
              <strong>{{ service.price }}</strong>
              <a routerLink="/book" [queryParams]="{ serviceId: service.id }">Book</a>
            </article>
          } @empty {
            <p>No services are listed.</p>
          }
        </div>
      } @else {
        <p>Loading services…</p>
      }
      </section>
      <section class="stylist-catalog-section">
        <div class="catalog-heading">
          <p class="eyebrow dark">By appointment</p>
          <h2>Services by stylist</h2>
        </div>
        <label class="select-field">
          Select a stylist
          <select [(ngModel)]="selectedStylistId" (ngModelChange)="loadStylistServices($event)">
            <option [ngValue]="null">Choose a stylist</option>
            @if (users$ | async; as users) {
              @for (user of users; track user.id) {
                @if (user.role === 'stylist') {
                  <option [ngValue]="user.id">{{ user.displayName }}</option>
                }
              }
            }
          </select>
        </label>
        @if (stylistServices$ | async; as services) {
          <div class="catalog-list compact">
            @for (service of services; track service.id) {
              <article>
                <div><h3>{{ service.name }}</h3></div>
                <p class="catalog-duration">{{ service.durationMinutes }} min</p>
                <strong>{{ service.price }}</strong>
              </article>
            } @empty {
              <p>This stylist has no listed services.</p>
            }
          </div>
        } @else if (selectedStylistId !== null) {
          <p>Loading stylist services…</p>
        }
      </section>
      <section class="booking-band">
        <p class="eyebrow">Choose your appointment</p>
        <h2>Book at the salon.</h2>
        <a class="button button-light" routerLink="/book">Book now</a>
      </section>
    </div>
  `,
})
export class ServicesPageComponent {
  protected readonly api = inject(ApiService);
  protected readonly salon$ = this.api.getSalon();
  protected readonly services$ = this.api.getServices();
  protected readonly users$ = this.api.getUsers();
  protected selectedStylistId: number | null = null;
  protected stylistServices$?: Observable<ServiceRead[]>;

  protected loadStylistServices(stylistId: number | null): void {
    this.stylistServices$ = stylistId === null ? undefined : this.api.getStylistServices(stylistId);
  }
}
