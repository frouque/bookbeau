import { inject, Injectable } from '@angular/core';
import { forkJoin, Observable, of, switchMap, map } from 'rxjs';
import { ApiService } from './api.service';
import {
  ReservationPublic,
  ServiceRead,
  UserPublic,
  WorkingHoursBlock,
} from './models';

export interface StylistSchedule {
  stylist: UserPublic;
  services: ServiceRead[];
  workingHours: WorkingHoursBlock[];
  busySlots: ReservationPublic[];
}

@Injectable({ providedIn: 'root' })
export class StylistAvailabilityService {
  private readonly api = inject(ApiService);

  getSchedule(stylist: UserPublic): Observable<StylistSchedule> {
    return forkJoin({
      services: this.api.getStylistServices(stylist.id),
      workingHours: this.api.getStylistWorkingHours(stylist.id),
      busySlots: this.api.getStylistReservations(stylist.id),
    }).pipe(map((schedule) => ({ stylist, ...schedule })));
  }

  getScheduleById(stylistId: number): Observable<StylistSchedule> {
    return this.api.getUser(stylistId).pipe(switchMap((stylist) => this.getSchedule(stylist)));
  }

  getSchedules(stylists: UserPublic[]): Observable<StylistSchedule[]> {
    return stylists.length ? forkJoin(stylists.map((stylist) => this.getSchedule(stylist))) : of([]);
  }
}
