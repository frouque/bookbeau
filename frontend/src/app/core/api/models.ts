export type UserRole = 'owner' | 'stylist';

export type ReservationStatus =
  | 'pending_verification'
  | 'confirmed'
  | 'completed'
  | 'cancelled'
  | 'expired';

export interface SalonRead {
  id: number;
  name: string;
  timezone: string;
  depositPercent: number;
}

export type SalonIn = Omit<SalonRead, 'id'>;

export interface UserPublic {
  id: number;
  salonId: number;
  displayName: string;
  role: UserRole;
}

export interface UserRead extends UserPublic {
  email: string;
  createdAt: string;
}

export interface AuthResponse {
  accessToken: string;
  tokenType: string;
  user: UserRead;
}

export interface UserCreate {
  email: string;
  password: string;
  displayName: string;
}

export interface UserLogin {
  email: string;
  password: string;
}

export interface ServiceIn {
  name: string;
  description?: string | null;
  durationMinutes: number;
  price: string | number;
}

export interface ServiceRead extends ServiceIn {
  id: number;
  price: string;
}

export interface WorkingHoursBlock {
  weekday: number;
  startTime: string;
  endTime: string;
}

export interface FeedbackCreate {
  authorName?: string | null;
  rating: number;
  comment?: string | null;
  stylistId?: number | null;
}

export interface FeedbackRead extends FeedbackCreate {
  id: number;
  createdAt: string;
}

export interface FeedbackUpdate {
  authorName?: string | null;
  rating: number;
  comment?: string | null;
}

export interface MediaCreate {
  url: string;
  caption?: string | null;
  stylistId?: number | null;
}

export interface MediaRead extends MediaCreate {
  id: number;
  createdAt: string;
}

export interface MediaUpdate {
  url: string;
  caption?: string | null;
}

export interface Contact {
  type: 'phone';
  value: string;
}

export interface ReservationCreate {
  stylistId: number;
  serviceId: number;
  startTime: string;
  customerName: string;
  contact: Contact;
}

export interface ReservationConfirm {
  code?: string | null;
}

export interface ReservationPublic {
  id: number;
  stylistId: number;
  serviceId: number | null;
  startTime: string;
  endTime: string;
  status: ReservationStatus;
}

export interface ReservationRead extends ReservationPublic {
  salonId: number;
  customerName: string;
  contact: Contact;
  expiresAt: string | null;
  version: number;
  createdAt: string;
  smsFailed: boolean;
  payment: PaymentRead | null;
}

export interface ReservationUpdate {
  stylistId: number;
  serviceId: number;
  startTime: string;
}

export interface PaymentRead {
  status:
    | 'pending'
    | 'awaiting_payment'
    | 'paid'
    | 'failed'
    | 'waived'
    | 'cancelled'
    | 'refunding'
    | 'refunded'
    | 'refund_failed';
  amountCents: number;
  currency: string;
  checkoutUrl: string | null;
}

export interface ErrorResponse {
  error: string;
  message: string;
  correlationId: string;
  details?: Array<{ loc: Array<string | number>; msg: string }>;
}

export interface RaceResult {
  status: number;
  body: ReservationRead | ErrorResponse | unknown;
}
