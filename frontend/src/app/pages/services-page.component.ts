import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { forkJoin, map, Observable, shareReplay } from 'rxjs';
import { ApiService } from '../core/api/api.service';
import { StylistAvailabilityService, StylistSchedule } from '../core/api/stylist-availability.service';
import { AvailableAppointment, getAvailableAppointments, getServiceAppointments } from './availability';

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
          @if (rating$ | async; as rating) { <strong>{{ rating }}★</strong> }
          <span>{{ (rating$ | async) ? 'Guest-rated · ' : '' }}{{ (salon$ | async)?.timezone || 'local' }} appointments</span>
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
              <strong>&#36;{{ service.price }}</strong>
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
          <p>Upcoming times shown in salon local time.</p>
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
        @if (stylistAvailability$ | async; as availability) {
          <p class="availability-note">
            Showing upcoming appointments in {{ availability.timeZone }} time.
          </p>
          <div class="catalog-list compact">
            @for (service of availability.schedule.services; track service.id) {
              <article class="service-availability-row">
                <div>
                  <h3>{{ service.name }}</h3>
                  <p>{{ service.durationMinutes }} min · &#36;{{ service.price }}</p>
                  @if (getServiceAppointments(availability.appointments, service.id); as slots) {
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
  private readonly availabilityApi = inject(StylistAvailabilityService);
  protected readonly salon$ = this.api.getSalon();
  protected readonly services$ = this.api.getServices();
  protected readonly users$ = this.api.getUsers();
  /** The average of the salon's feedback, or null without any. */
  protected readonly rating$ = this.api.getFeedback().pipe(
    map((entries) =>
      entries.length
        ? (entries.reduce((sum, entry) => sum + entry.rating, 0) / entries.length).toFixed(1)
        : null,
    ),
    shareReplay({ bufferSize: 1, refCount: true }),
  );
  protected selectedStylistId: number | null = null;
  protected stylistAvailability$?: Observable<{
    schedule: StylistSchedule;
    appointments: AvailableAppointment[];
    timeZone: string;
  }>;

  protected loadStylistServices(stylistId: number | null): void {
    this.stylistAvailability$ =
      stylistId === null
        ? undefined
        : forkJoin({
            schedule: this.availabilityApi.getScheduleById(stylistId),
            salon: this.api.getSalon(),
          }).pipe(
            map(({ schedule, salon }) => ({
              schedule,
              appointments: getAvailableAppointments([schedule], salon.timezone),
              timeZone: salon.timezone,
            })),
          );
  }

  protected getServiceAppointments(
    appointments: AvailableAppointment[],
    serviceId: number,
  ): AvailableAppointment[] {
    return getServiceAppointments(appointments, serviceId);
  }
}
