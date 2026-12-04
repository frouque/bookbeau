import { HttpClient, HttpHeaders, HttpParams, HttpResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { RuntimeConfigService } from '../config/runtime-config.service';
import {
  AuthResponse,
  FeedbackCreate,
  FeedbackRead,
  FeedbackUpdate,
  MediaCreate,
  MediaRead,
  MediaUpdate,
  PaymentRead,
  ReservationConfirm,
  ReservationCreate,
  ReservationPublic,
  ReservationRead,
  ReservationStatus,
  ReservationUpdate,
  SalonIn,
  SalonRead,
  ServiceIn,
  ServiceRead,
  UserCreate,
  UserLogin,
  UserPublic,
  WorkingHoursBlock,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly config = inject(RuntimeConfigService);

  getSalon(): Observable<SalonRead> {
    return this.http.get<SalonRead>(this.url(`/salons/${this.config.value.salonId}`));
  }

  updateSalon(body: SalonIn): Observable<SalonRead> {
    return this.http.put<SalonRead>(this.url(`/salons/${this.config.value.salonId}`), body);
  }

  getUsers(): Observable<UserPublic[]> {
    return this.http.get<UserPublic[]>(
      this.url(`/salons/${this.config.value.salonId}/users`),
    );
  }

  getUser(userId: number): Observable<UserPublic> {
    return this.http.get<UserPublic>(this.url(`/users/${userId}`));
  }

  getServices(): Observable<ServiceRead[]> {
    return this.http.get<ServiceRead[]>(
      this.url(`/salons/${this.config.value.salonId}/services`),
    );
  }

  getStylistServices(stylistId: number): Observable<ServiceRead[]> {
    return this.http.get<ServiceRead[]>(this.url(`/stylists/${stylistId}/services`));
  }

  getStylistWorkingHours(stylistId: number): Observable<WorkingHoursBlock[]> {
    return this.http.get<WorkingHoursBlock[]>(
      this.url(`/stylists/${stylistId}/working-hours`),
    );
  }

  setStylistWorkingHours(
    stylistId: number,
    blocks: WorkingHoursBlock[],
  ): Observable<WorkingHoursBlock[]> {
    return this.http.put<WorkingHoursBlock[]>(
      this.url(`/stylists/${stylistId}/working-hours`),
      blocks,
    );
  }

  createService(body: ServiceIn): Observable<ServiceRead> {
    return this.http.post<ServiceRead>(this.url('/services'), body);
  }

  updateService(serviceId: number, body: ServiceIn): Observable<ServiceRead> {
    return this.http.put<ServiceRead>(this.url(`/services/${serviceId}`), body);
  }

  deleteService(serviceId: number): Observable<void> {
    return this.http.delete<void>(this.url(`/services/${serviceId}`));
  }

  setStylistServices(stylistId: number, serviceIds: number[]): Observable<ServiceRead[]> {
    return this.http.put<ServiceRead[]>(
      this.url(`/stylists/${stylistId}/services`),
      { serviceIds },
    );
  }

  getFeedback(): Observable<FeedbackRead[]> {
    return this.http.get<FeedbackRead[]>(
      this.url(`/salons/${this.config.value.salonId}/feedback`),
    );
  }

  getStylistFeedback(stylistId: number): Observable<FeedbackRead[]> {
    return this.http.get<FeedbackRead[]>(this.url(`/stylists/${stylistId}/feedback`));
  }

  createFeedback(body: FeedbackCreate): Observable<FeedbackRead> {
    return this.http.post<FeedbackRead>(
      this.url(`/salons/${this.config.value.salonId}/feedback`),
      body,
    );
  }

  updateFeedback(feedbackId: number, body: FeedbackUpdate): Observable<FeedbackRead> {
    return this.http.put<FeedbackRead>(this.url(`/feedback/${feedbackId}`), body);
  }

  deleteFeedback(feedbackId: number): Observable<void> {
    return this.http.delete<void>(this.url(`/feedback/${feedbackId}`));
  }

  getMedia(): Observable<MediaRead[]> {
    return this.http.get<MediaRead[]>(
      this.url(`/salons/${this.config.value.salonId}/media`),
    );
  }

  getStylistMedia(stylistId: number): Observable<MediaRead[]> {
    return this.http.get<MediaRead[]>(this.url(`/stylists/${stylistId}/media`));
  }

  createMedia(body: MediaCreate): Observable<MediaRead> {
    return this.http.post<MediaRead>(this.url('/media'), body);
  }

  updateMedia(mediaId: number, body: MediaUpdate): Observable<MediaRead> {
    return this.http.put<MediaRead>(this.url(`/media/${mediaId}`), body);
  }

  deleteMedia(mediaId: number): Observable<void> {
    return this.http.delete<void>(this.url(`/media/${mediaId}`));
  }

  getStylistReservations(stylistId: number): Observable<ReservationPublic[]> {
    return this.http.get<ReservationPublic[]>(
      this.url(`/stylists/${stylistId}/reservations`),
    );
  }

  getReservations(status?: ReservationStatus): Observable<ReservationRead[]> {
    let params = new HttpParams();
    if (status) {
      params = params.set('status', status);
    }
    return this.http.get<ReservationRead[]>(
      this.url(`/salons/${this.config.value.salonId}/reservations`),
      { params },
    );
  }

  createReservation(
    body: ReservationCreate,
    idempotencyKey: string,
  ): Observable<HttpResponse<ReservationRead>> {
    return this.http.post<ReservationRead>(this.url('/reservations'), body, {
      headers: new HttpHeaders({ 'Idempotency-Key': idempotencyKey }),
      observe: 'response',
    });
  }

  confirmReservation(
    reservationId: number,
    body: ReservationConfirm,
  ): Observable<ReservationRead> {
    return this.http.post<ReservationRead>(
      this.url(`/reservations/${reservationId}/confirm`),
      body,
    );
  }

  getPayment(reservationId: number): Observable<PaymentRead> {
    return this.http.get<PaymentRead>(this.url(`/reservations/${reservationId}/payment`));
  }

  updateReservation(
    reservationId: number,
    body: ReservationUpdate,
    version: number,
  ): Observable<ReservationRead> {
    return this.http.put<ReservationRead>(
      this.url(`/reservations/${reservationId}`),
      body,
      { headers: new HttpHeaders({ 'If-Match': String(version) }) },
    );
  }

  deleteReservation(reservationId: number, version: number): Observable<void> {
    return this.http.delete<void>(this.url(`/reservations/${reservationId}`), {
      headers: new HttpHeaders({ 'If-Match': String(version) }),
    });
  }

  login(body: UserLogin): Observable<AuthResponse> {
    return this.http.post<AuthResponse>(this.url('/users/login'), body);
  }

  signup(body: UserCreate): Observable<AuthResponse> {
    return this.http.post<AuthResponse>(this.url('/users/signup'), body);
  }

  private url(path: string): string {
    return `${this.config.value.apiBaseUrl.replace(/\/$/, '')}${path}`;
  }
}
