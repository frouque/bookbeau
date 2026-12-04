import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { FeedbackRead, UserRead, UserRole } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';
import { toApiDateTime, toDateTimeLocal } from '../date-time';
import { FeedbackAdminComponent } from './feedback-admin.component';
import { StylistsAdminComponent } from './stylists-admin.component';

const ava = { id: 2, salonId: 1, displayName: 'Ava', role: 'stylist' as UserRole };

function logIn(role: UserRole, id: number, api: object): AuthService {
  TestBed.configureTestingModule({ providers: [{ provide: ApiService, useValue: api }] });
  const auth = TestBed.inject(AuthService);
  auth.token.set('my-token');
  auth.user.set({ ...ava, role, id } as UserRead);
  return auth;
}

function canDeleteFeedback(role: UserRole, id: number, stylistId: number | null): boolean {
  const entry = { id: 5, rating: 4, stylistId } as FeedbackRead;
  logIn(role, id, { getFeedback: () => of([entry]) });
  const fixture = TestBed.createComponent(FeedbackAdminComponent);
  fixture.componentRef.setInput('staff', [ava]);
  fixture.detectChanges();
  const shown = fixture.nativeElement.querySelector('.feedback-delete') !== null;
  TestBed.resetTestingModule();
  return shown;
}

describe('Staff dashboard', () => {
  it('offers to delete only the feedback the user may delete', () => {
    expect(canDeleteFeedback('stylist', 2, 2)).toBe(true);
    expect(canDeleteFeedback('stylist', 2, 3)).toBe(false);
    expect(canDeleteFeedback('stylist', 2, null)).toBe(false);
    expect(canDeleteFeedback('owner', 1, 3)).toBe(true);
    expect(canDeleteFeedback('owner', 1, null)).toBe(true);
  });

  it('keeps the owner logged in after creating a stylist account', () => {
    const auth = logIn('owner', 1, {
      signup: () => of({ accessToken: 'stylist-token', tokenType: 'bearer', user: ava }),
    });
    const fixture = TestBed.createComponent(StylistsAdminComponent);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const values = { displayName: 'Ava', email: 'ava@salon.com', password: 'a-password' };
    for (const [name, value] of Object.entries(values)) {
      const field = element.querySelector<HTMLInputElement>(`[formControlName=${name}]`)!;
      field.value = value;
      field.dispatchEvent(new Event('input'));
    }
    element.querySelector('form')!.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(element.textContent).toContain('Ava can now log in');
    expect(auth.getToken()).toBe('my-token');
    expect(auth.user()?.id).toBe(1);
  });

  it("edits times in the salon's time zone", () => {
    const utc = '2026-12-08T15:00:00.000Z';
    expect(toDateTimeLocal(utc, 'America/Toronto')).toBe('2026-12-08T10:00');
    expect(toApiDateTime('2026-12-08T10:00', 'America/Toronto')).toBe(utc);
    expect(toApiDateTime('2026-12-08T10:00', 'Europe/Paris')).toBe('2026-12-08T09:00:00.000Z');
    // 02:30 is skipped when daylight saving time starts.
    expect(toApiDateTime('2027-03-14T02:30', 'America/Toronto')).toBeNull();
  });
});
