import { computed, inject, Injectable, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';
import { ApiService } from '../api/api.service';
import { AuthResponse, UserLogin, UserRead } from '../api/models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly api = inject(ApiService);
  private readonly storedToken =
    typeof sessionStorage === 'undefined' ? null : sessionStorage.getItem('bookbeau-token');
  private readonly storedUser =
    typeof sessionStorage === 'undefined'
      ? null
      : sessionStorage.getItem('bookbeau-user');

  readonly token = signal<string | null>(this.storedToken);
  readonly user = signal<UserRead | null>(
    this.storedUser ? (JSON.parse(this.storedUser) as UserRead) : null,
  );
  readonly isLoggedIn = computed(() => this.token() !== null);
  readonly isOwner = computed(() => this.user()?.role === 'owner');

  login(body: UserLogin): Observable<AuthResponse> {
    return this.api.login(body).pipe(tap((response) => this.save(response)));
  }

  /** Which buttons to show; the API enforces the same rule. */
  canManage(stylistId: number | null | undefined): boolean {
    return this.isOwner() || (stylistId != null && stylistId === this.user()?.id);
  }

  getToken(): string | null {
    return this.token();
  }

  logout(): void {
    this.clearToken();
  }

  clearToken(): void {
    this.token.set(null);
    this.user.set(null);
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.removeItem('bookbeau-token');
      sessionStorage.removeItem('bookbeau-user');
    }
  }

  private save(response: AuthResponse): void {
    this.token.set(response.accessToken);
    this.user.set(response.user);
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem('bookbeau-token', response.accessToken);
      sessionStorage.setItem('bookbeau-user', JSON.stringify(response.user));
    }
  }
}
